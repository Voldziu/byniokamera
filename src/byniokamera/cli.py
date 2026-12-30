"""Command-line interface: a thin wrapper over the core façade (Polish output)."""

import argparse
import sys
from collections.abc import Sequence
from pathlib import Path

from byniokamera import messages
from byniokamera.core import (
    DEFAULT_LIBRARY,
    BynioKameraError,
    Camera,
    ClearStatus,
    Library,
    camera_at,
    eject,
    find_cameras,
    load_config,
)
from byniokamera.utils.logger import configure_logging, get_logger

logger = get_logger(__name__)

EXIT_OK = 0
EXIT_ERROR = 1
EXIT_PARTIAL = 2


def _parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="byniokamera", description="Zgrywanie zdjęć z aparatu Kodak Charmera."
    )
    parser.add_argument("--log-dir", type=Path, help=argparse.SUPPRESS)
    commands = parser.add_subparsers(dest="command", required=True)

    commands.add_parser("cameras", help="pokaż podłączone aparaty")

    import_cmd = commands.add_parser("import", help="zgraj nowe zdjęcia i filmy")
    import_cmd.add_argument("--source", type=Path, help="katalog aparatu (z folderem DCIM)")
    import_cmd.add_argument("--library", type=Path, help="folder biblioteki")
    clear = import_cmd.add_mutually_exclusive_group()
    clear.add_argument("--clear-card", dest="clear_card", action="store_true", default=None)
    clear.add_argument("--no-clear-card", dest="clear_card", action="store_false")
    import_cmd.add_argument("--no-eject", action="store_true", help="nie wysuwaj aparatu")

    clear_cmd = commands.add_parser("clear", help="wyczyść kartę w aparacie")
    clear_cmd.add_argument("--source", type=Path, help="katalog aparatu (z folderem DCIM)")
    clear_cmd.add_argument("--library", type=Path, help="folder biblioteki")
    clear_cmd.add_argument(
        "--all", action="store_true", help="usuń wszystko z DCIM, także niezgrane pliki"
    )
    clear_cmd.add_argument("--yes", action="store_true", help="nie pytaj o potwierdzenie")

    reorganize_cmd = commands.add_parser("reorganize", help="uporządkuj istniejącą bibliotekę")
    reorganize_cmd.add_argument("--library", type=Path, help="folder biblioteki")
    reorganize_cmd.add_argument("--yes", action="store_true", help="nie pytaj o potwierdzenie")
    return parser


def _library_path(explicit: Path | None) -> Path:
    if explicit is not None:
        return explicit
    config = load_config()
    return config.library if config is not None else DEFAULT_LIBRARY


def _ask(question: str, *, default: bool) -> bool:
    if not sys.stdin.isatty():
        return default
    hint = "[T/n]" if default else "[t/N]"
    answer = input(f"{question} {hint} ").strip().lower()
    if not answer:
        return default
    return answer in {"t", "tak", "y", "yes"}


def _choose_camera(cameras: list[Camera]) -> Camera | None:
    if len(cameras) == 1:
        return cameras[0]
    print(messages.CHOOSE_CAMERA)
    for number, camera in enumerate(cameras, start=1):
        print(f"  {number}. {camera.name} ({camera.root})")
    if not sys.stdin.isatty():
        print("Wskaż aparat opcją --source.")
        return None
    answer = input("Numer: ").strip()
    if answer.isdigit() and 1 <= int(answer) <= len(cameras):
        return cameras[int(answer) - 1]
    return None


def _cmd_cameras() -> int:
    cameras = find_cameras()
    if not cameras:
        print(f"Nie znaleziono aparatu. {messages.NO_CAMERA}")
        return EXIT_ERROR
    for camera in cameras:
        print(f"{camera.name}\t{camera.root}")
    return EXIT_OK


def _print_progress(done: int, total: int, _name: str | None) -> None:
    end = "\n" if done == total else ""
    print(f"\r{done} / {total}", end=end, flush=True)


def _resolve_camera(source: Path | None) -> Camera | None:
    if source is not None:
        camera = camera_at(source)
        if camera is None:
            print(f"W {source} nie ma folderu DCIM.")
        return camera
    cameras = find_cameras()
    if not cameras:
        print(f"Nie znaleziono aparatu. {messages.NO_CAMERA}")
        return None
    return _choose_camera(cameras)


def _cmd_import(args: argparse.Namespace) -> int:
    camera = _resolve_camera(args.source)
    if camera is None:
        return EXIT_ERROR

    library = Library.open(_library_path(args.library))
    print(f"Zgrywam z {camera.name} do {library.root}")
    report = library.import_from(camera, on_progress=_print_progress)
    print(messages.import_summary(report))

    if not report.failures:
        clear_card = args.clear_card
        if clear_card is None:
            clear_card = _ask(messages.CLEAR_CARD_QUESTION, default=True)
        if clear_card:
            print(messages.clear_summary(library.clear_card(report)))

    if not args.no_eject:
        print(messages.EJECTED if eject(camera) else messages.EJECT_FAILED)
    return EXIT_PARTIAL if report.failures else EXIT_OK


def _cmd_clear(args: argparse.Namespace) -> int:
    camera = _resolve_camera(args.source)
    if camera is None:
        return EXIT_ERROR
    library = Library.open(_library_path(args.library), create=False)
    print(messages.CHECKING_CARD)
    plan = library.plan_clear(camera, everything=args.all, on_progress=_print_progress)
    if not plan.to_delete:
        print(messages.NOTHING_TO_CLEAR)
        return EXIT_OK
    print(messages.clear_confirmation(plan))
    if not args.yes:
        if not _ask(messages.CLEAR_CONFIRM_QUESTION, default=False):
            print("Anulowano. Nic nie zostało usunięte.")
            return EXIT_OK
        not_imported = plan.count(ClearStatus.NOT_IMPORTED)
        if plan.needs_destructive_confirmation and not _ask(
            messages.full_clear_warning(not_imported), default=False
        ):
            print("Anulowano. Nic nie zostało usunięte.")
            return EXIT_OK
    result = library.apply_clear(plan)
    print(messages.clear_summary(result))
    return EXIT_OK


def _cmd_reorganize(args: argparse.Namespace) -> int:
    library = Library.open(_library_path(args.library))
    print(f"Sprawdzam bibliotekę {library.root}…")
    plan = library.plan_reorganize()
    print(messages.reorganize_preview(plan))
    if plan.needs_confirmation and not (args.yes or _ask("Kontynuować?", default=False)):
        print("Anulowano. Nic nie zostało zmienione.")
        return EXIT_OK
    result = library.apply_reorganize(plan)
    print(messages.reorganize_summary(result))
    if result.journal is not None:
        print(f"Dziennik zmian: {result.journal}")
    return EXIT_PARTIAL if result.failures else EXIT_OK


def main(argv: Sequence[str] | None = None) -> int:
    args = _parser().parse_args(argv)
    configure_logging(log_dir=args.log_dir, console=True)
    logger.info("CLI started: %s", args.command)
    try:
        if args.command == "cameras":
            return _cmd_cameras()
        if args.command == "import":
            return _cmd_import(args)
        if args.command == "clear":
            return _cmd_clear(args)
        return _cmd_reorganize(args)
    except BynioKameraError as error:
        print(messages.error_message(error))
        return EXIT_ERROR
    except KeyboardInterrupt:
        print("\nPrzerwano.")
        return EXIT_ERROR


if __name__ == "__main__":
    sys.exit(main())
