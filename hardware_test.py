"""Experimental hardware test utility. Use only after reviewing backups."""
import argparse
import json
from pathlib import Path
from detect import detect
from deployment import deploy
from recovery import recover
from probe import __doc__ as probe_description

def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument("operation",choices=["inspect","deploy","recover"])
    parser.add_argument("--device",type=Path,required=True)
    parser.add_argument("--package",type=Path)
    args=parser.parse_args()
    device=args.device.resolve(strict=True)
    if device not in [p.resolve() for p in detect()]:
        parser.error("Device is not a detected iPod volume")
    if args.operation=="inspect":
        from database import parse
        from playback_stats import parse as parse_stats, associate
        db=device/"iPod_Control/iTunes"
        data=parse((db/"iTunesSD").read_bytes())
        stats=parse_stats((db/"iTunesStats").read_bytes())
        print(json.dumps(associate(data,stats),indent=2))
        return
    if args.package is None:
        parser.error("A local staged package is required")
    print("EXPERIMENTAL: hardware compatibility is not established.")
    print("Back up all iPod files before continuing. Do not disconnect during writes.")
    print("Device:",device)
    print("Package:",args.package.resolve())
    import tkinter as tk
    from confirmation import confirm
    root=tk.Tk()
    root.withdraw()
    try:
        approved=confirm(root,args.operation,f"Device: {device}\nPackage: {args.package.resolve()}\n\nVerify your backup before continuing. Keep the device connected.")
    finally:
        root.destroy()
    if not approved:
        print("Cancelled; no writes performed.")
        return
    if args.operation=="deploy":
        print("Transferred files:",deploy(device,args.package,experimental=True))
    else:
        print(recover(device,args.package,confirmed=True))
if __name__=="__main__":
    main()
