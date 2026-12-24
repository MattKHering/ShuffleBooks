"""A folder is one ordered book. The queue never modifies source files."""
from dataclasses import dataclass
from pathlib import Path
import re
from local_audio import EXTENSIONS

@dataclass(frozen=True)
class FolderBook:
    root: Path
    chapters: tuple

    @property
    def name(self):
        return self.root.name

def natural(name):
    return tuple((0,int(part)) if part.isdigit() else (1,part.casefold())
                 for part in re.split(r"(\d+)",name))

def queue_item(path):
    path=Path(path).resolve(strict=True)
    if path.is_file() and path.suffix.lower() in EXTENSIONS:
        return path
    if not path.is_dir() or not path.name:
        raise ValueError(f"Choose a book folder or M4B, M4A or MP3 file: {path.name}")
    files=[]
    pending=[path]
    while pending:
        for child in pending.pop().iterdir():
            if child.is_symlink() or child.is_junction() or child.name.startswith("."):
                continue
            if child.is_dir():
                pending.append(child)
            elif child.is_file() and child.suffix.lower() in EXTENSIONS:
                files.append(child)
    if not files:
        raise ValueError(f"No M4B, M4A or MP3 chapters found in {path.name}.")
    files.sort(key=lambda f:tuple(natural(p) for p in f.relative_to(path).parts))
    return FolderBook(path,tuple(files))

def chapters(item):
    return item.chapters if isinstance(item,FolderBook) else (Path(item),)

def queue_size(item):
    return sum(f.stat().st_size for f in chapters(item))
