"""Core façade. Frontends import only from this module."""

from byniokamera.core.camera import (
    DEFAULT_VOLUMES_ROOT,
    camera_at,
    count_media,
    eject,
    find_cameras,
)
from byniokamera.core.config import DEFAULT_LIBRARY, Config, load_config, save_config
from byniokamera.core.errors import (
    BynioKameraError,
    ClearCardRefusedError,
    InsufficientSpaceError,
    LibraryBusyError,
)
from byniokamera.core.library import Library
from byniokamera.core.models import (
    Camera,
    ClearResult,
    ImportReport,
    ProgressCallback,
    ReorganizePlan,
    ReorganizeResult,
    ScanResult,
)

__all__ = [
    "DEFAULT_LIBRARY",
    "DEFAULT_VOLUMES_ROOT",
    "BynioKameraError",
    "Camera",
    "ClearCardRefusedError",
    "ClearResult",
    "Config",
    "ImportReport",
    "InsufficientSpaceError",
    "Library",
    "LibraryBusyError",
    "ProgressCallback",
    "ReorganizePlan",
    "ReorganizeResult",
    "ScanResult",
    "camera_at",
    "count_media",
    "eject",
    "find_cameras",
    "load_config",
    "save_config",
]
