"""Clear camera on demand: plan_clear / apply_clear, normal and full clear."""

import fcntl
import shutil
from datetime import datetime, timedelta
from pathlib import Path

import pytest

from byniokamera.core import (
    Camera,
    ClearStatus,
    Library,
    LibraryBusyError,
    LibraryUnavailableError,
)
from byniokamera.testing.fake_card import write_photo, write_video

T = datetime(2026, 12, 30, 14, 30, 12)


def card_files(card: Path) -> set[str]:
    return {p.relative_to(card).as_posix() for p in card.rglob("*") if p.is_file()}


@pytest.fixture
def mixed_card(card: Path, camera: Camera, library: Library) -> Path:
    """A Card with imported, deliberately deleted, never imported and unsupported files."""
    photos = card / "DCIM" / "PHOTO"
    write_photo(photos / "OLD_1.JPG", seed=1, birth=T)
    write_photo(photos / "OLD_2.JPG", seed=2, birth=T + timedelta(minutes=1))
    write_video(card / "DCIM" / "VIDEO" / "OLD_3.AVI", seed=3, birth=T + timedelta(minutes=2))
    report = library.import_from(camera)
    deleted_copy = next(i for i in report.imported if i.source.path.name == "OLD_2.JPG")
    deleted_copy.library_path.unlink()  # the user deleted this bad shot from the Library
    # Taken after the import: never imported.
    write_photo(photos / "NEW_1.JPG", seed=10, birth=T + timedelta(hours=1))
    write_video(card / "DCIM" / "VIDEO" / "NEW_2.AVI", seed=11, birth=T + timedelta(hours=2))
    (card / "DCIM" / "MISC").mkdir()
    (card / "DCIM" / "MISC" / "settings.txt").write_text("firmware=1.0")
    (photos / "._OLD_1.JPG").write_bytes(b"AppleDouble")
    (photos / ".DS_Store").write_bytes(b"Bud1")
    (card / "README.TXT").write_text("outside DCIM")
    return card


def test_normal_plan_counts_files_and_touches_nothing(
    mixed_card: Path, camera: Camera, library: Library
) -> None:
    before = card_files(mixed_card)

    plan = library.plan_clear(camera)

    assert card_files(mixed_card) == before
    assert plan.count(ClearStatus.KNOWN) == 3
    assert plan.count(ClearStatus.NOT_IMPORTED) == 2
    assert plan.count(ClearStatus.SKIPPED) == 1
    assert plan.count(ClearStatus.JUNK) == 2
    assert sorted(item.path.name for item in plan.to_delete) == [
        "OLD_1.JPG",
        "OLD_2.JPG",
        "OLD_3.AVI",
    ]
    assert sorted((item.path.name, item.status) for item in plan.to_keep) == [
        ("NEW_1.JPG", ClearStatus.NOT_IMPORTED),
        ("NEW_2.AVI", ClearStatus.NOT_IMPORTED),
        ("settings.txt", ClearStatus.SKIPPED),
    ]
    assert not plan.needs_destructive_confirmation


def test_normal_clear_deletes_known_files_and_keeps_the_rest(
    mixed_card: Path, camera: Camera, library: Library
) -> None:
    result = library.apply_clear(library.plan_clear(camera))

    assert len(result.deleted) == 3
    assert card_files(mixed_card) == {
        "README.TXT",
        "DCIM/PHOTO/NEW_1.JPG",
        "DCIM/VIDEO/NEW_2.AVI",
        "DCIM/MISC/settings.txt",
        "DCIM/PHOTO/._OLD_1.JPG",
        "DCIM/PHOTO/.DS_Store",
    }
    assert sorted(item.path.name for item in result.kept) == [
        "NEW_1.JPG",
        "NEW_2.AVI",
        "settings.txt",
    ]


@pytest.mark.usefixtures("mixed_card")
def test_full_plan_includes_everything_inside_dcim(camera: Camera, library: Library) -> None:
    plan = library.plan_clear(camera, everything=True)

    assert len(plan.to_delete) == 8
    assert plan.to_keep == []
    assert plan.needs_destructive_confirmation
    assert plan.count(ClearStatus.NOT_IMPORTED) == 2


@pytest.mark.usefixtures("mixed_card")
def test_both_views_come_from_one_scan(camera: Camera, library: Library) -> None:
    plan = library.plan_clear(camera)

    full = plan.with_everything(everything=True)

    assert len(full.to_delete) == 8
    assert len(full.with_everything(everything=False).to_delete) == 3


def test_full_clear_keeps_folders_and_everything_outside_dcim(
    mixed_card: Path, camera: Camera, library: Library
) -> None:
    result = library.apply_clear(library.plan_clear(camera, everything=True))

    assert card_files(mixed_card) == {"README.TXT"}
    assert result.kept == []
    for folder in ("PHOTO", "VIDEO", "MISC"):
        assert (mixed_card / "DCIM" / folder).is_dir()


def test_full_clear_of_imported_media_needs_no_extra_warning(
    card: Path, camera: Camera, library: Library
) -> None:
    write_photo(card / "DCIM" / "PHOTO" / "A.JPG", seed=1, birth=T)
    library.import_from(camera)
    (card / "DCIM" / "PHOTO" / "notes.txt").write_text("x")

    plan = library.plan_clear(camera, everything=True)

    assert len(plan.to_delete) == 2
    assert not plan.needs_destructive_confirmation


def test_file_disappearing_between_plan_and_apply_is_tolerated(
    mixed_card: Path, camera: Camera, library: Library
) -> None:
    plan = library.plan_clear(camera)
    (mixed_card / "DCIM" / "PHOTO" / "OLD_1.JPG").unlink()

    result = library.apply_clear(plan)

    assert sorted(item.path.name for item in result.deleted) == ["OLD_2.JPG", "OLD_3.AVI"]
    assert not (mixed_card / "DCIM" / "VIDEO" / "OLD_3.AVI").exists()


def test_clearing_needs_the_library(
    mixed_card: Path, camera: Camera, library: Library, library_root: Path
) -> None:
    plan = library.plan_clear(camera, everything=True)
    shutil.rmtree(library_root)
    before = card_files(mixed_card)

    with pytest.raises(LibraryUnavailableError):
        library.plan_clear(camera)
    with pytest.raises(LibraryUnavailableError):
        library.apply_clear(plan)

    assert card_files(mixed_card) == before


def test_clearing_respects_the_library_lock(
    mixed_card: Path, camera: Camera, library: Library, library_root: Path
) -> None:
    plan = library.plan_clear(camera)
    before = card_files(mixed_card)
    with (library_root / ".byniokamera" / "lock").open("a") as handle:
        fcntl.flock(handle.fileno(), fcntl.LOCK_EX | fcntl.LOCK_NB)

        with pytest.raises(LibraryBusyError):
            library.apply_clear(plan)

    assert card_files(mixed_card) == before


def test_opening_a_missing_library_without_creating_it_fails(tmp_path: Path) -> None:
    with pytest.raises(LibraryUnavailableError):
        Library.open(tmp_path / "Disconnected disk" / "Photos", create=False)

    assert not (tmp_path / "Disconnected disk").exists()
