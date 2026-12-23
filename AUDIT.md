# Preview audit

Reviewed synchronization, removal transaction, recovery and desktop controls.
Source fingerprints are now checked against staged copies; metadata probes have
a timeout; local diagnostics record exception classes only. Added synthetic
volume tests for duplicates, corruption, source mutation and unsafe staging,
and recovery tests for corrupt backups and journal tampering.

Remaining risks: device identity is based on drive path and database snapshots,
not a hardware serial; multi-file writes are not atomic; unplugging during a
write can defeat rollback; interrupted removal has no automated recovery;
partial deployment media requires manual review. Physical firmware behavior,
VoiceOver and bookmark semantics remain unverified. This is not a security
certification.

## FFmpeg redistribution
The Chocolatey package is a distribution mechanism, not a license grant.
FFmpeg may be LGPL or GPL depending on build flags and linked components.
Inspect the exact packaged binaries with -version and -L; retain their license
notices, identify exact corresponding source and build configuration, and
satisfy applicable source distribution obligations before public release.
Do not assume a generic FFmpeg source link satisfies those obligations.
The existing experimental artifact is not a cleared public distribution.
Permanent binary release is gated on completing this review.

References: https://ffmpeg.org/legal.html and https://ffmpeg.org/download.html
