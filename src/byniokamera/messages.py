"""Polish user-facing texts shared by the CLI and the GUI."""

from byniokamera.core import (
    BynioKameraError,
    Camera,
    ClearCardRefusedError,
    ClearPlan,
    ClearResult,
    ClearStatus,
    ImportReport,
    InsufficientSpaceError,
    LibraryBusyError,
    LibraryUnavailableError,
    ReorganizePlan,
    ReorganizeResult,
)

NO_CAMERA = "Podłącz aparat i włącz go."
CLEAR_CARD_QUESTION = "Wyczyścić kartę w aparacie?"
EJECTED = "Możesz odłączyć aparat."
EJECT_FAILED = "Nie udało się wysunąć aparatu — wysuń go ręcznie (Finder → ⏏)."
CLOCK_HINT = "Ustaw datę i godzinę w aparacie (menu → ikona kalendarza → SET DATE)."
CHOOSE_CAMERA = "Podłączono kilka aparatów. Wybierz jeden:"
EJECT_QUESTION = "Czy chcesz wysunąć aparat?"
EJECT_REMINDER = "Wysuń aparat przed odłączeniem kabla."
NOTHING_TO_CLEAR = "Na karcie nie ma nic do usunięcia."
FULL_CLEAR_CHECKBOX = "Wyczyść wszystko — także niezgrane i nieobsługiwane pliki"
CLEAR_CONFIRM_QUESTION = "Usunąć?"
CHECKING_CARD = "Sprawdzam, co jest na karcie…"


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


def post_import_clear_question(report: ImportReport) -> str:
    return (
        f"Zgrano: nowe {len(report.imported)}, już były {len(report.known)}, "
        f"pominięte {len(report.skipped)}.\n\n{CLEAR_CARD_QUESTION}"
    )


def _hidden(count: int) -> str:
    return plural(count, "ukryty plik macOS", "ukryte pliki macOS", "ukrytych plików macOS")


def clear_summary(result: ClearResult) -> str:
    """Counts what the user can see; hidden macOS helper files are mentioned apart."""
    visible = [item for item in result.deleted if item.status is not ClearStatus.JUNK]
    hidden = len(result.deleted) - len(visible)
    text = f"Usunięto z karty: {len(visible)}"
    if result.kept:
        text += f", zostało: {len(result.kept)}"
    if hidden:
        text += f" (oraz {_hidden(hidden)})"
    return text


def clear_confirmation(plan: ClearPlan) -> str:
    """Concrete numbers for the Clear camera confirmation (normal or Full clear)."""
    not_imported = plan.count(ClearStatus.NOT_IMPORTED)
    skipped = plan.count(ClearStatus.SKIPPED)
    if plan.everything:
        hidden = plan.count(ClearStatus.JUNK)
        visible = len(plan.to_delete) - hidden
        everything = f"Usunę z aparatu wszystko z folderu DCIM: {files(visible)}"
        if hidden:
            everything += f" (oraz {_hidden(hidden)})"
        lines = [f"{everything}."]
        if not_imported:
            lines.append(
                f"W tym {plural(not_imported, 'niezgrany', 'niezgrane', 'niezgranych')} "
                "— tych zdjęć i filmów nie ma w bibliotece!"
            )
        lines.append("Foldery w aparacie zostaną.")
        return "\n".join(lines)
    lines = [f"Usunę z aparatu: {files(len(plan.to_delete))} (już zgrane)."]
    if not_imported:
        lines.append(
            f"Zostanie: {plural(not_imported, 'niezgrany', 'niezgrane', 'niezgranych')} "
            "— najpierw kliknij Zgraj zdjęcia."
        )
    if skipped:
        unsupported = plural(
            skipped, "nieobsługiwany plik", "nieobsługiwane pliki", "nieobsługiwanych plików"
        )
        lines.append(f"Zostanie też: {unsupported}.")
    return "\n".join(lines)


def full_clear_warning(not_imported: int) -> str:
    """Second warning before a Full clear destroys media that was never imported."""
    if not_imported == 1:
        body = "1 zdjęcie lub film NIE zostało zgrane i zostanie bezpowrotnie usunięte"
    elif not_imported % 10 in (2, 3, 4) and not_imported % 100 not in (12, 13, 14):
        body = (
            f"{not_imported} zdjęcia lub filmy NIE zostały zgrane i zostaną bezpowrotnie usunięte"
        )
    else:
        body = (
            f"{not_imported} zdjęć i filmów NIE zostało zgranych i zostanie bezpowrotnie usuniętych"
        )
    return f"Uwaga: {body}. Usunąć wszystko?"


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
    if isinstance(error, LibraryUnavailableError):
        return (
            f"Folder ze zdjęciami jest niedostępny: {error.path}. "
            "Podłącz dysk z biblioteką i spróbuj ponownie. Nic nie zostało usunięte."
        )
    if isinstance(error, ClearCardRefusedError):
        return "Nie wyczyszczę karty, bo podczas zgrywania wystąpiły błędy."
    return f"Błąd: {error}"
