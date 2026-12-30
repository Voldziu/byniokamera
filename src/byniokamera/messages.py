"""Polish user-facing texts shared by the CLI and the GUI."""

from byniokamera.core import (
    BynioKameraError,
    Camera,
    ClearCardRefusedError,
    ClearResult,
    ImportReport,
    InsufficientSpaceError,
    LibraryBusyError,
    ReorganizePlan,
    ReorganizeResult,
)

NO_CAMERA = "Podłącz aparat i włącz go."
CLEAR_CARD_QUESTION = "Wyczyścić kartę w aparacie?"
EJECTED = "Możesz odłączyć aparat."
EJECT_FAILED = "Nie udało się wysunąć aparatu — wysuń go ręcznie (Finder → ⏏)."
CLOCK_HINT = "Ustaw datę i godzinę w aparacie (menu → ikona kalendarza → SET DATE)."
CHOOSE_CAMERA = "Podłączono kilka aparatów. Wybierz jeden:"


def plural(count: int, one: str, few: str, many: str) -> str:
    """Polish plural: 1 plik, 2-4 pliki (but 12-14 plików), 5+ plików."""
    if count == 1:
        return f"{count} {one}"
    if count % 10 in (2, 3, 4) and count % 100 not in (12, 13, 14):
        return f"{count} {few}"
    return f"{count} {many}"


def files(count: int) -> str:
    return plural(count, "plik", "pliki", "plików")


def human_size(size: int) -> str:
    """Format a byte count the Polish way, e.g. ``1,5 GB``."""
    value = float(size)
    for unit in ("B", "KB", "MB", "GB"):
        if value < 1024 or unit == "GB":
            text = f"{value:.0f}" if unit == "B" else f"{value:.1f}"
            return f"{text.replace('.', ',')} {unit}"
        value /= 1024
    return f"{size} B"


def camera_status(camera: Camera, file_count: int) -> str:
    return f"Aparat podłączony: {camera.name}, {files(file_count)}"


def import_summary(report: ImportReport) -> str:
    counts = (
        f"Nowe: {len(report.imported)}, już były: {len(report.known)}, "
        f"pominięte: {len(report.skipped)}"
    )
    lines = [counts]
    if report.aborted:
        lines.append("Import przerwany — aparat został odłączony. Podłącz go i spróbuj ponownie.")
    if report.failures:
        lines.append(f"Błędy: {len(report.failures)}")
        lines.extend(f"  • {failure.path.name}: {failure.reason}" for failure in report.failures)
    if report.suspicious:
        lines.append(
            "Uwaga, podejrzana data (przed 2020 r. lub w przyszłości): "
            f"{files(len(report.suspicious))}. {CLOCK_HINT}"
        )
    return "\n".join(lines)


def clear_summary(result: ClearResult) -> str:
    text = f"Usunięto z karty: {len(result.deleted)}"
    if result.kept:
        text += (
            f", zostawiono: {len(result.kept)} "
            "(nie ma ich w bibliotece — np. zostały z niej usunięte)"
        )
    return text


def reorganize_preview(plan: ReorganizePlan) -> str:
    duplicates = plural(len(plan.duplicates), "duplikat", "duplikaty", "duplikatów")
    return (
        f"Do przeniesienia i zmiany nazwy: {files(len(plan.moves))}. "
        f"Znalezione duplikaty: {duplicates} (trafią do folderu _duplikaty). "
        f"Bez zmian: {files(len(plan.unchanged))}."
    )


def reorganize_summary(result: ReorganizeResult) -> str:
    text = (
        f"Przeniesiono: {result.moved}, duplikaty: {result.duplicates_moved}, "
        f"nowe w indeksie: {result.newly_indexed}"
    )
    if result.failures:
        text += f", błędy: {len(result.failures)}"
    return text


def error_message(error: BynioKameraError) -> str:
    if isinstance(error, LibraryBusyError):
        return "Inne zgrywanie do tej biblioteki właśnie trwa. Poczekaj, aż się skończy."
    if isinstance(error, InsufficientSpaceError):
        return (
            f"Za mało miejsca na dysku: potrzeba {human_size(error.needed)}, "
            f"wolne {human_size(error.free)}."
        )
    if isinstance(error, ClearCardRefusedError):
        return "Nie wyczyszczę karty, bo podczas zgrywania wystąpiły błędy."
    return f"Błąd: {error}"
