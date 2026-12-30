"""Value objects exchanged through the core façade."""

from collections.abc import Callable
from dataclasses import dataclass, field, replace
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
        """Source files (with hashes) that are Known and may be deleted from the Card."""
        imported = [(item.source.path, item.sha256) for item in self.imported]
        known = [(item.source.path, item.sha256) for item in self.known]
        return imported + known

    @property
    def ok(self) -> bool:
        return not self.failures and not self.aborted


class ClearStatus(StrEnum):
    """Why a file on the Card is deleted or kept by a clear."""

    KNOWN = "known"  # content hash is in the Index
    NOT_IMPORTED = "not-imported"  # a photo or video the Index has never seen
    SKIPPED = "skipped"  # unsupported file
    JUNK = "junk"  # ignored macOS helper file (._*, .DS_Store, hidden)


@dataclass(frozen=True)
class ClearItem:
    path: Path
    status: ClearStatus
    sha256: str | None = None


@dataclass(frozen=True)
class ClearPlan:
    """The result of checking a Card before clearing; computing it touches nothing.

    ``items`` covers every regular file inside DCIM. A normal clear deletes only
    Known files; a Full clear (``everything``) deletes every file inside DCIM.
    """

    camera: Camera
    items: tuple[ClearItem, ...]
    everything: bool = False

    def with_everything(self, *, everything: bool) -> "ClearPlan":
        """The same scan viewed as a normal or a Full clear."""
        return replace(self, everything=everything)

    def count(self, status: ClearStatus) -> int:
        return sum(1 for item in self.items if item.status is status)

    @property
    def to_delete(self) -> list[ClearItem]:
        if self.everything:
            return list(self.items)
        return [item for item in self.items if item.status is ClearStatus.KNOWN]

    @property
    def to_keep(self) -> list[ClearItem]:
        """Files a normal clear leaves on the Card (ignored junk is not listed)."""
        if self.everything:
            return []
        return [
            item
            for item in self.items
            if item.status in (ClearStatus.NOT_IMPORTED, ClearStatus.SKIPPED)
        ]

    @property
    def needs_destructive_confirmation(self) -> bool:
        """A Full clear that would destroy media never imported into the Library."""
        return self.everything and self.count(ClearStatus.NOT_IMPORTED) > 0


@dataclass
class ClearResult:
    deleted: list[ClearItem] = field(default_factory=list)
    kept: list[ClearItem] = field(default_factory=list)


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
