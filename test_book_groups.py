import tempfile
from pathlib import Path
from unittest import TestCase
from manager_check import setup
from database_writer import append_books
from bookmarks import migrate
from book_groups import group_books,remember_titles,mark
from library_manager import scan,execute
from database import parse

class GroupTests(TestCase):
    def setUp(self):
        t=tempfile.TemporaryDirectory()
        self.addCleanup(t.cleanup)
        self.root=Path(t.name)
        self.device,db=setup(self.root)
        sd=db/"iTunesSD"
        stats=db/"iTunesStats"
        tracks=[]
        for i in range(6):
            name=f"iPod_Control/Music/F00/book{i}.mp3"
            (self.device/name).write_bytes(bytes([i])*12)
            tracks.append(dict(dbid=100+i,playlist_id=200+i//3,chapter=i%3+1,path="/"+name,duration_ms=1000))
        old=sd.read_bytes()
        out,newstats,_=migrate(old,append_books(old,tracks),stats.read_bytes())
        sd.write_bytes(out)
        stats.write_bytes(newstats)
        self.snap=scan(self.device)

    def test_playlist_order_and_names(self):
        self.snap[3].albums={2:"Album",3:"Album"}
        remember_titles(self.root,[dict(playlist_id=201,title="Second Book")])
        self.assertEqual(list(group_books(self.snap,self.root).values()),[("Album",(2,3,4)),("Second Book",(5,6,7))])

    def test_partial(self):
        self.assertEqual(mark((2,3,4),{3}),"[-]")
        self.assertEqual(mark((2,3,4),{0}),"[ ]")
        self.assertEqual(mark((2,3,4),{2,3,4}),"[X]")

    def test_whole_title_only(self):
        members=next(iter(group_books(self.snap,self.root).values()))[1]
        execute(self.snap,members,self.root,confirmed=True)
        other=scan(self.device)
        self.assertEqual([p["tracks"] for p in parse(other[1])["playlists"]],[[1,0,2,3,4],[2,3,4]])
        self.assertEqual(other[2][8:],self.snap[2][8:72]+self.snap[2][168:])
        self.assertEqual([r[3] for r in other[3][:5]],[self.snap[3][i][3] for i in [0,1,5,6,7]])
