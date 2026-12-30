# SHA-256 content identity and an append-only SQLite Index stored in the Library

The Charmera restarts its file numbering after the card is emptied, so file names say
nothing about identity. A file is identified by the SHA-256 of its bytes, and every hash
ever seen is kept in a SQLite Index at `<Library>/.byniokamera/index.sqlite`. Rows are never
deleted: a photo the user deletes from the Library stays a Known file and is never
re-imported. Only the row's Library path may change, through Reorganize. Each imported file
is committed on its own, so an interruption keeps all completed work. The Index lives inside
the Library, so moving the Library to another disk keeps everything consistent.

## Considered Options

- **Name + size + date matching**: breaks exactly in the renumbering case this app exists for.
- **Faster hashes or partial hashes**: SHA-256 runs faster than the card can be read over
  USB 2, so it costs nothing in practice and rules out collisions.
- **Index in `~/Library/Application Support`**: would go out of sync as soon as the Library
  is moved or restored from a backup.
- **Forgetting deleted files** (indexing only what is on disk): deleted bad shots would come
  back on every import of an uncleared card.

## Consequences

- Every Import re-reads the whole Card to hash it (about 1 minute per 2 GB over USB 2). That
  is acceptable because the Card is normally cleared after each Import; a hash cache is out of
  scope for v1.
- "Rebuild index" can only add knowledge. If the Index is lost, files deleted from the
  Library before the loss become importable again.
