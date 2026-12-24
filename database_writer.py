"""Experimental in-memory writer. Never deploy directly to an iPod."""
import struct
from pathlib import PurePosixPath
from database import parse, DatabaseError

def u32(data, offset):
    return struct.unpack_from("<I", data, offset)[0]

def put(data, offset, value):
    struct.pack_into("<I", data, offset, value)

def append_books(original, books):
    """books: iterable of dicts(path, duration_ms, dbid, playlist_id).
    Each book is one chaptered AAC file. IDs must be unique nonzero uint64.
    Returns candidate bytes only; does not copy media or write statistics.
    """
    parsed = parse(original)
    books=list(books)
    if not books:
        return bytes(original)
    th, ph = u32(original,36), u32(original,40)
    tc, pc = len(parsed["tracks"]), len(parsed["playlists"])
    pt=u32(original,ph+4)-4*pc
    if pt not in (20,68):
        raise DatabaseError("Unsupported playlist header")
    if u32(original,8)!=64 or th!=64 or u32(original,th+4)!=20+4*tc or u32(original,ph+4)!=pt+4*pc:
        raise DatabaseError("Unsupported header layout")
    tracks = [bytearray(original[t["offset"]:t["offset"]+u32(original,t["offset"]+4)]) for t in parsed["tracks"]]
    playlists=[]
    for i in range(pc):
        pos=u32(original,ph+pt+4*i)
        playlists.append(bytearray(original[pos:pos+u32(original,pos+4)]))
    # Refuse layouts with unknown padding or trailing bytes rather than discard them.
    def contiguous(records, start, end, offsets):
        for record, offset in zip(records,offsets):
            if offset!=start:
                raise DatabaseError("Unsupported padding")
            start+=len(record)
        if start!=end:
            raise DatabaseError("Unsupported trailing bytes")
    contiguous(tracks,th+20+4*tc,ph,[t["offset"] for t in parsed["tracks"]])
    contiguous(playlists,ph+pt+4*pc,len(original),[u32(original,ph+pt+4*i) for i in range(pc)])
    if any(p["type"] not in (1,2,4) for p in parsed["playlists"]):
        raise DatabaseError("Unsupported playlist types")
    masters=[p for p in playlists if u32(p,24)==1]
    if len(masters)>1 or u32(original,32)>tc:
        raise DatabaseError("Inconsistent master or music count")
    if masters:
        master=masters[0]
        n=u32(master,8)
        if len(master)!=44+4*n or u32(master,12)>n:
            raise DatabaseError("Unsupported master layout")
        members=struct.unpack_from(f"<{n}I",master,44)
        if len(set(members))!=n:
            raise DatabaseError("Duplicate master members")
        # Keep the original order and music-only count. Extend an all-track
        # master, but preserve a music-only master on subsequent syncs.
        if n==tc:
            for index in range(tc,tc+len(books)):
                master.extend(struct.pack("<I",index))
            put(master,4,len(master))
            put(master,8,n+len(books))
        elif n!=u32(original,32):
            raise DatabaseError("Ambiguous master membership")
    ids={int(t["dbid"],16) for t in parsed["tracks"]}|{int(p["dbid"],16) for p in parsed["playlists"]}
    paths={t["path"].casefold() for t in parsed["tracks"]}
    album=max((t["album_id"] for t in parsed["tracks"]),default=0)
    active=None
    for book in books:
        path=book["path"]
        pp=PurePosixPath(path)
        raw=path.encode("utf-8")
        if not path.startswith("/iPod_Control/Music/") or ".." in pp.parts or "\\" in path or "\0" in path or pp.suffix.lower() not in (".m4a",".m4b",".mp3") or len(raw)>255 or path.casefold() in paths:
            raise ValueError("Invalid or duplicate media path")
        duration=book["duration_ms"]
        if not 0<duration<2**32:
            raise ValueError("Invalid duration")
        continuation=book.get("chapter",1)>1
        if continuation and (active!=book["playlist_id"] or book["chapter"]!=u32(playlists[-1],8)+1):
            raise DatabaseError("Invalid chapter sequence")
        for ident in ([book["dbid"]] if continuation else [book["dbid"],book["playlist_id"]]):
            if not 0<ident<2**64 or ident in ids:
                raise ValueError("Invalid or duplicate ID")
            ids.add(ident)
        paths.add(path.casefold())
        if not continuation: album+=1
        t=bytearray(372)
        t[:4]=b"rths"
        put(t,4,372)
        put(t,12,duration)
        put(t,20,1 if pp.suffix.lower()==".mp3" else 2)
        t[24:24+len(raw)]=raw
        t[285]=1
        put(t,312,album)
        struct.pack_into("<H",t,316,book.get("chapter",1))
        struct.pack_into("<Q",t,328,book["dbid"])
        if not continuation:
            active=book["playlist_id"]
            p=bytearray(44)
            p[:4]=b"lphs"
            struct.pack_into("<Q",p,16,active)
            put(p,24,4)
            playlists.append(p)
        p=playlists[-1]
        p.extend(struct.pack("<I",len(tracks)))
        put(p,4,len(p))
        put(p,8,u32(p,8)+1)
        tracks.append(t)
    def section(header, records, start):
        h=bytearray(header)
        base=len(h)
        put(h,4,base+4*len(records))
        put(h,8,len(records))
        offset=start+base+4*len(records)
        for record in records:
            h.extend(struct.pack("<I",offset))
            offset+=len(record)
        return h+b"".join(records)
    head=bytearray(original[:64])
    put(head,12,len(tracks))
    put(head,16,len(playlists))
    ts=section(original[th:th+20],tracks,64)
    newph=64+len(ts)
    put(head,40,newph)
    phead=bytearray(original[ph:ph+pt])
    # Compact headers use 16-bit fields. Extended headers use 32-bit indices.
    nonbooks=sum(u32(p,24)!=4 for p in playlists)
    if pt==20:
        if len(playlists)>=0xffff:
            raise DatabaseError("Playlist limit exceeded")
        if struct.unpack_from("<H",phead,12)[0]!=0xffff:
            struct.pack_into("<H",phead,12,len(playlists))
        struct.pack_into("<H",phead,16,nonbooks)
    else:
        # shuffle-db-ng uses -1 for absent groups and 0 for the first
        # master. Infer the first audiobook index from the ordered records.
        if any(u32(p,24)==4 for p in playlists[:nonbooks]):
            raise DatabaseError("Interleaved audiobook playlists")
        put(phead,20,nonbooks)
    ps=section(phead,playlists,newph)
    candidate=bytes(head+ts+ps)
    check=parse(candidate)
    if len(check["tracks"])!=len(tracks) or len(check["playlists"])!=len(playlists):
        raise DatabaseError("Candidate validation failed")
    for before,after in zip(parsed["tracks"],check["tracks"]):
        if any(before[k]!=after[k] for k in before if k!="offset"):
            raise DatabaseError("Existing track changed")
    return candidate
