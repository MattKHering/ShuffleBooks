import json
import struct
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch
from test_database import fixture
from sync_engine import stage

class SyncTests(unittest.TestCase):
    def setUp(self):
        self.tmp=tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.root=Path(self.tmp.name).resolve()
        self.device=self.root/"ipod"
        self.db=self.device/"iPod_Control/iTunes"
        self.db.mkdir(parents=True)
        (self.db/"iTunesSD").write_bytes(fixture())
        (self.db/"iTunesStats").write_bytes(struct.pack("<10I",1,0,32,67890,2,3,4,5,6,7))
        self.old=self.device/"iPod_Control/Music/F00/old.m4b"
        self.old.parent.mkdir(parents=True)
        self.old.write_bytes(b"old audio")
        self.book=self.root/"new.m4b"
        self.book.write_bytes(b"new audio")
        self.output=self.root/"stage"
    def probe(self,*args,**kwargs):
        return json.dumps(dict(streams=[dict(codec_name="aac",codec_type="audio")],chapters=[{}],format=dict(duration="180")))
    def voice(self,title,id,root):
        p=root/"iPod_Control/Speakable/Playlists"/f"{id:016x}.wav"
        p.parent.mkdir(parents=True,exist_ok=True)
        p.write_bytes(b"voice")
        return p
    def test_duplicate_existing(self):
        self.book.write_bytes(self.old.read_bytes())
        self.assertEqual(stage(self.device,[self.book],self.output)["status"],"nothing_to_sync")
        self.assertFalse(self.output.exists())
    def test_duplicate_batch_and_read_only(self):
        duplicate=self.root/"copy.m4b"
        duplicate.write_bytes(self.book.read_bytes())
        with patch("sync_engine.subprocess.check_output",side_effect=self.probe),patch("sync_engine.generate",side_effect=self.voice):
            result=stage(self.device,[self.book,duplicate],self.output)
        self.assertEqual(result["progress"]["added"],1)
        self.assertEqual(result["skipped"],["copy.m4b"])
        self.assertEqual((self.db/"iTunesSD").read_bytes(),fixture())
        self.assertEqual(len(list(self.old.parent.iterdir())),1)
    def test_corrupt_database(self):
        (self.db/"iTunesSD").write_bytes(b"bad")
        with self.assertRaises(ValueError):
            stage(self.device,[self.book],self.output)
        self.assertFalse(self.output.exists())
    def test_source_mutation(self):
        def changed(*a,**kw):
            self.book.write_bytes(b"changed")
            return self.probe()
        with patch("sync_engine.subprocess.check_output",side_effect=changed):
            with self.assertRaises(OSError):
                stage(self.device,[self.book],self.output)
        self.assertFalse((self.output/"manifest.json").exists())
    def test_staging_on_device(self):
        with self.assertRaises(ValueError):
            stage(self.device,[self.book],self.device/"stage")
