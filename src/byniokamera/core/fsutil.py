"""Low-level filesystem helpers: hashing copies, file times, safe renames, locking."""

import ctypes
import ctypes.util
import errno
import fcntl
import hashlib
import os
from collections.abc import Iterator
from contextlib import contextmanager
from datetime import datetime
from pathlib import Path

from byniokamera.core.errors import LibraryBusyError
from byniokamera.utils.logger import get_logger

logger = get_logger(__name__)

CHUNK_SIZE = 1024 * 1024

# <sys/attr.h>
_ATTR_BIT_MAP_COUNT = 5
_ATTR_CMN_CRTIME = 0x00000200
# <stdio.h>
_RENAME_EXCL = 0x00000004


class _AttrList(ctypes.Structure):
    _fields_ = (
        ("bitmapcount", ctypes.c_ushort),
        ("reserved", ctypes.c_uint16),
        ("commonattr", ctypes.c_uint32),
        ("volattr", ctypes.c_uint32),
        ("dirattr", ctypes.c_uint32),
        ("fileattr", ctypes.c_uint32),
        ("forkattr", ctypes.c_uint32),
    )


class _TimeSpec(ctypes.Structure):
    _fields_ = (("tv_sec", ctypes.c_long), ("tv_nsec", ctypes.c_long))


def _libc() -> ctypes.CDLL:
    return ctypes.CDLL(ctypes.util.find_library("c"), use_errno=True)


def set_birthtime(path: Path, when: datetime) -> None:
    """Set the creation date (birth time) of ``path`` via ``setattrlist``.

    ``when`` is a naive local time. Works on APFS and on FAT volumes.
    """
    timestamp = when.timestamp()
    attrs = _AttrList(_ATTR_BIT_MAP_COUNT, 0, _ATTR_CMN_CRTIME, 0, 0, 0, 0)
    seconds = int(timestamp // 1)
    spec = _TimeSpec(seconds, int((timestamp - seconds) * 1_000_000_000))
    result = _libc().setattrlist(
        os.fsencode(path), ctypes.byref(attrs), ctypes.byref(spec), ctypes.sizeof(spec), 0
    )
    if result != 0:
        code = ctypes.get_errno()
        raise OSError(code, os.strerror(code), str(path))


def set_file_times(path: Path, when: datetime) -> None:
    """Set modification and creation dates of ``path`` to ``when``."""
    timestamp = when.timestamp()
    os.utime(path, (timestamp, timestamp))
    set_birthtime(path, when)


def rename_no_replace(source: Path, target: Path) -> None:
    """Atomically rename ``source`` to ``target``; raise FileExistsError if it exists."""
    result = _libc().renamex_np(os.fsencode(source), os.fsencode(target), _RENAME_EXCL)
    if result != 0:
        code = ctypes.get_errno()
        if code == errno.EEXIST:
            raise FileExistsError(code, os.strerror(code), str(target))
        raise OSError(code, os.strerror(code), str(source))


def sha256_of(path: Path) -> str:
    """Return the hex SHA-256 of a file's content."""
    digest = hashlib.sha256()
    with path.open("rb") as stream:
        while chunk := stream.read(CHUNK_SIZE):
            digest.update(chunk)
    return digest.hexdigest()


def copy_and_hash(source: Path, target: Path) -> str:
    """Stream ``source`` into a new file ``target`` while hashing; fsync; return the hash."""
    digest = hashlib.sha256()
    with source.open("rb") as reader, target.open("xb") as writer:
        while chunk := reader.read(CHUNK_SIZE):
            digest.update(chunk)
            writer.write(chunk)
        writer.flush()
        os.fsync(writer.fileno())
    return digest.hexdigest()


def make_dirs(directory: Path, created: list[Path]) -> None:
    """Create ``directory`` and missing parents, appending each new one to ``created``."""
    missing: list[Path] = []
    current = directory
    while not current.exists():
        missing.append(current)
        current = current.parent
    for path in reversed(missing):
        path.mkdir(exist_ok=True)
        created.append(path)


def remove_empty_dirs(directories: list[Path]) -> None:
    """Remove those of ``directories`` that are empty, deepest first."""
    for directory in sorted(set(directories), key=lambda path: len(path.parts), reverse=True):
        try:
            directory.rmdir()
        except OSError:
            continue


@contextmanager
def exclusive_lock(lock_path: Path) -> Iterator[None]:
    """Hold an exclusive, non-blocking ``flock`` on ``lock_path``.

    Raises :class:`LibraryBusyError` when another process (or open file) holds it.
    """
    lock_path.parent.mkdir(parents=True, exist_ok=True)
    with lock_path.open("a") as handle:
        try:
            fcntl.flock(handle.fileno(), fcntl.LOCK_EX | fcntl.LOCK_NB)
        except BlockingIOError as exc:
            logger.warning("Library lock is held: %s", lock_path)
            raise LibraryBusyError(str(lock_path)) from exc
        try:
            yield
        finally:
            fcntl.flock(handle.fileno(), fcntl.LOCK_UN)
