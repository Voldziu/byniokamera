"""Camera detection and ejection."""

import shutil
import subprocess
from pathlib import Path

from byniokamera.core.media import is_media, iter_visible_files
from byniokamera.core.models import Camera
from byniokamera.utils.logger import get_logger

logger = get_logger(__name__)

DEFAULT_VOLUMES_ROOT = Path("/Volumes")
_DCIM = "DCIM"


def find_cameras(volumes_root: Path = DEFAULT_VOLUMES_ROOT) -> list[Camera]:
    """Return every immediate child of ``volumes_root`` that has a ``DCIM`` directory.

    Volume names are not checked. Results are sorted by name.
    """
    try:
        children = sorted(volumes_root.iterdir(), key=lambda path: path.name)
    except OSError:
        return []
    cameras: list[Camera] = []
    for child in children:
        try:
            dcim = child / _DCIM
            if child.is_dir() and dcim.is_dir():
                cameras.append(Camera(name=child.name, root=child, dcim=dcim))
        except OSError:
            continue
    return cameras


def count_media(camera: Camera) -> int:
    """Number of candidate photos and videos on the Camera (for the status line)."""
    try:
        return sum(1 for path in iter_visible_files(camera.dcim) if is_media(path))
    except OSError:
        return 0


def camera_at(path: Path) -> Camera | None:
    """Build a Camera from a volume root or a ``DCIM`` directory given explicitly."""
    if path.name.upper() == _DCIM and path.is_dir():
        return Camera(name=path.parent.name, root=path.parent, dcim=path)
    dcim = path / _DCIM
    if dcim.is_dir():
        return Camera(name=path.name, root=path, dcim=dcim)
    return None


def eject(camera: Camera) -> bool:
    """Eject the Camera's volume with ``diskutil``. Returns ``True`` on success."""
    diskutil = shutil.which("diskutil") or "/usr/sbin/diskutil"
    try:
        result = subprocess.run(
            [diskutil, "eject", str(camera.root)],
            capture_output=True,
            text=True,
            timeout=60,
            check=False,
        )
    except (OSError, subprocess.SubprocessError):
        logger.exception("Eject of %s failed", camera.root)
        return False
    if result.returncode != 0:
        logger.warning("Eject of %s failed: %s", camera.root, result.stderr.strip())
        return False
    logger.info("Ejected %s", camera.root)
    return True
