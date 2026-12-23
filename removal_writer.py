"""Experimental removal candidate; never writes to the device."""
import struct
from database import parse, DatabaseError
from database_writer import u32, put, append_books
from removal_plan import plan
from bookmarks import migrate

def remove_books(original, stats, playlist_ids):
    # Reuse strict layout checks before manipulating any records.
    append_books(original, [])
    db=parse(original)
    removal=plan(original,playlist_ids)
    removed=set(removal["remove_track_ids"])
    selected=set(removal["remove_playlists"])
    tracks=[]
    mapping={}
    for i,t in enumerate(db["tracks"]):
        if t["dbid"] in removed: continue
        mapping[i]=len(tracks)
        offset=t["offset"]
        tracks.append(original[offset:offset+u32(original,offset+4)])
    th,ph=u32(original,36),u32(original,40)
    playlists=[]
    for i,p in enumerate(db["playlists"]):
        if p["dbid"] in selected: continue
        offset=u32(original,ph+20+4*i)
        record=bytearray(original[offset:offset+u32(original,offset+4)])
        if len(record)!=44+4*len(p["tracks"]):
            raise DatabaseError("Unsupported playlist record layout")
        for j,index in enumerate(p["tracks"]):
            if index not in mapping:
                raise DatabaseError("Remaining playlist references removed track")
            put(record,44+4*j,mapping[index])
        playlists.append(record)
    def section(header,records,start):
        h=bytearray(header)
        put(h,4,20+4*len(records))
        put(h,8,len(records))
        offset=start+20+4*len(records)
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
    phead=bytearray(original[ph:ph+20])
    struct.pack_into("<H",phead,16,sum(u32(p,24)!=4 for p in playlists) or 0xffff)
    candidate=bytes(head+ts+section(phead,playlists,newph))
    checked=parse(candidate)
    expected=[t["dbid"] for t in db["tracks"] if t["dbid"] not in removed]
    if [t["dbid"] for t in checked["tracks"]]!=expected:
        raise DatabaseError("Unexpected retained tracks")
    expected_playlists=[(p["dbid"],[mapping[i] for i in p["tracks"]]) for p in db["playlists"] if p["dbid"] not in selected]
    if [(p["dbid"],p["tracks"]) for p in checked["playlists"]]!=expected_playlists:
        raise DatabaseError("Unexpected retained playlists")
    candidate,newstats,summary=migrate(original,candidate,stats)
    return candidate,newstats,removal,summary
