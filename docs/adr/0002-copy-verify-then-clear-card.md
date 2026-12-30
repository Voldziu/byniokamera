# Copy, verify, then optionally clear the card

Copies are streamed from the Card into a `.part` file in the destination folder while hashing,
fsynced, re-read and compared, given the Capture time as creation and modification date, and
renamed atomically to a final name that never overwrites an existing file (`renamex_np` with
`RENAME_EXCL`). Only then is the Index row written. Clearing the card is a separate, optional
step that is refused when the Import had any failures. It deletes a source file only if its
hash is in the Index **and** the Index's Library copy exists with the expected size. Skipped
files, ignored macOS files and directories are never deleted. All Library writes happen under
an exclusive `flock` on `<Library>/.byniokamera/lock`.

## Considered Options

- **Move instead of copy** (delete each source right after copying it): one bug or unplugged
  cable away from losing photos.
- **Clear every Known file**: a photo deliberately deleted from the Library would then be
  deleted from the Card as well, with no copy left anywhere. v1 prefers to keep it on the Card.

## Consequences

- Photos the user deleted from the Library stay on the Card and appear as "kept" after every
  Import until they are deleted on the camera. Revisit this if it turns out to be annoying.
- Leftover `*.part` files from an interrupted run are removed at the start of the next Import,
  so an unplugged cable never needs manual cleanup.
