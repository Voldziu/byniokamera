"""Reorganize: register existing Library files and move them into the canonical layout."""

import csv
from collections.abc import Callable, Iterator
from contextlib import contextmanager
from datetime import datetime
from pathlib import Path, PurePosixPath
from typing import TextIO

from byniokamera.core import fsutil
from byniokamera.core.index import Index, IndexEntry
from byniokamera.core.media import describe, is_media, iter_visible_files
from byniokamera.core.models import (
    FailedFile,
    LibraryFile,
    PlannedMove,
    ProgressCallback,
    ReorganizePlan,
    ReorganizeResult,
)
from byniokamera.core.naming import candidate_paths
from byniokamera.utils.logger import get_logger

logger = get_logger(__name__)

DUPLICATES_DIR = "_duplikaty"
JOURNAL_COLUMNS = ("old_path", "new_path", "sha256")
_FINDER_JUNK = ".DS_Store"


def _key(path: PurePosixPath) -> str:
    """APFS is case-insensitive by default: compare paths case-folded."""
    return path.as_posix().casefold()


def plan(root: Path, state_dir_name: str, on_progress: ProgressCallback) -> ReorganizePlan:
    """Hash every media file in the Library and work out where it belongs."""
    paths = [
        path
        for path in iter_visible_files(
            root, exclude_top=frozenset({state_dir_name, DUPLICATES_DIR})
        )
        if is_media(path)
    ]
    files: list[LibraryFile] = []
    for done, path in enumerate(paths):
        on_progress(done, len(paths), path.name)
        media = describe(path, root)
        files.append(
            LibraryFile(
                path=PurePosixPath(media.relative_path),
                sha256=fsutil.sha256_of(path),
                size=media.size,
                capture_time=media.capture_time,
                capture_source=media.capture_source,
            )
        )
    on_progress(len(paths), len(paths), None)
    files.sort(key=lambda item: (item.capture_time, item.path.as_posix()))

    managed = {_key(item.path) for item in files}
    reserved: set[str] = set()

    def is_free(candidate: PurePosixPath) -> bool:
        key = _key(candidate)
        if key in reserved:
            return False
        return key in managed or not (root / candidate).exists()

    result = ReorganizePlan()
    seen: set[str] = set()
    canonical: list[LibraryFile] = []
    for item in files:
        if item.sha256 in seen:
            target = _first_free(
                is_free, _duplicate_candidates(PurePosixPath(DUPLICATES_DIR) / item.path)
            )
            reserved.add(_key(target))
            result.duplicates.append(PlannedMove(item, target))
        else:
            seen.add(item.sha256)
            canonical.append(item)
    for item in canonical:
        target = _first_free(is_free, candidate_paths(item.capture_time, item.path.suffix))
        reserved.add(_key(target))
        if target == item.path:
            result.unchanged.append(item)
        else:
            result.moves.append(PlannedMove(item, target))
    logger.info(
        "Reorganize plan: %d moves, %d duplicates, %d unchanged",
        len(result.moves),
        len(result.duplicates),
        len(result.unchanged),
    )
    return result


def _duplicate_candidates(path: PurePosixPath) -> Iterator[PurePosixPath]:
    """``path`` itself, then ``stem_2.ext``, ``stem_3.ext``... (original name kept)."""
    yield path
    number = 2
    while True:
        yield path.parent / f"{path.stem}_{number}{path.suffix}"
        number += 1


def _first_free(
    is_free: Callable[[PurePosixPath], bool], candidates: Iterator[PurePosixPath]
) -> PurePosixPath:
    for candidate in candidates:
        if is_free(candidate):
            return candidate
    raise AssertionError("unreachable: candidate names are infinite")


class _Applier:
    """Performs a plan inside the Library lock."""

    def __init__(self, root: Path, journal_dir: Path, index: Index) -> None:
        self.root = root
        self.journal_dir = journal_dir
        self.index = index
        self.result = ReorganizeResult()
        self._journal_handle: TextIO | None = None
        self._journal: csv.DictWriter[str] | None = None
        self._vacated: set[Path] = set()

    @contextmanager
    def session(self) -> Iterator["_Applier"]:
        try:
            yield self
        finally:
            if self._journal_handle is not None:
                self._journal_handle.close()
            self._remove_vacated_dirs()

    def _record(self, old: PurePosixPath, new: PurePosixPath, digest: str) -> None:
        if self._journal is None:
            self.journal_dir.mkdir(parents=True, exist_ok=True)
            stamp = datetime.now().strftime("%Y%m%d-%H%M%S")
            path = self.journal_dir / f"reorganize-{stamp}.csv"
            number = 2
            while path.exists():
                path = self.journal_dir / f"reorganize-{stamp}-{number}.csv"
                number += 1
            self._journal_handle = path.open("w", newline="", encoding="utf-8")
            self._journal = csv.DictWriter(self._journal_handle, fieldnames=JOURNAL_COLUMNS)
            self._journal.writeheader()
            self.result.journal = path
        self._journal.writerow(
            {"old_path": old.as_posix(), "new_path": new.as_posix(), "sha256": digest}
        )
        if self._journal_handle is not None:
            self._journal_handle.flush()

    def _move(self, old: PurePosixPath, new: PurePosixPath, digest: str) -> None:
        source = self.root / old
        target = self.root / new
        target.parent.mkdir(parents=True, exist_ok=True)
        if target.exists() and source.samefile(target):
            source.rename(target)  # case-only rename on a case-insensitive volume
        else:
            fsutil.rename_no_replace(source, target)
        self._record(old, new, digest)
        self._vacated.add(source.parent)
        logger.info("Moved %s -> %s", old, new)

    def _index(self, item: LibraryFile, library_path: PurePosixPath) -> None:
        if self.index.contains(item.sha256):
            self.index.set_library_path(item.sha256, library_path.as_posix())
            return
        self.index.add(
            IndexEntry(
                sha256=item.sha256,
                size=item.size,
                library_path=library_path.as_posix(),
                original_name=item.path.name,
                source_path=item.path.as_posix(),
                source_volume=None,
                capture_time=item.capture_time,
                capture_source=item.capture_source,
            )
        )
        self.result.newly_indexed += 1

    def _exists(self, path: PurePosixPath, item: LibraryFile) -> bool:
        if (self.root / path).is_file():
            return True
        self.result.failures.append(FailedFile(self.root / path, "file disappeared"))
        logger.warning("Planned file %s (%s) disappeared", path, item.sha256)
        return False

    def apply_duplicates(self, moves: list[PlannedMove]) -> None:
        for move in moves:
            if not self._exists(move.source, move.file):
                continue
            target = move.target
            for candidate in _duplicate_candidates(move.target):
                if not (self.root / candidate).exists():
                    target = candidate
                    break
            try:
                self._move(move.source, target, move.file.sha256)
            except OSError as exc:
                self.result.failures.append(FailedFile(self.root / move.source, str(exc)))
                continue
            self.result.duplicates_moved += 1

    def apply_moves(self, moves: list[PlannedMove]) -> None:
        pending = [(move, move.source) for move in moves if self._exists(move.source, move.file)]
        while pending:
            waiting: list[tuple[PlannedMove, PurePosixPath]] = []
            for move, current in pending:
                source = self.root / current
                target = self.root / move.target
                if target.exists() and not source.samefile(target):
                    waiting.append((move, current))
                    continue
                try:
                    self._move(current, move.target, move.file.sha256)
                except OSError as exc:
                    self._give_up(move, current, str(exc))
                    continue
                self._index(move.file, move.target)
                self.result.moved += 1
            if waiting and len(waiting) == len(pending):
                waiting = self._break_deadlock(waiting)
            pending = waiting

    def _break_deadlock(
        self, waiting: list[tuple[PlannedMove, PurePosixPath]]
    ) -> list[tuple[PlannedMove, PurePosixPath]]:
        """Unblock moves whose targets are all occupied.

        A target occupied by a file outside the plan (it appeared after planning)
        is never touched: that move fails and its file stays put, still indexed.
        Targets occupied by other pending files form a name cycle, broken by
        parking one of those files under a temporary name.
        """
        remaining = list(waiting)
        while True:
            currents = {_key(current) for _, current in remaining}
            blocked = [item for item in remaining if _key(item[0].target) not in currents]
            if not blocked:
                break
            for move, current in blocked:
                logger.warning("Target %s is occupied; leaving %s in place", move.target, current)
                self._give_up(move, current, f"{move.target} is already taken")
            remaining = [item for item in remaining if item not in blocked]
        # Every remaining target is held by another remaining file, so they form at
        # least one cycle; parking a file whose spot is someone's target breaks it.
        targets = {_key(move.target) for move, _ in remaining}
        for position, (move, current) in enumerate(remaining):
            if _key(current) not in targets:
                continue
            spot = self._parking_spot(current)
            try:
                self._move(current, spot, move.file.sha256)
            except OSError as exc:
                self._give_up(move, current, str(exc))
                return remaining[:position] + remaining[position + 1 :]
            remaining[position] = (move, spot)
            return remaining
        for move, current in remaining:  # unreachable in theory; never loop forever
            self._give_up(move, current, f"{move.target} is already taken")
        return []

    def _give_up(self, move: PlannedMove, current: PurePosixPath, reason: str) -> None:
        """Record a failed move; the file stays where it is but remains indexed."""
        self.result.failures.append(FailedFile(self.root / current, reason))
        self._index(move.file, current)

    def _parking_spot(self, current: PurePosixPath) -> PurePosixPath:
        number = 1
        while True:
            candidate = current.parent / f"{current.stem}_reorganize-tmp{number}{current.suffix}"
            if not (self.root / candidate).exists():
                return candidate
            number += 1

    def index_unchanged(self, items: list[LibraryFile]) -> None:
        for item in items:
            self._index(item, item.path)

    def _remove_vacated_dirs(self) -> None:
        for directory in sorted(self._vacated, key=lambda path: len(path.parts), reverse=True):
            current = directory
            while current != self.root and self.root in current.parents:
                try:
                    entries = list(current.iterdir())
                except OSError:
                    break
                if any(entry.name != _FINDER_JUNK for entry in entries):
                    break
                for entry in entries:
                    entry.unlink(missing_ok=True)
                try:
                    current.rmdir()
                except OSError:
                    break
                logger.info("Removed emptied folder %s", current)
                current = current.parent


def apply(root: Path, journal_dir: Path, index: Index, plan_: ReorganizePlan) -> ReorganizeResult:
    """Perform a plan. The caller holds the Library lock."""
    applier = _Applier(root, journal_dir, index)
    with applier.session():
        applier.apply_duplicates(plan_.duplicates)
        applier.apply_moves(plan_.moves)
        applier.index_unchanged(plan_.unchanged)
    result = applier.result
    logger.info(
        "Reorganized: %d moved, %d duplicates, %d newly indexed, %d failures",
        result.moved,
        result.duplicates_moved,
        result.newly_indexed,
        len(result.failures),
    )
    return result
