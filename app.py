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
from work_progress import Work
from confirmation import confirm
from book_queue import FolderBook,queue_item,chapters,queue_size
from sync_engine import stage
import sys
from sync_engine import FOLLOWUP
MANAGE = "--manage-test" in sys.argv
MULTI = "--multi-test" in sys.argv or MANAGE
ALPHA_ONLY = "--alpha-test" in sys.argv
TEST_MODE = MULTI or ALPHA_ONLY
SAMPLES = [Path(sys.executable).parent/name for name in (["Alpha.m4b",*FOLLOWUP] if MANAGE else FOLLOWUP if MULTI else ["Alpha.m4b"])]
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
            if not MANAGE and self.library_path.exists():
                data=json.loads(self.library_path.read_text(encoding='utf-8'))
                if data.get('version')!=1 or not isinstance(data.get('books'),list): raise ValueError('Unknown library format')
                self.books=list(dict.fromkeys(Path(p) for p in data['books'] if isinstance(p,str) and Path(p).is_absolute()))
        except Exception as e:
            self.library_error=str(e)
        self.events=queue.Queue()
        self.progress_events=queue.Queue()
        self.item_events=queue.Queue()
        def report(message,percent):
            self.progress_events.put((message,percent))
        report.items=lambda done,total:self.item_events.put(("Titles",done,total,None,None))
        report.transfer=lambda *event:self.item_events.put(event)
        self.report_progress=report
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
        from library_tab import LibraryTab
        self.manager=LibraryTab(tabs,self)
        tabs.add(self.manager,text="Wipe / Manage")
        self.device.bind("<<ComboboxSelected>>",self.manager.invalidate,add="+")
        self.device.bind("<<ComboboxSelected>>",self.manager.auto_load,add="+")
        tabs.bind("<<NotebookTabChanged>>",self.manager.auto_load,add="+")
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
        self.add_button=ttk.Button(toolbar,text="Browse…",command=self.add)
        self.add_button.pack(side="left")
        self.folder_button=ttk.Button(toolbar,text="Add folder…" if MANAGE else "Import chapter folder",command=self.import_folder)
        self.folder_button.pack(side="left",padx=8)
        self.remove_button=ttk.Button(toolbar,text="Remove selected",command=self.remove)
        self.remove_button.pack(side="left",padx=8)
        self.library=ttk.Treeview(upload_tab,columns=("size","remove") if MANAGE else ("size",),show="tree headings",selectmode="extended")
        self.library.heading("#0",text="Upload queue • drop books or folders here")
        if MANAGE:
            ttk.Button(toolbar,text="Select all",command=lambda:self.library.selection_set(self.library.get_children())).pack(side="left")
            self.queue_info=tk.StringVar(value="Drop audiobook files below")
            ttk.Label(toolbar,textvariable=self.queue_info).pack(side="right",padx=8)
            self.library.bind("<<TreeviewSelect>>",lambda event:self.queue_summary())
            self.library.heading("remove",text="Remove")
            self.library.column("remove",width=86,anchor="center",stretch=False)
            self.library.bind("<Button-1>",self.queue_click)
            self.library.bind("<Delete>",lambda event:self.remove() if not self.busy else None)
            self.library.tag_configure("chapter",foreground="#52647a",background="#f3f6fa")
            self.library.tag_configure("folder",foreground="#174a88",font=("Segoe UI",10,"bold"))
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
        if MANAGE:
            self.title_button=ttk.Button(actions,text="Add missing spoken titles",command=self.add_titles)
            self.title_button.pack(side="left",padx=6)
            self.speak=tk.BooleanVar(value=True)
            ttk.Checkbutton(actions,text="Speak book titles",variable=self.speak).pack(side="left")
        self.sync_button=ttk.Button(actions,text="Sync books (experimental)",command=self.sync,style="Primary.TButton")
        self.sync_button.pack(side="right")
        self.test_button=self.recovery_button
        ttk.Label(upload_tab,text="Drop a folder for one book, or files for separate books. Use the arrow to see chapters. Selecting a chapter selects its whole book. × removes a book from this queue only." if MANAGE else "Bravo and Charlie are preselected. Alpha must already be installed." if MULTI else "Alpha.m4b is preselected. Preview first. Keep the backup created during sync." if TEST_MODE else "Drag and drop M4B or M4A files into the library. Device writes remain experimental.",style="Muted.TLabel",wraplength=650).grid(sticky="w",pady=8)
        ttk.Label(frame,textvariable=self.status,wraplength=650).grid(sticky="w",pady=12)
        self.progress=ttk.Progressbar(frame,mode="determinate",maximum=100)
        self.progress.grid(sticky="ew",pady=(0,6))
        self.progress.grid_remove()
        self.detail=ttk.Label(frame,text="",style="Muted.TLabel")
        self.detail.grid(sticky="w",pady=(0,3))
        self.detail.grid_remove()
        self.item_progress=ttk.Progressbar(frame,mode="determinate",maximum=100)
        self.item_progress.grid(sticky="ew",pady=(0,5))
        self.item_progress.grid_remove()
        self.after(100,self.poll)
        self.refresh()
        if TEST_MODE:
            self.title("ShuffleBooks | Library manager" if MANAGE else "ShuffleBooks | Three-book test" if MULTI else "ShuffleBooks | Alpha hardware test")
            self.books=[] if MANAGE else SAMPLES
            self.library_error=None
            for button in (self.folder_button,self.remove_button,self.add_button,
                           self.test_button,self.init_button,self.installed_button):
                if MANAGE and button in (self.folder_button,self.remove_button,self.add_button): continue
                button.pack_forget() if button.winfo_manager()=="pack" else button.grid_remove()
            self.sync_button.configure(text="Upload" if MANAGE else "Add Bravo and Charlie" if MULTI else "Sync Alpha (experimental)")
            self.status.set("Browse or drop M4B, M4A or MP3 files and book folders. Upload includes a verified backup." if MANAGE else "Check the drive, then preview Bravo and Charlie." if MULTI else "Alpha only. Check the drive and preview before syncing.")
        self.render()
        if self.library_error:
            messagebox.showwarning('Library','Could not load library. Original file will not be overwritten: '+self.library_error)

    def add_titles(self):
        from title_update import pending,install
        if self.busy or not self.device.get():
            messagebox.showinfo("Spoken titles","Select your Shuffle first.")
            return
        try:
            plan=pending(self.device.get())
        except Exception as exc:
            messagebox.showerror("Spoken titles",str(exc))
            return
        titles=list(plan[3].values())
        if not titles:
            messagebox.showinfo("Spoken titles","No missing audiobook titles with readable metadata were found.")
            return
        names="\n".join(titles[:10])
        if len(titles)>10: names+=f"\n… plus {len(titles)-10} more"
        if not confirm(self,"spoken titles",f"Add {len(titles)} missing titles to {plan[0]}?\n{names}\n\nThis backs up the Shuffle first and leaves playback records unchanged."):
            return
        folder=filedialog.askdirectory(title="Choose a backup destination on your PC")
        if not folder:return
        self.busy=True
        self.controls(False)
        self.status.set("Preparing spoken titles. Keep the Shuffle connected.")
        def work():
            try:
                saved=install(plan,folder,confirmed=True,progress=self.report_progress)
                self.events.put((True,f"Added {len(titles)} spoken titles. Playback records unchanged. Backup: {saved}"))
            except Exception as exc:self.events.put((False,str(exc)))
        threading.Thread(target=work,daemon=True).start()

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
        if not confirm(self,"restore",f"Replace files on {self.device.get()} with the backup below?\n\n{folder}\n\nA safety backup will be created first. Progress will revert to the selected snapshot."):
            return
        root=Path(self.device.get())
        self.busy=True
        self.controls(False)
        self.status.set("Verifying original backup. Do not disconnect.")
        def work():
            try:
                saved=restore_snapshot(root,folder,safety,confirmed=True,progress=self.report_progress)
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
                saved=backup(root,folder,progress=self.report_progress)
                self.events.put((True,f"Verified backup saved: {saved}"))
            except Exception as e:
                self.events.put((False,str(e)))
        threading.Thread(target=work,daemon=True).start()

    def refresh(self):
        self.manager.invalidate()
        try:
            drives=[str(p) for p in detect()]
            self.device["values"]=drives
            self.device.set(drives[0] if len(drives)==1 else "")
            self.storage()
            self.manager.auto_load()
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
                        if not confirm(window,"removal",f"Remove {len(playlists)} audiobook playlists and {len(result['unreferenced_media'])} unused media files from {root}? A verified backup will be created first."):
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
        if MANAGE: return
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

    def enqueue(self,paths):
        if not paths or self.busy:return
        try:
            incoming=[queue_item(p) for p in paths]
        except (OSError,ValueError) as exc:
            messagebox.showerror("Upload",str(exc))
            return
        # A folder supersedes its loose chapter files in this queue.
        items=list(dict.fromkeys(self.books+incoming))
        folders={item.root:item for item in items if isinstance(item,FolderBook)}
        grouped={p for item in folders.values() for p in chapters(item)}
        self.books=[i for i in items if (isinstance(i,FolderBook) and folders[i.root]==i)
                    or (not isinstance(i,FolderBook) and i not in grouped)]
        self.render()
        self.status.set(f"{len(self.books)} books queued. Highlight books to upload a subset, or upload all.")

    def queue_click(self,event):
        if self.library.identify_region(event.x,event.y) not in ("tree","cell"):return
        key=self.library.identify_row(event.y)
        if not key:return
        if self.busy:return "break"
        if self.library.identify_column(event.x)=="#2":
            if not self.library.parent(key):self.remove_rows({int(key)})
            return "break"
        if "indicator" in self.library.identify_element(event.x,event.y):
            self.library.item(key,open=not self.library.item(key,"open"))
            return "break"

    def selected_books(self):
        return {int(self.library.parent(key) or key) for key in self.library.selection()
                if self.library.exists(key)}

    def remove_rows(self,indices):
        if self.busy or not indices:return
        keep=self.selected_books()-indices
        remaining=[(i,b) for i,b in enumerate(self.books) if i not in indices]
        self.books=[b for _,b in remaining]
        self.render()
        self.library.selection_set([str(j) for j,(i,_) in enumerate(remaining) if i in keep])
        self.save_library()
        self.status.set("Removed from the queue only. Your files and iPod are unchanged.")

    def add(self):
        if MANAGE:
            names=filedialog.askopenfilenames(title="Choose audiobooks",filetypes=[("Audiobooks","*.m4b *.m4a *.mp3")])
            self.enqueue([Path(n).resolve() for n in names])
            return
        for name in filedialog.askopenfilenames(filetypes=[("AAC audiobooks","*.m4b *.m4a")]):
            path=Path(name).resolve()
            if path not in self.books:
                self.books.append(path)
        self.render()
        self.save_library()

    def drop_files(self,event):
        if TEST_MODE and not MANAGE: return
        if self.busy: return
        paths=[Path(p).resolve() for p in self.tk.splitlist(event.data)]
        folders=[p for p in paths if p.is_dir()]
        if MANAGE:
            self.enqueue(paths)
            return "copy"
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
        if MANAGE:
            self.enqueue([Path(folder)])
            return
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
        self.remove_rows(self.selected_books())

    def upload_files(self):
        if MULTI and not MANAGE:
            return list(SAMPLES)
        selected=self.selected_books()
        return [b for i,b in enumerate(self.books) if not selected or i in selected]

    def queue_summary(self):
        if not MANAGE:return
        books=self.upload_files()
        try:
            size=sum(queue_size(item) for item in books)
            count=sum(len(chapters(item)) for item in books)
            self.queue_info.set(f"{len(books)} books • {count} files • {size/1048576:.1f} MB")
            self.sync_button.configure(text=f"Upload ({len(books)})")
        except OSError:
            self.queue_info.set("File missing. Check the queue.")

    def render(self):
        expanded={self.library.item(k,"text") for k in self.library.get_children() if self.library.item(k,"open")}
        self.library.delete(*self.library.get_children())
        for i,item in enumerate(self.books):
            folder=isinstance(item,FolderBook)
            try: size=f"{queue_size(item)/1024**2:.1f} MB"
            except OSError: size="Missing file"
            values=(size,"×") if MANAGE else (size,)
            self.library.insert("","end",iid=str(i),text=item.name,values=values,
                tags=("missing" if size=="Missing file" else "folder" if folder else "book",),
                open=folder and item.name in expanded)
            if folder:
                for j,path in enumerate(item.chapters,1):
                    try: mb=f"{path.stat().st_size/1048576:.1f} MB"
                    except OSError: mb="Missing file"
                    self.library.insert(str(i),"end",iid=f"{i}.{j}",tags=("chapter",),
                        text=f"{j:02}   {path.relative_to(item.root)}",values=(mb,""))
        self.queue_summary()

    def preview(self):
        if self.busy or not self.books or not self.device.get():
            messagebox.showinfo("ShuffleBooks","Choose an iPod and add audiobook files.")
            return
        folder=filedialog.askdirectory(title="Choose a local preview folder")
        if not folder: return
        output=Path(folder)/("ShuffleBooks-"+uuid.uuid4().hex[:12])
        device=self.device.get()
        announce=MANAGE and self.speak.get()
        books=self.upload_files()
        if any(not p.is_file() for item in books for p in chapters(item)):
            messagebox.showerror('Library','Some selected books are missing. Remove or reimport them before staging.')
            return
        self.busy=True
        self.controls(False)
        self.status.set("Preparing local preview…")
        def work():
            try:
                result=stage(device,books,output,alpha_only=ALPHA_ONLY,followup=MULTI and not MANAGE,local=MANAGE,announce=announce,progress=self.report_progress)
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
        announce=MANAGE and self.speak.get()
        books=self.upload_files()
        if any(not p.is_file() for item in books for p in chapters(item)):
            messagebox.showerror("Sync","Selected audiobook files are missing.")
            return
        folder=filedialog.askdirectory(title="Choose local backup and staging destination")
        if not folder: return
        root=Path(folder).resolve()
        if root.is_relative_to(Path(device).resolve()):
            messagebox.showerror("Sync","Choose a destination outside the iPod.")
            return
        names="\n".join(f"{p.name} ({len(p.chapters)} chapters)" if isinstance(p,FolderBook) else p.name for p in books[:6])
        if len(books)>6: names+=f"\n… plus {len(books)-6} more"
        if not confirm(self,"upload",f"Upload {len(books)} book(s) to {device}?\n\n{names}\n\nA full backup will be verified before transfer. Keep the Shuffle connected."):
            return
        self.busy=True
        self.controls(False)
        self.status.set("Preparing sync and verified backup. Do not disconnect.")
        def work():
            try:
                output=root/("ShuffleBooks-"+uuid.uuid4().hex)
                work=Work(self.report_progress)
                result=stage(device,books,output,alpha_only=ALPHA_ONLY,followup=MULTI and not MANAGE,local=MANAGE,announce=announce,progress=work)
                if result["status"]=="nothing_to_sync":
                    self.events.put((True,"All selected audiobooks already exist. No changes made."))
                    return
                saved=backup(device,root,progress=work)
                from snapshot_restore import record_additions
                record_additions(saved,result)
                deploy(device,output,experimental=True,progress=work)
                from book_groups import remember_titles
                try:
                    remember_titles(self.library_path.parent,result["books"])
                except OSError:
                    logging.getLogger("shufflebooks").warning("Could not save local display titles")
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
        if not confirm(self,"deployment" if choice else "recovery",f"{operation.title()} on {self.device.get()} using this package?\n\n{folder}\n\nKeep the Shuffle connected until the operation finishes."):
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
        self.manager.enabled(enabled)
        if MANAGE: self.title_button.configure(state="normal" if enabled else "disabled")
        for button in (self.refresh_button,self.installed_button,self.eject_button,self.add_button,self.folder_button,self.remove_button,self.preview_button,self.sync_button,self.test_button,self.backup_button,self.restore_button,self.init_button):
            button.configure(state="normal" if enabled else "disabled")
        self.device.configure(state="readonly" if enabled else "disabled")
        self.item_progress.grid_remove()
        self.detail.grid_remove()
        if not enabled:
            self.item_events=queue.Queue()
            self.progress_events=queue.Queue()
            self.progress.configure(value=0)
            self.progress.grid()

    def poll(self):
        detail=None
        try:
            while True:
                detail=self.item_events.get_nowait()
        except queue.Empty:pass
        if self.busy and detail:
            phase,done,total,verified,count=detail
            if verified is None and done>=total:
                self.item_progress.grid_remove()
                self.detail.grid_remove()
            else:
                pct=100*done/max(1,total)
                if verified is None:
                    text=f"Spoken titles • {done} of {total} prepared"
                else:
                    text=(f"Upload {int(pct)}%  •  {done/1048576:.1f} of {total/1048576:.1f} MiB written"
                          f"  •  {verified} of {count} files verified")
                self.detail.configure(text=text)
                self.detail.grid()
                self.item_progress.configure(value=pct)
                self.item_progress.grid()
        latest=None
        try:
            while True:
                latest=self.progress_events.get_nowait()
        except queue.Empty: pass
        if self.busy and latest:
            message,percent=latest
            value=min(99,int(percent or 0))
            self.progress.configure(value=value)
            self.status.set(f"Overall {value}%  •  {message}")
        try:
            ok,msg=self.events.get_nowait()
            self.busy=False
            if ok:
                self.progress.configure(value=100)
                current=self.progress_events
                self.after(2500,lambda:self.progress.grid_remove() if current is self.progress_events else None)
            else:
                self.progress.grid_remove()
            self.controls(True)
            self.storage()
            if ok and isinstance(msg,tuple) and msg[0]=="inventory":
                self.manager.received(msg[1])
                msg=("Inventory loaded. Check only the items you want to remove." if msg[1][1] is not None else "Read-only inventory. Database validation failed.")
            else:
                self.manager.invalidate()
                if ok and self.manager.master.select()==str(self.manager):
                    if str(msg).startswith("Removed "):
                        messagebox.showinfo("Library updated",msg)
                    self.after_idle(self.manager.auto_load)
            if ok and isinstance(msg,Path):
                if msg not in self.books: self.books.append(msg)
                self.render()
                self.save_library()
                msg=f"Converted and added {msg.name}"
            self.status.set(f"100%  •  {msg}" if ok else msg)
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
            if not TEST_MODE:
                import tkinterdnd2
            for tool in (() if TEST_MODE else ("ffmpeg","ffprobe")):
                subprocess.check_output([tool,"-version"],stderr=subprocess.STDOUT,creationflags=getattr(subprocess,"CREATE_NO_WINDOW",0),timeout=30)
            root=App()
            root.withdraw()
            root.update_idletasks()
            root.update()
            assert root.manager.winfo_exists()
            assert root.sync_button.winfo_exists()
            if TEST_MODE:
                assert root.books==([] if MANAGE else SAMPLES)
                assert not root.installed_button.winfo_manager()
                assert not root.test_button.winfo_manager()
            assert root.eject_button.winfo_exists()
            if MANAGE:
                assert DND_FILES and root.add_button.winfo_manager()
                from manager_check import check
                check(SAMPLES,root.manager)
            elif MULTI:
                from multi_check import exercise_multi
                exercise_multi(SAMPLES)
            elif TEST_MODE:
                from alpha_check import exercise
                exercise(Path(sys.executable).parent/"Alpha.m4b")
            root.destroy()
            report.write_text("PASS",encoding="utf-8")
        except Exception as e:
            report.write_text("FAIL: "+repr(e),encoding="utf-8")
            sys.exit(1)
    else:
        App().mainloop()
