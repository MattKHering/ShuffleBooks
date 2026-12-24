"""Display groups derived from the device playlist membership, never filenames."""
import json
import os
import tempfile
from pathlib import Path
from database import parse

def remember_titles(folder,books):
    folder=Path(folder)/"book-titles"
    folder.mkdir(parents=True,exist_ok=True)
    for book in books:
        key=f"{book['playlist_id']:016x}"
        with tempfile.NamedTemporaryFile("w",encoding="utf8",dir=folder,delete=False) as f:
            json.dump(book["title"],f)
        os.replace(f.name,folder/(key+".json"))

def group_books(snapshot,folder):
    _,raw,_,rows=snapshot
    if raw is None:return {}
    groups={}
    albums=getattr(rows,"albums",{})
    for j,playlist in enumerate(parse(raw)["playlists"]):
        members=tuple(dict.fromkeys(playlist["tracks"]))
        if playlist["type"]!=4 or len(members)<2:continue
        key=playlist["dbid"]
        try:
            name=json.loads((Path(folder)/"book-titles"/(key+".json")).read_text(encoding="utf8"))
            if not isinstance(name,str):name=""
        except (ValueError,OSError):name=""
        tags={albums[i] for i in members if albums.get(i)}
        if not name and len(tags)==1:name=tags.pop()
        if not name:name="Book beginning with "+rows[members[0]][1]
        groups[f"book-{j}"]=(name,members)
    return groups

def mark(indices,chosen):
    hits=sum(i in chosen for i in indices)
    return "[X]" if hits==len(indices) else "[-]" if hits else "[ ]"
