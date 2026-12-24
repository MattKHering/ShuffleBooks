import tempfile
from pathlib import Path
from unittest import TestCase
from unittest.mock import patch
from book_queue import queue_item
from manager_check import setup
from database import parse
from sync_engine import stage
from deployment import deploy
from full_backup import inventory,backup
from snapshot_restore import restore,record_additions
from test_titles import placeholder

class FolderTests(TestCase):
    def setUp(self):
        tmp=tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root=Path(tmp.name)
        self.device,self.db=setup(self.root)
        self.folder=self.root/"A Book"
        self.folder.mkdir()
        for n in (10,2,1):
            (self.folder/f"Chapter {n}.MP3").write_bytes(bytes([n])*128)
        (self.folder/"cover.jpg").write_bytes(b"cover")
        self.item=queue_item(self.folder)

    def test_natural_order_and_discs(self):
        self.assertEqual([p.stem for p in self.item.chapters],["Chapter 1","Chapter 2","Chapter 10"])
        for n in (10,2):
            disc=self.folder/f"Disc {n}"
            disc.mkdir()
            (disc/"Part 1.m4a").touch()
        self.assertEqual([p.parent.name for p in queue_item(self.folder).chapters[-2:]],["Disc 2","Disc 10"])

    def test_empty(self):
        folder=self.root/"Empty"
        folder.mkdir()
        with self.assertRaises(ValueError):queue_item(folder)

    @patch("sync_engine.duration_ms",return_value=10000)
    def test_whole_book(self,_):
        before=inventory(self.device)
        package=self.root/"stage"
        with patch("sync_engine.generate",side_effect=placeholder) as voice:
            result=stage(self.device,[self.item],package,local=True,announce=True)
        self.assertEqual(voice.call_count,1)
        self.assertEqual(voice.call_args.args[0],"A Book")
        self.assertEqual(len(result["books"]),1)
        self.assertEqual(len(result["tracks"]),3)
        saved=backup(self.device,self.root)
        record_additions(saved,result)
        deploy(self.device,package,experimental=True)
        data=parse((self.db/"iTunesSD").read_bytes())
        self.assertEqual([p["tracks"] for p in data["playlists"]],[[1,0,2,3,4],[2,3,4]])
        self.assertEqual([t["track_number"] for t in data["tracks"][2:]],[1,2,3])
        self.assertEqual(len({t["album_id"] for t in data["tracks"][2:]}),1)
        self.assertEqual(stage(self.device,[self.item],self.root/"dup",local=True)["status"],"nothing_to_sync")
        restore(self.device,saved,self.root,confirmed=True)
        self.assertEqual(before,inventory(self.device))

    @patch("sync_engine.duration_ms",return_value=10000)
    def test_partial_duplicate(self,_):
        (self.folder/"Chapter 2.MP3").write_bytes((self.folder/"Chapter 1.MP3").read_bytes())
        with self.assertRaisesRegex(ValueError,"partial book"):
            stage(self.device,[self.item],self.root/"stage",local=True)

    @patch("sync_engine.duration_ms",return_value=10000)
    @patch("sync_engine.book_title",return_value="Loose")
    def test_mixed(self,*_):
        loose=self.root/"Loose.mp3"
        loose.write_bytes(b"separate")
        result=stage(self.device,[self.item,loose],self.root/"stage",local=True)
        self.assertEqual([b["title"] for b in result["books"]],["A Book","Loose"])
        self.assertEqual([t["chapter"] for t in result["tracks"]],[1,2,3,1])
