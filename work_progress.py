"""Operation-wide progress. A nested backup never completes its parent."""
import hashlib
import shutil
import time

BLOCK=256*1024

class Work:
    def __init__(self,notify=None,total=0):
        self.notify=notify
        self.total=total
        self.done=0
        self.last=0
        self.label=""
        self.percent=0
        self.phase("Measuring work")

    def phase(self,label):
        self.label=label
        self.advance(0,True)

    def advance(self,n,force=False):
        self.done+=n
        if not self.notify:return
        now=time.monotonic()
        if not force and now-self.last<0.06:return
        self.last=now
        self.percent=max(self.percent,min(99,100*self.done/max(1,self.total)))
        self.notify(self.label,self.percent)

    def finish(self,label):
        if self.notify:self.notify(label,100)

    def items(self,label,done,total):
        if self.notify:
            self.notify(f"{label} ({done}/{total})",self.percent)
            detail=getattr(self.notify,"items",None)
            if detail:detail(done,total)

def digest(path,work=None):
    with path.open("rb") as src:
        if work is None:return hashlib.file_digest(src,"sha256").hexdigest()
        h=hashlib.sha256()
        while block:=src.read(BLOCK):
            h.update(block)
            work.advance(len(block))
        return h.hexdigest()

class Transfer:
    """Only bytes written to device media files count toward this meter."""
    def __init__(self,work,total,count):
        self.work=work
        self.notify=getattr(work.notify,"transfer",None)
        self.total=total
        self.count=count
        self.written=0
        self.verified=0
        self.last=0
        self.report("Starting",True)

    def advance(self,n):
        self.work.advance(n)
        self.written+=n
        self.report("Copying")

    def report(self,phase,force=False):
        if not self.notify:return
        now=time.monotonic()
        if not force and now-self.last<0.06:return
        self.last=now
        self.notify(phase,self.written,self.total,self.verified,self.count)

def stream(src,dst,work):
    while block:=src.read(BLOCK):
        if dst.write(block)!=len(block):raise IOError("Incomplete file write")
        if work:work.advance(len(block))

def copy_file(src,dst,work):
    with open(src,"rb") as inp,open(dst,"xb") as out:
        stream(inp,out,work)
    shutil.copystat(src,dst)
    return dst
