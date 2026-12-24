"""Copy accessible device files and verify both source and destination."""
from work_progress import Work, digest, copy_file
import json
import shutil
import uuid
from pathlib import Path

def system_folder(name):
    return name.casefold() in ("system volume information","$recycle.bin")

def inventory(root,work=None,*,sizes=False):
    result={}
    pending=[root]
    while pending:
        directory=pending.pop()
        for p in directory.iterdir():
            if directory==root and system_folder(p.name):
                continue
            if p.is_symlink() or p.is_junction():
                raise ValueError(f"Unsupported link: {p}")
            if p.is_dir():
                pending.append(p)
            elif p.is_file():
                result[p.relative_to(root).as_posix()]=p.stat().st_size if sizes else digest(p,work)
            else:
                raise ValueError(f"Unsupported entry: {p}")
    return result

def measure(device):
    return sum(inventory(Path(device),sizes=True).values())

def backup(device,destination,progress=None):
    nested=isinstance(progress,Work)
    work=progress if nested else Work(progress)
    device=Path(device).resolve(strict=True)
    destination=Path(destination).resolve(strict=True)
    if destination.is_relative_to(device):
        raise ValueError("Backup must be outside the device")
    if not (device/"iPod_Control/iTunes/iTunesSD").is_file():
        raise ValueError("No recognized Shuffle database")
    required=measure(device)
    if not nested:work.total=4*required
    work.phase("Checking original files")
    original=inventory(device,work)
    if shutil.disk_usage(destination).free < required+1024*1024:
        raise ValueError("Insufficient backup storage")
    root=destination/("ShuffleBooks-backup-"+uuid.uuid4().hex)
    root.mkdir()
    payload=root/"device"
    work.phase("Copying backup")
    shutil.copytree(device,payload,copy_function=lambda src,dst:copy_file(src,dst,work),
        ignore=lambda d,names: [n for n in names if Path(d)==device and system_folder(n)])
    work.phase("Verifying backup copy")
    if inventory(payload,work)!=original:
        raise ValueError(f"Backup verification failed; incomplete copy at {root}")
    work.phase("Rechecking original files")
    if inventory(device,work)!=original:
        raise ValueError(f"Backup verification failed; incomplete copy at {root}")
    with (root/"verified.json").open("x",encoding="utf-8") as f:
        json.dump({"device":str(device),"files":original},f,indent=2)
    if not nested:work.finish("Backup verified")
    return root
