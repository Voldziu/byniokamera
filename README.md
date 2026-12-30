# BynioKamera

A tiny macOS app that copies photos (JPG) and videos (AVI) from a **Kodak Charmera** keychain
camera (connected over USB, mounted as a disk with a `DCIM` folder) into a dated photo library.
It never imports the same file twice, even after the camera restarts its file numbering.

- One big button: **Zgraj zdjęcia** ("Copy photos").
- Files are recognised by their content (SHA-256), not by name, so renumbered files are never
  confused and deleted photos never come back.
- Photos land in `~/Pictures/BynioKamera/YYYY/YYYY-MM-DD/YYYY-MM-DD_HH-MM-SS.jpg`.
- Every copy is verified before the card can be cleared, and only verified files are deleted.
- The camera is ejected at the end, so the cable can be unplugged straight away.

The user interface is in Polish; code and documentation are in English.

## Install on another Mac

You need macOS 12 or newer and an internet connection for the first install. No Homebrew,
Python or Xcode is required.

1. Get the code: either
   - `git clone https://github.com/Voldziu/byniokamera.git ~/byniokamera`, or
   - download **Code → Download ZIP** from GitHub, unzip it and move the folder somewhere
     permanent (for example your home folder). The app runs from this folder, so don't
     delete it afterwards.
2. Open **Terminal**, go to the folder and run the installer:

   ```bash
   cd ~/byniokamera
   ./install.sh
   ```

   The script:
   - installs [uv](https://docs.astral.sh/uv/) if it is missing (uv then downloads the right
     Python by itself),
   - installs the locked dependencies,
   - creates **`~/Applications/BynioKamera.app`** with an icon.
3. Open `~/Applications` in Finder and drag **BynioKamera** to the Dock.

Because the app is created on the Mac itself, Gatekeeper does not block it and no signing is
needed.

**Updating:** run `git pull` (or download the new ZIP into the same folder) and run
`./install.sh` again. If you move the folder, run `./install.sh` again too.

**Logs:** `~/Library/Logs/BynioKamera/` (`byniokamera.log` and `launcher.log`). Send these
when something goes wrong.

## Everyday use

1. Connect the camera with the USB cable and turn it on. The window shows
   "Aparat podłączony: Untitled, 87 plików" ("Camera connected: Untitled, 87 files"). If it
   says "Podłącz aparat i włącz go" ("Connect the camera and turn it on"), check the cable;
   the status refreshes every 2 seconds.
2. Click **Zgraj zdjęcia**. A progress bar shows "34 / 87".
3. Read the summary: "Nowe: 52, już były: 35, pominięte: 2" (new, already known, skipped).
   It stays in the window behind the questions that follow.
4. Answer **"Zgrano: nowe 52, już były 35, pominięte 2. Wyczyścić kartę w aparacie?"**
   ("Clear the card in the camera?"). **Tak** (yes) is the default. Only photos and videos
   the library knows are deleted; files never imported and unsupported files stay.
5. Answer **"Czy chcesz wysunąć aparat?"** ("Eject the camera?"). With **Tak** the app ejects
   it and shows "Możesz odłączyć aparat" ("You can unplug the camera"). With **Nie** it
   reminds you: "Wysuń aparat przed odłączeniem kabla" ("Eject before unplugging").
   **Otwórz folder** opens the photos in Finder.

If anything went wrong during the import, neither question is asked, so you can simply try
again.

**Wyczyść aparat** and **Wysuń aparat** (the two buttons under the big one) work at any time
while a camera is connected:

- **Wyczyść aparat** (clear camera) first checks the card (progress bar), then shows exactly
  how many files will be deleted (those already in the library) and how many will stay
  (not imported yet: click **Zgraj zdjęcia** first). **Anuluj** (cancel) is the default, and
  Enter cancels.
  - The **"Wyczyść wszystko — także niezgrane i nieobsługiwane pliki"** checkbox (clear
    everything, including files not imported and unsupported files) empties the card's `DCIM`
    folder completely, but keeps the folders. It is unchecked every time. If this would delete
    photos or videos that were never imported, a second warning shows how many, again with
    **Anuluj** as the default.
  - Afterwards the app asks whether to eject the camera.
- **Wysuń aparat** (eject camera) ejects it, e.g. after you answered **Nie** earlier.

Clearing needs the library folder: if it is on an external disk that isn't connected, the app
says so and deletes nothing.

**First run:** the app asks where to keep the photos (default `~/Pictures/BynioKamera`). If
that folder already contains photos copied by hand, it registers them so they are never
imported again. It shows a preview ("Do przeniesienia i zmiany nazwy: 1234 pliki. Znalezione
duplikaty: 12 …") and, only after you confirm, renames them into the same layout. Duplicates
are moved to `_duplikaty/`, never deleted. Every move is logged to a CSV file in
`.byniokamera/journal/` inside the library, so it can be undone.

**Ustawienia** (settings, bottom right): **Zmień folder** (change the library folder, e.g. to
an external disk) and **Przebuduj indeks** (rebuild the index, e.g. after moving the
library). Rebuilding only ever adds knowledge, so deleted photos still won't come back.

Good to know:

- A photo you delete from the library is remembered and won't be imported again. If it is
  still on the camera, the next clear deletes it from the card as well.
- If the camera is unplugged mid-import, nothing is broken: run the import again and it
  continues.
- Only JPG and AVI files are copied. Other files stay on the card untouched.

## Setting the camera's date and time

Photos are dated and named using the date the camera writes. If the summary warns about
suspicious dates (before 2020 or in the future), set the camera's clock:

1. Turn the camera on and press the **menu** button.
2. Move to the **calendar icon** (date settings).
3. Choose **SET DATE**, set the year, month, day, hour and minute, and confirm.

Check the result by taking a test photo and importing it. (These steps follow the camera's
menu labels; they haven't been checked against every firmware version yet.)

## Command line

The same core is available from the terminal (run inside the repo folder):

```bash
uv run byniokamera cameras
```

```bash
uv run byniokamera import [--source PATH] [--library PATH] [--clear-card | --no-clear-card] [--no-eject]
```

```bash
uv run byniokamera clear [--source PATH] [--library PATH] [--all] [--yes]
```

```bash
uv run byniokamera reorganize [--library PATH] [--yes]
```

`clear` prints what it would delete and asks first (twice with `--all` when never-imported
media would be lost) unless `--yes` is given; it does not eject. Without `--source`, `import`
and `clear` find the camera automatically. Without `--library`, the CLI uses
the folder chosen in the app, or `~/Pictures/BynioKamera`.

## Development

```bash
uv sync
```

```bash
uv run pre-commit install
```

```bash
uv run pytest
```

```bash
uv run pre-commit run --all-files
```

ruff (lint and format), mypy `--strict` and pytest are configured in `pyproject.toml`;
pre-commit runs them on every commit. The tests drive the core façade (`byniokamera.core`)
against real temporary folders with generated JPEG and AVI files.

### Fake camera

`scripts/fake_camera.py` creates a FAT32 disk image that mounts like the real camera at
`/Volumes/Untitled`, with `DCIM/PHOTO` and `DCIM/VIDEO`. It contains photos with valid, missing
and malformed EXIF, implausible creation dates, a suspicious 2019 date, real AVI files, a
duplicate in a nested folder, an unsupported file and macOS junk files.

```bash
uv run python scripts/fake_camera.py create
```

```bash
uv run byniokamera import --library /tmp/test-library
```

```bash
uv run python scripts/fake_camera.py detach
```

`create` leaves the image mounted (add `--detach` to unmount it afterwards); `attach`
re-mounts an existing image. The image is written to `build/fake-charmera.dmg`.

### Layout

- `src/byniokamera/core/`: the façade (`find_cameras`, `Library`) and its collaborators
  (scanning, capture time, naming, Index, reorganize).
- `src/byniokamera/cli.py`, `gui.py`: thin frontends; `messages.py` holds the Polish texts.
- `src/byniokamera/utils/logger.py`: logging setup; every module uses `get_logger(__name__)`.
- `src/byniokamera/testing/`: fake-card builders shared by the tests and the fake camera script.
- `install.sh`, `scripts/make_icon.py`: install and `.app` generation.

## Documentation

- [CONTEXT.md](CONTEXT.md): the domain vocabulary (Camera, Card, Library, Index, Import…).
- [docs/adr/](docs/adr/): architecture decisions:
  - [0001: SHA-256 identity and an append-only Index](docs/adr/0001-sha256-identity-and-append-only-index.md)
  - [0002: Copy, verify, then clear the card](docs/adr/0002-copy-verify-then-clear-card.md)
  - [0003: Library layout and capture time](docs/adr/0003-library-layout-and-capture-time.md)
  - [0004: Tkinter and a locally generated .app](docs/adr/0004-tkinter-and-locally-generated-app.md)
  - [0005: Full clear deletes files, never formats](docs/adr/0005-full-clear-deletes-files-not-a-format.md)
