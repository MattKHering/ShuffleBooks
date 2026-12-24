"""Copy accessible device files and verify both source and destination."""
import hashlib
import json
import shutil
import uuid
from pathlib import Path

def digest(p):
    with p.open("rb") as f:
        return hashlib.file_digest(f,"sha256").hexdigest()

def inventory(root):
    result={}
    for p in root.rglob("*"):
        if p.is_symlink() or p.is_junction():
            raise ValueError(f"Unsupported link: {p}")
        if p.is_file():
            result[p.relative_to(root).as_posix()]=digest(p)
        elif not p.is_dir():
            raise ValueError(f"Unsupported entry: {p}")
    return result

def backup(device,destination,progress=None):
    notify=progress or (lambda message,percent: None)
    notify('Scanning and hashing device files',None)
    device=Path(device).resolve(strict=True)
    destination=Path(destination).resolve(strict=True)
    if destination.is_relative_to(device):
        raise ValueError("Backup must be outside the device")
    if not (device/"iPod_Control/iTunes/iTunesSD").is_file():
        raise ValueError("No recognized Shuffle database")
    original=inventory(device)
    required=sum((device/p).stat().st_size for p in original)
    if shutil.disk_usage(destination).free < required+1024*1024:
        raise ValueError("Insufficient backup storage")
    root=destination/("ShuffleBooks-backup-"+uuid.uuid4().hex)
    root.mkdir()
    payload=root/"device"
    copied=0
    def copy_file(src,dst):
        nonlocal copied
        result=shutil.copy2(src,dst)
        copied+=Path(src).stat().st_size
        notify(f"Copying backup: {copied/1048576:.1f} / {required/1048576:.1f} MB",100*copied/max(required,1))
        return result
    notify("Copying device files",0)
    shutil.copytree(device,payload,copy_function=copy_file)
    notify("Verifying backup and original device hashes",None)
    if inventory(payload)!=original or inventory(device)!=original:
        raise ValueError(f"Backup verification failed; incomplete copy at {root}")
    with (root/"verified.json").open("x",encoding="utf-8") as f:
        json.dump({"device":str(device),"files":original},f,indent=2)
    return root
