from pathlib import Path
import tempfile
import struct
from alpha_check import library
from database import parse
from sync_engine import stage
from deployment import deploy
from library_manager import scan,execute
from full_backup import inventory
from snapshot_restore import restore

def setup(root):
    device=root/"shuffle"
    db=device/"iPod_Control/iTunes"
    db.mkdir(parents=True)
    (db/"iTunesSD").write_bytes(library())
    (db/"iTunesStats").write_bytes(struct.pack("<II",2,7)+struct.pack("<8I",32,1234,2,3,4,5,6,7)*2)
    music=device/"iPod_Control/Music/F00"
    music.mkdir(parents=True)
    for i in range(2):
        (music/f"{i}.mp3").write_bytes(bytes([i])*2048)
    (device/"notes.txt").write_text("keep")
    return device,db

def check(samples,ui=None):
    with tempfile.TemporaryDirectory() as tmp:
        root=Path(tmp)
        device,db=setup(root)
        if ui:
            from types import SimpleNamespace
            from tkinter import filedialog
            from shutil import copyfile
            folder=root/"Folder Book"
            folder.mkdir()
            for n,sample in zip((1,2,10),samples):
                copyfile(sample,folder/f"Chapter {n}.m4b")
            app=ui.app
            app.drop_files(SimpleNamespace(data=app.tk.call("list",str(folder))))
            tree=app.library
            if tree.item("0","open") or len(tree.get_children("0"))!=3:
                raise ValueError("Collapsed folder import failed")
            tree.item("0",open=True)
            tree.selection_set("0.2")
            grouped=app.upload_files()
            if len(grouped)!=1 or [p.stem for p in grouped[0].chapters]!=["Chapter 1","Chapter 2","Chapter 10"]:
                raise ValueError("Chapter selection failed")
            grouped_result=stage(device,grouped,root/"grouped",local=True)
            if len(grouped_result["books"])!=1 or len(grouped_result["tracks"])!=3:
                raise ValueError("Chapter grouping failed")
            deploy(device,root/"grouped",experimental=True)
            snap=scan(device)
            ui.received(snap)
            key=next(iter(ui.groups))
            children=ui.tree.get_children(key)
            if ui.tree.item(key,"open") or len(children)!=3:
                raise ValueError("Manage book was not collapsed")
            ui.tree.item(key,open=True)
            ui.toggle(children[0])
            if ui.tree.set(key,"pick")!="[-]" or ui.chosen!={2}:
                raise ValueError("Partial book selection failed")
            ui.toggle(key)
            if ui.chosen!={2,3,4} or ui.tree.set(key,"pick")!="[X]":
                raise ValueError("Whole book selection failed")
            execute(snap,ui.chosen,root,confirmed=True)
            if len(parse((db/"iTunesSD").read_bytes())["tracks"])!=2:
                raise ValueError("Whole book removal failed")
            ui.invalidate()
            app.remove_rows({0})
            if app.books or len(list(folder.iterdir()))!=3:raise ValueError("Queue removal failed")
            picker=filedialog.askopenfilenames
            try:
                filedialog.askopenfilenames=lambda **kw:[str(samples[0])]
                ui.app.add()
            finally:
                filedialog.askopenfilenames=picker
            ui.app.drop_files(SimpleNamespace(data=ui.app.tk.call("list",*[str(p) for p in samples])))
            if ui.app.books!=list(samples) or len(ui.app.library.get_children())!=3:
                raise ValueError("Browse or drop failed")
            ui.app.library.selection_set("1")
            if ui.app.upload_files()!=[samples[1]]: raise ValueError("Partial upload selection failed")
            ui.app.library.selection_remove("1")
            if ui.app.upload_files()!=list(samples): raise ValueError("Queue selection failed")
        stage(device,samples,root/"add",local=True)
        deploy(device,root/"add",experimental=True)
        stats=db/"iTunesStats"
        played=bytearray(stats.read_bytes())
        for i in range(3):
            struct.pack_into("<I",played,76+32*i,10000+i)
        stats.write_bytes(played)
        from title_update import pending
        if list(pending(device)[3].values())!=["Alpha","Bravo","Charlie"]:
            raise ValueError("Title lookup failed")
        if ui and not ui.app.speak.get(): raise ValueError("Title setting failed")
        before=inventory(device)
        snap=scan(device)
        if ui:
            import time
            app=ui.app
            app.device.set(str(device))
            ui.master.select(ui)
            app.update()
            limit=time.monotonic()+10
            while app.busy and time.monotonic()<limit:
                app.update()
                time.sleep(.01)
            if not ui.snapshot or len(ui.tree.get_children())!=len(snap[3]) or app.progress["value"]!=100:
                raise ValueError("Automatic inventory or progress failed")
            ui.select(False)
            if ui.chosen!={0,1}:raise ValueError("Songs filter failed")
            ui.toggle("5")
            ui.toggle("0")
            if ui.chosen!={1}:raise ValueError("Selection failed")
            ui.query.set("Bravo")
            if ui.tree.get_children()!=("3",):raise ValueError("Title search failed")
            ui.select(True)
            if ui.chosen!=set(range(5)):raise ValueError("Bulk selection failed")
            ui.clear()
        for selected in ({0,3},{0,1},set(range(5))):
            out=execute(snap,selected,root,confirmed=True)
            new=scan(device)
            data=parse(new[1])
            expected=[i for i in range(5) if i not in selected]
            if ([t["path"] for t in data["tracks"]]!=[parse(snap[1])["tracks"][i]["path"] for i in expected]
                or new[2][8:]!=b"".join(played[8+32*i:40+32*i] for i in expected)
                or not (device/"notes.txt").is_file()
                or any((device/snap[3][i][3]).exists() for i in selected)):
                raise ValueError("Selective deletion failed")
            if not expected:
                if data["playlists"][0]["tracks"] or len(new[2])!=8: raise ValueError("Library not cleared")
                stage(device,samples,root/"refill",local=True)
                deploy(device,root/"refill",experimental=True)
                if len(parse(scan(device)[1])["tracks"])!=3:raise ValueError("Refill failed")
                result=execute(scan(device),{0,1,2},None,confirmed=True,skip_backup=True)
                if result["backup"] is not None or parse(scan(device)[1])["tracks"]:
                    raise ValueError("No-backup deletion failed")
            restore(device,out["backup"],root,confirmed=True)
            if inventory(device)!=before:raise ValueError("Restore failed")
