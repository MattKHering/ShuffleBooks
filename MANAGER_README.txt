ShuffleBooks | Windows x64 | Library manager test build

Extract the ZIP to your PC and open ShuffleBooks.exe. Close earlier builds.
Connect one Shuffle and confirm the drive and capacity using Find iPod.
Keep your original backup. Use Backup > Create full backup before testing.
Never unplug the device during a transfer, deletion, backup or restore.

UPLOAD
Choose Upload > Browse or drag files from Explorer into the list. You can
pick several at once. Supported inputs are unprotected AAC M4B/M4A and MP3.
Drop a book folder into the queue or click Add folder. Each folder creates
one audiobook playlist with its folder name as the spoken title. Nested audio
files are sorted by relative path in natural number order (2 before 10).
Use the arrow to show or hide chapters. Selecting a chapter uploads the
whole book. The X beside each book removes it from the queue only.
Drop individual files for separate books. Audio is copied without conversion.
Keep only one book per folder. Covers and other non-audio files are ignored.
If only part of a book is already present, the upload stops before writing.
A verified backup is created automatically before every new transfer.
Use Ctrl or Shift to select specific rows. Nothing highlighted means the whole
queue. Check the count, size and confirmation list. Remove from queue affects
only this window. Preview sync stages a local copy without writing the device.
Click Upload, choose a PC folder and click Confirm upload. A verified backup is required.
Identical files are skipped. The queue resets when the app closes.
Alpha, Bravo and Charlie are optional test files. They are not preselected.
SPOKEN TITLES AND RESUME TEST
For existing Alpha, Bravo and Charlie, do not remove or re-upload them.
Note the current chapter and marker for each. Open Upload > Add missing
spoken titles. Check the names, confirm and select a backup folder on your
PC. This adds missing playlist WAVs only and verifies both database files
remain unchanged. Existing announcements are left intact. Books without
title or album tags are skipped during this operation.

New uploads have Speak book titles enabled by default. The application uses
an installed Windows speech voice offline and writes only the title tag,
falling back to the album or filename stem. Loose files are separate books.
Uncheck this option if your Windows speech components are unavailable.

Safely eject. Hold VoiceOver to enter playlist selection and listen for book
titles. The Shuffle may still announce built-in prompts like All Songs.
Select each title. Check resume against your notes, switch between books,
power off, wait 15 seconds and repeat. The chapter and marker narration
inside the sample audio is part of playback. It is not a menu announcement.
Report the exact menu wording and positions before and after. Windows
title-file routing was tested with placeholder files. Spoken output and
firmware behavior require a physical device test.

WIPE / MANAGE
Multi-file books start collapsed. Click the arrow to show or hide chapters.
Check the title to select every chapter, or expand it and check individual
chapters. A dash means partial selection. Review deletion lists the affected
books and files. New folder titles are remembered locally on this PC.
Older books use shared album tags or the first chapter as a label.
Opening the tab reads the selected drive automatically. Use Refresh to rescan. Check rows individually or search by
title, artist, filename, type or path. A dash marks a protected file.
Missing song or Missing book means an index entry has no file. Removing it
cleans up only that entry. Unindexed means a media file exists in Music
without a database entry. It can be checked individually. Select all songs
includes missing song entries and skips unindexed files and audiobook tracks.
Select entire library
includes unindexed audio and audiobooks and clears the indexed library, including bookmarks.
Both bulk actions cover hidden results. Review deletion lists all choices.
Check that your books are correctly identified, especially older MP3 files.
Click the red Confirm deletion or Confirm wipe button and choose a PC folder. To skip this backup, check Skip backup
for this deletion before confirming. This option resets every
time. Deleted files and bookmarks may be lost permanently. Both modes update
the library and playback statistics. Uploads still back up automatically.
After completion reload the inventory.
The operation updates iTunesSD and iTunesStats. It does not format the drive.
Unchecked files, settings, system files and unrelated data are preserved.
Windows recycle and volume metadata directories are omitted from the listing.
If the database cannot be read, only accessible files are shown, read-only.
Overall includes staging, backup and verification. Upload counts only media and spoken-title bytes written to the device. The file counter shows verified files. Wait for overall completion before unplugging. Inventory
uses item counts. Spoken title preparation has its own count. Percentages
measure work, not elapsed time. Wait for confirmation before ejecting.

RECOVERY
Reconnect the same Shuffle at the same drive letter. On Recovery select
Restore original backup and choose the automatic pre-operation backup folder
containing verified.json. Choose a separate PC folder for a safety backup
and click Confirm restore. This reverts progress to the snapshot. Extra files without
a matching upload receipt may remain on disk. Do not retry interrupted writes
blindly. Preserve the backup and journal. Safely eject before disconnecting.

This unsigned build was tested on simulated volumes. Each new firmware
behavior, including multi-file chapter resume and an empty library, needs hardware testing.
Try deleting one expendable track and restoring it before clearing a library.
No Apple software, subscription or internet is needed.

Self-test without hardware in PowerShell from this extracted folder
Start-Process .\ShuffleBooks.exe -ArgumentList '--self-test report.txt' -Wait
Get-Content .\report.txt
Keep the three supplied samples beside the executable for this optional test.
