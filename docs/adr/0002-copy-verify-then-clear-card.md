# Copy, verify, then optionally clear every Known file from the card

Copies are streamed from the Card into a `.part` file in the destination folder while hashing,
fsynced, re-read and compared, given the Capture time as creation and modification date, and
renamed atomically to a final name that never overwrites an existing file (`renamex_np` with
`RENAME_EXCL`). Only then is the Index row written. Clearing the card is a separate, optional
step. It deletes a Card file only if its content hash is in the Index, i.e. it is a Known file,
whether or not its Library copy still exists. The Index only ever holds hashes that were
verified in the Library at some point, so a photo that was never imported is never deleted by
a normal clear. Skipped files, ignored macOS files and directories are not deleted by a normal
clear (see ADR 0005 for the explicit Full clear). The post-import clear is refused when the
Import had failures or was aborted. Clearing needs the Library, and so the Index, to be
reachable; otherwise nothing is deleted. All Library writes and clears happen under an exclusive
`flock` on `<Library>/.byniokamera/lock`.

## Considered Options

- **Move instead of copy** (delete each source right after copying it): one bug or unplugged
  cable away from losing photos.
- **Delete only files whose Library copy exists with the expected size** (the v1 rule): photos
  deliberately deleted from the Library stayed on the Card and showed up as "kept" after every
  Import, forever. We dropped it after using v1 on the target Mac: the user had already decided
  those shots were unwanted, and the Index still guarantees nothing unimported is deleted.

## Consequences

- A photo deleted from the Library is also cleared from the Card at the next clear, leaving no
  copy anywhere. That is intended: deleting it from the Library is the user's decision.
- Leftover `*.part` files from an interrupted run are removed at the start of the next Import,
  so an unplugged cable never needs manual cleanup.
