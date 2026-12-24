"""Explicit click confirmation for device changes."""
import tkinter as tk
from tkinter import ttk

RED="#b4232d"

def red_button(parent,label,command):
    return tk.Button(parent,text=label,command=command,background=RED,
                     foreground="white",activebackground="#891923",
                     activeforeground="white",font=("Segoe UI",10,"bold"),
                     relief="flat",borderwidth=0,padx=16,pady=8,cursor="hand2")

def confirm(parent,action,message):
    dialog=tk.Toplevel(parent)
    dialog.withdraw()
    dialog.title("Confirm "+action)
    if parent.winfo_viewable():
        dialog.transient(parent)
    dialog.resizable(False,False)
    body=ttk.Frame(dialog,padding=20)
    body.pack(fill="both",expand=True)
    ttk.Label(body,text="Confirm "+action,font=("Segoe UI",14,"bold")).pack(anchor="w")
    ttk.Label(body,text=message,wraplength=490,justify="left").pack(anchor="w",pady=(12,20))
    controls=ttk.Frame(body)
    controls.pack(fill="x")
    accepted=False
    def accept():
        nonlocal accepted
        accepted=True
        dialog.destroy()
    red_button(controls,"Confirm "+action,accept).pack(side="right")
    cancel=ttk.Button(controls,text="Cancel",command=dialog.destroy)
    cancel.pack(side="right",padx=10)
    dialog.bind("<Escape>",lambda e:dialog.destroy())
    dialog.protocol("WM_DELETE_WINDOW",dialog.destroy)
    dialog.update_idletasks()
    if parent.winfo_viewable():
        x=parent.winfo_rootx()+(parent.winfo_width()-dialog.winfo_reqwidth())//2
        y=parent.winfo_rooty()+(parent.winfo_height()-dialog.winfo_reqheight())//2
        dialog.geometry(f"+{max(0,x)}+{max(0,y)}")
    previous=parent.grab_current()
    dialog.deiconify()
    dialog.grab_set()
    cancel.focus_set()
    parent.wait_window(dialog)
    if previous and previous.winfo_exists():previous.grab_set()
    return accepted
