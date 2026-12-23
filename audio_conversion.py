"""Convert ordered local audio chapters to a chaptered AAC audiobook."""
import subprocess
import tempfile
import json
from pathlib import Path

def run(*args):
    subprocess.run(args,check=True,stdin=subprocess.DEVNULL)

def convert(sources,output,title,bitrate=64):
    sources=[Path(p).resolve(strict=True) for p in sources]
    output=Path(output).resolve()
    if not sources or output.suffix.lower()!=".m4b" or output.exists():
        raise ValueError("Choose source chapters and a new M4B output.")
    if bitrate not in (48,64,96,128):
        raise ValueError("Unsupported bitrate")
    def escape(s):
        return str(s).replace("\\","\\\\").replace("=","\\=").replace(";","\\;").replace("#","\\#").replace("\n"," ").replace("\r"," ")
    with tempfile.TemporaryDirectory(dir=output.parent) as tmp:
        root=Path(tmp)
        metadata=[";FFMETADATA1","title="+escape(title),"genre=Audiobook"]
        listing=[]
        start=0
        for i,source in enumerate(sources):
            clip=root/f"{i:06}.m4a"
            run("ffmpeg","-v","error","-i",str(source),"-map","0:a:0","-vn","-ac","1","-ar","44100","-c:a","aac","-b:a",f"{bitrate}k",str(clip))
            duration=float(subprocess.check_output(["ffprobe","-v","error","-show_entries","format=duration","-of","default=nw=1:nk=1",str(clip)],text=True))
            end=start+round(duration*1000)
            if end<=start: raise ValueError("Empty chapter")
            metadata.extend(["[CHAPTER]","TIMEBASE=1/1000",f"START={start}",f"END={end}","title="+escape(source.stem)])
            start=end
            listing.append(f"file '{clip.name}'")
        (root/"list.txt").write_text("\n".join(listing),encoding="utf-8")
        (root/"meta.txt").write_text("\n".join(metadata),encoding="utf-8")
        candidate=root/"book.m4b"
        run("ffmpeg","-v","error","-f","concat","-safe","1","-i",str(root/"list.txt"),"-f","ffmetadata","-i",str(root/"meta.txt"),"-map","0:a:0","-map_metadata","1","-map_chapters","1","-c:a","copy","-movflags","+faststart","-f","mp4",str(candidate))
        info=json.loads(subprocess.check_output(["ffprobe","-v","error","-show_chapters","-of","json",str(candidate)],text=True))
        if len(info.get("chapters",[]))!=len(sources): raise ValueError("Chapter verification failed")
        import os
        os.link(candidate,output)
    return output
