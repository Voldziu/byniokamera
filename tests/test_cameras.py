"""Camera detection: any immediate child of the volumes root with a DCIM directory."""

from pathlib import Path

from byniokamera.core import count_media, find_cameras
from byniokamera.testing.fake_card import build_fake_camera


def test_no_volumes_means_no_camera(volumes: Path) -> None:
    (volumes / "Macintosh HD").mkdir()
    (volumes / "Backup").mkdir()
    (volumes / "Backup" / "Photos").mkdir()

    assert find_cameras(volumes) == []


def test_single_charmera_is_detected(volumes: Path) -> None:
    root = build_fake_camera(volumes)

    (camera,) = find_cameras(volumes)

    assert camera.name == "Untitled"
    assert camera.root == root
    assert camera.dcim == root / "DCIM"


def test_several_cameras_are_listed_by_name_regardless_of_volume_name(volumes: Path) -> None:
    build_fake_camera(volumes, "Untitled")
    build_fake_camera(volumes, "NO NAME")
    (volumes / "Data").mkdir()

    names = [camera.name for camera in find_cameras(volumes)]

    assert names == ["NO NAME", "Untitled"]


def test_missing_volumes_root_means_no_camera(tmp_path: Path) -> None:
    assert find_cameras(tmp_path / "does-not-exist") == []


def test_media_count_ignores_hidden_and_unsupported_files(volumes: Path) -> None:
    root = build_fake_camera(volumes)
    (root / "DCIM" / "PHOTO" / "A.JPG").write_bytes(b"x")
    (root / "DCIM" / "VIDEO" / "B.avi").write_bytes(b"x")
    (root / "DCIM" / "PHOTO" / "._A.JPG").write_bytes(b"x")
    (root / "DCIM" / "PHOTO" / "notes.txt").write_bytes(b"x")

    (camera,) = find_cameras(volumes)

    assert count_media(camera) == 2
