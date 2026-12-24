"""The notes in a SQLite database (notes.db) instead of one JSON file.

* Full-text search (FTS5) over title, text and tags, when this SQLite has it.
* Autosave writes only the notes that changed, in one transaction.
* The first time a folder is opened, notes.json is copied into the database,
  the copy is checked note by note, and the old file is kept as
  notes.pre-sqlite.json.  If anything goes wrong the folder keeps using notes.json.
* Backups stay human-readable JSON (they can be restored with Import).
"""
import json
import os
import re
import shutil
import sqlite3
import time
from datetime import datetime
from pathlib import Path

from models import Note
from paths import notes_dir
from storage import (
    BACKUP_DIRNAME,
    BACKUP_KEEP,
    BACKUP_MIN_INTERVAL,
    NOTES_FILENAME,
    count_notes,
    list_backups,
    load_notes,
    notes_payload,
    parse_notes_data,
)
from store import JsonStore

DB_FILENAME = "notes.db"
DB_SCHEMA_VERSION = 3          # 2 = full-text search index, 3 = folder column
PRE_SQLITE_NAME = "notes.pre-sqlite.json"

SCHEMA = """
CREATE TABLE IF NOT EXISTS notes (
    id         TEXT PRIMARY KEY,
    title      TEXT NOT NULL DEFAULT '',
    content    TEXT NOT NULL DEFAULT '',
    created_at TEXT NOT NULL DEFAULT '',
    updated_at TEXT NOT NULL DEFAULT '',
    pinned     INTEGER NOT NULL DEFAULT 0,
    deleted_at TEXT NOT NULL DEFAULT '',
    archived   INTEGER NOT NULL DEFAULT 0,
    tags       TEXT NOT NULL DEFAULT '[]',
    folder     TEXT NOT NULL DEFAULT ''
)
"""
COLUMNS = "id, title, content, created_at, updated_at, pinned, deleted_at, archived, tags, folder"
UPSERT = (
    f"INSERT INTO notes ({COLUMNS}) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?) "
    "ON CONFLICT(id) DO UPDATE SET title=excluded.title, content=excluded.content, "
    "created_at=excluded.created_at, updated_at=excluded.updated_at, pinned=excluded.pinned, "
    "deleted_at=excluded.deleted_at, archived=excluded.archived, tags=excluded.tags, folder=excluded.folder"
)

# Full-text index kept in step with `notes` by triggers (an "external content" table).
FTS_SQL = [
    "CREATE VIRTUAL TABLE IF NOT EXISTS notes_fts USING fts5("
    "title, content, tags, content='notes', content_rowid='rowid', "
    "tokenize='unicode61 remove_diacritics 2')",
    "CREATE TRIGGER IF NOT EXISTS notes_ai AFTER INSERT ON notes BEGIN "
    "INSERT INTO notes_fts(rowid, title, content, tags) "
    "VALUES (new.rowid, new.title, new.content, new.tags); END",
    "CREATE TRIGGER IF NOT EXISTS notes_ad AFTER DELETE ON notes BEGIN "
    "INSERT INTO notes_fts(notes_fts, rowid, title, content, tags) "
    "VALUES ('delete', old.rowid, old.title, old.content, old.tags); END",
    "CREATE TRIGGER IF NOT EXISTS notes_au AFTER UPDATE ON notes BEGIN "
    "INSERT INTO notes_fts(notes_fts, rowid, title, content, tags) "
    "VALUES ('delete', old.rowid, old.title, old.content, old.tags); "
    "INSERT INTO notes_fts(rowid, title, content, tags) "
    "VALUES (new.rowid, new.title, new.content, new.tags); END",
]
_NO_FTS = [False]   # set once if this SQLite build has no FTS5


def _fingerprint(note: Note) -> str:
    return json.dumps(note.to_dict(), ensure_ascii=False, sort_keys=True)


def _row(note: Note) -> tuple:
    d = note.to_dict()
    return (
        d["id"], d["title"], d["content"], d["created_at"], d["updated_at"],
        int(bool(d["pinned"])), d.get("deleted_at") or "", int(bool(d.get("archived"))),
        json.dumps(d.get("tags") or [], ensure_ascii=False), d.get("folder") or "",
    )


def _note(row) -> Note:
    try:
        tags = json.loads(row[8])
    except (TypeError, ValueError):
        tags = []
    return Note.from_dict({
        "id": row[0], "title": row[1], "content": row[2], "created_at": row[3],
        "updated_at": row[4], "pinned": bool(row[5]), "deleted_at": row[6],
        "archived": bool(row[7]), "tags": tags, "folder": row[9],
    })


def _connect(path: Path) -> sqlite3.Connection:
    return sqlite3.connect(path, timeout=5)


def _init(conn: sqlite3.Connection) -> None:
    """Create or upgrade the tables (safe to call every time)."""
    conn.execute(SCHEMA)
    columns = {r[1] for r in conn.execute("PRAGMA table_info(notes)")}
    if "folder" not in columns:          # database made before folders existed
        conn.execute("ALTER TABLE notes ADD COLUMN folder TEXT NOT NULL DEFAULT ''")
    version = conn.execute("PRAGMA user_version").fetchone()[0]
    if version < 2 and not _NO_FTS[0]:
        try:
            for statement in FTS_SQL:
                conn.execute(statement)
            conn.execute("INSERT INTO notes_fts(notes_fts) VALUES ('rebuild')")   # index existing notes
            version = 2
        except sqlite3.OperationalError:
            _NO_FTS[0] = True             # no FTS5 here: search falls back to plain matching
            conn.rollback()
    if version == 0:
        version = 1
    if version >= 2:
        version = DB_SCHEMA_VERSION      # the folder column is in place
    if conn.execute("PRAGMA user_version").fetchone()[0] != version:
        conn.execute(f"PRAGMA user_version = {version}")
    conn.commit()


def _has_fts(conn: sqlite3.Connection) -> bool:
    return conn.execute("SELECT 1 FROM sqlite_master WHERE name = 'notes_fts'").fetchone() is not None


def _read_all(conn: sqlite3.Connection) -> list[Note]:
    return [_note(r) for r in conn.execute(f"SELECT {COLUMNS} FROM notes ORDER BY rowid")]


def _write(conn: sqlite3.Connection, notes: list[Note], cache: dict) -> int:
    """Bring the table in line with `notes`, touching only what changed."""
    changed = 0
    seen = set()
    for n in notes:
        seen.add(n.id)
        fp = _fingerprint(n)
        if cache.get(n.id) != fp:
            conn.execute(UPSERT, _row(n))
            cache[n.id] = fp
            changed += 1
    for gone in set(cache) - seen:
        conn.execute("DELETE FROM notes WHERE id = ?", (gone,))
        del cache[gone]
        changed += 1
    return changed


class SqliteStore:
    def __init__(self):
        self._saved: dict = {}            # db path -> {note id: fingerprint} as last written
        self._json = JsonStore()          # used only for folders where the database can't be used
        self._json_folders: set = set()
        self.notice = ""                 # set when the app had to restore from a backup

    # ---- locations -------------------------------------------------------
    def _db(self, folder: Path | None = None) -> Path:
        return (folder or notes_dir()) / DB_FILENAME

    def _json_path(self, folder: Path | None = None) -> Path:
        return (folder or notes_dir()) / NOTES_FILENAME

    def data_path(self, folder: Path | None = None) -> Path:
        db, js = self._db(folder), self._json_path(folder)
        return js if (js.exists() and not db.exists()) else db

    def exists(self, folder: Path | None = None) -> bool:
        return self._db(folder).exists() or self._json_path(folder).exists()

    has_data = exists

    # ---- one-time move from notes.json ------------------------------------
    def _ensure(self) -> bool:
        """True if this folder's notes can live in the database."""
        folder = notes_dir()
        if folder in self._json_folders:
            return False
        db, js = self._db(), self._json_path()
        if db.exists() or not js.exists():
            return True
        try:
            self._migrate(folder)
            return True
        except Exception:
            self._json_folders.add(folder)   # keep using notes.json, which is untouched
            return False

    def _migrate(self, folder: Path) -> None:
        js, db = self._json_path(folder), self._db(folder)
        notes = load_notes(js)               # also upgrades old JSON versions, keeps a copy
        if not js.exists():
            return                           # unreadable file was set aside; start fresh
        tmp = folder / "notes.db.tmp"
        tmp.unlink(missing_ok=True)
        try:
            conn = _connect(tmp)
            try:
                _init(conn)
                with conn:
                    _write(conn, notes, {})
            finally:
                conn.close()
            check = _connect(tmp)
            try:
                back = _read_all(check)
            finally:
                check.close()
            a = sorted((n.to_dict() for n in notes), key=lambda d: d["id"])
            b = sorted((n.to_dict() for n in back), key=lambda d: d["id"])
            if a != b:
                raise OSError("The database copy does not match the notes file")
            os.replace(tmp, db)
        except BaseException:
            tmp.unlink(missing_ok=True)
            raise
        try:
            js.replace(folder / PRE_SQLITE_NAME)
        except OSError:
            pass   # both files present: the database wins from now on

    # ---- the store interface ---------------------------------------------
    def load(self) -> list[Note]:
        if not self._ensure():
            return self._json.load()
        db = self._db()
        if not db.exists():
            return []
        self._copy_before_upgrade(db)
        try:
            conn = _connect(db)
            try:
                try:
                    _init(conn)          # upgrades an older database (adds the search index)
                except sqlite3.Error:
                    pass                 # e.g. read-only folder: reading still works
                notes = _read_all(conn)
            finally:
                conn.close()
        except sqlite3.DatabaseError as err:
            text = str(err).lower()
            if not any(s in text for s in ("not a database", "malformed", "no such table", "encrypted")):
                # locked, unreadable, ...: not proof of damage. Never carry on with an empty list,
                # the next save would then delete the real notes.
                raise OSError(f"Can't open the notes database: {err}") from err
            self._saved.pop(db, None)
            try:
                db.replace(db.with_name("notes.corrupt.db"))   # keep it, don't overwrite it
            except OSError:
                pass
            notes = self._from_newest_backup()
            if notes:
                self.notice = (
                    "The notes database was damaged. It was set aside as notes.corrupt.db and your "
                    "notes were restored from the newest backup. Changes made after that backup may be missing."
                )
            else:
                self.notice = (
                    "The notes database was damaged and no backup could be read. It was set aside as "
                    "notes.corrupt.db. Use Import to restore a backup from the backups folder."
                )
            return notes
        self._saved[db] = {n.id: _fingerprint(n) for n in notes}
        return notes

    def _copy_before_upgrade(self, db: Path) -> None:
        """Keep a copy of an older database before its layout is upgraded (once per version)."""
        try:
            conn = sqlite3.connect(f"{db.as_uri()}?mode=ro", uri=True, timeout=5)
            try:
                version = conn.execute("PRAGMA user_version").fetchone()[0]
            finally:
                conn.close()
            if 0 < version < DB_SCHEMA_VERSION:
                folder = db.parent / BACKUP_DIRNAME
                folder.mkdir(parents=True, exist_ok=True)
                target = folder / f"notes-before-upgrade-from-v{version}.db"
                if not target.exists():
                    shutil.copy2(db, target)
        except (sqlite3.Error, OSError):
            pass   # the backup is a bonus: never stop the app from starting

    def engine_label(self) -> str:
        if notes_dir() in self._json_folders:
            return "JSON file (SQLite is not available here)"
        return "SQLite database"

    def _from_newest_backup(self) -> list[Note]:
        for path in list_backups():
            try:
                notes, _ = parse_notes_data(json.loads(path.read_text(encoding="utf-8")))
                return notes
            except (OSError, ValueError, TypeError, AttributeError, KeyError):
                continue
        return []

    def save(self, notes: list[Note]) -> None:
        if not self._ensure():
            self._json.save(notes)
            return
        db = self._db()
        db.parent.mkdir(parents=True, exist_ok=True)
        try:
            conn = _connect(db)
            try:
                _init(conn)
                cache = self._saved.get(db)
                if cache is None:
                    cache = {n.id: _fingerprint(n) for n in _read_all(conn)}
                    self._saved[db] = cache
                with conn:
                    _write(conn, notes, cache)
            finally:
                conn.close()
        except sqlite3.Error as err:
            self._saved.pop(db, None)      # unknown state: re-read before the next save
            raise OSError(str(err)) from err

    def search(self, text: str) -> list[str] | None:
        """Ids of the notes matching every word of `text` (a word may be just its start),
        best match first. None if full-text search isn't available."""
        words = re.findall(r"\w+", text, re.UNICODE)
        if not words or not self._ensure():
            return None
        db = self._db()
        if not db.exists():
            return None
        query = " ".join(f'"{w}"*' for w in words)
        try:
            conn = _connect(db)
            try:
                if not _has_fts(conn):
                    return None
                rows = conn.execute(
                    "SELECT notes.id FROM notes_fts JOIN notes ON notes.rowid = notes_fts.rowid "
                    "WHERE notes_fts MATCH ? ORDER BY bm25(notes_fts, 10.0, 1.0, 5.0)",
                    (query,),
                ).fetchall()
            finally:
                conn.close()
        except sqlite3.Error:
            return None
        return [r[0] for r in rows]

    def count(self, folder: Path | None = None) -> int | None:
        db = self._db(folder)
        if db.exists():
            try:
                conn = sqlite3.connect(f"{db.as_uri()}?mode=ro", uri=True, timeout=5)
                try:
                    return conn.execute("SELECT COUNT(*) FROM notes").fetchone()[0]
                finally:
                    conn.close()
            except sqlite3.Error:
                return None
        js = self._json_path(folder)
        return count_notes(js) if js.exists() else None

    def backup(self, force: bool = False):
        if not self._ensure():
            return self._json.backup(force)
        db = self._db()
        if not db.exists():
            return None
        try:
            conn = _connect(db)
            try:
                notes = _read_all(conn)
            finally:
                conn.close()
        except sqlite3.Error:
            return None
        payload = json.dumps(notes_payload(notes), ensure_ascii=False, indent=2).encode("utf-8")
        folder = db.parent / BACKUP_DIRNAME
        existing = list_backups(folder)
        if existing:
            newest = existing[0]
            try:
                if newest.read_bytes() == payload:
                    return None            # nothing new to protect
                age = time.time() - newest.stat().st_mtime
            except OSError:
                age = BACKUP_MIN_INTERVAL
            if not force and age < BACKUP_MIN_INTERVAL:
                return None
        try:
            folder.mkdir(parents=True, exist_ok=True)
            target = folder / f"notes-{datetime.now():%Y%m%d-%H%M%S}.json"
            target.write_bytes(payload)
        except OSError:
            return None
        for old in list_backups(folder)[BACKUP_KEEP:]:
            try:
                old.unlink()
            except OSError:
                pass
        return target

    def backups(self) -> list[Path]:
        return list_backups()

    def copy_to(self, notes: list[Note], folder: Path) -> None:
        """Write the notes into another folder's database and check the copy."""
        db = self._db(folder)
        folder.mkdir(parents=True, exist_ok=True)
        try:
            conn = _connect(db)
            try:
                _init(conn)
                with conn:
                    _write(conn, notes, {})
            finally:
                conn.close()
            if self.count(folder) != len(notes):
                raise OSError("The copy could not be verified")
        except (sqlite3.Error, OSError) as err:
            try:
                db.unlink(missing_ok=True)   # don't leave a half-made database behind
            except OSError:
                pass
            raise OSError(str(err)) from err

    def retire(self) -> None:
        """After a move: keep the old database (or file) under another name."""
        if notes_dir() in self._json_folders:
            self._json.retire()
            return
        old = self._db()
        if old.exists():
            try:
                old.replace(old.with_name("notes.before-move.db"))
            except OSError:
                pass   # leaving the old file in place is harmless
