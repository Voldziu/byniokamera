"""CLI smoke test: import from a fake camera directory into a temporary Library."""

from datetime import datetime
from pathlib import Path

import pytest

from byniokamera.cli import main
from byniokamera.testing.fake_card import write_photo


def test_cli_imports_from_a_fake_camera(
    card: Path, library_root: Path, tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    write_photo(card / "DCIM" / "PHOTO" / "DSC_0001.JPG", seed=1, birth=datetime(2026, 12, 30, 14))
    (card / "DCIM" / "PHOTO" / "notes.txt").write_text("x")

    exit_code = main(
        [
            "--log-dir",
            str(tmp_path / "logs"),
            "import",
            "--source",
            str(card),
            "--library",
            str(library_root),
            "--clear-card",
            "--no-eject",
        ]
    )

    output = capsys.readouterr().out
    assert exit_code == 0
    assert "Nowe: 1, już były: 0, pominięte: 1" in output
    assert (library_root / "2026" / "2026-12-30" / "2026-12-30_14-00-00.jpg").is_file()
    assert not (card / "DCIM" / "PHOTO" / "DSC_0001.JPG").exists(), "card was cleared"
    assert (card / "DCIM" / "PHOTO" / "notes.txt").exists()


@pytest.fixture
def imported_card(card: Path, library_root: Path, tmp_path: Path) -> Path:
    write_photo(card / "DCIM" / "PHOTO" / "OLD.JPG", seed=1, birth=datetime(2026, 12, 30, 14))
    log_dir = str(tmp_path / "logs")
    args = ["--log-dir", log_dir, "import", "--source", str(card), "--library", str(library_root)]
    assert main([*args, "--no-clear-card", "--no-eject"]) == 0
    write_photo(card / "DCIM" / "PHOTO" / "NEW.JPG", seed=2, birth=datetime(2026, 12, 30, 15))
    (card / "DCIM" / "PHOTO" / "notes.txt").write_text("x")
    return card


def test_cli_clear_deletes_only_known_files(
    imported_card: Path, library_root: Path, tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    capsys.readouterr()
    common = ["--source", str(imported_card), "--library", str(library_root)]

    exit_code = main(["--log-dir", str(tmp_path / "logs"), "clear", *common, "--yes"])

    output = capsys.readouterr().out
    assert exit_code == 0
    assert "Usunięto z karty: 1" in output
    remaining = {p.name for p in (imported_card / "DCIM" / "PHOTO").iterdir()}
    assert remaining == {"NEW.JPG", "notes.txt"}


def test_cli_clear_all_empties_dcim(
    imported_card: Path, library_root: Path, tmp_path: Path
) -> None:
    common = ["--source", str(imported_card), "--library", str(library_root)]

    exit_code = main(["--log-dir", str(tmp_path / "logs"), "clear", *common, "--all", "--yes"])

    assert exit_code == 0
    assert list((imported_card / "DCIM" / "PHOTO").iterdir()) == []
    assert (imported_card / "DCIM" / "VIDEO").is_dir()


def test_cli_clear_without_yes_on_a_pipe_deletes_nothing(
    imported_card: Path, library_root: Path, tmp_path: Path
) -> None:
    common = ["--source", str(imported_card), "--library", str(library_root)]

    main(["--log-dir", str(tmp_path / "logs"), "clear", *common])

    assert (imported_card / "DCIM" / "PHOTO" / "OLD.JPG").exists()
