# Tkinter and a locally generated `.app` via the install script

The GUI is plain Tkinter, and the app is installed by `install.sh` from a clone or ZIP of the
public repo. The script installs `uv` if needed, runs `uv sync --frozen`, and writes
`~/Applications/BynioKamera.app`: an `Info.plist`, an icon, and a shell launcher that changes
into the repo and execs the **absolute** path of `uv` (`uv run --frozen byniokamera-gui`),
because Finder-launched apps don't get the user's shell `PATH`. A bundle created locally
carries no quarantine attribute, so Gatekeeper doesn't block it and no signing or notarisation
is needed. Updating means pulling and re-running the script. uv is restricted to its own
managed Python builds (`python-preference = "only-managed"`), because Homebrew's Python ships
without Tk.

## Considered Options

- **py2app / Briefcase standalone bundle**: needs signing and notarisation to pass Gatekeeper
  on another Mac, plus a separate build pipeline, which is out of proportion for one user.
- **A web UI or a native Swift app**: more moving parts than a single window with one button
  needs.

## Consequences

- The `.app` depends on the repo staying where it was installed. Moving the repo means running
  `install.sh` again.
- The GUI process is Python started by the launcher, not the bundle executable, so the GUI
  sets its own Dock icon at runtime.
