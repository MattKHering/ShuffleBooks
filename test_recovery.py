import json
import unittest
from test_deployment import DeploymentTests
from recovery import recover

class RecoveryTests(unittest.TestCase):
    def setUp(self):
        self.fixture=DeploymentTests("test_success")
        self.fixture.setUp()
        self.addCleanup(self.fixture.doCleanups)
        f=self.fixture
        self.device=f.device
        self.package=f.package
        self.db=f.db
        self.journal=self.package/"deployment-journal.json"
        self.journal.write_text(json.dumps(dict(state="pending",device=str(self.device),new_files=[f.rel])),encoding="utf-8")
        target=self.device/f.rel
        target.parent.mkdir(parents=True)
        target.write_bytes(f.source.read_bytes())
        (self.db/"iTunesStats").write_bytes(f.newstats)

    def run_recovery(self):
        return recover(self.device,self.package,confirmed=True)

    def test_partial_database_update(self):
        result=self.run_recovery()
        self.assertEqual(result,dict(restored_databases=1,removed_files=1))
        self.fixture.assert_original()

    def test_unknown_database(self):
        (self.db/"iTunesSD").write_bytes(b"unknown")
        with self.assertRaises(ValueError): self.run_recovery()
        self.assertEqual((self.db/"iTunesSD").read_bytes(),b"unknown")
        self.assertTrue((self.device/self.fixture.rel).exists())

    def test_partial_media(self):
        (self.device/self.fixture.rel).write_bytes(b"partial")
        with self.assertRaises(ValueError): self.run_recovery()
        self.assertEqual((self.db/"iTunesStats").read_bytes(),self.fixture.newstats)

    def test_corrupt_backup(self):
        (self.package/"original/iTunesStats").write_bytes(b"corrupt")
        with self.assertRaises(ValueError): self.run_recovery()
        self.assertEqual((self.db/"iTunesStats").read_bytes(),self.fixture.newstats)
    def test_journal_path_mismatch(self):
        state=json.loads(self.journal.read_text(encoding="utf-8"))
        state["new_files"]=["../outside"]
        self.journal.write_text(json.dumps(state),encoding="utf-8")
        with self.assertRaises(ValueError): self.run_recovery()
        self.assertEqual((self.db/"iTunesStats").read_bytes(),self.fixture.newstats)
    def test_confirmation_required(self):
        with self.assertRaises(PermissionError): recover(self.device,self.package)

    def test_already_resolved(self):
        self.journal.with_suffix(".result").write_text("committed",encoding="utf-8")
        with self.assertRaises(ValueError): self.run_recovery()

if __name__=="__main__":
    unittest.main()
