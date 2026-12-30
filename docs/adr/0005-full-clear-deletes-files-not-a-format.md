# Full clear deletes files inside DCIM; it is never a format

"Wyczyść wszystko" (Full clear) deletes every regular file inside the Camera's `DCIM` (Known,
never imported, Skipped and hidden macOS files alike) but keeps every folder and everything
outside `DCIM`, so the camera keeps its layout and settings. It is offered only as an
unchecked-by-default checkbox in the Clear camera confirmation, with "Anuluj" as the default.
When it would destroy media that was never imported, a second warning with the count follows,
again defaulting to "Anuluj". It still needs the Library, and so the Index, to be reachable:
without the Index it could not tell never-imported media apart, so it could not warn about it.
Every deleted file is logged with its status (known, not imported, skipped, junk).

## Considered Options

- **Formatting the volume** (`diskutil erase`): it could change the file system or volume name
  the camera expects. Formatting stays in the camera's own menu.
- **Allowing a Full clear without the Library**: technically possible, but it would delete
  never-imported photos without the warning.
