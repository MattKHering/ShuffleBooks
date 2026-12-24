from pathlib import Path
from unittest import TestCase
from unittest.mock import patch
import tempfile
from manager_check import setup
from library_manager import scan,execute
from database import parse
from full_backup import inventory

class SkipBackupTests(TestCase):
    def setUp(self):
        tmp=tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root=Path(tmp.name)
        self.device,self.db=setup(self.root)
        self.snap=scan(self.device)

    def delete(self,indices):
        with patch("removal_transaction.backup",side_effect=AssertionError("Unexpected backup")):
            return execute(self.snap,indices,None,confirmed=True,skip_backup=True)

    def test_reindexed_without_backup(self):
        result=self.delete({0})
        self.assertIsNone(result["backup"])
        _,sd,stats,_=scan(self.device)
        db=parse(sd)
        self.assertEqual(db["playlists"][0]["tracks"],[0])
        self.assertTrue(db["tracks"][0]["path"].endswith("1.mp3"))
        self.assertEqual(stats[8:],self.snap[2][40:])
        self.assertFalse(list(self.root.rglob("verified.json")))

    def test_wipe_without_backup(self):
        self.delete({0,1})
        _,sd,stats,_=scan(self.device)
        self.assertFalse(parse(sd)["tracks"])
        self.assertEqual(len(stats),8)
        self.assertTrue((self.device/"notes.txt").exists())

    def test_confirmation_required(self):
        with self.assertRaises(ValueError):
            execute(self.snap,{0},None,skip_backup=True)

    def test_first_unlink_failure(self):
        before=inventory(self.device)
        with patch.object(Path,"unlink",side_effect=OSError("locked")),self.assertRaisesRegex(RuntimeError,"Original library retained"):
            self.delete({0})
        self.assertEqual(inventory(self.device),before)

    def test_partial_unlink_failure(self):
        unlink=Path.unlink
        def fail_second(p,*args,**kwargs):
            if p.name=="1.mp3":raise OSError("locked")
            return unlink(p,*args,**kwargs)
        with patch.object(Path,"unlink",fail_second),self.assertRaisesRegex(RuntimeError,"1 of 2"):
            self.delete({0,1})
        updated=scan(self.device)
        self.assertEqual(len(parse(updated[1])["tracks"]),0)
        self.assertEqual(sum(r[0]=="Unindexed" for r in updated[3]),1)
