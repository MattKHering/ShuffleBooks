"""ShuffleBooks desktop prototype with explicit experimental device writes."""
import tkinter as tk
from tkinter import ttk, filedialog, messagebox
from pathlib import Path
import shutil
import threading
import queue
import uuid
from detect import detect
from eject import eject
from sync_engine import stage
from deployment import deploy
from recovery import recover
from audio_conversion import convert
from full_backup import backup
from initialize import empty_library
from snapshot_restore import verify as verify_snapshot, restore as restore_snapshot
from removal_plan import plan as plan_removal
from removal_transaction import remove as remove_device_books
from database import parse
from playback_stats import parse as parse_stats, associate
import re
import json
import os
import tempfile
import subprocess
import logging
from logging.handlers import RotatingFileHandler
from tkinter import simpledialog

try:
    from tkinterdnd2 import TkinterDnD, DND_FILES
    Root=TkinterDnD.Tk
except ImportError:
    DND_FILES=None
    Root=tk.Tk

class App(Root):
    def __init__(self):
        super().__init__()
        self.title("ShuffleBooks | Offline audiobook library")
        self.geometry("900x650")
        self.minsize(760,560)
        style=ttk.Style(self)
        if "clam" in style.theme_names(): style.theme_use("clam")
        self.configure(background="#f4f6fa")
        style.configure(".",font=("Segoe UI",10),background="#f4f6fa",foreground="#172338")
        style.configure("TFrame",background="#f4f6fa")
        style.configure("TLabel",background="#f4f6fa",foreground="#172338")
        style.configure("Muted.TLabel",foreground="#52647a")
        style.configure("Section.TLabel",font=("Segoe UI",17,"bold"))
        style.configure("TNotebook",background="#f4f6fa",borderwidth=0)
        style.configure("TNotebook.Tab",padding=(24,12),font=("Segoe UI",11,"bold"),background="#e5eaf1")
        style.map("TNotebook.Tab",background=[("selected","#ffffff")],foreground=[("selected","#1557a5")])
        style.configure("TButton",background="#e7edf5",borderwidth=0)
        style.map("TButton",background=[("active","#d5e2f3"),("disabled","#e9edf2")])
        style.configure("Primary.TButton",background="#195cb5",foreground="#ffffff",borderwidth=0)
        style.map("Primary.TButton",background=[("disabled","#a5b5ca"),("active","#124a95")],foreground=[("disabled","#ffffff")])
        style.configure("Treeview",background="#ffffff",fieldbackground="#ffffff",foreground="#172338",borderwidth=0)
        style.configure("Treeview.Heading",background="#e5eaf1",foreground="#172338",relief="flat")
        style.map("Treeview",background=[("selected","#dbeafe")],foreground=[("selected","#17365d")])
        style.configure("Horizontal.TProgressbar",background="#195cb5",troughcolor="#e1e7ef",borderwidth=0)
        style.configure("Treeview",rowheight=34)
        style.configure("Treeview.Heading",font=("Segoe UI",10,"bold"))
        style.configure("Primary.TButton",font=("Segoe UI",10,"bold"),padding=(14,9))
        style.configure("TButton",padding=(9,6))
        self.library_path=Path(os.environ.get('LOCALAPPDATA',str(Path.home())))/'ShuffleBooks'/'library.json'
        try:
            self.library_path.parent.mkdir(parents=True,exist_ok=True)
            handler=RotatingFileHandler(self.library_path.parent/'diagnostics.log',maxBytes=512000,backupCount=2,encoding='utf-8')
            logging.getLogger('shufflebooks').addHandler(handler)
            logging.getLogger('shufflebooks').setLevel(logging.INFO)
        except OSError:
            pass
        self.books=[]
        self.library_error=None
        try:
            if self.library_path.exists():
                data=json.loads(self.library_path.read_text(encoding='utf-8'))
                if data.get('version')!=1 or not isinstance(data.get('books'),list): raise ValueError('Unknown library format')
                self.books=list(dict.fromkeys(Path(p) for p in data['books'] if isinstance(p,str) and Path(p).is_absolute()))
        except Exception as e:
            self.library_error=str(e)
        self.events=queue.Queue()
        self.progress_events=queue.Queue()
        self.busy=False
        self.protocol("WM_DELETE_WINDOW",self.close)
        self.columnconfigure(0,weight=1)
        self.rowconfigure(0,weight=1)
        frame=ttk.Frame(self,padding=24)
        frame.grid(sticky="nsew")
        frame.columnconfigure(0,weight=1)
        frame.rowconfigure(4,weight=1)
        ttk.Label(frame,text="ShuffleBooks",font=("Segoe UI",24,"bold")).grid(sticky="w")
        ttk.Label(frame,text="Your books. Your Shuffle. No iTunes.").grid(sticky="w",pady=(0,18))
        devicebar=ttk.Frame(frame)
        devicebar.grid(sticky="ew")
        devicebar.columnconfigure(0,weight=1)
        self.device=ttk.Combobox(devicebar,state="readonly")
        self.device.grid(row=0,column=0,sticky="ew")
        self.device.bind("<<ComboboxSelected>>",lambda e:self.storage())
        self.refresh_button=ttk.Button(devicebar,text="Find iPod",command=self.refresh)
        self.refresh_button.grid(row=0,column=1,padx=(8,0))
        self.installed_button=ttk.Button(devicebar,text="On iPod",command=self.installed)
        self.installed_button.grid(row=0,column=2,padx=(8,0))
        self.eject_button=ttk.Button(devicebar,text="Eject",command=self.eject_device)
        self.eject_button.grid(row=0,column=3,padx=(8,0))
        self.space=tk.StringVar(value="Connect your Shuffle")
        storagebar=ttk.Frame(frame)
        storagebar.grid(sticky="ew",pady=(10,16))
        ttk.Label(storagebar,textvariable=self.space,style="Muted.TLabel").pack(anchor="w")
        self.capacity=ttk.Progressbar(storagebar,mode="determinate",maximum=100)
        self.capacity.pack(fill="x",pady=(6,0))
        tabs=ttk.Notebook(frame)
        tabs.grid(sticky="nsew")
        backup_tab=ttk.Frame(tabs,padding=16)
        upload_tab=ttk.Frame(tabs,padding=12)
        recovery_tab=ttk.Frame(tabs,padding=16)
        tabs.add(backup_tab,text="Backup")
        tabs.add(upload_tab,text="Upload")
        tabs.add(recovery_tab,text="Recovery")
        ttk.Label(backup_tab,text="Protect your original iPod",style="Section.TLabel").pack(anchor="w",pady=(8,4))
        ttk.Label(backup_tab,text="Save your music, settings and playlists to your computer before making changes.",wraplength=650,style="Muted.TLabel").pack(anchor="w",pady=(0,20))
        ttk.Label(backup_tab,text="1. Choose a backup folder\n2. Copy device files\n3. Verify file integrity",justify="left").pack(anchor="w",pady=(0,20))
        self.backup_button=ttk.Button(backup_tab,text="Create full backup",command=self.create_backup,style="Primary.TButton")
        self.backup_button.pack(anchor="w")
        ttk.Label(recovery_tab,text="Recover your device",style="Section.TLabel").pack(anchor="w",pady=(8,4))
        ttk.Label(recovery_tab,text="Select your original ShuffleBooks backup folder. Restoration verifies the backup and saves the current device state before replacing iPod files.",wraplength=650,style="Muted.TLabel").pack(anchor="w",pady=(0,20))
        self.restore_button=ttk.Button(recovery_tab,text="Restore original backup (experimental)",command=self.restore_original,style="Primary.TButton")
        self.restore_button.pack(anchor="w",pady=(0,12))
        self.recovery_button=ttk.Button(recovery_tab,text="Advanced deployment / recovery",command=self.hardware)
        self.recovery_button.pack(anchor="w")
        upload_tab.columnconfigure(0,weight=1)
        upload_tab.rowconfigure(1,weight=1)
        toolbar=ttk.Frame(upload_tab)
        toolbar.grid(sticky="ew",pady=8)
        self.add_button=ttk.Button(toolbar,text="Add audiobooks",command=self.add)
        self.add_button.pack(side="left")
        self.folder_button=ttk.Button(toolbar,text="Import chapter folder",command=self.import_folder)
        self.folder_button.pack(side="left",padx=8)
        self.remove_button=ttk.Button(toolbar,text="Remove from library",command=self.remove)
        self.remove_button.pack(side="left",padx=8)
        self.library=ttk.Treeview(upload_tab,columns=("size",),show="tree headings",selectmode="extended")
        self.library.heading("#0",text="Local audiobook library")
        self.library.heading("size",text="Size")
        self.library.column("size",width=130,stretch=False)
        self.library.column("#0",width=460)
        self.library.tag_configure("missing",foreground="#a12622")
        self.library.grid(sticky="nsew",row=1,column=0)
        scroll=ttk.Scrollbar(upload_tab,orient="vertical",command=self.library.yview)
        scroll.grid(row=1,column=1,sticky="ns")
        self.library.configure(yscrollcommand=scroll.set)
        if DND_FILES:
            self.library.drop_target_register(DND_FILES)
            self.library.dnd_bind("<<Drop>>",self.drop_files)
        self.status=tk.StringVar(value="Add audiobooks or drop files into the library. Device writes require confirmation.")
        actions=ttk.Frame(upload_tab)
        actions.grid(sticky="ew",pady=(4,0))
        self.init_button=ttk.Button(actions,text="Preview device initialization",command=self.preview_initialization)
        self.init_button.pack(side="left",padx=(0,8))
        self.preview_button=ttk.Button(actions,text="Preview sync",command=self.preview)
        self.preview_button.pack(side="left")
        self.sync_button=ttk.Button(actions,text="Sync books (experimental)",command=self.sync,style="Primary.TButton")
        self.sync_button.pack(side="right")
        self.test_button=self.recovery_button
        ttk.Label(upload_tab,text="Drag and drop M4B or M4A files into the library. Device writes remain experimental.",style="Muted.TLabel",wraplength=650).grid(sticky="w",pady=8)
        ttk.Label(frame,textvariable=self.status,wraplength=650).grid(sticky="w",pady=12)
        self.progress=ttk.Progressbar(frame,mode="indeterminate")
        self.progress.grid(sticky="ew",pady=(0,6))
        self.progress.grid_remove()
        self.after(100,self.poll)
        self.refresh()
        self.render()
        if self.library_error:
            messagebox.showwarning('Library','Could not load library. Original file will not be overwritten: '+self.library_error)

    def restore_original(self):
        if self.busy or not self.device.get():
            return
        folder=filedialog.askdirectory(title="Select ShuffleBooks-backup folder containing verified.json")
        if not folder:
            return
        if not (Path(folder)/"verified.json").is_file():
            messagebox.showerror("Recovery","Select the parent backup folder, not its device subfolder.")
            return
        safety=filedialog.askdirectory(title="Choose folder for current-state safety backup")
        if not safety:
            return
        if simpledialog.askstring("Confirm restore","This replaces iPod files with the selected backup. Type RESTORE to continue.")!="RESTORE":
            return
        root=Path(self.device.get())
        self.busy=True
        self.controls(False)
        self.status.set("Verifying original backup. Do not disconnect.")
        def work():
            try:
                saved=restore_snapshot(root,folder,safety,confirmed=True,progress=lambda m,p:self.progress_events.put((m,p)))
                self.events.put((True,f"Restore verified. Safety backup: {saved}"))
            except Exception as e:
                self.events.put((False,str(e)))
        threading.Thread(target=work,daemon=True).start()

    def preview_initialization(self):
        if self.busy or not self.device.get():
            messagebox.showinfo("Device setup","Connect and select your iPod first.")
            return
        try:
            root=Path(self.device.get())
            folder=root/"iPod_Control/iTunes"
            original=(folder/"iTunesSD").read_bytes()
            stats=(folder/"iTunesStats").read_bytes()
            candidate,newstats=empty_library(original,stats)
            count=len(parse(original)["tracks"])
            messagebox.showinfo("Initialization preview",f"Validated empty library candidate.\n{count} existing tracks would be removed.\nNo device files were changed.\nInitialization writes are not enabled yet.")
        except Exception as e:
            messagebox.showerror("Initialization preview",str(e))

    def create_backup(self):
        if self.busy or not self.device.get():
            return
        root=Path(self.device.get())
        folder=filedialog.askdirectory(title="Choose backup destination")
        if not folder:
            return
        self.busy=True
        self.controls(False)
        self.status.set("Creating verified backup. Do not disconnect.")
        def work():
            try:
                saved=backup(root,folder,progress=lambda message,percent:self.progress_events.put((message,percent)))
                self.events.put((True,f"Verified backup saved: {saved}"))
            except Exception as e:
                self.events.put((False,str(e)))
        threading.Thread(target=work,daemon=True).start()

    def refresh(self):
        try:
            drives=[str(p) for p in detect()]
            self.device["values"]=drives
            self.device.set(drives[0] if len(drives)==1 else "")
            self.storage()
        except Exception as e:
            self.status.set(str(e))

    def installed(self):
        if self.busy or not self.device.get():
            messagebox.showinfo("On iPod","Select an iPod first.")
            return
        try:
            root=Path(self.device.get()).resolve(strict=True)
            db=root/"iPod_Control/iTunes"
            snapshot=(db/"iTunesSD").read_bytes()
            database=parse(snapshot)
            stats=associate(database,parse_stats((db/"iTunesStats").read_bytes()))
            indices={i for p in database["playlists"] if p["type"]==4 for i in p["tracks"]}
            window=tk.Toplevel(self)
            window.title("Installed audiobooks — experimental management")
            window.geometry("760x400")
            tree=ttk.Treeview(window,columns=("size","bookmark","stats"),show="tree headings")
            tree.heading("#0",text="Audiobook title")
            tree.heading("size",text="Size")
            tree.heading("bookmark",text="DB bookmark")
            tree.heading("stats",text="Stats bookmark (raw)")
            tree.column("#0",width=290)
            for col in ("size","bookmark","stats"): tree.column(col,width=130)
            tree.pack(fill="both",expand=True,padx=12,pady=12)
            total=0
            for i in sorted(indices):
                track=database["tracks"][i]
                row=stats[i]
                path=(root/track["path"].lstrip("/").replace(":","/")).resolve()
                size="Missing"
                if path.is_relative_to(root) and path.is_file():
                    n=path.stat().st_size
                    total+=n
                    size=f"{n/1024**2:.1f} MB"
                ms=track["bookmark_ms"]
                title=Path(track["path"]).name
                if path.is_relative_to(root) and path.is_file():
                    try:
                        info=json.loads(subprocess.check_output(["ffprobe","-v","error","-show_entries","format_tags=title,album","-of","json",str(path)],text=True,timeout=5,creationflags=getattr(subprocess,"CREATE_NO_WINDOW",0)))
                        tags={k.lower():v for k,v in info.get("format",{}).get("tags",{}).items()}
                        title=tags.get("title") or tags.get("album") or title
                    except (OSError,ValueError,subprocess.SubprocessError):
                        pass
                tree.insert("","end",iid=str(i),text=title,values=(size,f"{ms/1000:.1f} s",row["statistics"]["bookmark_raw"]))
            def preview_removal(execute=False):
                if self.busy: return
                selected={int(i) for i in tree.selection()}
                if not selected:
                    messagebox.showinfo("Removal preview","Select an audiobook first.",parent=window)
                    return
                try:
                    if (db/"iTunesSD").read_bytes()!=snapshot:
                        raise ValueError("Device inventory changed. Reopen On iPod.")
                    playlists=[p for p in database["playlists"] if p["type"]==4 and selected.intersection(p["tracks"])]
                    if any(not set(p["tracks"]).issubset(selected) for p in playlists):
                        raise ValueError("Select all tracks belonging to each affected audiobook playlist.")
                    result=plan_removal(snapshot,[p["dbid"] for p in playlists])
                    if execute:
                        folder=filedialog.askdirectory(title="Choose local verified backup destination",parent=window)
                        if not folder: return
                        if Path(folder).resolve().is_relative_to(root):
                            raise ValueError("Backup must be outside the iPod.")
                        if simpledialog.askstring("Experimental removal",f"Remove {len(playlists)} audiobook playlists and {len(result['unreferenced_media'])} unused media files? Hardware compatibility is unverified. Type REMOVE to confirm.",parent=window)!="REMOVE":
                            return
                        if (db/"iTunesSD").read_bytes()!=snapshot:
                            raise ValueError("Device inventory changed. Reopen On iPod.")
                        ids=[p["dbid"] for p in playlists]
                        self.busy=True
                        self.controls(False)
                        window.destroy()
                        self.status.set("Backing up and removing audiobooks. Do not disconnect.")
                        def work():
                            try:
                                outcome=remove_device_books(root,ids,folder,confirmed=True,expected_database=snapshot)
                                self.events.put((True,f"Removed {outcome['removed_files']} audio files. Backup: {outcome['backup']}"))
                            except Exception as e:
                                logging.getLogger("shufflebooks").error("Operation failed: %s",type(e).__name__)
                                self.events.put((False,str(e)))
                        threading.Thread(target=work,daemon=True).start()
                        return
                    messagebox.showinfo("Removal preview",f"Playlists to remove: {len(result['remove_playlists'])}\nTracks to remove: {len(result['remove_track_ids'])}\nShared tracks protected: {len(result['retain_shared_track_ids'])}\nUnused media files: {len(result['unreferenced_media'])}\n\nPreview only. No files changed.",parent=window)
                except Exception as e:
                    messagebox.showerror("Removal preview",str(e),parent=window)
            ttk.Button(window,text="Preview removal",command=preview_removal).pack(pady=6)
            ttk.Button(window,text="Remove selected (experimental)",command=lambda:preview_removal(True)).pack(pady=6)
            ttk.Label(window,text=f"{len(indices)} audiobook tracks · {total/1024**2:.1f} MB · Bookmark interpretation unverified").pack(pady=6)
        except Exception as e:
            messagebox.showerror("On iPod",str(e))

    def eject_device(self):
        if self.busy or not self.device.get(): return
        try:
            result=eject(self.device.get())
            self.device.set("")
            self.storage()
            self.status.set(result)
        except Exception as e:
            messagebox.showwarning("Eject",f"Could not confirm ejection: {e}. Use Windows Safely Remove Hardware before unplugging.")
    def storage(self):
        if not self.device.get():
            self.capacity.configure(value=0)
            self.space.set("Select an accessible iPod")
            return
        try:
            usage=shutil.disk_usage(self.device.get())
            self.capacity.configure(value=100*usage.used/max(usage.total,1))
            self.space.set(f"iPod connected  |  {usage.free/1024**2:.0f} MB free of {usage.total/1024**2:.0f} MB")
        except OSError as e:
            self.capacity.configure(value=0)
            self.space.set(str(e))

    def save_library(self):
        if self.library_error: return
        tmp=None
        try:
            self.library_path.parent.mkdir(parents=True,exist_ok=True)
            with tempfile.NamedTemporaryFile(mode='w',encoding='utf-8',dir=self.library_path.parent,delete=False) as f:
                tmp=Path(f.name)
                json.dump({'version':1,'books':[str(p.resolve()) for p in self.books]},f,indent=2)
                f.flush()
                os.fsync(f.fileno())
            os.replace(tmp,self.library_path)
        except OSError as e:
            messagebox.showerror('Library','Could not save library: '+str(e))
        finally:
            if tmp and tmp.exists(): tmp.unlink(missing_ok=True)

    def add(self):
        for name in filedialog.askopenfilenames(filetypes=[("AAC audiobooks","*.m4b *.m4a")]):
            path=Path(name).resolve()
            if path not in self.books:
                self.books.append(path)
        self.render()
        self.save_library()

    def drop_files(self,event):
        if self.busy: return
        paths=[Path(p).resolve() for p in self.tk.splitlist(event.data)]
        folders=[p for p in paths if p.is_dir()]
        if folders:
            if len(paths)!=1:
                messagebox.showinfo('Import','Drop one chapter folder at a time, or multiple M4B files.')
                return
            self.import_folder(str(folders[0]))
            return
        if any(not p.is_file() or p.suffix.lower() not in ('.m4b','.m4a') for p in paths):
            messagebox.showinfo('Import','Drop M4B/M4A files or a folder containing audio chapters.')
            return
        self.books=list(dict.fromkeys(self.books+paths))
        self.render()
        self.save_library()

    def import_folder(self,folder=None):
        if self.busy: return
        if folder is None: folder=filedialog.askdirectory(title="Select folder containing audiobook chapters")
        if not folder: return
        root=Path(folder)
        def natural(p):
            return [(0,int(x)) if x.isdigit() else (1,x.casefold()) for x in re.split(r"(\d+)",p.name)]
        sources=sorted((p for p in root.iterdir() if p.is_file() and p.suffix.lower() in (".mp3",".m4a",".wav",".flac",".ogg")),key=natural)
        if not sources:
            messagebox.showinfo("Import","No supported audio chapters found.")
            return
        bitrate=simpledialog.askinteger("Compression","Choose 48, 64, 96 or 128 kbps",initialvalue=64)
        if bitrate is None: return
        if bitrate not in (48,64,96,128):
            messagebox.showerror("Import","Choose one of the listed bitrates.")
            return
        name=filedialog.asksaveasfilename(title="Save converted audiobook locally",initialfile=root.name+".m4b",defaultextension=".m4b",filetypes=[("Audiobook","*.m4b")])
        if not name: return
        output=Path(name).resolve()
        if any(output.is_relative_to(Path(d).resolve()) for d in detect()):
            messagebox.showerror("Import","Save to your computer, not the iPod.")
            return
        if not messagebox.askokcancel("Chapter order","Convert in this order?\n"+"\n".join(p.name for p in sources[:15])+ (f"\n… and {len(sources)-15} more" if len(sources)>15 else "")):
            return
        self.busy=True
        self.controls(False)
        self.status.set("Converting chapters locally…")
        def work():
            try:
                result=convert(sources,output,root.name,bitrate)
                self.events.put((True,result))
            except Exception as e:
                logging.getLogger("shufflebooks").error("Operation failed: %s",type(e).__name__)
                self.events.put((False,str(e)))
        threading.Thread(target=work,daemon=True).start()

    def remove(self):
        selected={int(i) for i in self.library.selection()}
        self.books=[p for i,p in enumerate(self.books) if i not in selected]
        self.render()
        self.save_library()

    def render(self):
        self.library.delete(*self.library.get_children())
        for i,p in enumerate(self.books):
            try: size=f"{p.stat().st_size/1024**2:.1f} MB"
            except OSError: size="Missing file"
            self.library.insert("","end",iid=str(i),text=p.stem,values=(size,),tags=("missing",) if not p.is_file() else ())

    def preview(self):
        if self.busy or not self.books or not self.device.get():
            messagebox.showinfo("ShuffleBooks","Select an iPod and at least one chaptered audiobook.")
            return
        folder=filedialog.askdirectory(title="Choose a local preview folder")
        if not folder: return
        output=Path(folder)/("ShuffleBooks-"+uuid.uuid4().hex[:12])
        device=self.device.get()
        books=[self.books[int(i)] for i in self.library.selection()] or list(self.books)
        if any(not p.is_file() for p in books):
            messagebox.showerror('Library','Some selected books are missing. Remove or reimport them before staging.')
            return
        self.busy=True
        self.controls(False)
        self.status.set("Preparing local preview…")
        def work():
            try:
                result=stage(device,books,output)
                if result["status"]=="nothing_to_sync":
                    self.events.put((True,"All selected audiobooks already exist. No changes needed."))
                else:
                    self.events.put((True,f"Preview saved to {output}. {result['progress']['retained']} existing records retained; {len(result.get('skipped',[]))} duplicates skipped. No device writes."))
            except Exception as e:
                logging.getLogger("shufflebooks").error("Operation failed: %s",type(e).__name__)
                self.events.put((False,str(e)))
        threading.Thread(target=work,daemon=True).start()

    def sync(self):
        if self.busy or not self.device.get() or not self.books:
            messagebox.showinfo("Sync","Select an iPod and audiobook files.")
            return
        device=self.device.get()
        books=[self.books[int(i)] for i in self.library.selection()] or list(self.books)
        if any(not p.is_file() for p in books):
            messagebox.showerror("Sync","Selected audiobook files are missing.")
            return
        folder=filedialog.askdirectory(title="Choose local backup and staging destination")
        if not folder: return
        root=Path(folder).resolve()
        if root.is_relative_to(Path(device).resolve()):
            messagebox.showerror("Sync","Choose a destination outside the iPod.")
            return
        if simpledialog.askstring("Experimental sync",f"Prepare and transfer {len(books)} selected books after a verified backup. Hardware compatibility is unverified. Type SYNC to confirm.")!="SYNC":
            return
        self.busy=True
        self.controls(False)
        self.status.set("Preparing sync and verified backup. Do not disconnect.")
        def work():
            try:
                output=root/("ShuffleBooks-"+uuid.uuid4().hex)
                result=stage(device,books,output)
                if result["status"]=="nothing_to_sync":
                    self.events.put((True,"All selected audiobooks already exist. No changes made."))
                    return
                saved=backup(device,root)
                deploy(device,output,experimental=True)
                self.events.put((True,f"Sync finished: {len(result['books'])} added, {len(result.get('skipped',[]))} skipped. Backup: {saved}. Playback compatibility unverified."))
            except Exception as e:
                logging.getLogger("shufflebooks").error("Operation failed: %s",type(e).__name__)
                self.events.put((False,str(e)))
        threading.Thread(target=work,daemon=True).start()

    def hardware(self):
        if self.busy or not self.device.get():
            messagebox.showinfo("Hardware test","Select an iPod first.")
            return
        choice=messagebox.askyesnocancel("Experimental hardware test","Hardware compatibility is unverified. Deployment first creates and verifies a local full-file backup.\n\nYes: deploy a staged package.\nNo: recover an interrupted deployment.\nCancel: leave device unchanged.")
        if choice is None: return
        folder=filedialog.askdirectory(title="Select existing ShuffleBooks staging package")
        if not folder: return
        backup_folder=filedialog.askdirectory(title="Choose local destination for verified full-device backup") if choice else None
        if choice and not backup_folder: return
        operation="DEPLOY" if choice else "RECOVER"
        if simpledialog.askstring("Confirm experimental write",f"Type {operation} to confirm. Do not disconnect during operation.")!=operation:
            return
        device=self.device.get()
        self.busy=True
        self.controls(False)
        self.status.set("Experimental device operation in progress. Do not disconnect.")
        def work():
            try:
                if choice:
                    saved=backup(device,backup_folder)
                    result=deploy(device,folder,experimental=True)
                    result=f'{result}; verified backup: {saved}'
                else:
                    result=recover(device,folder,confirmed=True)
                self.events.put((True,f"Operation finished: {result}. Hardware playback remains to be verified."))
            except Exception as e:
                logging.getLogger("shufflebooks").error("Operation failed: %s",type(e).__name__)
                self.events.put((False,str(e)))
        threading.Thread(target=work,daemon=True).start()

    def controls(self,enabled):
        for button in (self.refresh_button,self.installed_button,self.eject_button,self.add_button,self.folder_button,self.remove_button,self.preview_button,self.sync_button,self.test_button,self.backup_button,self.restore_button,self.init_button):
            button.configure(state="normal" if enabled else "disabled")
        self.device.configure(state="readonly" if enabled else "disabled")
        self.progress.stop()
        if enabled:
            self.progress.grid_remove()
        else:
            self.progress.configure(mode="indeterminate",value=0)
            self.progress.grid()
            self.progress.start(12)

    def poll(self):
        try:
            while True:
                message,percent=self.progress_events.get_nowait()
                if self.busy:
                    self.status.set(message)
                    self.progress.stop()
                    if percent is None:
                        self.progress.configure(mode="indeterminate")
                        self.progress.start(12)
                    else:
                        self.progress.configure(mode="determinate",value=percent)
        except queue.Empty: pass
        try:
            ok,msg=self.events.get_nowait()
            self.busy=False
            self.controls(True)
            self.storage()
            if ok and isinstance(msg,Path):
                if msg not in self.books: self.books.append(msg)
                self.render()
                self.save_library()
                msg=f"Converted and added {msg.name}"
            self.status.set(msg)
            if not ok: messagebox.showerror("Operation failed",msg)
        except queue.Empty: pass
        self.after(100,self.poll)

    def close(self):
        if self.busy:
            messagebox.showinfo("ShuffleBooks","Wait for the current operation to finish.")
        else: self.destroy()

if __name__=="__main__":
    import sys
    if "--self-test" in sys.argv:
        report=Path(sys.argv[sys.argv.index("--self-test")+1])
        try:
            import tkinterdnd2
            for tool in ("ffmpeg","ffprobe"):
                subprocess.check_output([tool,"-version"],stderr=subprocess.STDOUT,creationflags=getattr(subprocess,"CREATE_NO_WINDOW",0),timeout=30)
            root=App()
            root.withdraw()
            root.update_idletasks()
            root.update()
            assert root.sync_button.winfo_exists()
            assert root.eject_button.winfo_exists()
            root.destroy()
            report.write_text("PASS",encoding="utf-8")
        except Exception as e:
            report.write_text("FAIL: "+repr(e),encoding="utf-8")
            sys.exit(1)
    else:
        App().mainloop()
