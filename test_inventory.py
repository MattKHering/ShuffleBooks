import tempfile
import unittest
from pathlib import Path
from manager_check import setup
from library_manager import scan,execute,deletion_plan
from full_backup import inventory
from snapshot_restore import restore

class InventoryTests(unittest.TestCase):
    def setUp(self):
        tmp=tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root=Path(tmp.name)
        self.device,self.db=setup(self.root)
        self.missing=self.device/"iPod_Control/Music/F00/0.mp3"
        self.loose=self.missing.with_name("loose.mp3")
        self.missing.rename(self.loose)
        self.snap=scan(self.device,browse=True)
        self.index=next(i for i,r in enumerate(self.snap[3]) if r[0]=="Unindexed")

    def test_missing_and_unindexed(self):
        self.assertEqual(self.snap[3][0][0],"Missing song")
        self.assertEqual(self.snap[3][1][0],"Song")
        before=inventory(self.device)
        result=execute(self.snap,{0},self.root,confirmed=True)
        self.assertTrue(self.loose.exists())
        self.assertEqual(result["removed_files"],0)
        restore(self.device,result["backup"],self.root,confirmed=True)
        self.assertEqual(before,inventory(self.device))

    def test_unindexed_only(self):
        old=inventory(self.device)
        result=execute(self.snap,{self.index},self.root,confirmed=True)
        self.assertFalse(self.loose.exists())
        self.assertEqual((self.db/"iTunesSD").read_bytes(),self.snap[1])
        restore(self.device,result["backup"],self.root,confirmed=True)
        self.assertEqual(old,inventory(self.device))

    def test_missing_reappeared(self):
        self.missing.write_bytes(b"returned")
        with self.assertRaisesRegex(ValueError,"Media changed"):
            execute(self.snap,{0},self.root,confirmed=True)
        self.assertTrue(self.missing.exists())

    def test_broken_database_readonly(self):
        (self.db/"iTunesStats").write_bytes(b"bad")
        snap=scan(self.device,browse=True)
        self.assertIsNone(snap[1])
        self.assertTrue(any(r[3].endswith("loose.mp3") for r in snap[3]))
        self.assertTrue(all(r[0]=="Read only" for r in snap[3]))
        with self.assertRaises(ValueError): deletion_plan(snap,{0})
