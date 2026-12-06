import os
import sys
from pathlib import Path
import subprocess

_notes_dir: Path | None = None  # set by use_notes_dir(); None means the default folder
IS_MOBILE = sys.platform in ("android", "ios")

def open_folder(folder: Path) -> None:
    """Show a folder in the system file manager (desktop only)."""
    if sys.platform == "win32":
        os.startfile(folder)  # type: ignore[attr-defined]
    elif sys.platform == "darwin":
        subprocess.Popen(["open", str(folder)])
    else:
        subprocess.Popen(["xdg-open", str(folder)])

def default_data_dir() -> Path:
    """Folder for settings.json, and the default folder for notes."""
    if sys.platform in ("android", "ios"):
        # The home folder isn't writable on mobile. Flet gives each app a
        # private data folder through this environment variable.
        base = os.environ.get("FLET_APP_STORAGE_DATA")
        if not base:
            raise RuntimeError("FLET_APP_STORAGE_DATA is not set")
        folder = Path(base)
    else:
        folder = Path.home() / ".leafnote"
    folder.mkdir(parents=True, exist_ok=True)
    return folder


def is_usable_folder(folder: Path) -> bool:
    """True if the folder exists (or can be created) and we can write a file in it."""
    try:
        folder.mkdir(parents=True, exist_ok=True)
        probe = folder / ".leafnote-write-test"
        probe.write_text("ok", encoding="utf-8")
        probe.unlink()
        return True
    except OSError:
        return False


def use_notes_dir(configured: str) -> str | None:
    """Choose the notes folder from the setting.

    An empty setting means the default folder. If the configured folder can't be
    used, fall back to the default and return a message for the user.
    """
    global _notes_dir
    if not configured:
        _notes_dir = None
        return None
    folder = Path(configured).expanduser()
    if is_usable_folder(folder):
        _notes_dir = folder
        return None
    _notes_dir = None
    return f"Couldn't use {folder}; using the default folder instead."


def notes_dir() -> Path:
    return _notes_dir if _notes_dir is not None else default_data_dir()