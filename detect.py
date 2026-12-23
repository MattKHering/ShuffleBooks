"""Discover candidate iPod volumes without writing to them."""
import ctypes
import os
import string
from pathlib import Path

def detect():
    if os.name != "nt":
        raise RuntimeError("Windows is required for automatic discovery.")
    mask = ctypes.windll.kernel32.GetLogicalDrives()
    candidates = []
    for index, letter in enumerate(string.ascii_uppercase):
        if mask & (1 << index):
            root = Path(letter + ":/")
            if ctypes.windll.kernel32.GetDriveTypeW(str(root)) not in (2, 3):
                continue
            try:
                if (root / "iPod_Control" / "iTunes" / "iTunesSD").is_file():
                    candidates.append(root)
            except OSError:
                continue
    return candidates

if __name__ == "__main__":
    devices = detect()
    if not devices:
        print("No accessible iPod database found.")
    for device in devices:
        print("Candidate iPod:", device)
