"""Read-only device probe. No Apple software required."""
import argparse
import hashlib
import json
import shutil
from pathlib import Path
from datetime import datetime

def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("drive", type=Path)
    parser.add_argument("--output", type=Path, default=Path.home() / "ShuffleBooks-backups")
    args = parser.parse_args()
    root = args.drive.resolve(strict=True)
    source = root / "iPod_Control" / "iTunes"
    if not source.is_dir() or not (source / "iTunesSD").is_file():
        parser.error("Expected Shuffle database not found. No files changed.")
    output = args.output.resolve()
    if output == root or root in output.parents:
        parser.error("Backup destination must be outside the device.")
    destination = output / datetime.now().strftime("%Y%m%d-%H%M%S-%f")
    destination.mkdir(parents=True, exist_ok=False)
    shutil.copytree(source, destination / "iTunes")
    manifest = []
    for path in sorted((destination / "iTunes").rglob("*")):
        if path.is_file():
            data = path.read_bytes()
            manifest.append({"path": str(path.relative_to(destination)), "size": len(data),
                             "sha256": hashlib.sha256(data).hexdigest()})
    usage = shutil.disk_usage(root)
    report = {"database_files": manifest, "capacity_bytes": usage.total,
              "free_bytes": usage.free,
              "note": "Database presence does not establish hardware generation."}
    (destination / "manifest.json").write_text(json.dumps(report, indent=2), encoding="utf-8")
    print("Backup created:", destination)
    print(json.dumps(report, indent=2))
    print("No device files modified.")

if __name__ == "__main__":
    main()
