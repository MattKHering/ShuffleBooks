"""Experimental removal transaction. Physical compatibility unverified."""
import json
import os
from pathlib import Path
from full_backup import backup, digest,measure
from work_progress import Work
from removal_writer import remove_books

def remove(device,playlist_ids,backup_destination,*,confirmed=False,expected_database=None):
    if not confirmed:
        raise ValueError("Explicit removal confirmation required")
    root=Path(device).resolve(strict=True)
    db=root/"iPod_Control/iTunes"
    sd,stats=db/"iTunesSD",db/"iTunesStats"
    old,oldstats=sd.read_bytes(),stats.read_bytes()
    if expected_database is not None and old!=expected_database:
        raise RuntimeError("Device inventory changed since selection")
    candidate,newstats,plan,summary=remove_books(old,oldstats,playlist_ids)
    return commit_removal(root,backup_destination,old,oldstats,candidate,newstats,plan,summary)

def commit_removal(root,backup_destination,old,oldstats,candidate,newstats,plan,summary,progress=None,*,skip_backup=False):
    db=root/"iPod_Control/iTunes"
    sd,stats=db/"iTunesSD",db/"iTunesStats"
    if sd.read_bytes()!=old or stats.read_bytes()!=oldstats:
        raise RuntimeError("Library changed. Refresh before deleting.")
    work=Work(progress)
    size=0
    for name in plan["unreferenced_media"]:
        media=(root/name.lstrip("/").replace(":","/")).resolve(strict=True)
        if not media.is_relative_to(root/"iPod_Control/Music"):raise ValueError("Unsafe media path")
        size+=media.stat().st_size
    if skip_backup is True:
        work.total=2*size
        saved=None
        work.phase("Checking selected files before deletion")
    else:
        work.total=4*measure(root)+4*size
        saved=backup(root,backup_destination,progress=work)
        work.phase("Checking selected files against the backup")
    if sd.read_bytes()!=old or stats.read_bytes()!=oldstats:
        raise RuntimeError("Database changed during backup")
    files=[]
    hashes={}
    for name in plan["unreferenced_media"]:
        p=(root/name.lstrip("/").replace(":","/")).resolve(strict=True)
        if not p.is_relative_to(root/"iPod_Control/Music") or not p.is_file():
            raise ValueError("Unsafe media path")
        copy=saved/"device"/p.relative_to(root) if saved else None
        hashes[p]=digest(p,work)
        if copy and hashes[p]!=digest(copy,work):
            raise ValueError("Media differs from verified backup")
        files.append((p,copy))
    if saved:
        journal=saved/"removal-journal.json"
        with journal.open("x",encoding="utf-8") as f:
            json.dump({"state":"pending","device":str(root),"files":[str(p.relative_to(root)) for p,_ in files]},f)
            f.flush()
            os.fsync(f.fileno())
    def replace(path,data):
        tmp=path.with_name(path.name+".shufflebooks-remove.tmp")
        with tmp.open("xb") as f:
            f.write(data)
            f.flush()
            os.fsync(f.fileno())
        os.replace(tmp,path)
    changed=[]
    deleted=[]
    try:
        if sd.read_bytes()!=old or stats.read_bytes()!=oldstats:
            raise RuntimeError("Database changed before removal")
        work.phase("Updating the library. Keep the iPod connected.")
        for path,data,original in ((stats,newstats,oldstats),(sd,candidate,old)):
            if original==data:continue
            replace(path,data)
            changed.append((path,original))
            if path.read_bytes()!=data:
                raise IOError("Database verification failed")
        for p,copy in files:
            work.phase(f"Checking and removing file {len(deleted)+1} of {len(files)}")
            if p.resolve(strict=True)!=p or digest(p,work)!=hashes[p] or (copy and digest(copy,work)!=hashes[p]):
                raise IOError("Media changed before deletion")
            p.unlink()
            deleted.append((p,copy))
        if sd.read_bytes()!=candidate or stats.read_bytes()!=newstats or any(p.exists() for p,_ in files):
            raise IOError("Final library verification failed")
    except Exception as exc:
        # After the first permanent unlink, restoring old indices would
        # point at missing files. Keep the verified new database instead.
        if not saved and deleted:
            raise RuntimeError(f"Deletion interrupted after {len(deleted)} of {len(files)} files. No backup was made. The updated library was retained. Refresh to review unindexed files. {exc}") from exc
        errors=[]
        for p,copy in reversed(deleted):
            try:
                replace(p,copy.read_bytes())
            except Exception as e: errors.append(str(e))
        for p,data in reversed(changed):
            try: replace(p,data)
            except Exception as e: errors.append(str(e))
        if not saved:
            state="Rollback errors: "+str(errors) if errors else "Original library retained."
            raise RuntimeError(f"Deletion failed before any files were removed. {state} {exc}") from exc
        (saved/"removal-result.txt").write_text("rollback incomplete: "+"; ".join(errors) if errors else "rolled back",encoding="utf-8")
        raise RuntimeError(f"Removal failed; backup: {saved}; rollback errors: {errors}") from exc
    if saved:(saved/"removal-result.txt").write_text("committed",encoding="utf-8")
    work.finish("Removal verified")
    return {"backup":str(saved) if saved else None,"progress":summary,"removed_files":len(deleted)}
