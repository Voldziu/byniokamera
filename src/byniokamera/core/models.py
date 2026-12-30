"""Value objects exchanged through the core façade."""

from dataclasses import dataclass
from pathlib import Path


@dataclass(frozen=True)
class Camera:
    """A mounted volume containing a ``DCIM`` directory."""

    name: str
    root: Path
    dcim: Path
