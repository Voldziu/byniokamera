"""Finding media files and deciding their Capture time."""

import os
import re
import struct
import warnings
from collections.abc import Iterator
from datetime import datetime, timedelta
from pathlib import Path

from PIL import Image

from byniokamera.core.models import CaptureSource, MediaFile, ScanResult
from byniokamera.utils.logger import get_logger

logger = get_logger(__name__)

PHOTO_EXTENSIONS = frozenset({".jpg", ".jpeg"})
VIDEO_EXTENSIONS = frozenset({".avi"})
MEDIA_EXTENSIONS = PHOTO_EXTENSIONS | VIDEO_EXTENSIONS

_PLAUSIBLE_AFTER = datetime(1990, 1, 1)
_SUSPICIOUS_BEFORE = datetime(2020, 1, 1)
# FAT stores modification times with 2-second resolution, creation times finer.
_FAT_MTIME_SLACK_SECONDS = 2.0


def is_media(path: Path) -> bool:
    return path.suffix.lower() in MEDIA_EXTENSIONS


def iter_visible_files(root: Path, *, exclude_top: frozenset[str] = frozenset()) -> Iterator[Path]:
    """Yield regular files under ``root``, skipping hidden files and directories.

    Names starting with a dot (``._*``, ``.DS_Store``, ``.Trashes``...) are ignored.
    Top-level directories named in ``exclude_top`` are not entered.
    """
    for directory, dirnames, filenames in os.walk(root):
        current = Path(directory)
        dirnames[:] = sorted(
            name
            for name in dirnames
            if not name.startswith(".") and not (current == root and name in exclude_top)
        )
        for name in sorted(filenames):
            if name.startswith("."):
                continue
            path = current / name
            if path.is_file() and not path.is_symlink():
                yield path


def describe(path: Path, base: Path) -> MediaFile:
    """Stat a media file and determine its Capture time."""
    stat = path.stat()
    capture_time, source = capture_time_of(path, stat)
    return MediaFile(
        path=path,
        relative_path=path.relative_to(base).as_posix(),
        size=stat.st_size,
        capture_time=capture_time,
        capture_source=source,
    )


def scan_tree(root: Path, base: Path) -> ScanResult:
    """Scan ``root`` recursively; paths are reported relative to ``base``."""
    media: list[MediaFile] = []
    skipped: list[Path] = []
    for path in iter_visible_files(root):
        if is_media(path):
            media.append(describe(path, base))
        else:
            skipped.append(path)
    media.sort(key=lambda item: (item.capture_time, item.relative_path))
    return ScanResult(media=tuple(media), skipped=tuple(skipped))


def is_suspicious(when: datetime, *, now: datetime | None = None) -> bool:
    """A Capture time before 2020 or in the future suggests a wrong camera clock."""
    return when < _SUSPICIOUS_BEFORE or when > (now or datetime.now())


def capture_time_of(path: Path, stat: os.stat_result) -> tuple[datetime, CaptureSource]:
    """Apply the Capture time rules (naive local times).

    Photos: birthtime, EXIF DateTimeOriginal, EXIF DateTime, mtime.
    Videos: birthtime, mtime minus the AVI duration, mtime.
    """
    birth = datetime.fromtimestamp(stat.st_birthtime)
    modified = datetime.fromtimestamp(stat.st_mtime)
    if _birthtime_is_plausible(stat):
        return birth, CaptureSource.BIRTHTIME
    logger.debug("Implausible birthtime %s for %s", birth, path)
    extension = path.suffix.lower()
    if extension in PHOTO_EXTENSIONS:
        exif_time = read_exif_time(path)
        if exif_time is not None:
            return exif_time, CaptureSource.EXIF
    elif extension in VIDEO_EXTENSIONS:
        duration = read_avi_duration(path)
        if duration is not None:
            return modified - duration, CaptureSource.MTIME_MINUS_DURATION
    return modified, CaptureSource.MTIME


def _birthtime_is_plausible(stat: os.stat_result) -> bool:
    birth = datetime.fromtimestamp(stat.st_birthtime)
    return birth > _PLAUSIBLE_AFTER and stat.st_birthtime <= (
        stat.st_mtime + _FAT_MTIME_SLACK_SECONDS
    )


# --- EXIF ---------------------------------------------------------------

_EXIF_IFD_POINTER = 0x8769
_TAG_DATETIME = 0x0132
_TAG_DATETIME_ORIGINAL = 0x9003
# Standard "YYYY:MM:DD HH:MM:SS" and the Charmera's malformed "YYYY:MM:DD:HH:MM:SS".
_EXIF_DATE = re.compile(r"^\s*(\d{4}):(\d{2}):(\d{2})[ :T](\d{2}):(\d{2}):(\d{2})")


def read_exif_time(path: Path) -> datetime | None:
    """Return DateTimeOriginal, else DateTime, else None. Never raises."""
    try:
        with warnings.catch_warnings():
            warnings.simplefilter("ignore")
            with Image.open(path) as image:
                exif = image.getexif()
                original = exif.get_ifd(_EXIF_IFD_POINTER).get(_TAG_DATETIME_ORIGINAL)
                fallback = exif.get(_TAG_DATETIME)
    except Exception:
        logger.debug("Unreadable EXIF in %s", path, exc_info=True)
        return None
    for value in (original, fallback):
        parsed = parse_exif_datetime(value)
        if parsed is not None:
            return parsed
    return None


def parse_exif_datetime(value: object) -> datetime | None:
    if isinstance(value, bytes):
        value = value.decode("ascii", errors="ignore")
    if not isinstance(value, str):
        return None
    match = _EXIF_DATE.match(value)
    if match is None:
        return None
    year, month, day, hour, minute, second = (int(part) for part in match.groups())
    try:
        return datetime(year, month, day, hour, minute, second)
    except ValueError:
        return None


# --- AVI ----------------------------------------------------------------

_AVI_HEADER_BYTES = 64 * 1024


def read_avi_duration(path: Path) -> timedelta | None:
    """Duration from the RIFF ``avih`` header (µs per frame x total frames). Never raises."""
    try:
        with path.open("rb") as stream:
            header = stream.read(_AVI_HEADER_BYTES)
    except OSError:
        return None
    if len(header) < 12 or header[:4] != b"RIFF" or header[8:12] != b"AVI ":
        return None
    position = header.find(b"avih", 12)
    if position < 0 or len(header) < position + 8 + 20:
        return None
    micro_sec_per_frame = struct.unpack_from("<I", header, position + 8)[0]
    total_frames = struct.unpack_from("<I", header, position + 8 + 16)[0]
    if micro_sec_per_frame == 0 or total_frames == 0:
        return None
    return timedelta(microseconds=micro_sec_per_frame * total_frames)
