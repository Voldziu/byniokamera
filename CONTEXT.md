# BynioKamera

Copying photos and videos from a Kodak Charmera keychain camera into a dated folder on a
Mac, so that nothing is ever imported twice and nothing is lost when the card is emptied.

## Language

### Devices and places

**Camera**:
A mounted volume containing a `DCIM` directory; for the Charmera usually `/Volumes/Untitled`.
_Avoid_: device, disk, drive

**Card**:
The storage of a **Camera**; the source of an **Import**.
_Avoid_: SD card, memory, volume

**Library**:
The destination folder chosen by the user (default `~/Pictures/BynioKamera`), laid out by
**Capture time**.
_Avoid_: archive, collection, photos folder

**Index**:
The record of every content hash ever seen in the **Library**. It only ever grows.
_Avoid_: database, catalog, cache

### Files

**Known file**:
A file whose content hash is in the **Index**, whether or not its **Library** copy still exists.
_Avoid_: old file, already imported

**Duplicate**:
A second file in the **Library** with the same content hash as another file there.
_Avoid_: copy

**Capture time**:
The timestamp assigned to a media file, which decides its folder, name and order in the
**Library**.
_Avoid_: date taken, EXIF date, timestamp

**Suspicious date**:
A **Capture time** before 2020 or in the future, which suggests the **Camera** clock is not set.
_Avoid_: wrong date, invalid date

**Skipped file**:
A regular file on the **Card** that is not a JPG or AVI; it is counted and left alone.
_Avoid_: ignored file (ignored files, like `._*` and `.DS_Store`, are left out of an **Import**
entirely and are deleted only by a **Full clear**)

### Operations

**Import**:
Copying the new (not **Known**) files from a **Camera** into the **Library**.
_Avoid_: sync, transfer, download, backup

**Clear card**:
Deleting from the **Card** every **Known file**, whether or not its **Library** copy still
exists, and no file that is not Known.
_Avoid_: format, wipe, empty

**Full clear**:
Deleting every file inside the **Camera**'s `DCIM` (Known, never imported, **Skipped** and
ignored files alike), keeping the folders and everything outside `DCIM`. A Full clear is never
a format.
_Avoid_: format, erase, wipe

**Clear plan**:
The result of checking a **Card** before clearing: which files would be deleted and which would
stay, and why.
_Avoid_: preview, dry run

**Reorganize**:
Scanning the **Library**, registering every media file in the **Index** and moving or
renaming files into the canonical layout; **Duplicates** go to `_duplikaty/`. Used on first
run and by "Rebuild index" ("Przebuduj indeks").
_Avoid_: rebuild, cleanup, rescan
