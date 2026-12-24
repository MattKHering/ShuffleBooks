"""Generate local playlist announcements using Windows SAPI.
File layout reference: https://github.com/nims11/IPod-Shuffle-4g/blob/master/ipod-shuffle-4g.py
"""
import os
import subprocess
import tempfile
import wave
from pathlib import Path

def generate(title, playlist_id, staging_root):
    if os.name != "nt":
        raise RuntimeError("Windows speech synthesis required")
    if not isinstance(playlist_id,int) or not 0<playlist_id<2**64:
        raise ValueError("Invalid playlist ID")
    title=" ".join(title.split())[:200]
    if not title:
        raise ValueError("Empty audiobook title")
    target=Path(staging_root)/"iPod_Control"/"Speakable"/"Playlists"/f"{playlist_id:016x}.wav"
    target.parent.mkdir(parents=True,exist_ok=True)
    if target.exists():
        raise FileExistsError(target)
    script="""
$ErrorActionPreference = 'Stop'
Add-Type -AssemblyName System.Speech
$s = New-Object System.Speech.Synthesis.SpeechSynthesizer
try {
    $format=[System.Speech.AudioFormat.SpeechAudioFormatInfo]::new(22050,[System.Speech.AudioFormat.AudioBitsPerSample]::Sixteen,[System.Speech.AudioFormat.AudioChannel]::Mono)
    $s.SetOutputToWaveFile($env:SB_WAV,$format)
    $s.Speak($env:SB_TITLE)
} finally { $s.Dispose() }
"""
    with tempfile.TemporaryDirectory() as tmp:
        wav=Path(tmp)/"speech.wav"

        env=dict(os.environ,SB_WAV=str(wav),SB_TITLE=title)
        subprocess.run(["powershell.exe","-NoProfile","-NonInteractive","-Command",script],env=env,check=True,timeout=60,creationflags=getattr(subprocess,"CREATE_NO_WINDOW",0))
        with wave.open(str(wav),"rb") as audio:
            if (audio.getnchannels()!=1 or audio.getsampwidth()!=2 or
                audio.getframerate()!=22050 or audio.getnframes()==0):
                raise ValueError("Invalid announcement audio")
            with wave.open(str(target),"wb") as out:
                out.setparams(audio.getparams())
                out.writeframes(audio.readframes(audio.getnframes()))
    return target

def book_title(path, fallback=True):
    from tinytag import TinyTag
    tag=TinyTag.get(str(path),duration=False)
    return " ".join((tag.title or tag.album or (path.stem if fallback else "")).split())[:200]
