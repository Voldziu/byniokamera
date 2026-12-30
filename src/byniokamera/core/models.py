"""Value objects exchanged through the core façade."""

from collections.abc import Callable
from dataclasses import dataclass, field
from datetime import datetime
from enum import StrEnum
from pathlib import Path, PurePosixPath

ProgressCallback = Callable[[int, int, str | None], None]
"""Called with (done, total, current file name or None when finished)."""


@dataclass(frozen=True)
class Camera:
    """A mounted volume containing a ``DCIM`` directory."""

    name: str
    root: Path
    dcim: Path


class CaptureSource(StrEnum):
    """Where a Capture time came from (stored in the Index for diagnostics)."""

    BIRTHTIME = "birthtime"
    EXIF = "exif"
    MTIME_MINUS_DURATION = "mtime-minus-duration"
    MTIME = "mtime"


@dataclass(frozen=True)
class MediaFile:
    """A photo or video found on a Card or in the Library."""

    path: Path
    relative_path: str  # POSIX path relative to the volume / Library root
    size: int
    capture_time: datetime
    capture_source: CaptureSource


@dataclass(frozen=True)
class ScanResult:
    """Candidate media (in capture-time order) and skipped files of a Camera."""

    media: tuple[MediaFile, ...]
    skipped: tuple[Path, ...]

    @property
    def total_size(self) -> int:
        return sum(item.size for item in self.media)


@dataclass(frozen=True)
class ImportedFile:
    source: MediaFile
    library_path: Path
    sha256: str


@dataclass(frozen=True)
class KnownFile:
    source: MediaFile
    sha256: str


@dataclass(frozen=True)
class FailedFile:
    path: Path
    reason: str


@dataclass
class ImportReport:
    """Everything that happened during one Import."""

    camera: Camera
    imported: list[ImportedFile] = field(default_factory=list)
    known: list[KnownFile] = field(default_factory=list)
    skipped: list[Path] = field(default_factory=list)
    failures: list[FailedFile] = field(default_factory=list)
    suspicious: list[MediaFile] = field(default_factory=list)
    aborted: bool = False

    @property
    def clearable(self) -> list[tuple[Path, str]]:
        """Source files (with hashes) that may be deleted from the Card."""
        imported = [(item.source.path, item.sha256) for item in self.imported]
        known = [(item.source.path, item.sha256) for item in self.known]
        return imported + known


@dataclass
class ClearResult:
    deleted: list[Path] = field(default_factory=list)
    kept: list[Path] = field(default_factory=list)


@dataclass(frozen=True)
class LibraryFile:
    """A media file already in the Library, with its hash and Capture time."""

    path: PurePosixPath  # relative to the Library root
    sha256: str
    size: int
    capture_time: datetime
    capture_source: CaptureSource


@dataclass(frozen=True)
class PlannedMove:
    file: LibraryFile
    target: PurePosixPath  # relative to the Library root

    @property
    def source(self) -> PurePosixPath:
        return self.file.path


@dataclass
class ReorganizePlan:
    """What Reorganize would do; computing it touches nothing."""

    moves: list[PlannedMove] = field(default_factory=list)
    duplicates: list[PlannedMove] = field(default_factory=list)
    unchanged: list[LibraryFile] = field(default_factory=list)

    @property
    def needs_confirmation(self) -> bool:
        """True when applying would move or rename anything."""
        return bool(self.moves or self.duplicates)


@dataclass
class ReorganizeResult:
    moved: int = 0
    duplicates_moved: int = 0
    newly_indexed: int = 0
    journal: Path | None = None
    failures: list[FailedFile] = field(default_factory=list)
