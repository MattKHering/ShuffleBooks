import struct
import unittest
from test_database import fixture
from database import parse, DatabaseError
from database_writer import append_books, u32, put
from bookmarks import migrate
from removal_writer import remove_books

class RemovalTests(unittest.TestCase):
    def setUp(self):
        old=fixture()
        candidate=append_books(old,[
            dict(path="/iPod_Control/Music/F00/bravo.m4b",duration_ms=180000,dbid=44,playlist_id=45),
            dict(path="/iPod_Control/Music/F00/charlie.m4b",duration_ms=180000,dbid=46,playlist_id=47)])
        original_stats=struct.pack("<10I",1,0,32,67890,2,3,4,5,6,7)
        self.db,self.stats,_=migrate(old,candidate,original_stats)
        stats=bytearray(self.stats)
        struct.pack_into("<I",stats,8+2*32+4,98765)
        self.stats=bytes(stats)

    def test_middle_book_and_reindex(self):
        candidate,stats,plan,summary=remove_books(self.db,self.stats,["000000000000002d"])
        parsed=parse(candidate)
        self.assertEqual([int(t["dbid"],16) for t in parsed["tracks"]],[42,46])
        self.assertEqual([p["tracks"] for p in parsed["playlists"]],[[0],[1]])
        self.assertEqual(stats[8:40],self.stats[8:40])
        self.assertEqual(stats[40:72],self.stats[72:104])
        self.assertEqual(summary,dict(retained=2,added=0,removed=1))

    def test_multiple_books(self):
        candidate,stats,plan,summary=remove_books(self.db,self.stats,["000000000000002d","000000000000002f"])
        self.assertEqual(len(parse(candidate)["tracks"]),1)
        self.assertEqual(summary["removed"],2)

    def test_shared_track(self):
        db=bytearray(self.db)
        ph=u32(db,40)
        last=u32(db,ph+20+4*2)
        put(db,last+44,1)
        candidate,stats,plan,summary=remove_books(bytes(db),self.stats,["000000000000002d"])
        self.assertEqual(summary["removed"],0)
        self.assertEqual(len(plan["retain_shared_track_ids"]),1)
        self.assertFalse(plan["unreferenced_media"])

    def test_unknown_playlist(self):
        with self.assertRaises(DatabaseError):
            remove_books(self.db,self.stats,["ffffffffffffffff"])

    def test_empty_selection(self):
        with self.assertRaises(DatabaseError):
            remove_books(self.db,self.stats,[])

if __name__=="__main__":
    unittest.main()
