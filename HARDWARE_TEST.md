# ShuffleBooks hardware acceptance protocol

No iTunes or firmware modification is required by this protocol. Hardware compatibility is unverified.

## Gate 1: read-only preview
- Extract the Windows preview artifact and launch ShuffleBooks.exe.
- Connect the fourth-generation Shuffle using its USB cable.
- Confirm Windows exposes a drive and ShuffleBooks detects it.
- Copy the entire device, including hidden files, to a local backup. Verify the copy before any writes.
- Import Alpha, Bravo and Charlie M4B samples and prepare a local sync preview.
- Confirm manifest.json exists and the device remains unchanged.
- Stop if detection, staging, backup or validation fails.

## Gate 2: experimental deployment
Only proceed with a verified newer build containing experimental controls, a verified full backup, and a successful preview. Do not disconnect during writes. Do not proceed on a device containing irreplaceable media.
- Select the staged package and explicitly confirm DEPLOY.
- Safely eject using Windows.
- Verify VoiceOver announces book titles and audio plays.
- Listen to Alpha to a recognizable marker, switch to Bravo and listen to another marker, then return to Alpha.
- Record whether Alpha resumes at its previous marker. Repeat for Bravo and Charlie.
- Test chapter navigation and automatic chapter progression independently.
- Power off and back on; repeat book selection and record resume behavior.
- Reconnect, inspect playback statistics and compare with observed positions.
- Stage and add another uniquely named book only after the first tests pass. Verify earlier positions survive.

## Failure handling
Stop on unexpected behavior. Preserve the full backup, staged package, journal and error message. Do not repeatedly deploy or restore blindly. Recovery is experimental and refuses unknown database states; manual review may be required.

## Acceptance
Record pass/fail/unknown for detection, title announcements, playback, chapter navigation, automatic progression, independent bookmarks, power cycling and incremental sync. A successful build is not proof of hardware compatibility.
