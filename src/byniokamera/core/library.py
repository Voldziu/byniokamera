"""The Library façade: the single entry point used by the CLI and the GUI."""

import itertools
import shutil
import uuid
from collections.abc import Iterator
from pathlib import Path, PurePosixPath

from byniokamera.core import clearing, fsutil, reorganize
from byniokamera.core.errors import (
    ClearCardRefusedError,
    InsufficientSpaceError,
    LibraryUnavailableError,
)
from byniokamera.core.index import Index, IndexEntry
from byniokamera.core.media import is_suspicious, scan_tree
from byniokamera.core.models import (
    Camera,
    ClearItem,
    ClearPlan,
    ClearResult,
    ClearStatus,
    FailedFile,
    ImportedFile,
    ImportReport,
    KnownFile,
    MediaFile,
    ProgressCallback,
    ReorganizePlan,
    ReorganizeResult,
    ScanResult,
)
from byniokamera.core.naming import candidate_paths
from byniokamera.utils.logger import get_logger

logger = get_logger(__name__)

STATE_DIR_NAME = ".byniokamera"
PART_SUFFIX = ".part"


def _no_progress(_done: int, _total: int, _name: str | None) -> None:
    return None


class Library:
    """A destination folder plus its Index."""

    def __init__(self, root: Path) -> None:
        self.root = root
        self.state_dir = root / STATE_DIR_NAME
        self.index_path = self.state_dir / "index.sqlite"
        self.lock_path = self.state_dir / "lock"

    @classmethod
    def open(cls, root: Path, *, create: bool = True) -> "Library":
        """Open the Library at ``root``, creating the folder unless ``create`` is false.

        With ``create=False`` a missing folder (e.g. an unplugged external disk)
        raises :class:`LibraryUnavailableError` instead of being created.
        """
        root = root.expanduser().resolve()
        if not create and not root.is_dir():
            raise LibraryUnavailableError(root)
        library = cls(root)
        library.state_dir.mkdir(parents=True, exist_ok=True)
        logger.info("Opened library %s", root)
        return library

    # --- scanning -------------------------------------------------------

    def scan(self, camera: Camera) -> ScanResult:
        """List candidate media (in capture-time order) and skipped files on a Camera."""
        return scan_tree(camera.dcim, camera.root)

    # --- import ---------------------------------------------------------

    def import_from(
        self, camera: Camera, on_progress: ProgressCallback | None = None
    ) -> ImportReport:
        """Copy every unknown media file from ``camera`` into the Library."""
        progress = on_progress or _no_progress
        with fsutil.exclusive_lock(self.lock_path), Index.open(self.index_path) as index:
            self._remove_leftover_parts()
            scan = self.scan(camera)
            self._check_free_space(scan.total_size)
            report = ImportReport(camera=camera, skipped=list(scan.skipped))
            total = len(scan.media)
            created_dirs: list[Path] = []
            logger.info("Importing %d files from %s", total, camera.root)
            try:
                for done, media in enumerate(scan.media):
                    progress(done, total, media.relative_path)
                    try:
                        self._import_one(camera, media, index, report, created_dirs)
                    except OSError as exc:
                        logger.exception("Import of %s failed", media.path)
                        report.failures.append(FailedFile(media.path, str(exc)))
                        if not camera.dcim.is_dir():
                            logger.warning("Camera %s disappeared; aborting", camera.root)
                            report.aborted = True
                            break
            finally:
                fsutil.remove_empty_dirs(created_dirs)
            progress(total, total, None)
        logger.info(
            "Import done: %d new, %d known, %d skipped, %d failed",
            len(report.imported),
            len(report.known),
            len(report.skipped),
            len(report.failures),
        )
        return report

    # --- clear card -----------------------------------------------------

    def clear_card(self, report: ImportReport) -> ClearResult:
        """Post-import Clear card: delete the Import's Known source files.

        Refused when the Import had failures or was aborted. Works from the report
        without re-hashing; Skipped files are listed as kept, never deleted.
        """
        if not report.ok:
            raise ClearCardRefusedError(f"{len(report.failures)} failures in the import")
        items = [ClearItem(path, ClearStatus.KNOWN, digest) for path, digest in report.clearable]
        items += [ClearItem(path, ClearStatus.SKIPPED) for path in report.skipped]
        return self.apply_clear(ClearPlan(camera=report.camera, items=tuple(items)))

    def plan_clear(
        self,
        camera: Camera,
        *,
        everything: bool = False,
        on_progress: ProgressCallback | None = None,
    ) -> ClearPlan:
        """Check the Card (hashing media against the Index); touch nothing."""
        self._require_available()
        with Index.open(self.index_path) as index:
            return clearing.plan(
                camera, index, everything=everything, on_progress=on_progress or _no_progress
            )

    def apply_clear(self, plan: ClearPlan) -> ClearResult:
        """Delete the planned files under the Library lock."""
        self._require_available()
        with fsutil.exclusive_lock(self.lock_path), Index.open(self.index_path) as index:
            return clearing.apply(plan, index)

    def _require_available(self) -> None:
        if not self.root.is_dir() or not self.state_dir.is_dir():
            logger.error("Library %s is not available", self.root)
            raise LibraryUnavailableError(self.root)

    # --- reorganize -----------------------------------------------------

    def plan_reorganize(self, on_progress: ProgressCallback | None = None) -> ReorganizePlan:
        """Hash and date every media file in the Library; touch nothing."""
        return reorganize.plan(self.root, STATE_DIR_NAME, on_progress or _no_progress)

    def apply_reorganize(self, plan: ReorganizePlan) -> ReorganizeResult:
        """Perform ``plan``: move files, write the journal, update the Index."""
        with fsutil.exclusive_lock(self.lock_path), Index.open(self.index_path) as index:
            return reorganize.apply(self.root, self.state_dir / "journal", index, plan)

    # --- helpers --------------------------------------------------------

    def _remove_leftover_parts(self) -> None:
        for directory, dirnames, filenames in self.root.walk():
            if directory == self.root and STATE_DIR_NAME in dirnames:
                dirnames.remove(STATE_DIR_NAME)
            for name in filenames:
                if name.endswith(PART_SUFFIX):
                    logger.info("Removing leftover %s", directory / name)
                    (directory / name).unlink(missing_ok=True)

    def _check_free_space(self, needed: int) -> None:
        free = shutil.disk_usage(self.root).free
        if needed > free:
            logger.error("Not enough space: need %d, free %d", needed, free)
            raise InsufficientSpaceError(needed=needed, free=free)

    def _import_one(
        self,
        camera: Camera,
        media: MediaFile,
        index: Index,
        report: ImportReport,
        created_dirs: list[Path],
    ) -> None:
        candidates = candidate_paths(media.capture_time, media.path.suffix)
        first = next(candidates)
        target_dir = self.root / first.parent
        fsutil.make_dirs(target_dir, created_dirs)
        part = target_dir / f"import-{uuid.uuid4().hex}{PART_SUFFIX}"
        try:
            digest = fsutil.copy_and_hash(media.path, part)
            if index.contains(digest):
                report.known.append(KnownFile(media, digest))
                return
            if fsutil.sha256_of(part) != digest:
                raise OSError(f"verification failed for {media.path}")
            fsutil.set_file_times(part, media.capture_time)
            final = self._place(part, itertools.chain([first], candidates))
            index.add(
                IndexEntry(
                    sha256=digest,
                    size=media.size,
                    library_path=final.relative_to(self.root).as_posix(),
                    original_name=media.path.name,
                    source_path=media.relative_path,
                    source_volume=camera.name,
                    capture_time=media.capture_time,
                    capture_source=media.capture_source,
                )
            )
            report.imported.append(ImportedFile(media, final, digest))
            if is_suspicious(media.capture_time):
                report.suspicious.append(media)
            logger.info("Imported %s -> %s", media.relative_path, final)
        finally:
            part.unlink(missing_ok=True)

    def _place(self, part: Path, candidates: Iterator[PurePosixPath]) -> Path:
        """Rename ``part`` to the first free candidate; never overwrite."""
        for relative in candidates:
            final = self.root / relative
            try:
                fsutil.rename_no_replace(part, final)
            except FileExistsError:
                continue
            return final
        raise AssertionError("unreachable: candidate names are infinite")
