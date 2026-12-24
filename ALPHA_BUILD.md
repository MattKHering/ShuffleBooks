Base MattKHering/ShuffleBooks 0087d1f. See ALPHA_TEST.txt for this build.
The general app and its existing CI workflow are separate from this restricted
test build. Use Python 3.12 with Tk and PyInstaller 6.11.1, run build_alpha.ps1
and place the original Actions artifact 17728597052 Alpha.m4b alongside the
executable. The digest is pinned in sync_engine.py. The sample was probed as
AAC with three 60-second chapters and a container duration of 180.023220 s.

Format references reviewed
https://github.com/nims11/IPod-Shuffle-4g/tree/a97a99a
https://github.com/ikelos/shuffle-db-ng/tree/c0e1811
https://github.com/fadingred/libgpod/blob/4a8a33e/src/itdb_itunesdb.c

A 20-byte hphs prefix and a 68-byte prefix have distinct field widths.
The latter uses 32-bit fields. shuffle-db-ng writes an absent audiobook
sentinel at +20 and master index zero at +16. Using +20 as the first
audiobook index when books exist is an inference awaiting hardware testing.
An all-track master gains the new index at its end. Its music count and the
database music count stay unchanged. Existing track records and statistics
are retained. Podcast and ambiguous layouts are refused. The self-test uses
synthetic database records and dummy prior media. It cannot test firmware.
