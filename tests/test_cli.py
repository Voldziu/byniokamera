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
