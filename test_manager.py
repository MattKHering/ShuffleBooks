import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch
from manager_check import setup,check
from library_manager import scan,execute,rewrite
from full_backup import inventory
from database import parse
from sync_engine import FOLLOWUP

class ManageTests(unittest.TestCase):
    def setUp(self):
        t=tempfile.TemporaryDirectory()
        self.addCleanup(t.cleanup)
        self.root=Path(t.name)
        self.device,self.db=setup(self.root)
        self.snapshot=scan(self.device)

    def test_confirmation(self):
        with self.assertRaises(ValueError):
            execute(self.snapshot,{0},self.root)

    def test_protected(self):
        for s in ({2},set(),{-1}):
            with self.assertRaises(ValueError):
                execute(self.snapshot,s,self.root,confirmed=True)

    def test_stale(self):
        (self.db/"iTunesStats").write_bytes(b"changed")
        with self.assertRaises(RuntimeError):
            execute(self.snapshot,{0},self.root,confirmed=True)

    def test_reindex(self):
        out,stats,_=rewrite(*self.snapshot[1:3],{0})
        self.assertEqual(parse(out)["playlists"][0]["tracks"],[0])
        self.assertEqual(len(stats),40)

    def test_rollback(self):
        original=Path.unlink
        before=inventory(self.device)
        def fail(p,*args,**kwargs):
            if p.name=="1.mp3": raise OSError("test")
            return original(p,*args,**kwargs)
        with patch.object(Path,"unlink",fail),self.assertRaises(RuntimeError):
            execute(self.snapshot,{0,1},self.root,confirmed=True)
        self.assertEqual(inventory(self.device),before)

    @unittest.skipUnless(all((Path("..")/n).exists() for n in ["Alpha.m4b",*FOLLOWUP]),"requires samples")
    def test_select_wipe_refill_restore(self):
        check([Path("..")/n for n in ["Alpha.m4b",*FOLLOWUP]])
    def test_invalid_container(self):
        from local_audio import duration_ms
        p=self.root/"Fake book.m4b"
        p.write_bytes(b"not an audiobook")
        with self.assertRaises(ValueError): duration_ms(p)

    @unittest.skipUnless(Path("../My Chapter.mp3").exists(),"requires MP3 fixture")
    def test_mp3_upload_duplicate_removal(self):
        from sync_engine import stage
        from deployment import deploy
        p=Path("../My Chapter.mp3")
        result=stage(self.device,[p,p],self.root/"pkg",local=True)
        self.assertEqual(result["skipped"],[p.name])
        deploy(self.device,self.root/"pkg",experimental=True)
        snap=scan(self.device)
        self.assertEqual(parse(snap[1])["tracks"][-1]["file_type"],1)
        self.assertEqual(snap[3][2][0],"Audiobook")
        self.assertEqual(stage(self.device,[p],self.root/"again",local=True)["status"],"nothing_to_sync")
        execute(snap,{2},self.root,confirmed=True)
        self.assertEqual(inventory(self.device).keys(),{r[3] for r in self.snapshot[3]})
