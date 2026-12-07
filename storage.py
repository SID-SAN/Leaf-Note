import json
import os
from pathlib import Path

from models import Note
from paths import default_data_dir, notes_dir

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