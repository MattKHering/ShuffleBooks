"""Add missing playlist announcements without writing iTunesSD or iTunesStats."""
from pathlib import Path
import os
import tempfile
from database import parse
from library_manager import media_path
from voiceover import generate,book_title
from full_backup import digest,backup,measure
from work_progress import Work
from snapshot_restore import record_additions

def pending(device):
    root=Path(device).resolve(strict=True)
    db=root/"iPod_Control/iTunes"
    original=(db/"iTunesSD").read_bytes()
    stats=(db/"iTunesStats").read_bytes()
    data=parse(original)
    jobs={}
    ids=[p["dbid"] for p in data["playlists"]]
    for p in data["playlists"]:
        if p["type"]!=4 or not p["tracks"]: continue
        key=p["dbid"]
        if not int(key,16) or ids.count(key)!=1:
            raise ValueError("Ambiguous audiobook playlist ID")
        path=root/"iPod_Control/Speakable/Playlists"/(key+".wav")
        if path.exists(): continue
        source=media_path(root,data["tracks"][p["tracks"][0]])
        name=book_title(source,False)
        if name: jobs[key]=name
    return root,original,stats,jobs

def install(plan,destination,*,confirmed=False,progress=None):
    if not confirmed: raise ValueError("Confirmation required")
    root,original,stats,jobs=plan
    destination=Path(destination).resolve(strict=True)
    if destination.is_relative_to(root) or not jobs: raise ValueError("Choose a PC folder and missing titles")
    if pending(root)!=plan: raise ValueError("Library changed. Review titles again.")
    work=Work(progress,4*measure(root))
    with tempfile.TemporaryDirectory(dir=destination) as tmp:
        files=[]
        for key,title in jobs.items():
            work.items("Preparing spoken titles",len(files),len(jobs))
            src=generate(title,int(key,16),tmp)
            rel=src.relative_to(tmp)
            if rel!=Path("iPod_Control/Speakable/Playlists")/(key+".wav"):
                raise ValueError("Unexpected announcement path")
            files.append((src,rel,digest(src)))
        work.items("Spoken titles ready",len(files),len(jobs))
        work.total+=2*sum(src.stat().st_size for src,_,_ in files)
        saved=backup(root,destination,progress=work)
        if pending(root)!=plan: raise ValueError("Library changed during backup")
        record_additions(saved,{"media":[],"announcements":[dict(path=p.as_posix(),sha256=h) for _,p,h in files]})
        created=[]
        try:
            for src,rel,h in files:
                work.phase(f"Installing title {len(created)+1} of {len(files)}")
                dst=root/rel
                if dst.resolve()!=dst: raise ValueError("Unexpected linked destination")
                dst.parent.mkdir(parents=True,exist_ok=True)
                with dst.open("xb") as out:
                    created.append(dst)
                    out.write(src.read_bytes())
                    out.flush()
                    os.fsync(out.fileno())
                work.advance(src.stat().st_size)
                if digest(dst,work)!=h: raise IOError("Title verification failed")
            db=root/"iPod_Control/iTunes"
            if (db/"iTunesSD").read_bytes()!=original or (db/"iTunesStats").read_bytes()!=stats:
                raise ValueError("Playback data changed during transfer")
        except Exception as exc:
            for path in created:
                try: path.unlink(missing_ok=True)
                except OSError: pass
            raise RuntimeError(f"Title update interrupted. Check backup {saved}: {exc}") from exc
        work.finish("Titles verified")
        return saved
