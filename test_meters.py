import io
from unittest import TestCase
from unittest.mock import patch
from work_progress import Work,Transfer,stream,BLOCK
from pathlib import Path

class MeterTests(TestCase):
    def test_51_file_transfer(self):
        def notify(label,percent): pass
        details=[]
        notify.transfer=lambda *e:details.append(e)
        work=Work(notify,100000)
        work.advance(84000,True)
        meter=Transfer(work,5100,51)
        for n in range(15):
            stream(io.BytesIO(bytes(100)),io.BytesIO(),meter)
            meter.verified+=1
            meter.report("Verified",True)
        _,written,total,verified,count=details[-1]
        self.assertEqual((written,total,verified,count),(1500,5100,15,51))
        self.assertEqual(int(100*written/total),29)
        self.assertGreaterEqual(work.percent,84)

    def test_uneven_file_sizes(self):
        def notify(*args):pass
        values=[]
        notify.transfer=lambda *args:values.append(args)
        with patch("work_progress.time.monotonic",side_effect=range(100)):
            meter=Transfer(Work(notify,10*BLOCK),4*BLOCK,2)
            stream(io.BytesIO(bytes(3*BLOCK)),io.BytesIO(),meter)
            self.assertEqual([v[1] for v in values],[0,BLOCK,2*BLOCK,3*BLOCK])
            self.assertEqual(values[-1][3],0)

    def test_no_typed_confirmation(self):
        for script in ("library_tab.py","app.py","hardware_test.py"):
            source=Path(__file__).with_name(script).read_text(encoding="utf8")
            self.assertNotIn("askstring(",source)
            self.assertNotIn("input(",source)
