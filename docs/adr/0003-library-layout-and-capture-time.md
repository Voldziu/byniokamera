# Library layout, creation-date-first capture time, and reorganising existing files

Files are stored as `YYYY/YYYY-MM-DD/YYYY-MM-DD_HH-MM-SS[_N].ext` (lowercase extension) using
their Capture time. Same-second files get `_2`, `_3`... in capture-time order, with ties broken
by the original path. The Capture time comes primarily from the file's **creation date
(birthtime)** on the card, because Charmera firmwares write missing or malformed EXIF and the
embedded video date is always 2010-06-29. A birthtime counts only when it is after 1990 and
not later than the modification date, with 2 s of slack for FAT's 2-second mtime resolution.
Otherwise photos fall back to EXIF `DateTimeOriginal`, then `DateTime` (accepting the
Charmera's malformed `YYYY:MM:DD:HH:MM:SS`), then mtime. Videos fall back to mtime minus the
duration from the AVI `avih` header (on the Charmera, mtime is when recording stopped), then
mtime. Dates before 2020 or in the future are flagged as suspicious but never corrected.
Files already in the Library (copied by hand earlier) are brought into the same layout by
Reorganize, after a preview and confirmation. Every move is written to a CSV journal so it can
be undone, and Duplicates go to `_duplikaty/` instead of being deleted.

## Considered Options

- **EXIF first**: unreliable on this camera (missing, malformed, or a corrupt MakerNote).
- **Keeping camera file names**: they collide after renumbering, which is the original problem.
- **ffprobe for video duration**: an extra binary on the target Mac for one number that sits
  at a fixed place in the RIFF header.

## Consequences

- Copied files get their creation and modification dates set to the Capture time. On APFS,
  setting an mtime earlier than the birthtime also moves the birthtime back. On FAT it does
  not, so the birthtime is always set explicitly with `setattrlist(ATTR_CMN_CRTIME)` as well.
- Not yet verified on real hardware: the actual Charmera file names and whether it writes FAT
  creation times. Record them on the first real-camera check and revisit these rules if needed.
