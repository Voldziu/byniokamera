"""User configuration: where the Library lives. A missing file means first run."""

import json
import os
from dataclasses import dataclass
from pathlib import Path

from byniokamera.utils.logger import get_logger

logger = get_logger(__name__)

CONFIG_DIR_ENV = "BYNIOKAMERA_CONFIG_DIR"
DEFAULT_CONFIG_DIR = Path.home() / "Library" / "Application Support" / "BynioKamera"
DEFAULT_LIBRARY = Path.home() / "Pictures" / "BynioKamera"
CONFIG_FILE_NAME = "config.json"


@dataclass(frozen=True)
class Config:
    library: Path


def config_path(config_dir: Path | None = None) -> Path:
    directory = config_dir or Path(os.environ.get(CONFIG_DIR_ENV, DEFAULT_CONFIG_DIR))
    return directory / CONFIG_FILE_NAME


def load_config(config_dir: Path | None = None) -> Config | None:
    """Return the saved configuration, or ``None`` on first run (or if unreadable)."""
    path = config_path(config_dir)
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
        return Config(library=Path(data["library"]))
    except FileNotFoundError:
        return None
    except (OSError, ValueError, KeyError, TypeError):
        logger.exception("Unreadable config %s; treating as first run", path)
        return None


def save_config(config: Config, config_dir: Path | None = None) -> None:
    path = config_path(config_dir)
    path.parent.mkdir(parents=True, exist_ok=True)
    temporary = path.with_suffix(".tmp")
    temporary.write_text(
        json.dumps({"library": str(config.library)}, indent=2) + "\n", encoding="utf-8"
    )
    temporary.replace(path)
    logger.info("Saved config: library=%s", config.library)
