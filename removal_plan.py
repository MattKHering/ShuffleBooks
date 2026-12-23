"""Read-only removal eligibility and reference analysis."""
from database import parse, DatabaseError

def plan(database,playlist_ids):
    db=parse(database)
    requested=set(playlist_ids)
    selected=[p for p in db["playlists"] if p["dbid"] in requested]
    if not requested or len(selected)!=len(requested) or any(p["type"]!=4 for p in selected):
        raise DatabaseError("Select existing audiobook playlists only")
    targets={i for p in selected for i in p["tracks"]}
    retained={i for p in db["playlists"] if p["dbid"] not in requested for i in p["tracks"]}
    removable=targets-retained
    tracks=db["tracks"]
    paths={tracks[i]["path"].casefold() for i in range(len(tracks)) if i not in removable}
    return {"remove_playlists":sorted(requested),
            "remove_track_ids":[tracks[i]["dbid"] for i in sorted(removable)],
            "retain_shared_track_ids":[tracks[i]["dbid"] for i in sorted(targets&retained)],
            "unreferenced_media":[tracks[i]["path"] for i in sorted(removable) if tracks[i]["path"].casefold() not in paths]}
