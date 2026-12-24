"""Offline smoke test using only a newly created temporary device."""
import struct
import tempfile
from pathlib import Path
from database import parse
from full_backup import backup,inventory
from snapshot_restore import restore,record_additions
from sync_engine import stage, digest, ALPHA_HASH
from deployment import deploy

def library():
    head=bytearray(64)
    struct.pack_into("<4sIIII",head,0,b"bdhs",0x02010001,64,2,1)
    struct.pack_into("<III",head,32,2,64,836)
    th=struct.pack("<4sII8xII",b"hths",28,2,92,464)
    tracks=bytearray()
    for i in range(2):
        t=bytearray(372)
        struct.pack_into("<4sI12xI256sI",t,0,b"rths",372,1,
                         f"/iPod_Control/Music/F00/{i}.mp3".encode(),123+i)
        struct.pack_into("<Q",t,328,42+i)
        tracks.extend(t)
    ph=struct.pack("<4s11I20xI",b"hphs",72,1,0xffffffff,0,0xffffffff,
                   0,0xffffffff,0,0xffffffff,0,0xffffffff,908)
    master=struct.pack("<4sIIIQI16xII",b"lphs",52,2,2,0,1,1,0)
    return bytes(head+th+tracks+ph+master)

def exercise(sample):
    with tempfile.TemporaryDirectory() as tmp:
        root=Path(tmp)
        device=root/"device"
        db=device/"iPod_Control/iTunes"
        db.mkdir(parents=True)
        sd=db/"iTunesSD"
        sd.write_bytes(library())
        stats=db/"iTunesStats"
        stats.write_bytes(struct.pack("<II",2,7)+struct.pack("<8I",32,1234,2,3,4,5,6,7)*2)
        music=device/"iPod_Control/Music/F00"
        music.mkdir(parents=True)
        for i in range(2):
            (music/f"{i}.mp3").write_bytes(bytes([i])*2048)
        before=inventory(device)
        old=stats.read_bytes()
        package=root/"stage"
        result=stage(device,[sample],package,alpha_only=True)
        if inventory(device)!=before:
            raise ValueError("Preview changed device")
        saved=backup(device,root)
        record_additions(saved,result)
        deploy(device,package,experimental=True)
        data=parse(sd.read_bytes())
        if (len(data["tracks"])!=3 or data["playlists"][0]["tracks"]!=[1,0,2]
            or data["playlists"][1]["tracks"]!=[2] or stats.read_bytes()[4:72]!=old[4:]
            or digest(device/result["media"][0]["path"])!=ALPHA_HASH
            or any(digest(device/k)!=v for k,v in before.items() if "/Music/" in k)):
            raise ValueError("Append verification failed")
        if stage(device,[sample],root/"again",alpha_only=True)["status"]!="nothing_to_sync":
            raise ValueError("Duplicate guard failed")
        restore(device,saved,root,confirmed=True)
        if inventory(device)!=before:
            raise ValueError("Restore verification failed")
