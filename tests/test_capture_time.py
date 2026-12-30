"""Capture time rules, observed through the names and dates of imported files."""

from datetime import datetime, timedelta
from pathlib import Path

import pytest

from byniokamera.core import Camera, Library
from byniokamera.testing.fake_card import (
    ExifVariant,
    jpeg_bytes,
    set_times,
    write_photo,
    write_video,
)

FAT_DEFAULT = datetime(1980, 1, 1)
EXIF_TIME = datetime(2026, 7, 14, 9, 15, 30)
MTIME = datetime(2026, 8, 1, 18, 0, 0)


def imported_name(library: Library, camera: Camera) -> str:
    report = library.import_from(camera)
    assert report.failures == []
    (item,) = report.imported
    return item.library_path.name


@pytest.fixture
def photos(card: Path) -> Path:
    return card / "DCIM" / "PHOTO"


@pytest.mark.parametrize("variant", [ExifVariant.VALID, ExifVariant.MALFORMED])
def test_implausible_birthtime_falls_back_to_exif(
    photos: Path, camera: Camera, library: Library, variant: ExifVariant
) -> None:
    write_photo(
        photos / "DSC_0001.JPG",
        seed=1,
        birth=FAT_DEFAULT,
        mtime=MTIME,
        exif=variant,
        exif_time=EXIF_TIME,
    )

    assert imported_name(library, camera) == "2026-07-14_09-15-30.jpg"


def test_photo_without_exif_falls_back_to_modification_date(
    photos: Path, camera: Camera, library: Library
) -> None:
    write_photo(photos / "DSC_0001.JPG", seed=1, birth=FAT_DEFAULT, mtime=MTIME)

    assert imported_name(library, camera) == "2026-08-01_18-00-00.jpg"


def test_corrupt_exif_is_treated_as_no_exif(photos: Path, camera: Camera, library: Library) -> None:
    from PIL import Image  # noqa: PLC0415 - only this test builds a broken JPEG

    path = photos / "DSC_0001.JPG"
    Image.new("RGB", (16, 16), (1, 2, 3)).save(path, "JPEG", exif=b"Exif\x00\x00MM\x00*garbage")
    set_times(path, birth=FAT_DEFAULT, mtime=MTIME)

    assert imported_name(library, camera) == "2026-08-01_18-00-00.jpg"


def test_plausible_birthtime_wins_over_exif(photos: Path, camera: Camera, library: Library) -> None:
    birth = datetime(2026, 7, 1, 10, 0, 0)
    write_photo(
        photos / "DSC_0001.JPG",
        seed=1,
        birth=birth,
        mtime=birth + timedelta(seconds=1),
        exif=ExifVariant.VALID,
        exif_time=EXIF_TIME,
    )

    assert imported_name(library, camera) == "2026-07-01_10-00-00.jpg"


def test_birthtime_after_modification_date_is_implausible(
    photos: Path, camera: Camera, library: Library
) -> None:
    write_photo(
        photos / "DSC_0001.JPG",
        seed=1,
        birth=MTIME + timedelta(days=3),
        mtime=MTIME,
        exif=ExifVariant.VALID,
        exif_time=EXIF_TIME,
    )

    assert imported_name(library, camera) == "2026-07-14_09-15-30.jpg"


def test_fat_mtime_rounding_does_not_make_birthtime_implausible(
    photos: Path, camera: Camera, library: Library
) -> None:
    birth = datetime(2026, 7, 1, 10, 0, 1, 500_000)
    write_photo(photos / "DSC_0001.JPG", seed=1, birth=birth, mtime=birth.replace(second=0))

    assert imported_name(library, camera) == "2026-07-01_10-00-01.jpg"


def test_video_without_birthtime_uses_recording_stop_minus_duration(
    card: Path, camera: Camera, library: Library, library_root: Path
) -> None:
    stop = datetime(2026, 8, 1, 18, 0, 10)
    write_video(
        card / "DCIM" / "VIDEO" / "VID_0001.AVI",
        seed=1,
        birth=FAT_DEFAULT,
        mtime=stop,
        frames=90,
        fps=30,
    )

    assert imported_name(library, camera) == "2026-08-01_18-00-07.avi"
    stat = (library_root / "2026" / "2026-08-01" / "2026-08-01_18-00-07.avi").stat()
    assert stat.st_birthtime == pytest.approx(datetime(2026, 8, 1, 18, 0, 7).timestamp())


def test_unreadable_video_header_falls_back_to_modification_date(
    card: Path, camera: Camera, library: Library
) -> None:
    path = card / "DCIM" / "VIDEO" / "VID_0001.AVI"
    path.write_bytes(b"RIFF\x10\x00\x00\x00AVI not really a video")
    set_times(path, birth=FAT_DEFAULT, mtime=MTIME)

    assert imported_name(library, camera) == "2026-08-01_18-00-00.avi"


def test_dates_before_2020_or_in_the_future_are_flagged_as_suspicious(
    photos: Path, camera: Camera, library: Library
) -> None:
    write_photo(photos / "OLD.JPG", seed=1, birth=datetime(2019, 12, 31, 23, 0, 0))
    future = datetime.now() + timedelta(days=30)
    write_photo(photos / "FUTURE.JPG", seed=2, birth=future)
    write_photo(photos / "OK.JPG", seed=3, birth=datetime(2026, 1, 1, 12, 0, 0))

    report = library.import_from(camera)

    assert sorted(item.path.name for item in report.suspicious) == ["FUTURE.JPG", "OLD.JPG"]
    assert len(report.imported) == 3, "suspicious files are still imported, dates untouched"


def test_jpeg_helper_produces_distinct_files() -> None:
    assert jpeg_bytes(1) != jpeg_bytes(2)
