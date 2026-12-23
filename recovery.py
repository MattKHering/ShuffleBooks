"""Explicit recovery of interrupted experimental deployment.
Never automatically overwrite unknown database contents.
"""
import json
import os
from pathlib import Path
from sync_engine import digest

def recover(device, package, *, confirmed=False):
    if not confirmed:
        raise PermissionError("Recovery requires explicit confirmation")
    device=Path(device).resolve(strict=True)
    package=Path(package).resolve(strict=True)
    if device==package or device in package.parents:
        raise ValueError("Package must be outside device")
    journal=package/"deployment-journal.json"
    result=journal.with_suffix(".result")
    if result.exists() and result.read_text(encoding="utf-8") in ("committed","rolled back","recovered"):
        raise ValueError("Deployment already resolved")
    state=json.loads(journal.read_text(encoding="utf-8"))
    manifest=json.loads((package/"manifest.json").read_text(encoding="utf-8"))
    if state["state"]!="pending" or Path(state["device"]).resolve()!=device:
        raise ValueError("Journal does not match device")
    dbdir=device/"iPod_Control/iTunes"
    restore=[]
    for name in ("iTunesSD","iTunesStats"):
        target=dbdir/name
        backup=package/"original"/name
        if digest(backup)!=manifest["original_sha256"][name]:
            raise ValueError("Backup checksum mismatch")
        current=digest(target)
        if current not in (manifest["original_sha256"][name],manifest["candidate_sha256"][name]):
            raise ValueError("Unrecognized database; manual recovery required")
        if current!=manifest["original_sha256"][name]:
            restore.append((target,backup.read_bytes()))
    expected={e["path"]:e["sha256"] for e in manifest["media"]+manifest.get("announcements",[])}
    paths=[Path(p).as_posix() for p in state["new_files"]]
    if set(paths)!=set(expected) or len(paths)!=len(expected):
        raise ValueError("Journal file list mismatch")
    remove=[]
    for rel in paths:
        if not rel.startswith(("iPod_Control/Music/","iPod_Control/Speakable/Playlists/")):
            raise ValueError("Unexpected recovery path")
        if any(x in ("",".","..") or ":" in x or chr(92) in x for x in rel.split("/")):
            raise ValueError("Invalid recovery path")
        target=(device/rel).resolve()
        if device not in target.parents:
            raise ValueError("Unsafe recovery path")
        if target.exists():
            if digest(target)!=expected[rel]:
                raise ValueError("Partial or modified media requires manual review")
            remove.append(target)
    for target,data in restore:
        temp=target.with_name(target.name+".recovery.tmp")
        with temp.open("xb") as f:
            f.write(data)
            f.flush()
            os.fsync(f.fileno())
        os.replace(temp,target)
        if digest(target)!=manifest["original_sha256"][target.name]:
            raise IOError("Recovery verification failed")
    for target in remove:
        target.unlink()
    result.write_text("recovered",encoding="utf-8")
    return {"restored_databases":len(restore),"removed_files":len(remove)}
