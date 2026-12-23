"""Read-only parser for documented iTunesStats format.
https://github.com/nims11/IPod-Shuffle-4g/blob/master/docs/iTunesStats3gen.md
Hardware validation required before using statistics to write a database.
"""
import argparse
import json
import struct
from pathlib import Path
from database import parse as parse_database

def parse(data):
    if len(data) < 8:
        raise ValueError("Truncated statistics header")
    count, unknown = struct.unpack_from("<II", data)
    if count > (len(data)-8)//32:
        raise ValueError("Invalid statistics count")
    records = []
    pos = 8
    for index in range(count):
        if pos+32 > len(data):
            raise ValueError("Truncated statistics record")
        size, bookmark, plays, last_play, skips, last_skip, u1, u2 = struct.unpack_from("<8I", data, pos)
        if size != 32:
            raise ValueError("Unsupported statistics record size")
        records.append(dict(index=index, bookmark_raw=bookmark, play_count=plays,
            last_play_raw=last_play, skip_count=skips, last_skip_raw=last_skip,
            unknown=[u1,u2]))
        pos += size
    if pos != len(data):
        raise ValueError("Unexpected trailing statistics data")
    return dict(header_unknown=unknown, records=records)

def associate(database, stats):
    tracks = database["tracks"]
    records = stats["records"]
    if len(tracks) != len(records):
        raise ValueError("Track counts differ; cannot safely associate statistics")
    ids = [t["dbid"] for t in tracks]
    if len(set(ids)) != len(ids) or any(int(i,16)==0 for i in ids):
        raise ValueError("Missing or duplicate stable track IDs")
    return [dict(dbid=t["dbid"], path=t["path"],
        database_bookmark_ms=t["bookmark_ms"], statistics=s)
        for t,s in zip(tracks,records)]

if __name__ == "__main__":
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("stats",type=Path)
    p.add_argument("--database",type=Path)
    args=p.parse_args()
    result=parse(args.stats.read_bytes())
    if args.database:
        result=associate(parse_database(args.database.read_bytes()),result)
    print(json.dumps(result,indent=2))
