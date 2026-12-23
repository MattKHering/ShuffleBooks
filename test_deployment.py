import json
import struct
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch
import deployment
from sync_engine import digest
from test_database import fixture
from database_writer import append_books
from bookmarks import migrate

class DeploymentTests(unittest.TestCase):
    def setUp(self):
        self.tmp=tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        root=Path(self.tmp.name)
        self.device=root/"device"
        self.package=root/"package"
        self.db=self.device/"iPod_Control/iTunes"
        self.db.mkdir(parents=True)
        self.old=fixture()
        self.stats=struct.pack("<10I",1,0,32,67890,2,3,4,5,6,7)
        self.rel="iPod_Control/Music/F00/new.m4b"
        new=append_books(self.old,[dict(path="/"+self.rel,duration_ms=180000,dbid=44,playlist_id=45)])
        self.new,self.newstats,_=migrate(self.old,new,self.stats)
        original=self.package/"original"
        original.mkdir(parents=True)
        candidate=self.package/"candidate/iPod_Control/iTunes"
        candidate.mkdir(parents=True)
        for name,old,new in (("iTunesSD",self.old,self.new),("iTunesStats",self.stats,self.newstats)):
            (self.db/name).write_bytes(old)
            (original/name).write_bytes(old)
            (candidate/name).write_bytes(new)
        self.source=self.package/"candidate"/self.rel
        self.source.parent.mkdir(parents=True)
        self.source.write_bytes(b"synthetic media fixture")
        manifest=dict(status="staged_only",media=[dict(path=self.rel,sha256=digest(self.source))],
            original_sha256={p.name:digest(p) for p in original.iterdir()},
            candidate_sha256={p.name:digest(p) for p in candidate.iterdir()})
        (self.package/"manifest.json").write_text(json.dumps(manifest),encoding="utf-8")

    def deploy(self):
        return deployment.deploy(self.device,self.package,experimental=True)

    def assert_original(self):
        self.assertEqual((self.db/"iTunesSD").read_bytes(),self.old)
        self.assertEqual((self.db/"iTunesStats").read_bytes(),self.stats)
        self.assertFalse((self.device/self.rel).exists())

    def test_success(self):
        self.assertEqual(self.deploy(),1)
        self.assertEqual((self.db/"iTunesSD").read_bytes(),self.new)
        self.assertEqual((self.db/"iTunesStats").read_bytes(),self.newstats)
        self.assertEqual(digest(self.device/self.rel),digest(self.source))

    def test_opt_in(self):
        with self.assertRaises(PermissionError):
            deployment.deploy(self.device,self.package)
        self.assert_original()

    def test_corrupt_media(self):
        self.source.write_bytes(b"changed")
        with self.assertRaises(ValueError): self.deploy()
        self.assert_original()

    def test_stale_database(self):
        (self.db/"iTunesStats").write_bytes(b"changed")
        with self.assertRaises(ValueError): self.deploy()
        self.assertEqual((self.db/"iTunesStats").read_bytes(),b"changed")
        self.assertFalse((self.device/self.rel).exists())

    def test_no_space(self):
        with patch("deployment.shutil.disk_usage",return_value=type("Usage",(),{"free":0})()):
            with self.assertRaises(ValueError): self.deploy()
        self.assert_original()

    def test_second_database_write_failure(self):
        real=deployment.os.replace
        def fail(src,dst):
            if Path(dst).name=="iTunesSD":
                raise OSError("simulated write failure")
            return real(src,dst)
        with patch("deployment.os.replace",side_effect=fail):
            with self.assertRaises(OSError): self.deploy()
        self.assert_original()

if __name__=="__main__":
    unittest.main()
