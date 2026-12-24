import struct
import tempfile
import unittest
from pathlib import Path
from alpha_check import library
from database import parse, DatabaseError
from database_writer import append_books, u32
from full_backup import backup,inventory
from snapshot_restore import restore,record_additions
from sync_engine import stage,digest

def book(i):
    return dict(path=f"/iPod_Control/Music/F00/B{i}.m4b",duration_ms=180023,
                dbid=100+i,playlist_id=200+i)

class FourthGeneration(unittest.TestCase):
    def test_offsets_and_order(self):
        old=library()
        new=append_books(old,[book(1)])
        self.assertEqual(struct.unpack_from("<III",new,32),(2,64,1212))
        self.assertEqual(new[96:840],old[92:836])
        self.assertEqual(struct.unpack_from("<5I",new,1216),(76,2,0xffffffff,0,1))
        self.assertEqual(new[1236:1280],old[860:904])
        self.assertEqual(struct.unpack_from("<II",new,1280),(1288,1344))
        self.assertEqual(struct.unpack_from("<III",new,1292),(56,3,2))
        self.assertEqual(struct.unpack_from("<3I",new,1332),(1,0,2))
        self.assertEqual(new[1124:1126],bytes([0,1]))
        self.assertEqual(parse(new)["playlists"][1]["type"],4)

    def test_incremental(self):
        once=append_books(library(),[book(1)])
        self.assertEqual(append_books(once,iter([])),once)
        twice=append_books(once,[book(2)])
        self.assertEqual(twice,append_books(library(),[book(1),book(2)]))
        self.assertEqual(u32(twice,u32(twice,40)+20),1)
        self.assertEqual([p["tracks"] for p in parse(twice)["playlists"]],[[1,0,2,3],[2],[3]])

    def test_duplicate_master(self):
        bad=bytearray(library())
        bad[-4:]=bad[-8:-4]
        with self.assertRaises(DatabaseError):
            append_books(bad,[book(1)])

    def test_unrecognized_padding(self):
        with self.assertRaises(DatabaseError):
            append_books(library()+b"x",[book(1)])

class RestoreTests(unittest.TestCase):
    def setUp(self):
        t=tempfile.TemporaryDirectory()
        self.addCleanup(t.cleanup)
        self.root=Path(t.name)
        self.device=self.root/"device"
        self.sd=self.device/"iPod_Control/iTunes/iTunesSD"
        self.sd.parent.mkdir(parents=True)
        self.sd.write_bytes(library())
        self.sd.with_name("iTunesStats").write_bytes(struct.pack("<2I",2,0)+struct.pack("<8I",32,0,0,0,0,0,0,0)*2)
        self.saved=backup(self.device,self.root)
        self.sd.write_bytes(append_books(library(),[book(1)]))

    def test_safety_and_extras(self):
        extra=self.device/"iPod_Control/Music/F00/SB0000000000000001.m4b"
        extra.parent.mkdir(parents=True)
        extra.write_bytes(b"added")
        other=extra.with_name("existing.mp3")
        other.write_bytes(b"keep")
        record_additions(self.saved,{"media":[dict(path=extra.relative_to(self.device).as_posix(),sha256=digest(extra))]})
        before=inventory(self.device)
        safety=restore(self.device,self.saved,self.root,confirmed=True)
        self.assertEqual(inventory(safety/"device"),before)
        self.assertEqual(self.sd.read_bytes(),library())
        self.assertFalse(extra.exists())
        self.assertEqual(other.read_bytes(),b"keep")

    def test_corrupt_snapshot(self):
        before=inventory(self.device)
        (self.saved/"device/iPod_Control/iTunes/iTunesSD").write_bytes(b"bad")
        with self.assertRaises(ValueError):
            restore(self.device,self.saved,self.root,confirmed=True)
        self.assertEqual(inventory(self.device),before)

    def test_confirmation(self):
        with self.assertRaises(ValueError):
            restore(self.device,self.saved,self.root)

    def test_wrong_sample(self):
        self.sd.write_bytes(library())
        sample=self.root/"Alpha.m4b"
        sample.write_bytes(b"wrong")
        with self.assertRaisesRegex(ValueError,"verified test sample"):
            stage(self.device,[sample],self.root/"stage",alpha_only=True)
        with self.assertRaisesRegex(ValueError,"only"):
            stage(self.device,[sample,sample],self.root/"stage",alpha_only=True)
