"""End-to-end test on a temporary volume, without touching any mounted Shuffle."""
from pathlib import Path
import struct
import tempfile
import sys
from alpha_check import library
from database import parse
from sync_engine import stage, digest, FOLLOWUP
from deployment import deploy
from full_backup import backup,inventory
from snapshot_restore import record_additions,restore

def exercise_multi(samples):
    alpha=Path(getattr(sys,"_MEIPASS",Path(__file__).resolve().parent.parent))/"Alpha.m4b"
    with tempfile.TemporaryDirectory() as tmp:
        root=Path(tmp)
        device=root/"shuffle"
        db=device/"iPod_Control/iTunes"
        db.mkdir(parents=True)
        sd=db/"iTunesSD"
        stats=db/"iTunesStats"
        sd.write_bytes(library())
        stats.write_bytes(struct.pack("<II",2,7)+struct.pack("<8I",32,1234,2,3,4,5,6,7)*2)
        music=device/"iPod_Control/Music/F00"
        music.mkdir(parents=True)
        for i in range(2):
            (music/f"{i}.mp3").write_bytes(bytes([i])*2048)
        stage(device,[alpha],root/"first",alpha_only=True)
        deploy(device,root/"first",experimental=True)
        data=bytearray(sd.read_bytes())
        struct.pack_into("<I",data,parse(data)["tracks"][2]["offset"]+280,43210)
        sd.write_bytes(data)
        played=bytearray(stats.read_bytes())
        struct.pack_into("<II",played,76,101234,3)
        stats.write_bytes(played)
        before=inventory(device)
        pkg=root/"second"
        result=stage(device,samples,pkg,followup=True)
        if inventory(device)!=before or result["progress"]!=dict(added=2,removed=0,retained=3):
            raise ValueError("Preview failed")
        saved=backup(device,root)
        record_additions(saved,result)
        deploy(device,pkg,experimental=True)
        after=parse(sd.read_bytes())
        if ([p["tracks"] for p in after["playlists"]]!=[[1,0,2,3,4],[2],[3],[4]]
            or after["tracks"][2]["bookmark_ms"]!=43210
            or stats.read_bytes()[4:104]!=played[4:] or len(stats.read_bytes())!=168
            or any(digest(device/k)!=v for k,v in before.items() if "/Music/" in k)
            or [digest(device/e["path"]) for e in result["media"]]!=list(FOLLOWUP.values())):
            raise ValueError("Three-book verification failed")
        if stage(device,samples,root/"repeat",followup=True)["status"]!="nothing_to_sync":
            raise ValueError("Duplicate prevention failed")
        restore(device,saved,root,confirmed=True)
        if inventory(device)!=before:
            raise ValueError("Original state not restored")
