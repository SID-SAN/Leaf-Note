import json
import os
from pathlib import Path

from models import Note

DATA_DIR = Path.home() / ".leafnote"
NOTES_FILE = DATA_DIR / "notes.json"


def load_notes(path: Path = NOTES_FILE) -> list[Note]:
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


def save_notes(notes: list[Note], path: Path = NOTES_FILE) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_suffix(".tmp")
    data = [note.to_dict() for note in notes]
    tmp.write_text(json.dumps(data, ensure_ascii=False, indent=2), encoding="utf-8")
    os.replace(tmp, path)  # atomic: a crash mid-write can't corrupt notes.json

SETTINGS_FILE = DATA_DIR / "settings.json"


def load_settings(path: Path = SETTINGS_FILE) -> dict:
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
        return data if isinstance(data, dict) else {}
    except (OSError, json.JSONDecodeError):
        return {}


def save_settings(settings: dict, path: Path = SETTINGS_FILE) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_suffix(".tmp")
    tmp.write_text(json.dumps(settings, indent=2), encoding="utf-8")
    os.replace(tmp, path)