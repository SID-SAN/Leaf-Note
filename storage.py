import json
import os
from pathlib import Path
from models import Note
from paths import default_data_dir, notes_dir
import shutil
import time
from datetime import datetime


NOTES_FILENAME = "notes.json"
def notes_file() -> Path:
    return notes_dir() / NOTES_FILENAME

def count_notes(path: Path) -> int | None:
    """Number of notes in a notes file, or None if it's missing or unreadable.

    Unlike load_notes, this never touches the file.
    """
    try:
        raw = json.loads(path.read_text(encoding="utf-8"))
        return len(raw) if isinstance(raw, list) else None
    except (OSError, json.JSONDecodeError):
        return None

def settings_file() -> Path:
    return default_data_dir() / "settings.json"


def load_notes(path: Path | None = None) -> list[Note]:
    path = path or notes_file()
    if not path.exists():
        return []
    try:
        raw = json.loads(path.read_text(encoding="utf-8"))
        return [Note.from_dict(item) for item in raw]
    except (json.JSONDecodeError, OSError, TypeError, AttributeError):
        # Unreadable file: keep a copy instead of silently losing it.
        try:
            path.replace(path.with_suffix(".corrupt.json"))
        except OSError:
            pass
        return []


def save_notes(notes: list[Note], path: Path | None = None) -> None:
    path = path or notes_file()
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_suffix(".tmp")
    data = [note.to_dict() for note in notes]
    tmp.write_text(json.dumps(data, ensure_ascii=False, indent=2), encoding="utf-8")
    os.replace(tmp, path)  # atomic: a crash mid-write can't corrupt notes.json


def load_settings(path: Path | None = None) -> dict:
    path = path or settings_file()
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
        return data if isinstance(data, dict) else {}
    except (OSError, json.JSONDecodeError):
        return {}


def save_settings(settings: dict, path: Path | None = None) -> None:
    path = path or settings_file()
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_suffix(".tmp")
    tmp.write_text(json.dumps(settings, indent=2), encoding="utf-8")
    os.replace(tmp, path)


BACKUP_DIRNAME = "backups"
BACKUP_KEEP = 10                 # how many backups to keep
BACKUP_MIN_INTERVAL = 60 * 60    # seconds between automatic (non-forced) backups

def backups_dir() -> Path:
    return notes_dir() / BACKUP_DIRNAME

def list_backups(folder: Path | None = None) -> list[Path]:
    """Backup files, newest first (the timestamped names sort chronologically)."""
    folder = folder or backups_dir()
    if not folder.is_dir():
        return []
    return sorted(folder.glob("notes-*.json"), reverse=True)

def backup_notes(force: bool = False, path: Path | None = None) -> Path | None:
    """Copy notes.json into the backups folder.

    Returns the new backup, or None if nothing was done: no notes file yet,
    content identical to the newest backup, or (unless force) too soon after it.
    """
    source = path or notes_file()
    if not source.exists():
        return None

    folder = source.parent / BACKUP_DIRNAME
    existing = list_backups(folder)
    if existing:
        newest = existing[0]
        try:
            if newest.read_bytes() == source.read_bytes():
                return None  # nothing new to protect
            age = time.time() - newest.stat().st_mtime
        except OSError:
            age = BACKUP_MIN_INTERVAL
        if not force and age < BACKUP_MIN_INTERVAL:
            return None
    try:
        folder.mkdir(parents=True, exist_ok=True)
        target = folder / f"notes-{datetime.now():%Y%m%d-%H%M%S}.json"
        shutil.copyfile(source, target)  # copyfile, so the file's date is "now"
    except OSError:
        return None

    for old in list_backups(folder)[BACKUP_KEEP:]:
        try:
            old.unlink()
        except OSError:
            pass
    return target