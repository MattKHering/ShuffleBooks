# ShuffleBooks

Offline audiobook manager for iPod Shuffle fourth generation. No iTunes or Apple software dependencies.

## Windows library manager

See [the library manager guide](MANAGER_README.txt) for upload, selective deletion, backups and recovery. Run `build_manager.ps1` with Windows Python 3.12 and Tk to build the current manager. Its output is in `../Upload`. The existing Windows preview workflow builds the earlier preview.

For the full test suite, install TinyTag 2.1.2 and place the optional Alpha.m4b, Bravo.m4b, Charlie.m4b and My Chapter.mp3 test fixtures in the parent of the checkout. Run `python -m unittest discover -v`. Media-dependent tests skip when fixtures are absent.

## Hardware feasibility

Independent per-book resume and embedded chapter navigation are unverified hardware requirements. Do not replace the database until backed up and validated.

## Read-only device probe

Connect the Shuffle to Windows via USB. With Python 3 installed, run `py probe.py E:/` (replace E: with the actual drive). The probe reads the device and creates a local backup of its iTunes database directory. It does not sync or modify the iPod. Keep backups private.

## Acceptance criteria

- Three books with at least three chapters each.
- Switch between books and resume exact chapter and timestamp.
- Power cycle and repeat.
- Add another book without resetting existing progress.
- No iTunes, Apple account or internet during normal operation.

## Research references

- https://github.com/nims11/IPod-Shuffle-4g
- https://github.com/ikelos/shuffle-db-ng

Review upstream licenses before incorporating code. Initial probe uses only Python standard library.
