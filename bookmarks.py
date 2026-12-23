"""Experimental offline bookmark migration; no device writes."""
import struct
from database import parse as parse_database
from playback_stats import parse as parse_stats, associate

def migrate(old_database, new_database, old_stats):
    old = parse_database(old_database)
    new = parse_database(new_database)
    stats = parse_stats(old_stats)
    associated = associate(old, stats)
    previous = {r["dbid"]: r for r in associated}
    ids = [t["dbid"] for t in new["tracks"]]
    if len(ids) != len(set(ids)) or any(int(i,16)==0 for i in ids):
        raise ValueError("New database contains invalid track IDs")
    candidate = bytearray(new_database)
    records = []
    retained = 0
    for t in new["tracks"]:
        prior = previous.get(t["dbid"])
        if prior is None:
            records.append(struct.pack("<8I",32,0,0,0,0,0,0,0))
            continue
        if prior["path"] != t["path"]:
            raise ValueError("Track path changed for existing ID; media identity unverified")
        # Keep both bookmark sources intact until hardware establishes precedence.
        struct.pack_into("<I",candidate,t["offset"]+280,prior["database_bookmark_ms"])
        index = prior["statistics"]["index"]
        records.append(old_stats[8+32*index:8+32*(index+1)])
        retained += 1
    result_stats = struct.pack("<II",len(records),stats["header_unknown"])+b"".join(records)
    associate(parse_database(candidate),parse_stats(result_stats))
    return bytes(candidate),result_stats,dict(retained=retained,
        added=len(ids)-retained,removed=len(previous)-retained)
