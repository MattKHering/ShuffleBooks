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
    $s.SetOutputToWaveFile($env:SB_WAV)
    $s.Speak($env:SB_TITLE)
} finally { $s.Dispose() }
"""
    with tempfile.TemporaryDirectory() as tmp:
        wav=Path(tmp)/"speech.wav"
        converted=Path(tmp)/"voice.wav"
        env=dict(os.environ,SB_WAV=str(wav),SB_TITLE=title)
        subprocess.run(["powershell.exe","-NoProfile","-NonInteractive","-Command",script],env=env,check=True,timeout=60)
        subprocess.run(["ffmpeg","-nostdin","-v","error","-y","-i",str(wav),"-ac","1","-ar","22050","-c:a","pcm_s16le",str(converted)],check=True,timeout=60)
        with wave.open(str(converted),"rb") as audio:
            if audio.getnchannels()!=1 or audio.getsampwidth()!=2 or audio.getnframes()==0:
                raise ValueError("Invalid announcement audio")
        with target.open("xb") as out:
            out.write(converted.read_bytes())
    return target
