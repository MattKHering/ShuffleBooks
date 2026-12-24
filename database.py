"""Parse documented third/fourth-generation iTunesSD layout.
Reference: https://github.com/nims11/IPod-Shuffle-4g/blob/master/docs/iTunesSD3gen.md
Unknown fields remain untouched; this module never writes device files.
"""
import struct
import json
import argparse
from pathlib import Path

class DatabaseError(ValueError):
    pass

def parse(data):
    def need(offset, size):
        if offset < 0 or size < 0 or offset + size > len(data):
            raise DatabaseError("Truncated or invalid database offset")
    def num(offset, size=4):
        need(offset, size)
        return int.from_bytes(data[offset:offset+size], "little")
    def magic(offset, expected):
        need(offset, 4)
        if data[offset:offset+4] != expected:
            raise DatabaseError(f"Unexpected record at {offset}")
    def records(header, tag, count, table_start, record_tag, minimum):
        magic(header, tag)
        length = num(header+4)
        need(header, length)
        if length < table_start or count > (length-table_start)//4:
            raise DatabaseError("Invalid offset table")
        previous_end = header + length
        for i in range(count):
            pos = num(header+table_start+i*4)
            magic(pos, record_tag)
            size = num(pos+4)
            if size < minimum or pos < previous_end:
                raise DatabaseError("Overlapping or short record")
            need(pos, size)
            previous_end = pos + size
            yield pos, size
    magic(0, b"bdhs")
    need(0, 64)
    if num(8) < 64:
        raise DatabaseError("Unsupported database header")
    tc, pc = num(12), num(16)
    th, ph = num(36), num(40)
    if th < num(8) or ph <= th:
        raise DatabaseError("Invalid section order")
    if num(th+8) != tc or num(ph+8) != pc:
        raise DatabaseError("Inconsistent record counts")
    tracks = []
    for pos, size in records(th,b"hths",tc,20,b"rths",372):
        if pos+size > ph:
            raise DatabaseError("Track overlaps playlist section")
        tracks.append(dict(index=len(tracks), offset=pos,
            path=data[pos+24:pos+280].split(b"\0",1)[0].decode("utf-8",errors="replace"),
            file_type=num(pos+20), bookmark_ms=num(pos+280),
            remember_position=bool(num(pos+285,1)), album_id=num(pos+312),
            track_number=num(pos+316,2), disc_number=num(pos+318,2),
            dbid=f"{num(pos+328,8):016x}"))
    playlists = []
    playlist_table = num(ph+4)-4*pc
    if playlist_table not in (20,68):
        raise DatabaseError("Unsupported playlist header layout")
    for pos,size in records(ph,b"hphs",pc,playlist_table,b"lphs",44):
        count=num(pos+8)
        if count > (size-44)//4:
            raise DatabaseError("Invalid playlist track count")
        indices=[num(pos+44+i*4) for i in range(count)]
        if any(i>=tc for i in indices):
            raise DatabaseError("Invalid playlist track index")
        playlists.append(dict(type=num(pos+24),dbid=f"{num(pos+16,8):016x}",tracks=indices))
    return dict(version=num(4), tracks=tracks, playlists=playlists)

if __name__ == "__main__":
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("database",type=Path)
    args=p.parse_args()
    print(json.dumps(parse(args.database.read_bytes()),indent=2))
