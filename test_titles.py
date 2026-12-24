import tempfile
from pathlib import Path
from unittest import TestCase,skipUnless
from unittest.mock import patch
from manager_check import setup
from sync_engine import stage,FOLLOWUP
from deployment import deploy
from title_update import pending,install
from full_backup import inventory
from snapshot_restore import restore
from database import parse

samples=[Path("..")/n for n in ("Alpha.m4b",*FOLLOWUP)]

def placeholder(title,key,root):
    p=Path(root)/"iPod_Control/Speakable/Playlists"/f"{key:016x}.wav"
    p.parent.mkdir(parents=True,exist_ok=True)
    p.write_bytes(title.encode())
    return p

@skipUnless(all(p.exists() for p in samples),"requires samples")
class TitleTests(TestCase):
    def setUp(self):
        t=tempfile.TemporaryDirectory()
        self.addCleanup(t.cleanup)
        self.root=Path(t.name)
        self.device,self.db=setup(self.root)
        self.pkg=self.root/"stage"

    def test_new_upload(self):
        with patch("sync_engine.generate",side_effect=placeholder):
            result=stage(self.device,samples,self.pkg,local=True,announce=True)
        self.assertEqual([r["title"] for r in result["books"]],["Alpha","Bravo","Charlie"])
        deploy(self.device,self.pkg,experimental=True)
        self.assertFalse(pending(self.device)[3])

    def test_backfill_and_undo(self):
        stage(self.device,samples,self.pkg,local=True)
        deploy(self.device,self.pkg,experimental=True)
        stats=self.db/"iTunesStats"
        played=stats.read_bytes()[:-4]+b"test"
        stats.write_bytes(played)
        before=inventory(self.device)
        plan=pending(self.device)
        self.assertEqual(list(plan[3].values()),["Alpha","Bravo","Charlie"])
        with patch("title_update.generate",side_effect=placeholder):
            saved=install(plan,self.root,confirmed=True)
        self.assertEqual(stats.read_bytes(),played)
        self.assertEqual((self.db/"iTunesSD").read_bytes(),plan[1])
        for p in parse(plan[1])["playlists"][1:]:
            self.assertEqual((self.device/"iPod_Control/Speakable/Playlists"/(p["dbid"]+".wav")).read_text(),plan[3][p["dbid"]])
        restore(self.device,saved,self.root,confirmed=True)
        self.assertEqual(inventory(self.device),before)

    def test_stale_plan(self):
        stage(self.device,samples,self.pkg,local=True)
        deploy(self.device,self.pkg,experimental=True)
        plan=pending(self.device)
        (self.db/"iTunesStats").write_bytes(b"changed")
        with self.assertRaisesRegex(ValueError,"changed"):
            install(plan,self.root,confirmed=True)
