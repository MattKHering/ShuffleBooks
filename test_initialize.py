import struct
import unittest
from test_database import fixture
from initialize import empty_library
from database import parse, DatabaseError
from playback_stats import parse as parse_stats

def original():
    old=bytearray(fixture())
    ph=460
    header=bytearray(72)
    header[:20]=old[ph:ph+20]
    struct.pack_into("<I",header,4,72)
    struct.pack_into("<I",header,68,ph+72)
    master=bytearray(old[ph+24:])
    struct.pack_into("<I",master,12,1)
    struct.pack_into("<I",master,24,1)
    return bytes(old[:ph]+header+master)

class InitializeTests(unittest.TestCase):
    def test_empty_extended(self):
        db=original()
        stats=struct.pack("<10I",1,0,32,67890,2,3,4,5,6,7)
        new,newstats=empty_library(db,stats)
        self.assertEqual(len(parse(db)["tracks"]),1)
        self.assertEqual(parse(new)["tracks"],[])
        self.assertEqual(parse(new)["playlists"][0]["type"],1)
        self.assertEqual(parse(new)["playlists"][0]["tracks"],[])
        self.assertEqual(parse_stats(newstats)["records"],[])
        self.assertEqual(new[84+20:84+68],db[460+20:460+68])
    def test_reject_wrong_playlist(self):
        with self.assertRaises(DatabaseError):
            empty_library(fixture(),struct.pack("<10I",1,0,32,0,0,0,0,0,0,0))
