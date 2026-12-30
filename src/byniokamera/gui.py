"""Tkinter GUI: one window, one big button. A thin layer over the core façade.

Long work (import, clear, eject, reorganize) runs in a worker thread. Tk is
not thread-safe, so workers never touch widgets: they put callables on a queue
that the Tk thread drains every 100 ms.
"""

import queue
import subprocess
import sys
import threading
import tkinter as tk
from collections.abc import Callable
from pathlib import Path
from tkinter import filedialog, messagebox, ttk

from PIL import ImageTk

from byniokamera import messages
from byniokamera.core import (
    DEFAULT_LIBRARY,
    BynioKameraError,
    Camera,
    ClearPlan,
    ClearResult,
    ClearStatus,
    Config,
    ImportReport,
    Library,
    LibraryUnavailableError,
    ReorganizePlan,
    ReorganizeResult,
    count_media,
    eject,
    find_cameras,
    load_config,
    save_config,
)
from byniokamera.icon import draw_icon
from byniokamera.utils.logger import DEFAULT_LOG_DIR, configure_logging, get_logger

logger = get_logger(__name__)

TITLE = "BynioKamera"
STATUS_REFRESH_MS = 2000
QUEUE_POLL_MS = 100
UNEXPECTED_ERROR = f"Coś poszło nie tak. Szczegóły są w dzienniku: {DEFAULT_LOG_DIR}"


class App:
    def __init__(self, root: tk.Tk) -> None:
        self.root = root
        self.events: queue.Queue[Callable[[], None]] = queue.Queue()
        self.library: Library | None = None
        self._configured_library: Path | None = None
        self.busy = False
        self._cameras: list[Camera] = []
        self._media_counts: dict[Path, int] = {}
        self._build()
        self.root.after(QUEUE_POLL_MS, self._drain_events)
        self.root.after(0, self._refresh_status)
        self.root.after(200, self._startup)

    # --- layout ---------------------------------------------------------

    def _build(self) -> None:
        self.root.title(TITLE)
        try:
            # The Python process is not inside the .app bundle, so set the Dock icon here.
            self._icon = ImageTk.PhotoImage(draw_icon(256))
            self.root.iconphoto(True, str(self._icon))  # noqa: FBT003 - Tk API
        except tk.TclError:
            logger.warning("Could not set the window icon", exc_info=True)
        self.root.geometry("560x520")
        self.root.minsize(480, 400)
        style = ttk.Style(self.root)
        style.configure("Big.TButton", font=("Helvetica", 22, "bold"), padding=(24, 18))
        style.configure("Status.TLabel", font=("Helvetica", 15))
        style.configure("Link.TLabel", foreground="#2a62c9", font=("Helvetica", 12, "underline"))

        frame = ttk.Frame(self.root, padding=20)
        frame.pack(fill=tk.BOTH, expand=True)

        self.status = tk.StringVar(value="Szukam aparatu…")
        ttk.Label(frame, textvariable=self.status, style="Status.TLabel").pack(anchor=tk.W)

        self.import_button = ttk.Button(
            frame, text="Zgraj zdjęcia", style="Big.TButton", command=self._on_import
        )
        self.import_button.pack(fill=tk.X, pady=(18, 8))

        actions = ttk.Frame(frame)
        actions.pack(fill=tk.X, pady=(0, 14))
        actions.columnconfigure((0, 1), weight=1, uniform="actions")
        self.clear_button = ttk.Button(
            actions, text="Wyczyść aparat", command=self._on_clear, state=tk.DISABLED
        )
        self.clear_button.grid(row=0, column=0, sticky=tk.EW, padx=(0, 4))
        self.eject_button = ttk.Button(
            actions, text="Wysuń aparat", command=self._on_eject, state=tk.DISABLED
        )
        self.eject_button.grid(row=0, column=1, sticky=tk.EW, padx=(4, 0))

        self.progress = ttk.Progressbar(frame, mode="determinate", maximum=1)
        self.progress.pack(fill=tk.X)
        self.counter = tk.StringVar(value="")
        ttk.Label(frame, textvariable=self.counter).pack(anchor=tk.E)

        self.summary = tk.Text(
            frame, height=8, wrap=tk.WORD, font=("Helvetica", 13), relief=tk.FLAT
        )
        self.summary.pack(fill=tk.BOTH, expand=True, pady=(8, 8))
        self.summary.configure(state=tk.DISABLED)

        bottom = ttk.Frame(frame)
        bottom.pack(fill=tk.X)
        self.open_button = ttk.Button(bottom, text="Otwórz folder", command=self._open_folder)
        settings = ttk.Label(bottom, text="Ustawienia", style="Link.TLabel", cursor="hand2")
        settings.pack(side=tk.RIGHT)
        settings.bind("<Button-1>", self._show_settings)

    def _set_summary(self, text: str) -> None:
        self.summary.configure(state=tk.NORMAL)
        self.summary.delete("1.0", tk.END)
        self.summary.insert("1.0", text)
        self.summary.configure(state=tk.DISABLED)

    def _append_summary(self, text: str) -> None:
        self.summary.configure(state=tk.NORMAL)
        self.summary.insert(tk.END, f"\n{text}")
        self.summary.configure(state=tk.DISABLED)

    def _set_busy(self, *, busy: bool) -> None:
        self.busy = busy
        self.import_button.configure(state=tk.DISABLED if busy else tk.NORMAL)
        self._update_action_buttons()

    def _update_action_buttons(self) -> None:
        """Clear/eject need a connected Camera and an idle app."""
        state = tk.NORMAL if self._cameras and not self.busy else tk.DISABLED
        self.clear_button.configure(state=state)
        self.eject_button.configure(state=state)

    def _repaint(self) -> None:
        """Let Tk redraw the window before a modal dialog blocks the event loop."""
        self.root.update_idletasks()

    def _show_progress(self, done: int, total: int) -> None:
        self.progress.configure(maximum=max(total, 1), value=done)
        self.counter.set(f"{done} / {total}")

    # --- background work ------------------------------------------------

    def _drain_events(self) -> None:
        try:
            while True:
                self.events.get_nowait()()
        except queue.Empty:
            pass
        self.root.after(QUEUE_POLL_MS, self._drain_events)

    def _progress_from_worker(self, done: int, total: int, _name: str | None) -> None:
        self.events.put(lambda: self._show_progress(done, total))

    def _in_background[T](self, work: Callable[[], T], on_done: Callable[[T], None]) -> None:
        self._set_busy(busy=True)

        def runner() -> None:
            try:
                result = work()
            except BynioKameraError as error:
                message = messages.error_message(error)
                self.events.put(lambda: self._fail(message))
            except Exception:
                logger.exception("Background task failed")
                self.events.put(lambda: self._fail(UNEXPECTED_ERROR))
            else:
                self.events.put(lambda: self._finish(on_done, result))

        threading.Thread(target=runner, daemon=True).start()

    def _finish[T](self, on_done: Callable[[T], None], result: T) -> None:
        self._set_busy(busy=False)
        on_done(result)

    def _fail(self, message: str) -> None:
        self._set_busy(busy=False)
        self._set_summary(message)
        messagebox.showerror(TITLE, message, parent=self.root)

    # --- status line ----------------------------------------------------

    def _refresh_status(self) -> None:
        try:
            cameras = find_cameras()
            self._cameras = cameras
            self._update_action_buttons()
            if not self.busy:
                self.status.set(self._status_text(cameras))
        except Exception:
            logger.exception("Status refresh failed")
        self.root.after(STATUS_REFRESH_MS, self._refresh_status)

    def _status_text(self, cameras: list[Camera]) -> str:
        roots = {camera.root for camera in cameras}
        self._media_counts = {k: v for k, v in self._media_counts.items() if k in roots}
        if not cameras:
            return messages.NO_CAMERA
        for camera in cameras:
            if camera.root not in self._media_counts:
                self._media_counts[camera.root] = count_media(camera)
        if len(cameras) == 1:
            return messages.camera_status(cameras[0], self._media_counts[cameras[0].root])
        listed = ", ".join(
            f"{c.name} ({messages.files(self._media_counts[c.root])})" for c in cameras
        )
        return f"Podłączone aparaty: {listed}"

    # --- first run and settings -----------------------------------------

    def _startup(self) -> None:
        config = load_config()
        if config is None:
            self._first_run()
            return
        self._configured_library = config.library
        try:
            self.library = Library.open(config.library, create=False)
        except LibraryUnavailableError as error:
            # E.g. the external Library disk is not connected: keep the setting.
            self._set_summary(messages.error_message(error))
        except OSError:
            logger.exception("Cannot open library %s", config.library)
            messagebox.showwarning(
                TITLE, f"Nie mogę otworzyć folderu {config.library}. Wybierz go ponownie."
            )
            self._first_run()

    def _first_run(self) -> None:
        use_default = messagebox.askyesno(
            "Gdzie trzymać zdjęcia?",
            f"Zdjęcia będą zapisywane w folderze:\n\n{DEFAULT_LIBRARY}\n\n"
            "Użyć tego folderu?\n(„Nie” pozwala wybrać inny)",
            parent=self.root,
        )
        folder = DEFAULT_LIBRARY if use_default else self._ask_folder()
        self._switch_library(folder or DEFAULT_LIBRARY)

    def _ask_folder(self) -> Path | None:
        chosen = filedialog.askdirectory(
            parent=self.root,
            title="Wybierz folder na zdjęcia",
            initialdir=str(Path.home() / "Pictures"),
            mustexist=False,
        )
        return Path(chosen) if chosen else None

    def _switch_library(self, folder: Path) -> None:
        try:
            library = Library.open(folder)
        except OSError:
            logger.exception("Cannot create library %s", folder)
            messagebox.showerror(TITLE, f"Nie mogę utworzyć folderu {folder}.", parent=self.root)
            return
        save_config(Config(library=library.root))
        self.library = library
        self._configured_library = library.root
        self._set_summary(f"Folder ze zdjęciami: {library.root}")
        self._reorganize(library)

    def _show_settings(self, event: "tk.Event[tk.Misc]") -> None:
        menu = tk.Menu(self.root, tearoff=False)
        current = str(self.library.root) if self.library else "—"
        menu.add_command(label=f"Folder: {current}", state=tk.DISABLED)
        menu.add_separator()
        menu.add_command(label="Zmień folder…", command=self._change_folder)
        menu.add_command(label="Przebuduj indeks", command=self._rebuild_index)
        menu.tk_popup(event.x_root, event.y_root)

    def _change_folder(self) -> None:
        if self.busy:
            return
        folder = self._ask_folder()
        if folder is not None:
            self._switch_library(folder)

    def _rebuild_index(self) -> None:
        if not self.busy and self.library is not None:
            self._reorganize(self.library)

    # --- reorganize -----------------------------------------------------

    def _reorganize(self, library: Library) -> None:
        self._append_summary("Sprawdzam zdjęcia, które już są w folderze…")
        self._in_background(
            lambda: library.plan_reorganize(on_progress=self._progress_from_worker),
            lambda plan: self._confirm_reorganize(library, plan),
        )

    def _confirm_reorganize(self, library: Library, plan: ReorganizePlan) -> None:
        if plan.needs_confirmation and not messagebox.askyesno(
            "Porządkowanie zdjęć",
            f"{messages.reorganize_preview(plan)}\n\n"
            "Każda zmiana zostanie zapisana w dzienniku. Kontynuować?",
            parent=self.root,
        ):
            self._append_summary("Anulowano porządkowanie. Nic nie zostało zmienione.")
            return
        self._in_background(lambda: library.apply_reorganize(plan), self._after_reorganize)

    def _after_reorganize(self, result: ReorganizeResult) -> None:
        self._append_summary(messages.reorganize_summary(result))
        self._append_summary("Gotowe. Możesz zgrywać zdjęcia z aparatu.")

    # --- import ---------------------------------------------------------

    def _require_library(self) -> Library | None:
        """The open Library; retried if its disk was missing at startup."""
        if self.library is not None:
            return self.library
        if self._configured_library is None:
            self._first_run()
            return None
        try:
            self.library = Library.open(self._configured_library, create=False)
        except LibraryUnavailableError as error:
            message = messages.error_message(error)
            self._set_summary(message)
            messagebox.showerror(TITLE, message, parent=self.root)
            return None
        return self.library

    def _choose_camera(self, action: str) -> Camera | None:
        cameras = find_cameras()
        if not cameras:
            messagebox.showinfo(TITLE, messages.NO_CAMERA, parent=self.root)
            return None
        return cameras[0] if len(cameras) == 1 else self._pick_camera(cameras, action)

    def _on_import(self) -> None:
        if self.busy:
            return
        library = self._require_library()
        if library is None:
            return
        camera = self._choose_camera("Zgraj")
        if camera is None:
            return
        self.open_button.pack_forget()
        self._set_summary(f"Zgrywam z aparatu {camera.name}…")
        self._show_progress(0, 0)
        self._in_background(
            lambda: library.import_from(camera, on_progress=self._progress_from_worker),
            lambda report: self._after_import(library, camera, report),
        )

    def _pick_camera(self, cameras: list[Camera], action: str) -> Camera | None:
        dialog = tk.Toplevel(self.root)
        dialog.title("Wybierz aparat")
        dialog.transient(self.root)
        dialog.grab_set()
        choice = tk.IntVar(value=0)
        result: list[Camera] = []
        ttk.Label(dialog, text=messages.CHOOSE_CAMERA, padding=12).pack(anchor=tk.W)
        for number, camera in enumerate(cameras):
            ttk.Radiobutton(
                dialog,
                text=f"{camera.name}  ({messages.files(self._media_counts.get(camera.root, 0))})",
                variable=choice,
                value=number,
                padding=(24, 4),
            ).pack(anchor=tk.W)

        def accept() -> None:
            result.append(cameras[choice.get()])
            dialog.destroy()

        buttons = ttk.Frame(dialog, padding=12)
        buttons.pack(fill=tk.X)
        ttk.Button(buttons, text=action, command=accept).pack(side=tk.RIGHT)
        ttk.Button(buttons, text="Anuluj", command=dialog.destroy).pack(side=tk.RIGHT, padx=8)
        self.root.wait_window(dialog)
        return result[0] if result else None

    def _after_import(self, library: Library, camera: Camera, report: ImportReport) -> None:
        self._set_summary(messages.import_summary(report))
        self._media_counts.pop(camera.root, None)
        self._show_open_button()
        if not report.ok:
            # Keep the camera mounted so the user can try again; ask nothing.
            self._append_summary("Spróbuj zgrać jeszcze raz. Karta nie została wyczyszczona.")
            return
        self._repaint()
        clear = bool(report.clearable) and messagebox.askyesno(
            TITLE,
            messages.post_import_clear_question(report),
            default=messagebox.YES,
            parent=self.root,
        )
        if clear:
            self._in_background(
                lambda: library.clear_card(report),
                lambda result: self._after_clear(camera, result),
            )
        else:
            self._ask_eject(camera)

    # --- clear camera ---------------------------------------------------

    def _on_clear(self) -> None:
        if self.busy:
            return
        library = self._require_library()
        if library is None:
            return
        camera = self._choose_camera("Wyczyść")
        if camera is None:
            return
        self.open_button.pack_forget()
        self._set_summary(messages.CHECKING_CARD)
        self._show_progress(0, 0)
        self._in_background(
            lambda: library.plan_clear(camera, on_progress=self._progress_from_worker),
            lambda plan: self._confirm_clear(library, camera, plan),
        )

    def _confirm_clear(self, library: Library, camera: Camera, plan: ClearPlan) -> None:
        if not plan.with_everything(everything=True).to_delete:
            self._append_summary(messages.NOTHING_TO_CLEAR)
            messagebox.showinfo(TITLE, messages.NOTHING_TO_CLEAR, parent=self.root)
            return
        self._repaint()
        dialog = ConfirmDialog(
            self.root,
            title="Wyczyść aparat",
            describe=lambda everything: messages.clear_confirmation(
                plan.with_everything(everything=everything)
            ),
            can_confirm=lambda everything: bool(
                plan.with_everything(everything=everything).to_delete
            ),
            confirm_label="Usuń",
            checkbox=messages.FULL_CLEAR_CHECKBOX,
        )
        if not dialog.confirmed:
            self._append_summary("Anulowano. Nic nie zostało usunięte.")
            return
        chosen = plan.with_everything(everything=dialog.checked)
        if chosen.needs_destructive_confirmation:
            warning = ConfirmDialog(
                self.root,
                title="Uwaga",
                describe=lambda _checked: messages.full_clear_warning(
                    chosen.count(ClearStatus.NOT_IMPORTED)
                ),
                confirm_label="Usuń wszystko",
            )
            if not warning.confirmed:
                self._append_summary("Anulowano. Nic nie zostało usunięte.")
                return
        self._in_background(
            lambda: library.apply_clear(chosen),
            lambda result: self._after_clear(camera, result),
        )

    def _after_clear(self, camera: Camera, result: ClearResult) -> None:
        self._media_counts.pop(camera.root, None)
        self._append_summary(messages.clear_summary(result))
        self._ask_eject(camera)

    # --- eject ----------------------------------------------------------

    def _ask_eject(self, camera: Camera) -> None:
        self._repaint()
        if messagebox.askyesno(
            TITLE, messages.EJECT_QUESTION, default=messagebox.YES, parent=self.root
        ):
            self._eject(camera)
        else:
            self._append_summary(messages.EJECT_REMINDER)

    def _on_eject(self) -> None:
        if self.busy:
            return
        camera = self._choose_camera("Wysuń")
        if camera is not None:
            self._eject(camera)

    def _eject(self, camera: Camera) -> None:
        self._in_background(lambda: eject(camera), self._after_eject)

    def _after_eject(self, ejected: bool) -> None:  # noqa: FBT001 - callback signature
        self._append_summary(messages.EJECTED if ejected else messages.EJECT_FAILED)

    def _show_open_button(self) -> None:
        self.open_button.pack(side=tk.LEFT)

    def _open_folder(self) -> None:
        if self.library is not None:
            subprocess.run(["/usr/bin/open", str(self.library.root)], check=False)


class ConfirmDialog:
    """A modal confirmation with an optional checkbox; "Anuluj" is the default.

    macOS message boxes cannot hold a checkbox, hence this small Tk dialog.
    Enter and Escape both cancel; only a click on the confirm button confirms.
    """

    def __init__(
        self,
        parent: tk.Tk,
        *,
        title: str,
        describe: Callable[[bool], str],
        confirm_label: str,
        can_confirm: Callable[[bool], bool] | None = None,
        checkbox: str | None = None,
    ) -> None:
        self.confirmed = False
        self.checked = False
        self._describe = describe
        self._can_confirm = can_confirm or (lambda _checked: True)
        self._dialog = tk.Toplevel(parent)
        self._dialog.title(title)
        self._dialog.transient(parent)
        self._dialog.resizable(width=False, height=False)
        body = ttk.Frame(self._dialog, padding=18)
        body.pack(fill=tk.BOTH, expand=True)
        self._text = tk.StringVar(value="")  # filled by _on_toggle
        ttk.Label(
            body, textvariable=self._text, wraplength=420, justify=tk.LEFT, font=("Helvetica", 13)
        ).pack(anchor=tk.W, pady=(0, 12))
        self._check = tk.BooleanVar(value=False)  # unchecked every time the dialog opens
        if checkbox is not None:
            ttk.Checkbutton(
                body, text=checkbox, variable=self._check, command=self._on_toggle
            ).pack(anchor=tk.W, pady=(0, 12))
        buttons = ttk.Frame(body)
        buttons.pack(fill=tk.X)
        cancel = ttk.Button(buttons, text="Anuluj", command=self._dialog.destroy, default=tk.ACTIVE)
        cancel.pack(side=tk.RIGHT)
        self._confirm = ttk.Button(buttons, text=confirm_label, command=self._on_confirm)
        self._confirm.pack(side=tk.RIGHT, padx=8)
        self._on_toggle()
        self._dialog.bind("<Return>", lambda _event: self._dialog.destroy())
        self._dialog.bind("<Escape>", lambda _event: self._dialog.destroy())
        self._dialog.grab_set()
        cancel.focus_set()
        parent.wait_window(self._dialog)

    def _on_toggle(self) -> None:
        checked = self._check.get()
        self._text.set(self._describe(checked))
        self._confirm.configure(state=tk.NORMAL if self._can_confirm(checked) else tk.DISABLED)

    def _on_confirm(self) -> None:
        self.confirmed = True
        self.checked = self._check.get()
        self._dialog.destroy()


def main() -> int:
    configure_logging()
    logger.info("GUI started (Python %s)", sys.version.split()[0])
    root = tk.Tk()
    App(root)
    root.mainloop()
    return 0


if __name__ == "__main__":
    sys.exit(main())
