import json
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch
import shutil
from full_backup import backup, inventory

class FullBackupTests(unittest.TestCase):
    def setUp(self):
        self.tmp=tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        root=Path(self.tmp.name)
        self.device=root/"ipod"
        self.destination=root/"backups"
        self.destination.mkdir()
        db=self.device/"iPod_Control/iTunes"
        db.mkdir(parents=True)
        (db/"iTunesSD").write_bytes(b"database")
        (self.device/"music.m4a").write_bytes(b"audio")
        (self.device/".hidden").write_bytes(b"hidden")

    def test_verified_copy(self):
        before=inventory(self.device)
        saved=backup(self.device,self.destination)
        self.assertEqual(inventory(saved/"device"),before)
        self.assertEqual(inventory(self.device),before)
        self.assertEqual(json.loads((saved/"verified.json").read_text())["files"],before)

    def test_destination_on_device(self):
        with self.assertRaises(ValueError):
            backup(self.device,self.device)
        self.assertEqual(len(list(self.destination.iterdir())),0)

    def test_insufficient_space(self):
        with patch("full_backup.shutil.disk_usage",return_value=shutil._ntuple_diskusage(100,100,0)):
            with self.assertRaisesRegex(ValueError,"Insufficient"):
                backup(self.device,self.destination)
        self.assertFalse(list(self.destination.iterdir()))

    def test_corrupt_copy(self):
        original=shutil.copytree
        def corrupt(src,dst,*args,**kwargs):
            result=original(src,dst,*args,**kwargs)
            if Path(src).resolve()==self.device.resolve():
                (Path(dst)/"music.m4a").write_bytes(b"corrupt")
            return result
        with patch("full_backup.shutil.copytree",side_effect=corrupt):
            with self.assertRaisesRegex(ValueError,"verification failed"):
                backup(self.device,self.destination)
        self.assertFalse(list(self.destination.rglob("verified.json")))

    def test_interrupted_copy(self):
        with patch("full_backup.shutil.copytree",side_effect=OSError("Disconnected")):
            with self.assertRaises(OSError):
                backup(self.device,self.destination)
        self.assertFalse(list(self.destination.rglob("verified.json")))

    def test_source_changed(self):
        original=shutil.copytree
        def changed(src,dst,*args,**kwargs):
            result=original(src,dst,*args,**kwargs)
            if Path(src).resolve()==self.device.resolve():
                (self.device/"music.m4a").write_bytes(b"changed")
            return result
        with patch("full_backup.shutil.copytree",side_effect=changed):
            with self.assertRaisesRegex(ValueError,"verification failed"):
                backup(self.device,self.destination)
        self.assertFalse(list(self.destination.rglob("verified.json")))

if __name__=="__main__":
    unittest.main()
