"""Render the app icon and convert it to .icns with macOS's built-in iconutil.

Usage: uv run python scripts/make_icon.py [OUTPUT.icns]   (default: build/BynioKamera.icns)
"""

import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

from byniokamera.icon import draw_icon

# (points, scale) pairs required by iconutil.
_SIZES = [
    (16, 1),
    (16, 2),
    (32, 1),
    (32, 2),
    (128, 1),
    (128, 2),
    (256, 1),
    (256, 2),
    (512, 1),
    (512, 2),
]


def make_icns(output: Path) -> Path:
    iconutil = shutil.which("iconutil") or "/usr/bin/iconutil"
    master = draw_icon(1024)
    with tempfile.TemporaryDirectory() as temporary:
        iconset = Path(temporary) / "BynioKamera.iconset"
        iconset.mkdir()
        for points, scale in _SIZES:
            suffix = "@2x" if scale == 2 else ""
            pixels = points * scale
            master.resize((pixels, pixels)).save(iconset / f"icon_{points}x{points}{suffix}.png")
        output.parent.mkdir(parents=True, exist_ok=True)
        subprocess.run([iconutil, "-c", "icns", str(iconset), "-o", str(output)], check=True)
    return output


def main() -> int:
    output = Path(sys.argv[1]) if len(sys.argv) > 1 else Path("build") / "BynioKamera.icns"
    print(make_icns(output))
    return 0


if __name__ == "__main__":
    sys.exit(main())
