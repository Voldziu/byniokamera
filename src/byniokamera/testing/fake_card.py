"""Builders for fake Charmera cards, shared by the tests and ``scripts/fake_camera.py``.

Everything here writes real files: JPEGs made with Pillow in three EXIF variants
and minimal Motion-JPEG AVI files with a correct ``avih`` header.
"""

import io
import os
import struct
from datetime import datetime, timedelta
from enum import StrEnum
from pathlib import Path
from typing import Any

from PIL import Image

from byniokamera.core.fsutil import set_birthtime

_EXIF_IFD_POINTER = 0x8769
_TAG_DATETIME = 0x0132
_TAG_DATETIME_ORIGINAL = 0x9003


class ExifVariant(StrEnum):
    """Which kind of EXIF block a generated JPEG carries."""

    VALID = "valid"
    NONE = "none"
    MALFORMED = "malformed"  # the Charmera's "YYYY:MM:DD:HH:MM:SS"


def build_fake_camera(volumes_root: Path, name: str = "Untitled") -> Path:
    """Create ``<volumes_root>/<name>/DCIM/{PHOTO,VIDEO}`` and return the volume root."""
    root = volumes_root / name
    (root / "DCIM" / "PHOTO").mkdir(parents=True, exist_ok=True)
    (root / "DCIM" / "VIDEO").mkdir(parents=True, exist_ok=True)
    return root


def set_times(path: Path, *, birth: datetime, mtime: datetime | None = None) -> None:
    """Set the modification date (default: ``birth``) and then the creation date."""
    modified = (mtime or birth).timestamp()
    os.utime(path, (modified, modified))
    set_birthtime(path, birth)


def jpeg_bytes(
    seed: int,
    *,
    exif: ExifVariant = ExifVariant.NONE,
    exif_time: datetime | None = None,
    size: tuple[int, int] = (32, 24),
) -> bytes:
    """Return the bytes of a small, unique JPEG."""
    color = ((seed * 37) % 256, (seed * 91) % 256, (seed * 53) % 256)
    image = Image.new("RGB", size, color)
    buffer = io.BytesIO()
    options: dict[str, Any] = {"quality": 85, "comment": f"byniokamera-seed-{seed}"}
    if exif is not ExifVariant.NONE:
        when = exif_time or datetime(2026, 1, 1, 12, 0, 0)
        fmt = "%Y:%m:%d %H:%M:%S" if exif is ExifVariant.VALID else "%Y:%m:%d:%H:%M:%S"
        stamp = when.strftime(fmt)
        exif_block = Image.Exif()
        exif_block[_TAG_DATETIME] = stamp
        exif_block.get_ifd(_EXIF_IFD_POINTER)[_TAG_DATETIME_ORIGINAL] = stamp
        options["exif"] = exif_block.tobytes()
    image.save(buffer, "JPEG", **options)
    return buffer.getvalue()


def write_photo(
    path: Path,
    *,
    seed: int,
    birth: datetime,
    mtime: datetime | None = None,
    exif: ExifVariant = ExifVariant.NONE,
    exif_time: datetime | None = None,
) -> Path:
    """Write a JPEG at ``path`` and set its creation/modification dates."""
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_bytes(jpeg_bytes(seed, exif=exif, exif_time=exif_time))
    set_times(path, birth=birth, mtime=mtime)
    return path


def _chunk(fourcc: bytes, data: bytes) -> bytes:
    padding = b"\x00" if len(data) % 2 else b""
    return fourcc + struct.pack("<I", len(data)) + data + padding


def _list(kind: bytes, data: bytes) -> bytes:
    return _chunk(b"LIST", kind + data)


def avi_bytes(seed: int, *, frames: int, fps: int = 30) -> bytes:
    """Return a minimal, valid Motion-JPEG AVI of ``frames`` frames at ``fps``."""
    width, height = 32, 24
    frame = jpeg_bytes(seed, size=(width, height))
    avih = struct.pack(
        "<14I",
        round(1_000_000 / fps),  # microseconds per frame
        len(frame) * fps,  # max bytes per second
        0,  # padding granularity
        0x10,  # AVIF_HASINDEX
        frames,  # total frames
        0,  # initial frames
        1,  # streams
        len(frame),  # suggested buffer size
        width,
        height,
        0,
        0,
        0,
        0,
    )
    strh = struct.pack(
        "<4s4sIHHIIIIIIIIhhhh",
        b"vids",
        b"MJPG",
        0,  # flags
        0,  # priority
        0,  # language
        0,  # initial frames
        1,  # scale
        fps,  # rate
        0,  # start
        frames,  # length
        len(frame),  # suggested buffer size
        -1 & 0xFFFFFFFF,  # quality
        0,  # sample size
        0,
        0,
        width,
        height,
    )
    strf = struct.pack(
        "<IiiHH4sIiiII", 40, width, height, 1, 24, b"MJPG", width * height * 3, 0, 0, 0, 0
    )
    stream_list = _list(b"strl", _chunk(b"strh", strh) + _chunk(b"strf", strf))
    hdrl = _list(b"hdrl", _chunk(b"avih", avih) + stream_list)
    movi_body = b""
    index = b""
    for _ in range(frames):
        offset = 4 + len(movi_body)
        movi_body += _chunk(b"00dc", frame)
        index += struct.pack("<4sIII", b"00dc", 0x10, offset, len(frame))
    body = b"AVI " + hdrl + _list(b"movi", movi_body) + _chunk(b"idx1", index)
    return b"RIFF" + struct.pack("<I", len(body)) + body


def write_video(
    path: Path,
    *,
    seed: int,
    birth: datetime,
    mtime: datetime | None = None,
    frames: int = 30,
    fps: int = 30,
) -> Path:
    """Write an AVI at ``path`` and set its creation/modification dates."""
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_bytes(avi_bytes(seed, frames=frames, fps=fps))
    set_times(path, birth=birth, mtime=mtime)
    return path


_FAT_DEFAULT = datetime(1980, 1, 1)


def populate_sample_card(root: Path) -> list[str]:
    """Fill a Card with a representative sample set; return one line per file.

    Covers: a same-second burst, valid / missing / malformed EXIF, implausible
    (FAT default) creation dates, an AVI dated by mtime minus duration, a
    suspicious 2019 date, a duplicate in a nested folder, an unsupported file
    and macOS junk files.
    """
    photos = root / "DCIM" / "PHOTO"
    videos = root / "DCIM" / "VIDEO"
    day = datetime(2026, 12, 29, 10, 0, 0)
    created: list[tuple[Path, str]] = []

    def note(path: Path, description: str) -> None:
        created.append((path, description))

    note(
        write_photo(
            photos / "DSC_0001.JPG",
            seed=101,
            birth=day,
            mtime=day,
            exif=ExifVariant.VALID,
            exif_time=day,
        ),
        "birthtime 2026-12-29 10:00:00, valid EXIF",
    )
    burst = day.replace(microsecond=600_000)
    note(
        write_photo(photos / "DSC_0002.JPG", seed=102, birth=burst, mtime=burst),
        "birthtime 2026-12-29 10:00:00.6 (same second), no EXIF",
    )
    malformed = datetime(2026, 12, 29, 11, 30, 15)
    note(
        write_photo(
            photos / "DSC_0003.JPG",
            seed=103,
            birth=_FAT_DEFAULT,
            mtime=malformed,
            exif=ExifVariant.MALFORMED,
            exif_time=malformed,
        ),
        "birthtime 1980 (implausible), malformed EXIF 2026:12:29:11:30:15",
    )
    late = datetime(2026, 12, 29, 12, 0, 0)
    note(
        write_photo(photos / "DSC_0004.JPG", seed=104, birth=_FAT_DEFAULT, mtime=late),
        "birthtime 1980 (implausible), no EXIF, mtime 2026-12-29 12:00:00",
    )
    old = datetime(2019, 6, 1, 9, 0, 0)
    note(
        write_photo(photos / "DSC_0005.JPG", seed=105, birth=old, mtime=old),
        "birthtime 2019-06-01 (suspicious: camera clock not set)",
    )
    clip_start = datetime(2026, 12, 29, 13, 0, 0)
    note(
        write_video(
            videos / "VID_0001.AVI",
            seed=201,
            birth=clip_start,
            mtime=clip_start + timedelta(seconds=2),
            frames=60,
        ),
        "AVI, birthtime 2026-12-29 13:00:00",
    )
    stop = datetime(2026, 12, 29, 14, 0, 10)
    note(
        write_video(videos / "VID_0002.AVI", seed=202, birth=_FAT_DEFAULT, mtime=stop, frames=90),
        "AVI, birthtime 1980, mtime 14:00:10 minus 3 s duration",
    )
    duplicate = root / "DCIM" / "100MEDIA" / "DSC_0001.JPG"
    duplicate.parent.mkdir(parents=True, exist_ok=True)
    duplicate.write_bytes((photos / "DSC_0001.JPG").read_bytes())
    set_times(duplicate, birth=day, mtime=day)
    note(duplicate, "identical copy of PHOTO/DSC_0001.JPG in a nested folder")
    unsupported = root / "DCIM" / "MISC" / "settings.txt"
    unsupported.parent.mkdir(parents=True, exist_ok=True)
    unsupported.write_text("firmware=1.0\n")
    note(unsupported, "unsupported file (skipped, never deleted)")
    (photos / "._DSC_0001.JPG").write_bytes(b"\x00\x05\x16\x07AppleDouble")
    note(photos / "._DSC_0001.JPG", "AppleDouble junk (ignored)")
    return [f"{path.relative_to(root).as_posix()}: {text}" for path, text in created]
