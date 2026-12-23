# ShuffleBooks

Offline audiobook manager for iPod Shuffle fourth generation. No iTunes or Apple software dependencies.

## Current milestone: hardware feasibility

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
