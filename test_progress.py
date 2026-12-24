from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch
from manager_check import setup
from work_progress import Work,BLOCK
from full_backup import backup,measure
from library_manager import execute,scan
from snapshot_restore import restore
from sync_engine import stage
from deployment import deploy

class ProgressTests(unittest.TestCase):
    def setUp(self):
        tmp=tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root=Path(tmp.name)
        self.device,self.db=setup(self.root)
        self.events=[]
        self.report=lambda label,p:self.events.append((label,p))

    def complete(self):
        values=[p for _,p in self.events]
        self.assertEqual(values[0],0)
        self.assertEqual(values,sorted(values))
        self.assertEqual(values.count(100),1)
        self.assertEqual(values[-1],100)
        self.events.clear()

    def test_chunked_backup(self):
        (self.device/"large").write_bytes(b"x"*(BLOCK*8))
        with patch("work_progress.time.monotonic",side_effect=range(10000)):
            backup(self.device,self.root,self.report)
        self.assertGreater(len([p for _,p in self.events if 25<p<50]),5)
        marks=dict(reversed(self.events))
        self.assertEqual(marks["Verifying backup copy"],50)
        self.assertEqual(marks["Rechecking original files"],75)
        self.complete()

    def test_failed_backup(self):
        with patch("full_backup.shutil.copytree",side_effect=OSError("disconnect")):
            with self.assertRaises(OSError):backup(self.device,self.root,self.report)
        self.assertTrue(all(p<100 for _,p in self.events))

    def test_removal_and_restore(self):
        snap=scan(self.device,self.report)
        self.complete()
        result=execute(snap,{0},self.root,confirmed=True,progress=self.report)
        self.complete()
        restore(self.device,result["backup"],self.root,confirmed=True,progress=self.report)
        self.complete()

    def test_shared_upload_budget(self):
        pkg=self.root/"pkg"
        book=self.root/"test.m4b"
        book.write_bytes(b"book"*BLOCK)
        work=Work(self.report)
        with patch("sync_engine.duration_ms",return_value=1234),patch("sync_engine.book_title",return_value="Test"):
            stage(self.device,[book,book],pkg,local=True,progress=work)
        self.assertEqual(work.done,4096+5*book.stat().st_size)
        remaining=4*measure(self.device)+3*book.stat().st_size
        self.assertEqual(work.total-work.done,remaining)
        backup(self.device,self.root,work)
        self.assertTrue(all(p<100 for _,p in self.events))
        deploy(self.device,pkg,experimental=True,progress=work)
        self.assertEqual(work.total,work.done)
        self.complete()

    def test_failed_upload(self):
        book=self.root/"test.m4b"
        book.write_bytes(b"book")
        pkg=self.root/"pkg"
        with patch("sync_engine.duration_ms",return_value=1234),patch("sync_engine.book_title",return_value="Test"):
            stage(self.device,[book],pkg,local=True,progress=self.report)
        self.complete()
        with patch("deployment.os.replace",side_effect=OSError("write failed")):
            with self.assertRaises(OSError):deploy(self.device,pkg,experimental=True,progress=self.report)
        self.assertTrue(all(p<100 for _,p in self.events))
