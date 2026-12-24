"""Experimental deployment. Not exposed in GUI pending hardware validation."""
import json
from work_progress import Work,stream,Transfer
import os
import shutil
from pathlib import Path
from sync_engine import digest
from database import parse
from playback_stats import parse as parse_stats, associate

def deploy(device, package, *, experimental=False,progress=None):
    if not experimental:
        raise PermissionError("Experimental deployment requires explicit opt-in")
    device=Path(device).resolve(strict=True)
    package=Path(package).resolve(strict=True)
    if device==package or device in package.parents:
        raise ValueError("Package must be outside device")
    manifest=json.loads((package/"manifest.json").read_text(encoding="utf-8"))
    if manifest["status"]!="staged_only":
        raise ValueError("Invalid package status")
    candidate=package/"candidate"
    dbdir=device/"iPod_Control"/"iTunes"
    names=("iTunesSD","iTunesStats")
    originals={}
    replacements={}
    for name in names:
        backup=package/"original"/name
        source=candidate/"iPod_Control"/"iTunes"/name
        target=dbdir/name
        if digest(backup)!=manifest["original_sha256"][name] or digest(target)!=digest(backup):
            raise ValueError("Backup invalid or device changed")
        if digest(source)!=manifest["candidate_sha256"][name]:
            raise ValueError("Candidate checksum mismatch")
        originals[name]=backup.read_bytes()
        replacements[name]=source.read_bytes()
    associate(parse(replacements["iTunesSD"]),parse_stats(replacements["iTunesStats"]))
    work=progress if isinstance(progress,Work) else Work(progress)
    transfers=[]
    seen=set()
    for entry in manifest["media"]+manifest.get("announcements",[]):
        rel=entry["path"]
        if not (rel.startswith("iPod_Control/Music/") or rel.startswith("iPod_Control/Speakable/Playlists/")):
            raise ValueError("Unexpected destination")
        if any(x in ("",".","..") or ":" in x or chr(92) in x for x in rel.split("/")):
            raise ValueError("Invalid path")
        src=(candidate/rel).resolve(strict=True)
        dst=(device/rel).resolve()
        if candidate not in src.parents or device not in dst.parents or dst.exists() or str(dst).casefold() in seen:
            raise ValueError("Unsafe or duplicate destination")
        seen.add(str(dst).casefold())
        transfers.append((src,dst,entry["sha256"]))
    size=sum(s.stat().st_size for s,_,_ in transfers)
    if not isinstance(progress,Work):work.total=3*size
    work.phase("Validating staged files")
    for src,_,expected in transfers:
        if digest(src,work)!=expected:
            raise ValueError("Media checksum mismatch")
    needed=size+sum(map(len,replacements.values()))
    if shutil.disk_usage(device).free<needed:
        raise ValueError("Insufficient space")
    journal=package/"deployment-journal.json"
    with journal.open("x",encoding="utf-8") as f:
        json.dump({"state":"pending","device":str(device),"new_files":[str(d.relative_to(device)) for _,d,_ in transfers]},f)
        f.flush()
        os.fsync(f.fileno())
    created=[]
    changed=[]
    def replace(target,data):
        temp=target.with_name(target.name+".shufflebooks.tmp")
        with temp.open("xb") as f:
            try:
                f.write(data)
                f.flush()
                os.fsync(f.fileno())
            except BaseException:
                f.close()
                temp.unlink(missing_ok=True)
                raise
        try:
            os.replace(temp,target)
        finally:
            temp.unlink(missing_ok=True)
    try:
        meter=Transfer(work,size,len(transfers))
        for index,(src,dst,expected) in enumerate(transfers,1):
            work.phase(f"Uploading file {index} of {len(transfers)}")
            dst.parent.mkdir(parents=True,exist_ok=True)
            with dst.open("xb") as out:
                created.append(dst)
                with src.open("rb") as inp:
                    stream(inp,out,meter)
                out.flush()
                os.fsync(out.fileno())
            meter.report("Verifying",True)
            work.phase(f"Verifying file {index} of {len(transfers)} on iPod")
            if digest(dst,work)!=expected:
                raise IOError("Transfer verification failed")
            meter.verified=index
            meter.report("Verified",True)
        for name in names:
            if (dbdir/name).read_bytes()!=originals[name]:
                raise RuntimeError("Device changed during transfer")
        meter.report("Saving library",True)
        work.phase("Saving and verifying library and playback data")
        for name in ("iTunesStats","iTunesSD"):
            replace(dbdir/name,replacements[name])
            changed.append(name)
        for name in names:
            if (dbdir/name).read_bytes()!=replacements[name]:
                raise IOError("Database verification failed")
    except BaseException:
        failures=[]
        for name in reversed(changed):
            try: replace(dbdir/name,originals[name])
            except Exception as e: failures.append(str(e))
        if not failures:
            for dst in reversed(created):
                try: dst.unlink(missing_ok=True)
                except Exception as e: failures.append(str(e))
        journal.with_suffix(".result").write_text("rollback incomplete: "+repr(failures) if failures else "rolled back",encoding="utf-8")
        if failures:
            raise RuntimeError("Rollback incomplete; retain package and reconnect device for recovery")
        raise
    journal.with_suffix(".result").write_text("committed",encoding="utf-8")
    work.finish("Upload verified")
    return len(transfers)
