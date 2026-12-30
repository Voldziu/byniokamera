"""The Library façade: the single entry point used by the CLI and the GUI."""

from pathlib import Path

from byniokamera.utils.logger import get_logger

logger = get_logger(__name__)

STATE_DIR_NAME = ".byniokamera"


class Library:
    """A destination folder plus its Index."""

    def __init__(self, root: Path) -> None:
        self.root = root
        self.state_dir = root / STATE_DIR_NAME

    @classmethod
    def open(cls, root: Path) -> "Library":
        """Open (creating if needed) the Library at ``root``."""
        root = root.expanduser().resolve()
        library = cls(root)
        library.state_dir.mkdir(parents=True, exist_ok=True)
        logger.info("Opened library %s", root)
        return library
