from tkinter import ttk, messagebox, filedialog, simpledialog
import tkinter as tk
import threading
from pathlib import Path
from confirmation import red_button
from book_groups import group_books,mark
from library_manager import scan,execute,deletion_plan

class LibraryTab(ttk.Frame):
    def __init__(self,tabs,app):
        super().__init__(tabs,padding=12)
        self.app=app
        self.snapshot=None
        self.groups={}
        self.targets={}
        self.chosen=set()
        self.buttons=[]
        self.columnconfigure(0,weight=1)
        self.rowconfigure(2,weight=1)
        bar=ttk.Frame(self)
        bar.grid(row=0,column=0,sticky="ew")
        def button(parent,text,command):
            b=ttk.Button(parent,text=text,command=command)
            b.pack(side="left",padx=(0,5))
            self.buttons.append(b)
            return b
        button(bar,"Refresh",self.load)
        button(bar,"Select all songs",lambda:self.select(False))
        button(bar,"Select entire library",lambda:self.select(True))
        button(bar,"Clear selection",self.clear)
        ttk.Label(bar,text="Search").pack(side="left")
        self.query=tk.StringVar()
        ttk.Entry(bar,textvariable=self.query,width=16).pack(side="left",fill="x",expand=True,padx=4)
        self.query.trace_add("write",lambda *_:self.render())
        ttk.Label(self,text="Use the arrow to see chapters. Check a book to remove all its chapters, or check individual chapters. Bulk actions include hidden results.",wraplength=710).grid(row=1,column=0,sticky="w",pady=6)
        self.tree=ttk.Treeview(self,columns=("pick","kind","size"),show="tree headings",selectmode="none",height=8)
        for key,label,width in (("#0","Title / artist or filename",325),("pick","Delete",78),("kind","Type",128),("size","MB",80)):
            self.tree.heading(key,text=label)
            self.tree.column(key,width=width,stretch=key=="#0",anchor="e" if key=="size" else "center" if key=="pick" else "w")
        self.tree.tag_configure("book",foreground="#174a88",font=("Segoe UI",10,"bold"))
        self.tree.tag_configure("partial",background="#fff3d8",foreground="#684000")
        self.tree.tag_configure("locked",foreground="#707070")
        self.tree.tag_configure("checked",background="#ffe4df",foreground="#832317")
        self.tree.grid(row=2,column=0,sticky="nsew")
        scroll=ttk.Scrollbar(self,command=self.tree.yview)
        scroll.grid(row=2,column=1,sticky="ns")
        self.tree.configure(yscrollcommand=scroll.set)
        self.tree.bind("<Button-1>",self.click)
        self.tree.bind("<space>",lambda e:self.toggle(self.tree.focus()))
        self.path=ttk.Label(self,text="Select a Shuffle to view its files.",wraplength=710)
        self.path.grid(row=3,column=0,sticky="w",pady=5)
        footer=ttk.Frame(self)
        footer.grid(row=4,column=0,sticky="ew")
        self.review=button(footer,"Review deletion…",self.confirm)
        self.count=ttk.Label(footer,text="")
        self.count.pack(side="left",padx=6)
        self.review.configure(state="disabled")

    def invalidate(self,*_):
        self.snapshot=None
        self.groups={}
        self.targets={}
        self.chosen.clear()
        self.path.configure(text="Select a Shuffle or click Refresh.")
        self.render()

    def enabled(self,value):
        for b in self.buttons: b.configure(state="normal" if value else "disabled")
        self.summary()

    def auto_load(self,*_):
        if self.master.select()!=str(self) or self.app.busy:return
        if self.app.device.get():
            self.load()
        else:
            self.invalidate()
            self.path.configure(text="Connect a Shuffle, then click Find iPod and select its drive.")

    def load(self):
        a=self.app
        if a.busy: return
        if not a.device.get():
            messagebox.showinfo("Library","Select a Shuffle first.")
            return
        root=a.device.get()
        self.invalidate()
        self.query.set("")
        self.path.configure(text=f"Reading files on {root}…")
        a.busy=True
        a.controls(False)
        a.status.set("Reading the library and file tags…")
        def worker():
            try: a.events.put((True,("inventory",scan(root,a.report_progress,browse=True))))
            except Exception as exc: a.events.put((False,str(exc)))
        threading.Thread(target=worker,daemon=True).start()

    def received(self,snapshot):
        self.snapshot=snapshot
        self.chosen.clear()
        self.groups=group_books(snapshot,self.app.library_path.parent)
        self.tree.delete(*self.tree.get_children())
        rows=snapshot[3]
        self.path.configure(text=(f"Read only • {snapshot[2]}" if snapshot[1] is None else
            f"{sum(r[0]=='Song' for r in rows)} songs • {sum(r[0]=='Audiobook' for r in rows)} audiobook tracks • "
            f"{sum(r[0].startswith('Missing') for r in rows)} missing • {sum(r[0]=='Unindexed' for r in rows)} unindexed"))
        self.render()

    def select(self,all_media):
        if self.snapshot:
            self.chosen={i for i,row in enumerate(self.snapshot[3]) if row[0] in ("Song","Missing song") or (all_media and row[0] in ("Audiobook","Missing book","Unindexed"))}
            self.render()

    def clear(self):
        self.chosen.clear()
        self.render()

    def summary(self):
        whole=sum(all(i in self.chosen for i in members) for _,members in self.groups.values())
        note=f" • {whole} complete books" if whole else ""
        self.count.configure(text=f"{len(self.tree.get_children())} rows • {len(self.chosen)} items selected{note}")
        self.review.configure(state="normal" if self.chosen and not self.app.busy else "disabled")

    def update_mark(self,key):
        members=self.targets[key]
        flag=mark(members,self.chosen)
        tag={"[X]":"checked","[-]":"partial"}.get(flag,"book" if key in self.groups else "plain")
        self.tree.set(key,"pick",flag)
        self.tree.item(key,tags=(tag,))

    def render(self):
        expanded={k for k in self.tree.get_children() if self.tree.item(k,"open")}
        self.tree.delete(*self.tree.get_children())
        self.targets={}
        if not self.snapshot:
            self.summary()
            return
        rows=self.snapshot[3]
        q=self.query.get().strip().casefold()
        def matches(i):
            kind,title,_,path=rows[i]
            return q in f"{kind} {title} {path}".casefold()
        def add(i,parent="",position=0):
            kind,title,size,path=rows[i]
            key=f"{parent}:{i}" if parent else str(i)
            if parent:
                title=f"{position:02}   {title}"
                kind="Missing" if size<0 else "Chapter"
            self.tree.insert(parent,"end",iid=key,text=title,values=("—",kind,"—" if size<0 else f"{size/1048576:.2f}"),tags=("locked",))
            if kind not in ("Protected","Read only"):
                self.targets[key]=(i,)
                self.update_mark(key)
        grouped=set()
        for key,(name,members) in self.groups.items():
            grouped.update(members)
            if q not in (name+" audiobook").casefold() and not any(matches(i) for i in members):continue
            size=sum(max(0,rows[i][2]) for i in members)
            self.tree.insert("","end",iid=key,text=name,open=key in expanded,
                values=("",f"{len(members)} chapters",f"{size/1048576:.2f}"))
            self.targets[key]=members
            self.update_mark(key)
            for pos,i in enumerate(members,1):add(i,key,pos)
        for i in range(len(rows)):
            if i not in grouped and matches(i):add(i)
        self.summary()

    def click(self,event):
        key=self.tree.identify_row(event.y)
        if not key:return
        if self.app.busy:return "break"
        if "indicator" in self.tree.identify_element(event.x,event.y):
            if key in self.groups:
                self.tree.focus(key)
                self.tree.item(key,open=not self.tree.item(key,"open"))
            return "break"
        self.toggle(key)
        return "break"

    def toggle(self,key):
        if not key or self.app.busy or not self.snapshot or not self.tree.exists(key):return
        self.tree.focus(key)
        if key in self.groups:
            name,members=self.groups[key]
            self.path.configure(text=f"{name} • {len(members)} chapters")
        else:
            self.path.configure(text=self.snapshot[3][int(key.split(":")[-1])][3])
        if key not in self.targets:return
        indices=set(self.targets[key])
        if indices<=self.chosen:self.chosen.difference_update(indices)
        else:self.chosen.update(indices)
        for row,items in self.targets.items():
            if not indices.isdisjoint(items):self.update_mark(row)
        self.summary()

    def confirm(self):
        a=self.app
        if a.busy or not self.chosen or not self.snapshot:return
        snap=self.snapshot
        root,old,stats,rows=snap
        selected=set(self.chosen)
        if Path(a.device.get()).resolve()!=root:
            self.invalidate()
            return
        try:
            _,_,result=deletion_plan(snap,selected)
        except Exception as exc:
            messagebox.showerror("Cannot remove tracks",str(exc))
            return
        win=tk.Toplevel(self)
        win.title("Review deletion")
        win.geometry("710x510")
        win.minsize(650,480)
        win.transient(a)
        win.grab_set()
        missing=sum(rows[i][0].startswith("Missing") for i in selected)
        loose=sum(rows[i][0]=="Unindexed" for i in selected)
        ttk.Label(win,text=f"{root}   •   Remove {len(selected)} items including {missing} missing entries and {loose} unindexed files?\n{result['retained']} indexed tracks will remain. Selected bookmarks will be removed.",padding=12).pack(anchor="w")
        pane=ttk.Frame(win)
        pane.pack(fill="both",expand=True,padx=12)
        box=tk.Text(pane,wrap="word",height=10)
        scroll=ttk.Scrollbar(pane,command=box.yview)
        scroll.pack(side="right",fill="y")
        box.configure(yscrollcommand=scroll.set)
        box.pack(side="left",fill="both",expand=True)
        for name,members in self.groups.values():
            hits=sum(i in selected for i in members)
            if hits:
                scope="Whole book" if hits==len(members) else "Partial book"
                box.insert("end",f"{scope} • {name} ({hits}/{len(members)} chapters)\n")
        box.insert("end","\n")
        for i in sorted(selected): box.insert("end",f"{rows[i][1]}   [{rows[i][0]}]\n{rows[i][3]}\n\n")
        box.configure(state="disabled")
        action="wipe" if not result["retained"] else "deletion"
        skip=tk.BooleanVar(win,value=False)
        ttk.Checkbutton(win,text="Skip backup for this deletion",variable=skip).pack(pady=(10,2))
        warning=ttk.Label(win,wraplength=600,justify="center")
        warning.pack(pady=4)
        def proceed():
            if a.busy:return
            no_backup=skip.get()
            folder=None
            if not no_backup:
                folder=filedialog.askdirectory(parent=win,title="Choose a backup destination on your PC")
                if not folder:return
                if Path(folder).resolve().is_relative_to(root):
                    messagebox.showerror("Backup","Choose a folder outside the iPod.",parent=win)
                    return
            win.destroy()
            a.busy=True
            a.controls(False)
            self.invalidate()
            a.status.set("Deleting without backup. Keep the Shuffle connected." if no_backup else "Verifying backup. Keep the Shuffle connected.")
            def worker():
                try:
                    outcome=execute(snap,selected,folder,confirmed=True,progress=a.report_progress,skip_backup=no_backup)
                    note="No backup created." if no_backup else f"Backup: {outcome['backup']}"
                    a.events.put((True,f"Removed {len(selected)} items. {result['retained']} remain. {note}"))
                except Exception as exc: a.events.put((False,str(exc)))
            threading.Thread(target=worker,daemon=True).start()
        actions=ttk.Frame(win,padding=10)
        actions.pack()
        cancel=ttk.Button(actions,text="Cancel",command=win.destroy)
        cancel.pack(side="left",padx=8)
        cancel.focus_set()
        win.bind("<Escape>",lambda e:win.destroy())
        go=red_button(actions,"Confirm "+action,proceed)
        go.pack(side="left")
        def mode_changed(*_):
            if skip.get():
                warning.configure(text="No recovery copy will be created. Deleted files and bookmarks may be lost permanently.",foreground="#a12622")
                go.configure(text=f"Confirm {action} without backup")
            else:
                warning.configure(text="A full backup will be verified before anything is removed.",foreground="#172338")
                go.configure(text="Confirm "+action)
        skip.trace_add("write",mode_changed)
        mode_changed()
