"""Restore verified file-level snapshots without formatting or firmware changes."""
import json
import re
import shutil
import os
from pathlib import Path
from full_backup import inventory, backup, digest,measure
from work_progress import Work,stream

def verify(folder,work=None):
    folder=Path(folder).resolve(strict=True)
    manifest=json.loads((folder/"verified.json").read_text(encoding="utf-8"))
    payload=folder/"device"
    expected=manifest["files"]
    if not isinstance(expected,dict) or "iPod_Control/iTunes/iTunesSD" not in expected:
        raise ValueError("Not a complete ShuffleBooks backup")
    if payload.is_symlink() or payload.is_junction() or inventory(payload,work)!=expected:
        raise ValueError("Backup integrity check failed")
    return manifest,payload

def restore(device,folder,safety_destination,*,confirmed=False,progress=None):
    if not confirmed:
        raise ValueError("Restore requires explicit confirmation")
    work=Work(progress)
    device=Path(device).resolve(strict=True)
    folder=Path(folder).resolve(strict=True)
    if folder.is_relative_to(device):
        raise ValueError("Backup must be outside the iPod")
    payload=folder/"device"
    if payload.is_symlink() or payload.is_junction():raise ValueError("Invalid backup")
    # Reserve a full rewrite until the hash comparison identifies changed files.
    work.total=4*measure(payload)+7*measure(device)
    work.phase("Verifying selected backup")
    manifest,payload=verify(folder,work)
    if Path(manifest["device"]).resolve()!=device:
        raise ValueError("Backup was created from a different drive letter")
    safety=backup(device,safety_destination,progress=work)
    work.phase("Comparing device and safety backup")
    current=inventory(device,work)
    if current!=verify(safety,work)[0]["files"]:
        raise ValueError("Device changed after safety backup")
    expected=manifest["files"]
    # Windows-managed files are not part of the iPod application state.
    def managed(name):
        return name.split("/")[0].casefold()=="ipod_control"
    target={k:v for k,v in expected.items() if managed(k)}
    existing={k:v for k,v in current.items() if managed(k)}
    if not target:
        raise ValueError("No iPod application files in backup")
    # A reused drive letter alone cannot identify a physical Shuffle.
    for k in target.keys() & existing.keys():
        if k.casefold().startswith("ipod_control/device/sysinfo") and existing[k]!=target[k]:
            raise ValueError("Device identity file differs from backup")
    changes=[k for k,v in target.items() if existing.get(k)!=v]
    extras=[k for k in existing if k not in target]
    # Never remove unrelated additions during rollback. Only remove files
    # created by this application when their content matches a sync receipt.
    preserved={}
    if extras:
        receipt=folder/"added.json"
        added=json.loads(receipt.read_text(encoding="utf8")) if receipt.exists() else {}
        pattern=r"iPod_Control/(Music/F00/SB[0-9a-f]{16}\.(?:m4b|mp3)|Speakable/Playlists/[0-9a-f]{16}\.wav)"
        preserved={k:existing[k] for k in extras
                   if not re.fullmatch(pattern,k) or added.get(k)!=existing[k]}
        extras=[k for k in extras if k not in preserved]
    required=sum((payload/k).stat().st_size for k in changes)
    if shutil.disk_usage(device).free<required+1048576:
        raise ValueError("Insufficient free space for safe restore; no device files changed")
    journal=safety/"restore-journal.json"
    journal.write_text(json.dumps({"source":str(folder),"device":str(device),"changes":changes,"extras":extras}),encoding="utf-8")
    sizes=inventory(device,sizes=True)
    final_size=sum(size for k,size in sizes.items() if k not in target and k not in extras)
    final_size+=sum((payload/k).stat().st_size for k in target)
    work.total=work.done+2*required+sum(sizes[k] for k in extras)+final_size
    total=len(changes)+len(extras)
    done=0
    try:
        for k in sorted(changes,key=lambda k: ("/iTunes/" in k,k.endswith("/iTunesSD"))):
            work.phase(f"Restoring file {done+1} of {total}")
            src=payload/k
            dst=device/k
            dst.parent.mkdir(parents=True,exist_ok=True)
            temp=dst.with_name(dst.name+".shufflebooks-restore.tmp")
            with temp.open("xb") as out,src.open("rb") as inp:
                stream(inp,out,work)
                out.flush()
                os.fsync(out.fileno())
            if digest(temp,work)!=target[k]:
                raise ValueError("Restored file hash mismatch")
            os.replace(temp,dst)
            done+=1

        for k in extras:
            if digest(device/k,work)!=existing[k]:
                raise ValueError("File changed during restore")
            (device/k).unlink()
            done+=1
            work.phase(f"Removing added files ({done}/{total})")
        work.phase("Verifying restored iPod files")
        if {k:v for k,v in inventory(device,work).items() if managed(k)}!=(target | preserved):
            raise ValueError("Restored device verification failed")
    except Exception as e:
        raise RuntimeError(f"Restore interrupted. Current-state safety backup: {safety}. {e}") from e
    (safety/"restore-completed.txt").write_text("Verified iPod_Control restoration",encoding="utf-8")
    work.finish("Restore verified")
    return safety

def record_additions(folder,manifest):
    entries=manifest["media"]+manifest.get("announcements",[])
    with (folder/"added.json").open("x",encoding="utf8") as out:
        json.dump({e["path"]:e["sha256"] for e in entries},out)
