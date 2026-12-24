"""Construct an empty library candidate; never write device files."""
import struct
from database import parse, DatabaseError
from playback_stats import parse as parse_stats

def empty_library(original,stats):
    db=parse(original)
    records=parse_stats(stats)["records"]
    if len(records)!=len(db["tracks"]):
        raise DatabaseError("Statistics count mismatch")
    u=lambda p:struct.unpack_from("<I",original,p)[0]
    th,ph=u(36),u(40)
    tc,pc=u(12),u(16)
    pt=u(ph+4)-4*pc
    if th!=64 or u(th+4)!=20+4*tc or pt not in (20,68):
        raise DatabaseError("Unsupported header layout")
    if pc!=1 or db["playlists"][0]["type"]!=1:
        raise DatabaseError("Expected a single original master playlist")
    if sorted(db["playlists"][0]["tracks"])!=list(range(tc)) or u(32)!=tc:
        raise DatabaseError("Unexpected master playlist membership")
    pos=u(ph+pt)
    if pos!=ph+pt+4 or u(pos+4)!=44+4*tc or pos+u(pos+4)!=len(original):
        raise DatabaseError("Unexpected playlist record layout")
    head=bytearray(original[:64])
    struct.pack_into("<I",head,12,0)
    struct.pack_into("<I",head,32,0)
    struct.pack_into("<I",head,40,84)
    tracks=bytearray(original[th:th+20])
    struct.pack_into("<II",tracks,4,20,0)
    playlists=bytearray(original[ph:ph+pt])
    playlists.extend(struct.pack("<I",84+pt+4))
    master=bytearray(original[pos:pos+44])
    struct.pack_into("<III",master,4,44,0,0)
    candidate=bytes(head+tracks+playlists+master)
    check=parse(candidate)
    if check["tracks"] or check["playlists"][0]["tracks"]:
        raise DatabaseError("Empty candidate validation failed")
    newstats=bytearray(stats[:8])
    struct.pack_into("<I",newstats,0,0)
    if parse_stats(newstats)["records"]:
        raise DatabaseError("Empty statistics validation failed")
    return candidate,bytes(newstats)
