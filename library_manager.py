"""Plan selective media removal. Never interpret a playlist index as a file path."""
from pathlib import Path
import struct
from database import parse,DatabaseError
from database_writer import u32,put
from bookmarks import migrate
from playback_stats import associate,parse as read_stats
from full_backup import system_folder

AUDIO={".mp3",".m4a",".m4b",".wav",".aac",".aa",".aax",".aif",".aiff"}

def media_path(root,track,*,allow_missing=False):
    rel=track["path"].replace(":","/").lstrip("/")
    path=(root/rel).resolve(strict=False)
    if (not path.is_relative_to(root/"iPod_Control/Music") or path.suffix.lower() not in AUDIO
        or ".." in rel.split("/") or chr(92) in rel or path!=root/rel):
        raise ValueError("Unsupported media path. No changes made.")
    if not allow_missing and not path.is_file():raise FileNotFoundError(path)
    return path

class InventoryRows(list):
    def __init__(self):
        super().__init__()
        self.albums={}

def title_for(path,rows=None,index=None):
    try:
        from tinytag import TinyTag
        tag=TinyTag.get(str(path),duration=False)
        if rows is not None and tag.album:rows.albums[index]=tag.album.strip()
        if tag.title:return " - ".join(x for x in (tag.title,tag.artist) if x)
    except Exception:
        pass
    return path.name

def scan(root,progress=None,*,browse=False):
    root=Path(root).resolve(strict=True)
    if progress:progress("Listing device files",0)
    db=root/"iPod_Control/iTunes"
    problem=""
    try:
        old=(db/"iTunesSD").read_bytes()
        stats=(db/"iTunesStats").read_bytes()
        data=parse(old)
        associate(data,read_stats(stats))
        paths=[media_path(root,t,allow_missing=True) for t in data["tracks"]]
    except (ValueError,OSError) as exc:
        if not browse:raise
        problem=str(exc)
        old=stats=None
        data={"tracks":[],"playlists":[]}
        paths=[]
    books={i for p in data["playlists"] if p["type"]==4 for i in p["tracks"]}
    rows=InventoryRows()
    known=set(paths)
    pending=[root]
    other=[]
    while pending:
        folder=pending.pop()
        try:
            children=list(folder.iterdir())
        except OSError:
            if not browse:raise
            problem="Some folders could not be read"
            continue
        for path in children:
            if folder==root and system_folder(path.name):continue
            if path.is_symlink() or path.is_junction():
                if not browse:raise ValueError("Linked files are unsupported")
                problem="Linked files were skipped"
                continue
            if path.is_dir():pending.append(path)
            elif path not in known:other.append(path)
    total=len(paths)+len(other)
    def report():
        count=len(rows)
        if progress and (count%5==0 or count==total):
            progress(f"Reading item {count} of {total}",min(99,100*count/max(1,total)))
    for i,path in enumerate(paths):
        kind="Audiobook" if i in books or path.suffix.lower() in (".m4b",".aa",".aax") else "Song"
        try:
            size=path.stat().st_size
            title=title_for(path,rows,i)
        except FileNotFoundError:
            kind="Missing book" if kind=="Audiobook" else "Missing song"
            title=path.name
            size=-1
        except OSError:
            if not browse:raise
            problem="Some tracks could not be read"
            title,size=path.name,-1
        rows.append((kind,title,size,path.relative_to(root).as_posix()))
        report()
    for path in other:
        media=path.is_relative_to(root/"iPod_Control/Music") and path.suffix.lower() in AUDIO
        try:size=path.stat().st_size
        except OSError:
            if not browse:raise
            problem="Some files could not be read"
            size=-1
        rows.append(("Unindexed" if media else "Protected",title_for(path) if media else path.name,
                     size,path.relative_to(root).as_posix()))
        report()
    if problem:
        old=None
        stats=problem
        rows=[("Read only",t,n,p) for _,t,n,p in rows]
    if progress:progress("Inventory complete",100)
    return root,old,stats,rows

def section(prefix,records,start):
    h=bytearray(prefix)
    size=len(h)+4*len(records)
    put(h,4,size)
    put(h,8,len(records))
    pos=start+size
    for record in records:
        h.extend(struct.pack("<I",pos))
        pos+=len(record)
    return bytes(h)+b"".join(records)

def rewrite(old,stats,selected):
    db=parse(old)
    tracks,lists=db["tracks"],db["playlists"]
    n=len(tracks)
    if not selected or not set(selected)<=set(range(n)):
        raise ValueError("Select indexed media only")
    ph=u32(old,40)
    pt=u32(old,ph+4)-4*len(lists)
    types=[p["type"] for p in lists]
    if (u32(old,8)!=64 or u32(old,36)!=64 or u32(old,68)!=20+4*n or
        pt not in (20,68) or types[:1]!=[1] or types.count(1)!=1 or
        types!=sorted(types) or not set(types)<={1,2,4}):
        raise DatabaseError("Unsupported library layout")
    books={i for p in lists if p["type"]==4 for i in p["tracks"]}
    if u32(old,32)!=n-len(books):
        raise DatabaseError("Ambiguous music count")
    keep={}
    records=[]
    pos=84+4*n
    for i,t in enumerate(tracks):
        if pos!=t["offset"]: raise DatabaseError("Unexpected track padding")
        end=pos+u32(old,pos+4)
        if i not in selected:
            keep[i]=len(records)
            records.append(old[pos:end])
        pos=end
    if pos!=ph: raise DatabaseError("Unexpected section padding")
    ts=section(old[64:84],records,64)
    newph=64+len(ts)
    playlists=[]
    pos=ph+pt+4*len(lists)
    for j,p in enumerate(lists):
        if pos!=u32(old,ph+pt+4*j) or u32(old,pos+4)!=44+4*len(p["tracks"]):
            raise DatabaseError("Unexpected playlist layout")
        rec=bytearray(old[pos:pos+44])
        pos+=u32(rec,4)
        members=[i for i in p["tracks"] if i in keep]
        if not members and j: continue
        if u32(rec,12)!=sum(i not in books for i in p["tracks"]):
            raise DatabaseError("Ambiguous playlist song count")
        for i in members: rec.extend(struct.pack("<I",keep[i]))
        put(rec,4,len(rec))
        put(rec,8,len(members))
        put(rec,12,sum(i not in books for i in members))
        playlists.append(rec)
    if pos!=len(old): raise DatabaseError("Unknown trailing data")
    head=bytearray(old[:64])
    put(head,12,len(records))
    put(head,16,len(playlists))
    put(head,32,len(set(keep)-books))
    put(head,40,newph)
    prefix=bytearray(old[ph:ph+pt])
    first=next((i for i,p in enumerate(playlists) if u32(p,24)==4),None)
    if pt==68:
        put(prefix,20,first if first is not None else 0xffffffff)
    else:
        if prefix[12:14]!=b"\xff\xff": struct.pack_into("<H",prefix,12,len(playlists))
        struct.pack_into("<H",prefix,16,first if first is not None else 0xffff)
    candidate=bytes(head)+ts+section(prefix,playlists,newph)
    candidate,newstats,summary=migrate(old,candidate,stats)
    if summary!=dict(retained=len(keep),added=0,removed=len(selected)):
        raise DatabaseError("Unexpected removal count")
    return candidate,newstats,summary

def deletion_plan(snapshot,selected):
    root,old,stats,rows=snapshot
    if old is None or not selected or any(i<0 or i>=len(rows) or rows[i][0] in ("Protected","Read only") for i in selected):
        raise ValueError("Choose removable library items only")
    tracks=parse(old)["tracks"]
    indexed={i for i in selected if i<len(tracks)}
    if indexed:
        return rewrite(old,stats,indexed)
    return old,stats,dict(retained=len(tracks),added=0,removed=0)

def execute(snapshot,selected,destination,*,confirmed=False,progress=None,skip_backup=False):
    if not confirmed: raise ValueError("Confirmation required")
    from removal_transaction import commit_removal
    root,old,stats,rows=snapshot
    selected=set(selected)
    candidate,newstats,summary=deletion_plan(snapshot,selected)
    tracks=parse(old)["tracks"]
    paths=[media_path(root,t,allow_missing=True) for t in tracks]
    remove=set()
    for i in selected:
        path=paths[i] if i<len(paths) else media_path(root,{"path":rows[i][3]})
        try:size=path.stat().st_size
        except FileNotFoundError:size=-1
        if path.relative_to(root).as_posix()!=rows[i][3] or size!=rows[i][2]:
            raise ValueError("Media changed. Refresh the list.")
        if size>=0:remove.add(path)
    remove-={p for i,p in enumerate(paths) if i not in selected}
    plan={"unreferenced_media":[p.relative_to(root).as_posix() for p in sorted(remove)]}
    return commit_removal(root,destination,old,stats,candidate,newstats,plan,summary,progress,skip_backup=skip_backup)
