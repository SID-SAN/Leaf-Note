"""Where the notes live.

Everything that reads or writes the notes goes through a store object, so the
storage format can change (JSON file today, SQLite next) without touching the
rest of the app.
"""
from pathlib import Path

from models import Note
from paths import notes_dir
from storage import (
    NOTES_FILENAME,
    backup_notes,
    count_notes,
    list_backups,
    load_notes,
    notes_file,
    save_notes,
)


class JsonStore:
    """The notes in one JSON file inside the notes folder."""

    def data_path(self, folder: Path | None = None) -> Path:
        return (folder or notes_dir()) / NOTES_FILENAME

    def exists(self, folder: Path | None = None) -> bool:
        return self.data_path(folder).exists()

    has_data = exists

    def load(self) -> list[Note]:
        return load_notes()

    def save(self, notes: list[Note]) -> None:
        save_notes(notes)

    def count(self, folder: Path | None = None) -> int | None:
        """Notes stored in a folder, or None if there is nothing readable."""
        return count_notes(self.data_path(folder))

    def backup(self, force: bool = False):
        return backup_notes(force=force)

    def search(self, text: str):
        return None   # no full-text index in the JSON store

    notice = ""

    def engine_label(self) -> str:
        return "JSON file"

    def backups(self) -> list[Path]:
        return list_backups()

    def copy_to(self, notes: list[Note], folder: Path) -> None:
        """Write the notes into another folder and check that the copy is complete."""
        path = self.data_path(folder)
        save_notes(notes, path)
        if count_notes(path) != len(notes):
            raise OSError("The copy could not be verified")

    def retire(self) -> None:
        """After a move: keep the old file under another name."""
        old = notes_file()
        if old.exists():
            try:
                old.replace(old.with_name("notes.before-move.json"))
            except OSError:
                pass  # leaving the old file in place is harmless


def open_store():
    """The store to use: SQLite when this Python has it, otherwise the JSON file."""
    try:
        import sqlite3  # noqa: F401  (missing on some builds)
        from sqlite_store import SqliteStore
        return SqliteStore()
    except Exception:
        return JsonStore()
