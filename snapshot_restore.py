"""Restore verified file-level snapshots without formatting or firmware changes."""
import json
import shutil
import os
from pathlib import Path
from full_backup import inventory, backup, digest

def verify(folder):
    folder=Path(folder).resolve(strict=True)
    manifest=json.loads((folder/"verified.json").read_text(encoding="utf-8"))
    payload=folder/"device"
    expected=manifest["files"]
    if not isinstance(expected,dict) or "iPod_Control/iTunes/iTunesSD" not in expected:
        raise ValueError("Not a complete ShuffleBooks backup")
    if payload.is_symlink() or payload.is_junction() or inventory(payload)!=expected:
        raise ValueError("Backup integrity check failed")
    return manifest,payload

def restore(device,folder,safety_destination,*,confirmed=False,progress=None):
    if not confirmed:
        raise ValueError("Restore requires explicit confirmation")
    notify=progress or (lambda message,percent:None)
    device=Path(device).resolve(strict=True)
    folder=Path(folder).resolve(strict=True)
    if folder.is_relative_to(device):
        raise ValueError("Backup must be outside the iPod")
    notify("Verifying selected backup",None)
    manifest,payload=verify(folder)
    if Path(manifest["device"]).resolve()!=device:
        raise ValueError("Backup was created from a different drive letter")
    notify("Saving current device state before restoration",None)
    safety=backup(device,safety_destination,progress=progress)
    current=inventory(device)
    expected=manifest["files"]
    # Windows-managed files are not part of the iPod application state.
    def managed(name):
        return name.split("/")[0].casefold()=="ipod_control"
    target={k:v for k,v in expected.items() if managed(k)}
    existing={k:v for k,v in current.items() if managed(k)}
    if not target:
        raise ValueError("No iPod application files in backup")
    changes=[k for k,v in target.items() if existing.get(k)!=v]
    extras=[k for k in existing if k not in target]
    required=sum((payload/k).stat().st_size for k in changes)
    if shutil.disk_usage(device).free<required+1048576:
        raise ValueError("Insufficient free space for safe restore; no device files changed")
    journal=safety/"restore-journal.json"
    journal.write_text(json.dumps({"source":str(folder),"device":str(device),"changes":changes,"extras":extras}),encoding="utf-8")
    total=len(changes)+len(extras)
    done=0
    try:
        for k in sorted(changes,key=lambda k:"/iTunes/" in k):
            src=payload/k
            dst=device/k
            dst.parent.mkdir(parents=True,exist_ok=True)
            temp=dst.with_name(dst.name+".shufflebooks-restore.tmp")
            with temp.open("xb") as out,src.open("rb") as inp:
                shutil.copyfileobj(inp,out)
                out.flush()
                os.fsync(out.fileno())
            if digest(temp)!=target[k]:
                raise ValueError("Restored file hash mismatch")
            os.replace(temp,dst)
            done+=1
            notify(f"Restoring files: {done}/{total}",100*done/max(total,1))
        for k in extras:
            (device/k).unlink()
            done+=1
            notify(f"Removing added files: {done}/{total}",100*done/max(total,1))
        notify("Verifying restored iPod files",None)
        if {k:v for k,v in inventory(device).items() if managed(k)}!=target:
            raise ValueError("Restored device verification failed")
    except Exception as e:
        raise RuntimeError(f"Restore interrupted. Current-state safety backup: {safety}. {e}") from e
    (safety/"restore-completed.txt").write_text("Verified iPod_Control restoration",encoding="utf-8")
    return safety
