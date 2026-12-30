"""The Index: an append-only SQLite record of every content hash seen in the Library."""

import sqlite3
from collections.abc import Iterator
from contextlib import contextmanager
from dataclasses import dataclass
from datetime import datetime
from pathlib import Path

from byniokamera.core.models import CaptureSource
from byniokamera.utils.logger import get_logger

logger = get_logger(__name__)

SCHEMA_VERSION = 1

_SCHEMA = """
CREATE TABLE IF NOT EXISTS files (
    sha256         TEXT PRIMARY KEY,
    size           INTEGER NOT NULL,
    library_path   TEXT,
    original_name  TEXT NOT NULL,
    source_path    TEXT NOT NULL,
    source_volume  TEXT,
    capture_time   TEXT NOT NULL,
    capture_source TEXT NOT NULL,
    first_seen     TEXT NOT NULL
)
"""


@dataclass(frozen=True)
class IndexEntry:
    sha256: str
    size: int
    library_path: str | None
    original_name: str
    source_path: str
    source_volume: str | None
    capture_time: datetime
    capture_source: CaptureSource


class Index:
    """Rows are never deleted; only ``library_path`` may change (via Reorganize)."""

    def __init__(self, connection: sqlite3.Connection) -> None:
        self._db = connection

    @classmethod
    @contextmanager
    def open(cls, path: Path) -> Iterator["Index"]:
        connection = sqlite3.connect(path)
        try:
            version = connection.execute("PRAGMA user_version").fetchone()[0]
            if version > SCHEMA_VERSION:
                raise RuntimeError(f"Index schema {version} is newer than supported")
            connection.execute(_SCHEMA)
            connection.execute(f"PRAGMA user_version = {SCHEMA_VERSION}")
            connection.commit()
            yield cls(connection)
        finally:
            connection.close()

    def get(self, sha256: str) -> IndexEntry | None:
        row = self._db.execute(
            "SELECT sha256, size, library_path, original_name, source_path, source_volume,"
            " capture_time, capture_source FROM files WHERE sha256 = ?",
            (sha256,),
        ).fetchone()
        if row is None:
            return None
        return IndexEntry(
            sha256=row[0],
            size=row[1],
            library_path=row[2],
            original_name=row[3],
            source_path=row[4],
            source_volume=row[5],
            capture_time=datetime.fromisoformat(row[6]),
            capture_source=CaptureSource(row[7]),
        )

    def contains(self, sha256: str) -> bool:
        return (
            self._db.execute("SELECT 1 FROM files WHERE sha256 = ?", (sha256,)).fetchone()
            is not None
        )

    def add(self, entry: IndexEntry) -> None:
        """Insert a new row and commit immediately."""
        self._db.execute(
            "INSERT INTO files (sha256, size, library_path, original_name, source_path,"
            " source_volume, capture_time, capture_source, first_seen)"
            " VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)",
            (
                entry.sha256,
                entry.size,
                entry.library_path,
                entry.original_name,
                entry.source_path,
                entry.source_volume,
                entry.capture_time.isoformat(),
                entry.capture_source.value,
                datetime.now().isoformat(timespec="seconds"),
            ),
        )
        self._db.commit()

    def set_library_path(self, sha256: str, library_path: str) -> None:
        self._db.execute(
            "UPDATE files SET library_path = ? WHERE sha256 = ?", (library_path, sha256)
        )
        self._db.commit()
