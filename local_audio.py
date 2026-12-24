"""Inspect a local audiobook without converting or altering it."""
from pathlib import Path
import struct

EXTENSIONS=(".m4b",".m4a",".mp3")

def audio_entries(f,start,end,route):
    while start+8<=end:
        f.seek(start)
        size,kind=struct.unpack(">I4s",f.read(8))
        header=8
        if size==1:
            size=struct.unpack(">Q",f.read(8))[0]
            header=16
        elif not size:
            size=end-start
        if size<header or start+size>end:
            raise ValueError("Invalid MP4 structure")
        if kind==route[0]:
            if len(route)>1:
                yield from audio_entries(f,start+header,start+size,route[1:])
            elif size>=header+16:
                f.seek(start+header+12)
                yield f.read(4)
        start+=size

def duration_ms(path):
    path=Path(path)
    if path.suffix.lower() not in EXTENSIONS:
        raise ValueError(f"Unsupported file: {path.name}")
    if path.suffix.lower()!=".mp3":
        with path.open("rb") as f:
            entries=list(audio_entries(f,0,path.stat().st_size,[b"moov",b"trak",b"mdia",b"minf",b"stbl",b"stsd"]))
        if b"mp4a" not in entries or any(x in entries for x in (b"drms",b"enca")):
            raise ValueError(f"{path.name}: choose an unprotected AAC audiobook")
    from tinytag import TinyTag
    tag=TinyTag.get(str(path))
    if not tag.duration or not tag.samplerate or tag.channels not in (1,2):
        raise ValueError(f"{path.name}: unreadable or unsupported audio")
    return round(tag.duration*1000)
