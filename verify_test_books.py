import json
import subprocess
import sys
from pathlib import Path

def inspect(path):
    return json.loads(subprocess.check_output(["ffprobe","-v","error","-show_format","-show_streams","-show_chapters","-of","json",str(path)],text=True))

def verify(root):
    for name in ("Alpha","Bravo","Charlie"):
        path=root/(name+".m4b")
        info=inspect(path)
        if not any(s.get("codec_name")=="aac" for s in info["streams"]):
            raise ValueError(f"{name}: AAC missing")
        chapters=info.get("chapters",[])
        if len(chapters)!=3:
            raise ValueError(f"{name}: expected three chapters")
        for i,ch in enumerate(chapters):
            if abs(float(ch["start_time"])-60*i)>0.1 or abs(float(ch["end_time"])-60*(i+1))>0.1:
                raise ValueError(f"{name}: incorrect chapter boundaries")
        if abs(float(info["format"]["duration"])-180)>1:
            raise ValueError(f"{name}: incorrect duration")
        for i in range(1,4):
            mp3=inspect(root/name/f"{i:02}.mp3")
            if not any(s.get("codec_name")=="mp3" for s in mp3["streams"]) or abs(float(mp3["format"]["duration"])-60)>1:
                raise ValueError(f"{name}: invalid MP3 chapter {i}")
        print(f"{name}: verified chapter metadata and audio formats")

if __name__=="__main__":
    verify(Path(sys.argv[1] if len(sys.argv)>1 else "test-books"))
