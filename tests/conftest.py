"""Shared fixtures: a fake ``/Volumes`` with one Charmera, and an empty Library."""

from pathlib import Path

import pytest

from byniokamera.core import Camera, Library, find_cameras
from byniokamera.testing.fake_card import build_fake_camera


@pytest.fixture
def volumes(tmp_path: Path) -> Path:
    root = tmp_path / "Volumes"
    root.mkdir()
    return root


@pytest.fixture
def card(volumes: Path) -> Path:
    """Root of the fake Card volume (``<tmp>/Volumes/Untitled``)."""
    return build_fake_camera(volumes)


@pytest.fixture
def camera(card: Path, volumes: Path) -> Camera:
    (found,) = find_cameras(volumes)
    assert found.root == card
    return found


@pytest.fixture
def library_root(tmp_path: Path) -> Path:
    return tmp_path / "Library"


@pytest.fixture
def library(library_root: Path) -> Library:
    return Library.open(library_root)
