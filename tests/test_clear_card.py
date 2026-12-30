"""Clear card: delete from the Card only what is verifiably in the Library."""

from datetime import datetime, timedelta
from pathlib import Path

import pytest

from byniokamera.core import Camera, ClearCardRefusedError, Library
from byniokamera.testing.fake_card import write_photo, write_video

T = datetime(2026, 12, 30, 14, 30, 12)


def card_files(card: Path) -> set[str]:
    return {p.relative_to(card).as_posix() for p in card.rglob("*") if p.is_file()}


def test_clear_card_deletes_imported_and_known_files_but_keeps_skipped_ones(
    card: Path, camera: Camera, library: Library
) -> None:
    write_photo(card / "DCIM" / "PHOTO" / "DSC_0001.JPG", seed=1, birth=T)
    write_video(card / "DCIM" / "VIDEO" / "VID_0001.AVI", seed=2, birth=T + timedelta(minutes=1))
    (card / "DCIM" / "PHOTO" / "notes.txt").write_text("not media")
    library.import_from(camera)
    # A second, identical copy appears (e.g. the card was not cleared last time).
    write_photo(card / "DCIM" / "100MEDIA" / "DSC_0001.JPG", seed=1, birth=T)
    report = library.import_from(camera)

    result = library.clear_card(report)

    assert card_files(card) == {"DCIM/PHOTO/notes.txt"}
    assert len(result.deleted) == 3
    assert result.kept == []
    assert (card / "DCIM" / "VIDEO").is_dir(), "directories are never deleted"


def test_files_whose_library_copy_is_missing_or_damaged_stay_on_the_card(
    card: Path, camera: Camera, library: Library
) -> None:
    write_photo(card / "DCIM" / "PHOTO" / "DELETED.JPG", seed=1, birth=T)
    write_photo(card / "DCIM" / "PHOTO" / "DAMAGED.JPG", seed=2, birth=T + timedelta(hours=1))
    write_photo(card / "DCIM" / "PHOTO" / "FINE.JPG", seed=3, birth=T + timedelta(hours=2))
    first = library.import_from(camera)
    by_name = {item.source.path.name: item.library_path for item in first.imported}
    by_name["DELETED.JPG"].unlink()  # deliberately deleted by the user
    by_name["DAMAGED.JPG"].write_bytes(b"truncated")
    report = library.import_from(camera)

    result = library.clear_card(report)

    assert sorted(path.name for path in result.kept) == ["DAMAGED.JPG", "DELETED.JPG"]
    assert [path.name for path in result.deleted] == ["FINE.JPG"]
    assert card_files(card) == {"DCIM/PHOTO/DAMAGED.JPG", "DCIM/PHOTO/DELETED.JPG"}


def test_clear_card_is_refused_when_the_import_had_failures(
    card: Path, camera: Camera, library: Library
) -> None:
    write_photo(card / "DCIM" / "PHOTO" / "DSC_0001.JPG", seed=1, birth=T)
    unreadable = write_photo(
        card / "DCIM" / "PHOTO" / "DSC_0002.JPG", seed=2, birth=T + timedelta(minutes=1)
    )
    unreadable.chmod(0o000)
    try:
        report = library.import_from(camera)
        assert len(report.failures) == 1

        with pytest.raises(ClearCardRefusedError):
            library.clear_card(report)
    finally:
        unreadable.chmod(0o644)

    assert card_files(card) == {"DCIM/PHOTO/DSC_0001.JPG", "DCIM/PHOTO/DSC_0002.JPG"}
