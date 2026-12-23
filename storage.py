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

NOTES_SCHEMA_VERSION = 5


def _migrate_v0_to_v1(data):
    """v0: a bare list of notes -> v1: {"version": 1, "notes": [...]}."""
    return {"notes": data}

def _migrate_v1_to_v2(data):
    """v2 adds created_at to every note (old notes: same as their last edit)."""
    notes = []
    for item in data.get("notes", []):
        if isinstance(item, dict):
            item = {**item, "created_at": item.get("created_at") or item.get("updated_at")}
        notes.append(item)
    return {**data, "notes": notes}


def _migrate_v2_to_v3(data):
    """v3 adds pinned (default False) to every note."""
    notes = []
    for item in data.get("notes", []):
        if isinstance(item, dict):
            item = {**item, "pinned": bool(item.get("pinned", False))}
        notes.append(item)
    return {**data, "notes": notes}


def _migrate_v3_to_v4(data):
    """v4 adds deleted_at (Trash), archived and tags to every note."""
    notes = []
    for item in data.get("notes", []):
        if isinstance(item, dict):
            item = {
                **item,
                "deleted_at": item.get("deleted_at") or "",
                "archived": bool(item.get("archived", False)),
                "tags": item.get("tags") if isinstance(item.get("tags"), list) else [],
            }
        notes.append(item)
    return {**data, "notes": notes}


def _migrate_v4_to_v5(data):
    """v5 adds folder (a name, '' = no folder) to every note."""
    notes = [
        {**item, "folder": str(item.get("folder") or "")} if isinstance(item, dict) else item
        for item in data.get("notes", [])
    ]
    return {**data, "notes": notes}


MIGRATIONS = {
    0: _migrate_v0_to_v1,
    1: _migrate_v1_to_v2,
    2: _migrate_v2_to_v3,
    3: _migrate_v3_to_v4,
    4: _migrate_v4_to_v5,
}


def notes_payload(notes: list[Note]) -> dict:
    return {
        "version": NOTES_SCHEMA_VERSION,
        "notes": [note.to_dict() for note in notes],
    }


def parse_notes_data(raw) -> tuple[list[Note], int]:
    """Migrate raw JSON up to the current schema.

    Returns (notes, version the data had before migrating).
    """
    if isinstance(raw, list):
        original = 0
        data = raw
    else:
        original = int(raw.get("version", 1))
        data = raw
    version = original
    while version < NOTES_SCHEMA_VERSION:
        data = MIGRATIONS[version](data)
        version += 1
    items = data["notes"] if isinstance(data, dict) else data
    return [Note.from_dict(item) for item in items], original

def count_notes(path: Path) -> int | None:
    """Number of notes in a notes file, or None if it's missing or unreadable.

    Unlike load_notes, this never touches the file.
    """
    try:
        raw = json.loads(path.read_text(encoding="utf-8"))
        if isinstance(raw, list):
            return len(raw)
        if isinstance(raw, dict) and isinstance(raw.get("notes"), list):
            return len(raw["notes"])
        return None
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
        notes, original = parse_notes_data(raw)
    except (json.JSONDecodeError, OSError, TypeError, AttributeError, KeyError, ValueError):
        # Unreadable file: keep a copy instead of silently losing it.
        try:
            path.replace(path.with_suffix(".corrupt.json"))
        except OSError:
            pass
        return []

    if original < NOTES_SCHEMA_VERSION:
        backup_notes(force=True, path=path)  # keep the old-format file
        try:
            save_notes(notes, path)          # upgrade it on disk
        except OSError:
            pass
    elif original > NOTES_SCHEMA_VERSION:
        # Written by a newer version of the app: keep a copy so a later
        # save from this older version can't destroy anything.
        keep = path.with_name(f"notes.from-v{original}.json")
        if not keep.exists():
            try:
                shutil.copyfile(path, keep)
            except OSError:
                pass
    return notes

def save_notes(notes: list[Note], path: Path | None = None) -> None:
    path = path or notes_file()
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_suffix(".tmp")
    tmp.write_text(
        json.dumps(notes_payload(notes), ensure_ascii=False, indent=2),
        encoding="utf-8",
    )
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