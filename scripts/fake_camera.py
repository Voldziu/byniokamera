"""Create and mount a fake Kodak Charmera: a FAT32 disk image mounted at /Volumes/Untitled.

Usage:
    uv run python scripts/fake_camera.py create [--image PATH] [--detach]
    uv run python scripts/fake_camera.py attach [--image PATH]
    uv run python scripts/fake_camera.py detach

``create`` makes a fresh image with DCIM/PHOTO and DCIM/VIDEO filled with sample
photos (valid, missing and malformed EXIF; implausible creation dates), real AVI
files, a duplicate in a nested folder, an unsupported file and macOS junk files.
"""

import argparse
import shutil
import subprocess
import sys
from pathlib import Path

from byniokamera.testing.fake_card import populate_sample_card

MOUNT_POINT = Path("/Volumes/Untitled")
DEFAULT_IMAGE = Path("build") / "fake-charmera.dmg"
IMAGE_SIZE = "64m"


def _hdiutil(*args: str) -> str:
    hdiutil = shutil.which("hdiutil") or "/usr/bin/hdiutil"
    result = subprocess.run([hdiutil, *args], check=True, capture_output=True, text=True)
    return result.stdout


def attach(image: Path) -> None:
    if MOUNT_POINT.exists():
        sys.exit(f"{MOUNT_POINT} already exists; detach it first.")
    # macOS would mount the FAT volume as "UNTITLED" or "NO NAME"; an explicit
    # mount point reproduces the Charmera's /Volumes/Untitled.
    _hdiutil("attach", "-mountpoint", str(MOUNT_POINT), str(image))
    print(f"Mounted {image} at {MOUNT_POINT}")


def detach() -> None:
    if not MOUNT_POINT.exists():
        print(f"{MOUNT_POINT} is not mounted.")
        return
    _hdiutil("detach", str(MOUNT_POINT))
    print(f"Detached {MOUNT_POINT}")


def create(image: Path, *, keep_mounted: bool) -> None:
    image.unlink(missing_ok=True)
    image.parent.mkdir(parents=True, exist_ok=True)
    _hdiutil(
        "create",
        "-size",
        IMAGE_SIZE,
        "-fs",
        "MS-DOS FAT32",
        "-volname",
        "UNTITLED",
        "-layout",
        "MBRSPUD",
        str(image),
    )
    attach(image)
    for line in populate_sample_card(MOUNT_POINT):
        print(f"  {line}")
    if not keep_mounted:
        detach()


def main() -> int:
    parser = argparse.ArgumentParser(description="Fake Kodak Charmera disk image.")
    commands = parser.add_subparsers(dest="command", required=True)
    create_cmd = commands.add_parser("create", help="create, fill and mount a fresh image")
    create_cmd.add_argument("--image", type=Path, default=DEFAULT_IMAGE)
    create_cmd.add_argument("--detach", action="store_true", help="detach after filling")
    attach_cmd = commands.add_parser("attach", help="mount an existing image")
    attach_cmd.add_argument("--image", type=Path, default=DEFAULT_IMAGE)
    commands.add_parser("detach", help=f"unmount {MOUNT_POINT}")
    args = parser.parse_args()

    if args.command == "create":
        create(args.image, keep_mounted=not args.detach)
    elif args.command == "attach":
        attach(args.image)
    else:
        detach()
    return 0


if __name__ == "__main__":
    sys.exit(main())
