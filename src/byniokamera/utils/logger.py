"""Central logging configuration.

Entry points call :func:`configure_logging` once at startup. Every other module
obtains its logger with ``get_logger(__name__)``.
"""

import logging
import logging.handlers
import sys
from pathlib import Path

DEFAULT_LOG_DIR = Path.home() / "Library" / "Logs" / "BynioKamera"
LOG_FILE_NAME = "byniokamera.log"
_ROOT_LOGGER_NAME = "byniokamera"
_FORMAT = "%(asctime)s %(levelname)-7s %(name)s: %(message)s"


def get_logger(name: str) -> logging.Logger:
    """Return a logger for ``name`` (pass ``__name__``)."""
    return logging.getLogger(name)


def configure_logging(
    *,
    log_dir: Path | None = None,
    console: bool = False,
    level: int = logging.INFO,
) -> Path | None:
    """Configure the ``byniokamera`` logger hierarchy once.

    Adds a rotating file handler in ``log_dir`` (default
    ``~/Library/Logs/BynioKamera``) and, if ``console`` is true, a stderr
    handler for warnings and errors. Returns the log file path, or ``None``
    when the log directory could not be created (logging then goes to stderr
    only). Calling it again replaces the previous handlers.
    """
    root = logging.getLogger(_ROOT_LOGGER_NAME)
    for handler in list(root.handlers):
        root.removeHandler(handler)
        handler.close()
    root.setLevel(level)
    root.propagate = False

    formatter = logging.Formatter(_FORMAT)
    log_path: Path | None = None
    target_dir = log_dir if log_dir is not None else DEFAULT_LOG_DIR
    try:
        target_dir.mkdir(parents=True, exist_ok=True)
        log_path = target_dir / LOG_FILE_NAME
        file_handler = logging.handlers.RotatingFileHandler(
            log_path, maxBytes=1_000_000, backupCount=3, encoding="utf-8"
        )
        file_handler.setFormatter(formatter)
        root.addHandler(file_handler)
    except OSError:
        log_path = None
        console = True

    if console:
        stream_handler = logging.StreamHandler(sys.stderr)
        stream_handler.setLevel(logging.WARNING)
        stream_handler.setFormatter(formatter)
        root.addHandler(stream_handler)
    return log_path
