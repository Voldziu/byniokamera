"""Reorganize: register existing Library files and move them into the canonical layout."""

import csv
import fcntl
from datetime import datetime
from pathlib import Path

import pytest

from byniokamera.core import Camera, Library, LibraryBusyError
from byniokamera.testing.fake_card import write_photo, write_video

T = datetime(2026, 12, 30, 14, 30, 12)
CANONICAL = "2026/2026-12-30/2026-12-30_10-00-00.jpg"


def snapshot(root: Path) -> dict[str, bytes]:
    return {
        path.relative_to(root).as_posix(): path.read_bytes()
        for path in root.rglob("*")
        if path.is_file() and ".byniokamera" not in path.relative_to(root).parts
    }


@pytest.fixture
def messy_library(library_root: Path) -> Path:
    """A Library folder with photos copied by hand before BynioKamera existed."""
    old = library_root / "Stare zdjecia"
    write_photo(old / "IMG_0001.JPG", seed=1, birth=T)
    write_photo(old / "kopia" / "IMG_0001 kopia.JPG", seed=1, birth=T)  # duplicate
    write_photo(old / "IMG_0002.jpeg", seed=2, birth=T)  # same second as IMG_0001
    write_video(old / "MOV_0001.AVI", seed=3, birth=datetime(2026, 12, 31, 9, 0, 0))
    write_photo(library_root / CANONICAL, seed=4, birth=datetime(2026, 12, 30, 10, 0, 0))
    (library_root / "Dokumenty").mkdir()
    (library_root / "Dokumenty" / "faktura.pdf").write_bytes(b"%PDF-1.4")
    (library_root / "Stare zdjecia" / "opis.txt").write_text("wakacje")
    return library_root


def test_plan_has_no_side_effects(messy_library: Path) -> None:
    before = snapshot(messy_library)
    library = Library.open(messy_library)

    plan = library.plan_reorganize()

    assert snapshot(messy_library) == before
    assert {(m.source.as_posix(), m.target.as_posix()) for m in plan.moves} == {
        ("Stare zdjecia/IMG_0001.JPG", "2026/2026-12-30/2026-12-30_14-30-12.jpg"),
        ("Stare zdjecia/IMG_0002.jpeg", "2026/2026-12-30/2026-12-30_14-30-12.jpeg"),
        ("Stare zdjecia/MOV_0001.AVI", "2026/2026-12-31/2026-12-31_09-00-00.avi"),
    }
    assert {(m.source.as_posix(), m.target.as_posix()) for m in plan.duplicates} == {
        (
            "Stare zdjecia/kopia/IMG_0001 kopia.JPG",
            "_duplikaty/Stare zdjecia/kopia/IMG_0001 kopia.JPG",
        ),
    }
    assert [entry.path.as_posix() for entry in plan.unchanged] == [CANONICAL]


def test_apply_moves_files_keeps_other_files_and_writes_a_journal(messy_library: Path) -> None:
    before = snapshot(messy_library)
    library = Library.open(messy_library)

    result = library.apply_reorganize(library.plan_reorganize())

    after = snapshot(messy_library)
    assert set(after) == {
        CANONICAL,
        "2026/2026-12-30/2026-12-30_14-30-12.jpg",
        "2026/2026-12-30/2026-12-30_14-30-12.jpeg",
        "2026/2026-12-31/2026-12-31_09-00-00.avi",
        "_duplikaty/Stare zdjecia/kopia/IMG_0001 kopia.JPG",
        "Dokumenty/faktura.pdf",
        "Stare zdjecia/opis.txt",
    }
    assert after["2026/2026-12-30/2026-12-30_14-30-12.jpg"] == before["Stare zdjecia/IMG_0001.JPG"]
    assert after["Stare zdjecia/opis.txt"] == before["Stare zdjecia/opis.txt"]
    assert not (messy_library / "Stare zdjecia" / "kopia").exists(), "emptied folder removed"
    assert (messy_library / "Dokumenty").is_dir()

    assert result.journal is not None
    with result.journal.open(newline="") as handle:
        rows = list(csv.DictReader(handle))
    assert {(row["old_path"], row["new_path"]) for row in rows} == {
        ("Stare zdjecia/IMG_0001.JPG", "2026/2026-12-30/2026-12-30_14-30-12.jpg"),
        ("Stare zdjecia/IMG_0002.jpeg", "2026/2026-12-30/2026-12-30_14-30-12.jpeg"),
        ("Stare zdjecia/MOV_0001.AVI", "2026/2026-12-31/2026-12-31_09-00-00.avi"),
        (
            "Stare zdjecia/kopia/IMG_0001 kopia.JPG",
            "_duplikaty/Stare zdjecia/kopia/IMG_0001 kopia.JPG",
        ),
    }
    assert all(len(row["sha256"]) == 64 for row in rows)
    assert result.journal.parent == messy_library / ".byniokamera" / "journal"


def test_reorganized_files_are_known_to_the_next_import(
    messy_library: Path, card: Path, camera: Camera
) -> None:
    library = Library.open(messy_library)
    library.apply_reorganize(library.plan_reorganize())
    write_photo(card / "DCIM" / "PHOTO" / "DSC_0001.JPG", seed=1, birth=T)  # same as IMG_0001
    write_photo(card / "DCIM" / "PHOTO" / "DSC_0002.JPG", seed=4, birth=T)  # the canonical one

    report = library.import_from(camera)

    assert report.imported == []
    assert len(report.known) == 2


def test_reorganize_is_idempotent(messy_library: Path) -> None:
    library = Library.open(messy_library)
    library.apply_reorganize(library.plan_reorganize())

    plan = library.plan_reorganize()

    assert plan.moves == []
    assert plan.duplicates == []
    assert len(plan.unchanged) == 4


def test_imported_library_needs_no_reorganizing(
    card: Path, camera: Camera, library: Library
) -> None:
    write_photo(card / "DCIM" / "PHOTO" / "A.JPG", seed=1, birth=T)
    write_photo(card / "DCIM" / "PHOTO" / "B.JPG", seed=2, birth=T)
    write_video(card / "DCIM" / "VIDEO" / "C.AVI", seed=3, birth=T)
    library.import_from(camera)

    plan = library.plan_reorganize()

    assert plan.moves == []
    assert plan.duplicates == []
    assert len(plan.unchanged) == 3


def test_rebuild_never_forgets_deleted_files(card: Path, camera: Camera, library: Library) -> None:
    write_photo(card / "DCIM" / "PHOTO" / "A.JPG", seed=1, birth=T)
    (imported,) = library.import_from(camera).imported
    imported.library_path.unlink()

    library.apply_reorganize(library.plan_reorganize())
    report = library.import_from(camera)

    assert report.imported == []
    assert len(report.known) == 1


def test_apply_is_refused_while_the_library_is_locked(messy_library: Path) -> None:
    library = Library.open(messy_library)
    plan = library.plan_reorganize()
    before = snapshot(messy_library)
    with (messy_library / ".byniokamera" / "lock").open("a") as handle:
        fcntl.flock(handle.fileno(), fcntl.LOCK_EX | fcntl.LOCK_NB)

        with pytest.raises(LibraryBusyError):
            library.apply_reorganize(plan)

    assert snapshot(messy_library) == before


def test_files_that_swap_names_are_reorganized_without_loss(library_root: Path) -> None:
    # Two files each sitting at the other's canonical name.
    early = datetime(2026, 5, 1, 8, 0, 0, 100_000)
    late = datetime(2026, 5, 1, 8, 0, 0, 900_000)
    day = library_root / "2026" / "2026-05-01"
    write_photo(day / "2026-05-01_08-00-00.jpg", seed=1, birth=late)
    write_photo(day / "2026-05-01_08-00-00_2.jpg", seed=2, birth=early)
    before = snapshot(library_root)
    library = Library.open(library_root)

    library.apply_reorganize(library.plan_reorganize())

    after = snapshot(library_root)
    assert after == {
        "2026/2026-05-01/2026-05-01_08-00-00.jpg": before[
            "2026/2026-05-01/2026-05-01_08-00-00_2.jpg"
        ],
        "2026/2026-05-01/2026-05-01_08-00-00_2.jpg": before[
            "2026/2026-05-01/2026-05-01_08-00-00.jpg"
        ],
    }


def test_uppercase_extension_is_lowercased_in_place(library_root: Path) -> None:
    day = library_root / "2026" / "2026-12-30"
    write_photo(day / "2026-12-30_14-30-12.JPG", seed=1, birth=T)
    content = (day / "2026-12-30_14-30-12.JPG").read_bytes()
    library = Library.open(library_root)

    library.apply_reorganize(library.plan_reorganize())

    assert set(snapshot(library_root)) == {"2026/2026-12-30/2026-12-30_14-30-12.jpg"}
    assert [p.name for p in day.iterdir()] == ["2026-12-30_14-30-12.jpg"]
    assert (day / "2026-12-30_14-30-12.jpg").read_bytes() == content


def test_target_taken_after_planning_is_reported_not_overwritten(library_root: Path) -> None:
    write_photo(library_root / "Stare" / "IMG_0001.JPG", seed=1, birth=T)
    library = Library.open(library_root)
    plan = library.plan_reorganize()
    (move,) = plan.moves
    intruder = library_root / move.target
    intruder.parent.mkdir(parents=True)
    intruder.write_bytes(b"appeared after planning")

    result = library.apply_reorganize(plan)

    assert intruder.read_bytes() == b"appeared after planning"
    assert len(result.failures) == 1
    assert len(snapshot(library_root)) == 2, "nothing was lost or overwritten"
    assert (library_root / "Stare" / "IMG_0001.JPG").exists(), "left in place, not renamed"


def test_chain_behind_a_blocked_target_terminates(library_root: Path) -> None:
    # B wants A's spot; A wants a spot taken by a file that appears after planning.
    day = library_root / "2026" / "2026-05-01"
    write_photo(
        day / "2026-05-01_08-00-00.jpg", seed=1, birth=datetime(2026, 5, 1, 8, 0, 0, 900_000)
    )
    write_photo(day / "x.jpg", seed=2, birth=datetime(2026, 5, 1, 8, 0, 0, 100_000))
    library = Library.open(library_root)
    plan = library.plan_reorganize()
    (day / "2026-05-01_08-00-00_2.jpg").write_bytes(b"intruder")

    result = library.apply_reorganize(plan)

    assert len(result.failures) == 2
    assert (day / "2026-05-01_08-00-00_2.jpg").read_bytes() == b"intruder"
    assert len(snapshot(library_root)) == 3
