"""Offline sync staging. Device deployment deliberately disabled."""
import hashlib
import json
import shutil
import subprocess
import uuid
from pathlib import Path
from database import parse
from database_writer import append_books
from bookmarks import migrate
from voiceover import generate

def digest(path):
    with path.open("rb") as f:
        return hashlib.file_digest(f,"sha256").hexdigest()

def stage(device, books, output):
    device=Path(device).resolve(strict=True)
    output=Path(output).resolve()
    if output==device or device in output.parents:
        raise ValueError("Staging must be outside device")
    dbdir=device/"iPod_Control"/"iTunes"
    dbfile=dbdir/"iTunesSD"
    statsfile=dbdir/"iTunesStats"
    old=dbfile.read_bytes()
    stats=statsfile.read_bytes()
    existing=parse(old)
    ids={int(t["dbid"],16) for t in existing["tracks"]}|{int(p["dbid"],16) for p in existing["playlists"]}
    def ident():
        while True:
            n=uuid.uuid4().int & ((1<<64)-1)
            if n and n not in ids:
                ids.add(n)
                return n
    entries=[]
    sources=[]
    skipped=[]
    known=set()
    fingerprints={}
    for track in existing["tracks"]:
        relative=track["path"].lstrip("/").replace(":","/")
        path=(device/relative).resolve()
        if path.is_relative_to(device) and path.is_file() and path.suffix.lower() in (".m4b",".m4a"):
            known.add(digest(path))
    for book in books:
        src=Path(book).resolve(strict=True)
        if not src.is_file() or src.suffix.lower() not in (".m4b",".m4a"):
            raise ValueError("Expected chaptered AAC audiobook")
        fingerprint=digest(src)
        if fingerprint in known:
            skipped.append(src.name)
            continue
        known.add(fingerprint)
        fingerprints[src]=fingerprint
        info=json.loads(subprocess.check_output(["ffprobe","-v","error","-show_format","-show_streams","-show_chapters","-of","json",str(src)],text=True,timeout=60,creationflags=getattr(subprocess,"CREATE_NO_WINDOW",0)))
        if not any(s.get("codec_name")=="aac" and s.get("codec_type")=="audio" for s in info["streams"]):
            raise ValueError("AAC audio required")
        if not info.get("chapters"):
            raise ValueError("Embedded chapters required")
        duration=round(float(info["format"]["duration"])*1000)
        track_id=ident()
        relative=f"iPod_Control/Music/F00/SB{track_id:016x}.m4b"
        if (device/relative).exists():
            raise ValueError("Destination already exists")
        entries.append(dict(path="/"+relative,duration_ms=duration,dbid=track_id,playlist_id=ident(),title=src.stem))
        sources.append((src,relative))
    if not entries:
        if skipped:
            return dict(status="nothing_to_sync",skipped=skipped,progress=dict(retained=len(existing["tracks"]),added=0,removed=0))
        raise ValueError("No books selected")
    candidate=append_books(old,entries)
    candidate,newstats,summary=migrate(old,candidate,stats)
    required=sum(s.stat().st_size for s,_ in sources)+len(candidate)+len(newstats)
    if shutil.disk_usage(device).free<required:
        raise ValueError("Insufficient device space")
    output.mkdir(parents=True,exist_ok=False)
    backup=output/"original"
    backup.mkdir()
    (backup/"iTunesSD").write_bytes(old)
    (backup/"iTunesStats").write_bytes(stats)
    target=output/"candidate"/"iPod_Control"/"iTunes"
    target.mkdir(parents=True)
    (target/"iTunesSD").write_bytes(candidate)
    (target/"iTunesStats").write_bytes(newstats)
    media=[]
    for src,relative in sources:
        dst=output/"candidate"/relative
        dst.parent.mkdir(parents=True,exist_ok=True)
        shutil.copy2(src,dst)
        if digest(src)!=fingerprints[src] or digest(dst)!=fingerprints[src]:
            raise IOError("Media copy verification failed")
        media.append(dict(path=relative,sha256=digest(dst)))
    announcements=[]
    for entry in entries:
        voice=generate(entry["title"],entry["playlist_id"],output/"candidate")
        relative=voice.relative_to(output/"candidate").as_posix()
        if (device/relative).exists():
            raise ValueError("VoiceOver destination already exists")
        required+=voice.stat().st_size
        announcements.append(dict(path=relative,sha256=digest(voice)))
    if shutil.disk_usage(device).free<required:
        raise ValueError("Insufficient space including announcements")
    if dbfile.read_bytes()!=old or statsfile.read_bytes()!=stats:
        raise RuntimeError("Device database changed during staging; discard candidate")
    manifest=dict(status="staged_only",skipped=skipped,required_bytes=required,books=entries,media=media,announcements=announcements,progress=summary,
        original_sha256={p.name:digest(p) for p in backup.iterdir()},
        candidate_sha256={p.name:digest(p) for p in target.iterdir()})
    (output/"manifest.json").write_text(json.dumps(manifest,indent=2),encoding="utf-8")
    return manifest
