"""ShuffleBooks desktop prototype. No device writes."""
import tkinter as tk
from tkinter import ttk, filedialog, messagebox
from pathlib import Path
import shutil
import threading
import queue
import uuid
from detect import detect
from sync_engine import stage
from deployment import deploy
from recovery import recover
from audio_conversion import convert
import re
from tkinter import simpledialog

class App(tk.Tk):
    def __init__(self):
        super().__init__()
        self.title("ShuffleBooks — Preview")
        self.geometry("780x560")
        self.minsize(600,440)
        self.books=[]
        self.events=queue.Queue()
        self.busy=False
        self.protocol("WM_DELETE_WINDOW",self.close)
        self.columnconfigure(0,weight=1)
        self.rowconfigure(0,weight=1)
        frame=ttk.Frame(self,padding=24)
        frame.grid(sticky="nsew")
        frame.columnconfigure(0,weight=1)
        frame.rowconfigure(5,weight=1)
        ttk.Label(frame,text="ShuffleBooks",font=("Segoe UI",24,"bold")).grid(sticky="w")
        ttk.Label(frame,text="Offline audiobook manager · Experimental preview").grid(sticky="w",pady=(0,18))
        devicebar=ttk.Frame(frame)
        devicebar.grid(sticky="ew")
        devicebar.columnconfigure(0,weight=1)
        self.device=ttk.Combobox(devicebar,state="readonly")
        self.device.grid(row=0,column=0,sticky="ew")
        self.device.bind("<<ComboboxSelected>>",lambda e:self.storage())
        self.refresh_button=ttk.Button(devicebar,text="Find iPod",command=self.refresh)
        self.refresh_button.grid(row=0,column=1,padx=(8,0))
        self.space=tk.StringVar(value="Connect your Shuffle")
        ttk.Label(frame,textvariable=self.space).grid(sticky="w",pady=8)
        toolbar=ttk.Frame(frame)
        toolbar.grid(sticky="ew",pady=8)
        self.add_button=ttk.Button(toolbar,text="Add audiobooks",command=self.add)
        self.add_button.pack(side="left")
        self.folder_button=ttk.Button(toolbar,text="Import chapter folder",command=self.import_folder)
        self.folder_button.pack(side="left",padx=8)
        self.remove_button=ttk.Button(toolbar,text="Remove selected",command=self.remove)
        self.remove_button.pack(side="left",padx=8)
        self.library=ttk.Treeview(frame,columns=("size",),show="tree headings",selectmode="extended")
        self.library.heading("#0",text="Audiobook")
        self.library.heading("size",text="Size")
        self.library.column("size",width=110,stretch=False)
        self.library.grid(sticky="nsew")
        self.status=tk.StringVar(value="Preview only — your iPod will not be modified.")
        ttk.Label(frame,textvariable=self.status,wraplength=650).grid(sticky="w",pady=12)
        self.preview_button=ttk.Button(frame,text="Prepare sync preview",command=self.preview)
        self.preview_button.grid(sticky="e")
        self.test_button=ttk.Button(frame,text="Experimental hardware test",command=self.hardware)
        self.test_button.grid(sticky="e",pady=6)
        self.after(100,self.poll)
        self.refresh()

    def refresh(self):
        try:
            drives=[str(p) for p in detect()]
            self.device["values"]=drives
            self.device.set(drives[0] if len(drives)==1 else "")
            self.storage()
        except Exception as e:
            self.status.set(str(e))

    def storage(self):
        if not self.device.get():
            self.space.set("Select an accessible iPod")
            return
        try:
            usage=shutil.disk_usage(self.device.get())
            self.space.set(f"{usage.free/1024**2:.0f} MB free of {usage.total/1024**2:.0f} MB")
        except OSError as e:
            self.space.set(str(e))

    def add(self):
        for name in filedialog.askopenfilenames(filetypes=[("AAC audiobooks","*.m4b *.m4a")]):
            path=Path(name)
            if path not in self.books:
                self.books.append(path)
        self.render()

    def import_folder(self):
        if self.busy: return
        folder=filedialog.askdirectory(title="Select folder containing audiobook chapters")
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
                self.events.put((False,str(e)))
        threading.Thread(target=work,daemon=True).start()

    def remove(self):
        selected={int(i) for i in self.library.selection()}
        self.books=[p for i,p in enumerate(self.books) if i not in selected]
        self.render()

    def render(self):
        self.library.delete(*self.library.get_children())
        for i,p in enumerate(self.books):
            try: size=f"{p.stat().st_size/1024**2:.1f} MB"
            except OSError: size="Unavailable"
            self.library.insert("","end",iid=str(i),text=p.stem,values=(size,))

    def preview(self):
        if self.busy or not self.books or not self.device.get():
            messagebox.showinfo("ShuffleBooks","Select an iPod and at least one chaptered audiobook.")
            return
        folder=filedialog.askdirectory(title="Choose a local preview folder")
        if not folder: return
        output=Path(folder)/("ShuffleBooks-"+uuid.uuid4().hex[:12])
        device=self.device.get()
        books=list(self.books)
        self.busy=True
        self.controls(False)
        self.status.set("Preparing local preview…")
        def work():
            try:
                result=stage(device,books,output)
                self.events.put((True,f"Preview saved to {output}. {result['progress']['retained']} existing records retained. No device writes."))
            except Exception as e:
                self.events.put((False,str(e)))
        threading.Thread(target=work,daemon=True).start()

    def hardware(self):
        if self.busy or not self.device.get():
            messagebox.showinfo("Hardware test","Select an iPod first.")
            return
        choice=messagebox.askyesnocancel("Experimental hardware test","Hardware compatibility is unverified. Back up ALL files on the iPod before proceeding.\n\nYes: deploy a staged package.\nNo: recover an interrupted deployment.\nCancel: leave device unchanged.")
        if choice is None: return
        folder=filedialog.askdirectory(title="Select existing ShuffleBooks staging package")
        if not folder: return
        operation="DEPLOY" if choice else "RECOVER"
        if simpledialog.askstring("Confirm experimental write",f"Type {operation} to confirm. Do not disconnect during operation.")!=operation:
            return
        device=self.device.get()
        self.busy=True
        self.controls(False)
        self.status.set("Experimental device operation in progress. Do not disconnect.")
        def work():
            try:
                result=deploy(device,folder,experimental=True) if choice else recover(device,folder,confirmed=True)
                self.events.put((True,f"Operation finished: {result}. Hardware playback remains to be verified."))
            except Exception as e:
                self.events.put((False,str(e)))
        threading.Thread(target=work,daemon=True).start()

    def controls(self,enabled):
        for button in (self.refresh_button,self.add_button,self.folder_button,self.remove_button,self.preview_button,self.test_button):
            button.configure(state="normal" if enabled else "disabled")
        self.device.configure(state="readonly" if enabled else "disabled")

    def poll(self):
        try:
            ok,msg=self.events.get_nowait()
            self.busy=False
            self.controls(True)
            if ok and isinstance(msg,Path):
                if msg not in self.books: self.books.append(msg)
                self.render()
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
    App().mainloop()
