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
from voiceover import generate,book_title
from local_audio import EXTENSIONS,duration_ms
from book_queue import FolderBook,chapters

from work_progress import Work, digest, copy_file
from full_backup import measure

ALPHA_HASH="745466af4100e1dec644c43562c2cd75874d1e0bb1fd585e0b7c04eb38d7c0d2"

FOLLOWUP={
    "Bravo.m4b":"968bfe13354498c8b780ad10936f7f4e422f0eac7ac6b760fb45174b9ea3d9b9",
    "Charlie.m4b":"eabcfd85dcea21bb1d837ebf0db969d0ab9f5d7eacc7499b285d9de3bc7262ff",
}

def stage(device, books, output, *, alpha_only=False, followup=False,local=False,announce=False,progress=None):
    samples={"Alpha.m4b":ALPHA_HASH,**FOLLOWUP} if followup=="library" else FOLLOWUP
    if followup and [Path(b).name for b in books]!=list(samples):
        raise ValueError("Both Bravo and Charlie must be selected in order")
    if alpha_only and (len(books)!=1 or Path(books[0]).name!="Alpha.m4b"):
        raise ValueError("Select only the supplied Alpha.m4b")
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
    nested=isinstance(progress,Work)
    work=progress if nested else Work(progress)
    books=list(books)
    # Source hash, stage copy, source recheck and staged hash. Upload
    # adds staged validation, device copy and device readback.
    factor=7 if nested else 4
    work.total=factor*sum(f.stat().st_size for b in books for f in chapters(b) if f.is_file())
    if nested:work.total+=4*measure(device)
    alpha=[]
    known=set()
    fingerprints={}
    indexed=[]
    for track in existing["tracks"]:
        relative=track["path"].lstrip("/").replace(":","/")
        path=(device/relative).resolve()
        if path.is_relative_to(device) and path.is_file() and path.suffix.lower() in EXTENSIONS:
            indexed.append((track,path))
    work.total+=sum(p.stat().st_size for _,p in indexed)
    work.phase("Checking existing media for duplicates")
    for track,path in indexed:
        media_hash=digest(path,work)
        known.add(media_hash)
        if media_hash==ALPHA_HASH:
            alpha.append(track["index"])
    if followup and followup!="library":
        if len(alpha)!=1 or not any(p["type"]==4 and p["tracks"]==alpha for p in existing["playlists"]):
            raise ValueError("Expected one installed Alpha audiobook. No changes made.")
    groups=[]
    for item in books:
        folder=isinstance(item,FolderBook)
        if folder and (not local or not 1<=len(item.chapters)<=65535):
            raise ValueError("Expected a folder with 1 to 65535 chapters")
        groups.append((item,ident(),len(chapters(item))))
    for item,playlist_id,count in groups:
        start=len(entries)
        for number,book in enumerate(chapters(item),1):
            src=Path(book).resolve(strict=True)
            if not src.is_file() or src.suffix.lower() not in (EXTENSIONS if local else (".m4b",".m4a")):
                raise ValueError("Expected chaptered AAC audiobook")
            work.phase(f"Checking {src.name}")
            fingerprint=digest(src,work)
            if followup and fingerprint!=samples.get(src.name):
                raise ValueError(f"Incorrect sample: {src.name}")
            if alpha_only and fingerprint!=ALPHA_HASH:
                raise ValueError("Alpha.m4b does not match the verified test sample")
            if fingerprint in known:
                work.total-=(factor-1)*src.stat().st_size
                if not isinstance(item,FolderBook):skipped.append(src.name)
                continue
            known.add(fingerprint)
            fingerprints[src]=fingerprint
            # The pinned fixture was independently probed at build time.
            if local:
                duration=duration_ms(src)
            elif alpha_only or followup:
                duration=180023
            else:
                info=json.loads(subprocess.check_output(["ffprobe","-v","error","-show_format","-show_streams","-show_chapters","-of","json",str(src)],text=True,timeout=60,creationflags=getattr(subprocess,"CREATE_NO_WINDOW",0)))
                if not any(s.get("codec_name")=="aac" and s.get("codec_type")=="audio" for s in info["streams"]):
                    raise ValueError("AAC audio required")
                if not info.get("chapters"):
                    raise ValueError("Embedded chapters required")
                duration=round(float(info["format"]["duration"])*1000)
            track_id=ident()
            suffix=".mp3" if src.suffix.lower()==".mp3" else ".m4b"
            relative=f"iPod_Control/Music/F00/SB{track_id:016x}{suffix}"
            if (device/relative).exists():
                raise ValueError("Destination already exists")
            entries.append(dict(path="/"+relative,duration_ms=duration,dbid=track_id,playlist_id=playlist_id,chapter=number,title=item.name if isinstance(item,FolderBook) else book_title(src) if local else src.stem))
            sources.append((src,relative))
        if isinstance(item,FolderBook):
            added=len(entries)-start
            if not added:
                skipped.append(item.name)
            elif added!=count:
                raise ValueError(f"{item.name} contains duplicate or already installed chapters. No partial book was uploaded.")
    if not entries:
        if skipped:
            work.finish("Duplicate check complete")
            return dict(status="nothing_to_sync",skipped=skipped,progress=dict(retained=len(existing["tracks"]),added=0,removed=0))
        raise ValueError("No books selected")
    candidate=append_books(old,entries)
    candidate,newstats,summary=migrate(old,candidate,stats)
    if local or followup:
        after=parse(candidate)
        for track in existing["tracks"]:
            start=track["offset"]
            end=start+int.from_bytes(old[start+4:start+8],"little")
            dest=after["tracks"][track["index"]]["offset"]
            if candidate[dest:dest+end-start]!=old[start:end]:
                raise ValueError("An existing track changed")
        if newstats[4:len(stats)]!=stats[4:] or summary["removed"]:
            raise ValueError("Playback records changed")
        for prev,nxt in zip(existing["playlists"],after["playlists"]):
            if (prev["dbid"]!=nxt["dbid"] or prev["type"]!=nxt["type"]
                or nxt["tracks"][:len(prev["tracks"])]!=prev["tracks"]):
                raise ValueError("Existing playlist changed")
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
        work.phase(f"Staging {src.name}")
        copy_file(src,dst,work)
        work.phase(f"Verifying {src.name}")
        if digest(src,work)!=fingerprints[src] or digest(dst,work)!=fingerprints[src]:
            raise IOError("Media copy verification failed")
        media.append(dict(path=relative,sha256=fingerprints[src]))
    book_entries=[entry for entry in entries if entry["chapter"]==1]
    announcements=[]
    for entry in ([] if (local and not announce) or alpha_only or followup else book_entries):
        work.items("Preparing spoken titles",len(announcements),len(book_entries))
        voice=generate(entry["title"],entry["playlist_id"],output/"candidate")
        relative=voice.relative_to(output/"candidate").as_posix()
        if (device/relative).exists():
            raise ValueError("VoiceOver destination already exists")
        required+=voice.stat().st_size
        if nested:work.total+=3*voice.stat().st_size
        announcements.append(dict(path=relative,sha256=digest(voice)))
    if announcements:work.items("Spoken titles ready",len(announcements),len(book_entries))
    if shutil.disk_usage(device).free<required:
        raise ValueError("Insufficient space including announcements")
    if dbfile.read_bytes()!=old or statsfile.read_bytes()!=stats:
        raise RuntimeError("Device database changed during staging; discard candidate")
    manifest=dict(status="staged_only",skipped=skipped,required_bytes=required,books=book_entries,tracks=entries,media=media,announcements=announcements,progress=summary,
        original_sha256={p.name:digest(p) for p in backup.iterdir()},
        candidate_sha256={p.name:digest(p) for p in target.iterdir()})
    (output/"manifest.json").write_text(json.dumps(manifest,indent=2),encoding="utf-8")
    if not nested:work.finish("Preview verified")
    return manifest
