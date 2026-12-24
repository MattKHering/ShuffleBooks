from pathlib import Path
import unittest
import tempfile
from alpha_check import library
from sync_engine import stage,FOLLOWUP
from multi_check import exercise_multi

class MultiTests(unittest.TestCase):
    def test_pair_required(self):
        with self.assertRaisesRegex(ValueError,"Both Bravo"):
            stage(".",["Bravo.m4b"],".",followup=True)

    def test_alpha_required(self):
        with tempfile.TemporaryDirectory() as tmp:
            root=Path(tmp)
            db=root/"shuffle/iPod_Control/iTunes"
            db.mkdir(parents=True)
            (db/"iTunesSD").write_bytes(library())
            (db/"iTunesStats").write_bytes(bytes(72))
            with self.assertRaisesRegex(ValueError,"installed Alpha"):
                stage(root/"shuffle",list(FOLLOWUP),root/"preview",followup=True)
            self.assertFalse((root/"preview").exists())

    @unittest.skipUnless(all((Path("..")/n).exists() for n in ["Alpha.m4b",*FOLLOWUP]),"requires original test books")
    def test_incremental_sync_and_restore(self):
        exercise_multi([Path("..")/n for n in FOLLOWUP])
