import struct
import unittest
from database import parse, DatabaseError
from database_writer import append_books
from bookmarks import migrate
from playback_stats import parse as parse_stats

def fixture():
    head=bytearray(64)
    struct.pack_into("<4sIIII",head,0,b"bdhs",0x02000003,64,1,1)
    struct.pack_into("<III",head,32,1,64,460)
    th=struct.pack("<4sII8xI",b"hths",24,1,88)
    track=bytearray(372)
    struct.pack_into("<4sI",track,0,b"rths",372)
    path=b"/iPod_Control/Music/F00/old.m4b"
    track[24:24+len(path)]=path
    struct.pack_into("<I",track,280,12345)
    track[285]=1
    struct.pack_into("<Q",track,328,42)
    ph=struct.pack("<4sIIHHHHI",b"hphs",24,1,0xffff,0xffff,0xffff,0,484)
    playlist=bytearray(48)
    struct.pack_into("<4sIIIQI",playlist,0,b"lphs",48,1,0,43,4)
    return bytes(head)+th+track+ph+playlist

class DatabaseTests(unittest.TestCase):
    def test_read(self):
        result=parse(fixture())
        self.assertEqual(result["tracks"][0]["bookmark_ms"],12345)
        self.assertEqual(result["playlists"][0]["tracks"],[0])
    def test_append_and_migrate(self):
        original=fixture()
        candidate=append_books(original,[dict(path="/iPod_Control/Music/F00/new.m4b",duration_ms=180000,dbid=44,playlist_id=45)])
        stats=struct.pack("<10I",1,0,32,67890,2,3,4,5,6,7)
        db,updated,summary=migrate(original,candidate,stats)
        self.assertEqual(summary,dict(retained=1,added=1,removed=0))
        self.assertEqual(parse(db)["tracks"][0]["bookmark_ms"],12345)
        self.assertEqual(updated[8:40],stats[8:])
        self.assertEqual(parse_stats(updated)["records"][1]["bookmark_raw"],0)
        self.assertTrue(parse(db)["tracks"][1]["remember_position"])
    def test_extended_playlist_header(self):
        old=fixture()
        ph=460
        header=bytearray(72)
        header[:20]=old[ph:ph+20]
        struct.pack_into("<I",header,4,72)
        struct.pack_into("<I",header,68,ph+72)
        extended=old[:ph]+header+old[ph+24:]
        self.assertEqual(parse(extended)["playlists"][0]["tracks"],[0])
        with self.assertRaises(DatabaseError):
            append_books(extended,[])
    def test_truncated(self):
        with self.assertRaises(DatabaseError): parse(fixture()[:-1])
    def test_duplicate_id(self):
        with self.assertRaises(ValueError):
            append_books(fixture(),[dict(path="/iPod_Control/Music/F00/new.m4b",duration_ms=1,dbid=42,playlist_id=45)])
    def test_invalid_stats(self):
        with self.assertRaises(ValueError): parse_stats(struct.pack("<II",1,0))

if __name__=="__main__":
    unittest.main()
