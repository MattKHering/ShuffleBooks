import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch
from test_removal import RemovalTests
from removal_transaction import remove
import os

class RemovalTransactionTests(unittest.TestCase):
    def setUp(self):
        fixture=RemovalTests()
        fixture.setUp()
        self.tmp=tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        root=Path(self.tmp.name).resolve()
        self.device=root/"ipod"
        self.backups=root/"backups"
        self.backups.mkdir()
        self.db=self.device/"iPod_Control/iTunes"
        self.db.mkdir(parents=True)
        self.original=fixture.db
        self.stats=fixture.stats
        (self.db/"iTunesSD").write_bytes(self.original)
        (self.db/"iTunesStats").write_bytes(self.stats)
        self.media=self.device/"iPod_Control/Music/F00"
        self.media.mkdir(parents=True)
        for name in ("old","bravo","charlie"):
            (self.media/(name+".m4b")).write_bytes(name.encode())

    def run_removal(self):
        return remove(self.device,["000000000000002d"],self.backups,confirmed=True)

    def assert_restored(self):
        self.assertEqual((self.db/"iTunesSD").read_bytes(),self.original)
        self.assertEqual((self.db/"iTunesStats").read_bytes(),self.stats)
        self.assertEqual((self.media/"bravo.m4b").read_bytes(),b"bravo")

    def test_success(self):
        result=self.run_removal()
        self.assertEqual(result["removed_files"],1)
        self.assertFalse((self.media/"bravo.m4b").exists())
        self.assertTrue((self.media/"charlie.m4b").exists())

    def test_confirmation(self):
        with self.assertRaises(ValueError):
            remove(self.device,["000000000000002d"],self.backups)
        self.assert_restored()

    def test_backup_failure(self):
        with patch("removal_transaction.backup",side_effect=ValueError("Corrupted backup")):
            with self.assertRaises(ValueError): self.run_removal()
        self.assert_restored()

    def test_database_failure(self):
        original=os.replace
        def fail(src,dst):
            if Path(dst).resolve()==(self.db/"iTunesSD").resolve():
                raise OSError("Simulated write failure")
            return original(src,dst)
        with patch("removal_transaction.os.replace",side_effect=fail):
            with self.assertRaises(RuntimeError): self.run_removal()
        self.assert_restored()

    def test_delete_failure(self):
        original=Path.unlink
        def fail(path,*args,**kwargs):
            if path.resolve()==(self.media/"bravo.m4b").resolve():
                raise OSError("Simulated deletion failure")
            return original(path,*args,**kwargs)
        with patch("pathlib.Path.unlink",new=fail):
            with self.assertRaises(RuntimeError): self.run_removal()
        self.assert_restored()

if __name__=="__main__":
    unittest.main()
