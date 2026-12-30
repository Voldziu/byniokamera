"""Canonical Library layout: ``YYYY/YYYY-MM-DD/YYYY-MM-DD_HH-MM-SS[_N].ext``."""

from collections.abc import Iterator
from datetime import datetime
from pathlib import PurePosixPath


def canonical_dir(when: datetime) -> PurePosixPath:
    return PurePosixPath(f"{when:%Y}", f"{when:%Y-%m-%d}")


def canonical_stem(when: datetime) -> str:
    return f"{when:%Y-%m-%d_%H-%M-%S}"


def candidate_names(stem: str, extension: str) -> Iterator[str]:
    """Yield ``stem.ext``, ``stem_2.ext``, ``stem_3.ext``... with a lowercase extension."""
    suffix = extension.lower()
    yield f"{stem}{suffix}"
    number = 2
    while True:
        yield f"{stem}_{number}{suffix}"
        number += 1


def candidate_paths(when: datetime, extension: str) -> Iterator[PurePosixPath]:
    """Yield Library-relative canonical paths for a file captured at ``when``."""
    directory = canonical_dir(when)
    for name in candidate_names(canonical_stem(when), extension):
        yield directory / name
