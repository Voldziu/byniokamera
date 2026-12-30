"""Clearing the Card: classify every file inside DCIM, then delete what the plan says."""

import os
from collections.abc import Iterator
from pathlib import Path

from byniokamera.core import fsutil
from byniokamera.core.index import Index
from byniokamera.core.media import is_media
from byniokamera.core.models import (
    Camera,
    ClearItem,
    ClearPlan,
    ClearResult,
    ClearStatus,
    ProgressCallback,
)
from byniokamera.utils.logger import get_logger

logger = get_logger(__name__)


def _all_files(dcim: Path) -> Iterator[tuple[Path, bool]]:
    """Yield (path, is_junk) for every regular file under ``dcim``, hidden ones included."""
    for directory, dirnames, filenames in os.walk(dcim):
        current = Path(directory)
        dirnames.sort()
        hidden_dir = any(part.startswith(".") for part in current.relative_to(dcim).parts)
        for name in sorted(filenames):
            path = current / name
            if path.is_symlink() or not path.is_file():
                continue
            yield path, hidden_dir or name.startswith(".")


def plan(
    camera: Camera, index: Index, *, everything: bool, on_progress: ProgressCallback
) -> ClearPlan:
    """Classify every file in the Camera's DCIM; hash media against the Index."""
    files = list(_all_files(camera.dcim))
    media_total = sum(1 for path, junk in files if not junk and is_media(path))
    items: list[ClearItem] = []
    done = 0
    for path, junk in files:
        if junk:
            items.append(ClearItem(path, ClearStatus.JUNK))
        elif is_media(path):
            on_progress(done, media_total, path.name)
            done += 1
            digest = fsutil.sha256_of(path)
            status = ClearStatus.KNOWN if index.contains(digest) else ClearStatus.NOT_IMPORTED
            items.append(ClearItem(path, status, digest))
        else:
            items.append(ClearItem(path, ClearStatus.SKIPPED))
    on_progress(media_total, media_total, None)
    result = ClearPlan(camera=camera, items=tuple(items), everything=everything)
    logger.info(
        "Clear plan for %s (everything=%s): %d to delete, %d to keep",
        camera.root,
        everything,
        len(result.to_delete),
        len(result.to_keep),
    )
    return result


def apply(plan_: ClearPlan, index: Index) -> ClearResult:
    """Delete the planned files. The caller holds the Library lock."""
    result = ClearResult(kept=list(plan_.to_keep))
    for item in plan_.to_delete:
        # Re-check Known files: a normal clear never deletes anything the Index lacks.
        if (
            not plan_.everything
            and item.status is ClearStatus.KNOWN
            and (item.sha256 is None or not index.contains(item.sha256))
        ):
            result.kept.append(ClearItem(item.path, ClearStatus.NOT_IMPORTED, item.sha256))
            continue
        try:
            item.path.unlink()
        except FileNotFoundError:
            continue  # e.g. an AppleDouble file macOS removed together with its photo
        except OSError:
            logger.exception("Could not delete %s", item.path)
            result.kept.append(item)
            continue
        logger.info("Deleted %s (%s)", item.path, item.status.value)
        result.deleted.append(item)
    logger.info("Cleared card: %d deleted, %d kept", len(result.deleted), len(result.kept))
    return result
