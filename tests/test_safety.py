"""Robustness of the Import: leftovers, locking, free space, an unplugged camera."""

import fcntl
import shutil
from collections import namedtuple
from datetime import datetime, timedelta
from pathlib import Path

import pytest

from byniokamera.core import Camera, InsufficientSpaceError, Library, LibraryBusyError
from byniokamera.testing.fake_card import write_photo

T = datetime(2026, 12, 30, 14, 30, 12)
DiskUsage = namedtuple("DiskUsage", "total used free")


def add_photos(card: Path, count: int) -> None:
    for seed in range(count):
        write_photo(
            card / "DCIM" / "PHOTO" / f"DSC_{seed:04}.JPG",
            seed=seed,
            birth=T + timedelta(minutes=seed),
        )


def test_leftover_part_files_from_an_interrupted_run_are_removed(
    card: Path, camera: Camera, library: Library, library_root: Path
) -> None:
    add_photos(card, 1)
    leftover = library_root / "2026" / "2026-12-29" / "import-deadbeef.part"
    leftover.parent.mkdir(parents=True)
    leftover.write_bytes(b"half a photo")
    unrelated = library_root / "notes.txt"
    unrelated.write_text("keep me")

    report = library.import_from(camera)

    assert not leftover.exists()
    assert unrelated.read_text() == "keep me"
    assert len(report.imported) == 1


def test_import_is_refused_while_another_process_holds_the_lock(
    card: Path, camera: Camera, library: Library, library_root: Path
) -> None:
    add_photos(card, 1)
    lock_path = library_root / ".byniokamera" / "lock"
    with lock_path.open("a") as handle:
        fcntl.flock(handle.fileno(), fcntl.LOCK_EX | fcntl.LOCK_NB)

        with pytest.raises(LibraryBusyError):
            library.import_from(camera)

    assert not (library_root / "2026").exists()


def test_import_is_refused_when_the_library_disk_is_too_small(
    card: Path,
    camera: Camera,
    library: Library,
    library_root: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    add_photos(card, 2)
    monkeypatch.setattr(shutil, "disk_usage", lambda _path: DiskUsage(10_000, 9_990, 10))

    with pytest.raises(InsufficientSpaceError):
        library.import_from(camera)

    assert not (library_root / "2026").exists(), "nothing is copied"


def test_unplugged_camera_aborts_with_a_partial_report(
    card: Path, camera: Camera, library: Library, library_root: Path
) -> None:
    add_photos(card, 3)

    def unplug_after_first(done: int, _total: int, _name: str | None) -> None:
        if done == 1:
            shutil.rmtree(card)

    report = library.import_from(camera, on_progress=unplug_after_first)

    assert report.aborted
    assert len(report.imported) == 1
    assert len(report.failures) == 1, "the run stops at the first missing file"
    assert (library_root / "2026" / "2026-12-30" / "2026-12-30_14-30-12.jpg").exists()
    assert list(library_root.rglob("*.part")) == []


def test_interrupted_import_simply_continues_next_time(
    card: Path, camera: Camera, library: Library
) -> None:
    add_photos(card, 3)
    backup = card.parent / "backup"
    shutil.copytree(card, backup)

    def unplug_after_first(done: int, _total: int, _name: str | None) -> None:
        if done == 1:
            shutil.rmtree(card)

    library.import_from(camera, on_progress=unplug_after_first)
    shutil.copytree(backup, card)  # plugged in again

    report = library.import_from(camera)

    assert len(report.known) == 1
    assert len(report.imported) == 2
    assert report.failures == []
