"""Import from a fake Card into a real temporary Library."""

from datetime import datetime, timedelta
from pathlib import Path

import pytest

from byniokamera.core import Camera, Library
from byniokamera.testing.fake_card import write_photo, write_video

T = datetime(2026, 12, 30, 14, 30, 12)


def library_files(root: Path) -> set[str]:
    """Media and other user-visible files in the Library, relative, POSIX style."""
    return {
        path.relative_to(root).as_posix()
        for path in root.rglob("*")
        if path.is_file() and ".byniokamera" not in path.relative_to(root).parts
    }


def assert_times(path: Path, expected: datetime) -> None:
    stat = path.stat()
    assert stat.st_mtime == pytest.approx(expected.timestamp(), abs=0.01)
    assert stat.st_birthtime == pytest.approx(expected.timestamp(), abs=0.01)


def test_first_import_lays_out_files_by_capture_time(
    card: Path, camera: Camera, library: Library, library_root: Path
) -> None:
    photos = card / "DCIM" / "PHOTO"
    videos = card / "DCIM" / "VIDEO"
    # A burst within one second; camera names deliberately out of creation order.
    first = write_photo(photos / "DSC_0009.JPG", seed=1, birth=T + timedelta(milliseconds=200))
    second = write_photo(photos / "DSC_0003.JPG", seed=2, birth=T + timedelta(milliseconds=700))
    third = write_photo(photos / "DSC_0004.JPEG", seed=3, birth=T + timedelta(days=1))
    clip = write_video(
        videos / "VID_0001.AVI",
        seed=4,
        birth=datetime(2026, 12, 30, 15, 0, 0),
        mtime=datetime(2026, 12, 30, 15, 0, 1),
    )

    report = library.import_from(camera)

    day = "2026/2026-12-30"
    assert library_files(library_root) == {
        f"{day}/2026-12-30_14-30-12.jpg",
        f"{day}/2026-12-30_14-30-12_2.jpg",
        f"{day}/2026-12-30_15-00-00.avi",
        "2026/2026-12-31/2026-12-31_14-30-12.jpeg",
    }
    assert (library_root / day / "2026-12-30_14-30-12.jpg").read_bytes() == first.read_bytes()
    assert (library_root / day / "2026-12-30_14-30-12_2.jpg").read_bytes() == second.read_bytes()
    assert (library_root / day / "2026-12-30_15-00-00.avi").read_bytes() == clip.read_bytes()
    assert_times(library_root / day / "2026-12-30_14-30-12.jpg", T + timedelta(milliseconds=200))
    assert_times(library_root / day / "2026-12-30_15-00-00.avi", datetime(2026, 12, 30, 15))
    assert len(report.imported) == 4
    assert report.known == []
    assert report.failures == []
    assert third.exists(), "import never touches the Card"


def test_progress_is_reported_for_every_file(card: Path, camera: Camera, library: Library) -> None:
    for seed in range(3):
        write_photo(card / "DCIM" / "PHOTO" / f"DSC_{seed}.JPG", seed=seed, birth=T)
    events: list[tuple[int, int]] = []

    library.import_from(camera, on_progress=lambda done, total, _name: events.append((done, total)))

    assert events[0] == (0, 3)
    assert events[-1] == (3, 3)


def test_second_import_of_the_same_card_imports_nothing_new(
    card: Path, camera: Camera, library: Library, library_root: Path
) -> None:
    for seed in range(3):
        write_photo(card / "DCIM" / "PHOTO" / f"DSC_{seed:04}.JPG", seed=seed, birth=T)
    library.import_from(camera)
    before = library_files(library_root)

    report = library.import_from(camera)

    assert report.imported == []
    assert len(report.known) == 3
    assert library_files(library_root) == before


def test_renumbered_card_with_new_content_is_imported(
    card: Path, camera: Camera, library: Library, library_root: Path
) -> None:
    photo = card / "DCIM" / "PHOTO" / "DSC_0001.JPG"
    write_photo(photo, seed=1, birth=T)
    library.import_from(camera)
    photo.unlink()
    # The camera restarted numbering: same name, different photo, later time.
    write_photo(photo, seed=2, birth=T + timedelta(hours=1))

    report = library.import_from(camera)

    assert len(report.imported) == 1
    assert library_files(library_root) == {
        "2026/2026-12-30/2026-12-30_14-30-12.jpg",
        "2026/2026-12-30/2026-12-30_15-30-12.jpg",
    }


def test_file_deleted_from_library_is_not_reimported(
    card: Path, camera: Camera, library: Library, library_root: Path
) -> None:
    write_photo(card / "DCIM" / "PHOTO" / "DSC_0001.JPG", seed=1, birth=T)
    (imported,) = library.import_from(camera).imported
    imported.library_path.unlink()
    imported.library_path.parent.rmdir()
    imported.library_path.parent.parent.rmdir()

    report = library.import_from(camera)

    assert report.imported == []
    assert len(report.known) == 1
    assert library_files(library_root) == set()
    assert not (library_root / "2026").exists(), "no empty folders are left behind"


def test_identical_files_on_the_card_are_imported_once(
    card: Path, camera: Camera, library: Library, library_root: Path
) -> None:
    write_photo(card / "DCIM" / "PHOTO" / "DSC_0001.JPG", seed=7, birth=T)
    write_photo(card / "DCIM" / "100MEDIA" / "COPY.JPG", seed=7, birth=T + timedelta(seconds=5))

    report = library.import_from(camera)

    assert len(report.imported) == 1
    assert len(report.known) == 1
    assert library_files(library_root) == {"2026/2026-12-30/2026-12-30_14-30-12.jpg"}


def test_unsupported_files_are_skipped_and_hidden_files_ignored(
    card: Path, camera: Camera, library: Library, library_root: Path
) -> None:
    photos = card / "DCIM" / "PHOTO"
    write_photo(photos / "DSC_0001.JPG", seed=1, birth=T)
    (photos / "._DSC_0001.JPG").write_bytes(b"\x00\x05\x16\x07 AppleDouble")
    (photos / ".DS_Store").write_bytes(b"Bud1")
    (card / "DCIM" / "MISC").mkdir()
    (card / "DCIM" / "MISC" / "info.txt").write_text("firmware 1.0")
    (photos / "CLIP.MOV").write_bytes(b"not handled")

    report = library.import_from(camera)

    assert sorted(path.name for path in report.skipped) == ["CLIP.MOV", "info.txt"]
    assert len(report.imported) == 1
    assert report.failures == []
    assert library_files(library_root) == {"2026/2026-12-30/2026-12-30_14-30-12.jpg"}
