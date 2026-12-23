"""Generate three spoken test books with embedded chapters using Windows SAPI and FFmpeg."""
import argparse
import subprocess
import tempfile
from pathlib import Path

def run(*args):
    subprocess.run(args, check=True)

def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--output", type=Path, default=Path("test-books"))
    args = p.parse_args()
    args.output.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory() as temp:
        root = Path(temp)
        for book in ("Alpha", "Bravo", "Charlie"):
            folder = args.output / book
            folder.mkdir(exist_ok=True)
            metadata = [";FFMETADATA1", f"title={book}", "genre=Audiobook"]
            inputs = []
            for chapter in range(1, 4):
                wav = root / f"{book}-{chapter}.wav"
                script = "$v=New-Object -ComObject SAPI.SpVoice; $s=New-Object -ComObject SAPI.SpFileStream; $s.Open($args[0],3,$false); $v.AudioOutputStream=$s; $v.Speak($args[1]) | Out-Null; $s.Close()"
                speech = " ".join(f"Book {book}, chapter {chapter}, marker {n}." for n in range(1, 13))
                run("powershell.exe", "-NoProfile", "-Command", "& {" + script + "}", str(wav), speech)
                clip = root / f"{book}-{chapter}.m4a"
                run("ffmpeg", "-nostdin", "-y", "-i", str(wav), "-af", "apad", "-t", "60", "-ac", "1", "-ar", "44100", "-c:a", "aac", "-b:a", "64k", str(clip))
                run("ffmpeg", "-nostdin", "-y", "-i", str(clip), "-c:a", "libmp3lame", "-b:a", "64k", "-metadata", f"album={book}", "-metadata", f"track={chapter}", str(folder / f"{chapter:02}.mp3"))
                inputs.append("file '" + clip.name + "'")
                metadata.extend(["[CHAPTER]", "TIMEBASE=1/1000", f"START={(chapter-1)*60000}", f"END={chapter*60000}", f"title=Chapter {chapter}"])
            listing = root / "concat.txt"
            listing.write_text("\n".join(inputs), encoding="utf-8")
            meta = root / "chapters.txt"
            meta.write_text("\n".join(metadata), encoding="utf-8")
            run("ffmpeg", "-nostdin", "-y", "-f", "concat", "-safe", "0", "-i", str(listing), "-f", "ffmetadata", "-i", str(meta), "-map_metadata", "1", "-map_chapters", "1", "-c:a", "copy", "-f", "mp4", str(args.output / f"{book}.m4b"))
if __name__ == "__main__":
    main()
