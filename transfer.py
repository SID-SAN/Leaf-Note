"""Export and import of notes. Pure Python: no UI code in here."""
import json
import re
from dataclasses import dataclass, field
from pathlib import Path
from storage import notes_payload, parse_notes_data
from models import Note

EXPORT_FORMATS = {
    "md": "Markdown (.md)",
    "txt": "Plain text (.txt)",
    "json": "JSON (.json)",
}
IMPORT_EXTENSIONS = ["md", "txt", "json"]

_INVALID_CHARS = re.compile(r'[<>:"/\\|?*\x00-\x1f]')
_RESERVED = {"CON", "PRN", "AUX", "NUL", *(f"COM{i}" for i in range(1, 10)),
             *(f"LPT{i}" for i in range(1, 10))}


def safe_filename(title: str, fallback: str = "Untitled") -> str:
    name = _INVALID_CHARS.sub("", title).strip().strip(".")[:80].strip()
    if not name:
        return fallback
    if name.upper() in _RESERVED:
        name = "_" + name
    return name


def note_to_text(note: Note, fmt: str) -> str:
    if fmt == "md":
        title = note.title.strip()
        return f"# {title}\n\n{note.content}\n" if title else f"{note.content}\n"
    return f"{note.content}\n"  # txt: body only, the title lives in the filename


def _unique_path(folder: Path, stem: str, ext: str) -> Path:
    path = folder / f"{stem}.{ext}"
    n = 2
    while path.exists():
        path = folder / f"{stem} ({n}).{ext}"
        n += 1
    return path


def export_notes(notes: list[Note], target: Path, fmt: str) -> int:
    """Write notes out; returns how many files were written.

    json: `target` is the file to write.  md/txt: `target` is a folder.
    """
    if fmt == "json":
        target.write_text(
            json.dumps(notes_payload(notes), ensure_ascii=False, indent=2),
            encoding="utf-8",
        )
        return 1
    target.mkdir(parents=True, exist_ok=True)
    for note in notes:
        path = _unique_path(target, safe_filename(note.title), fmt)
        path.write_text(note_to_text(note, fmt), encoding="utf-8")
    return len(notes)


def note_from_text(text: str, stem: str, ext: str) -> Note:
    text = text.lstrip("\ufeff").replace("\r\n", "\n")
    title, body = stem, text
    if ext == "md":
        lines = text.split("\n")
        first = next((i for i, line in enumerate(lines) if line.strip()), None)
        if first is not None and lines[first].startswith("# "):
            title = lines[first][2:].strip() or stem
            body = "\n".join(lines[first + 1:]).lstrip("\n")
    return Note(title=title, content=body.rstrip("\n"))


@dataclass
class ImportResult:
    notes: list[Note] = field(default_factory=list)
    errors: list[str] = field(default_factory=list)


def import_files(paths: list[Path]) -> ImportResult:
    result = ImportResult()
    for path in paths:
        ext = path.suffix.lower().lstrip(".")
        try:
            text = path.read_text(encoding="utf-8-sig")
            if ext == "json":
                notes, _ = parse_notes_data(json.loads(text))
                result.notes.extend(notes)
                if isinstance(raw, dict):
                    raw = raw.get("notes", [])  # also accept {"notes": [...]}
                result.notes.extend(Note.from_dict(item) for item in raw)
            elif ext in ("md", "txt"):
                result.notes.append(note_from_text(text, path.stem, ext))
            else:
                result.errors.append(f"{path.name}: unsupported file type")
        except (OSError, UnicodeDecodeError, json.JSONDecodeError, TypeError, AttributeError):
            result.errors.append(f"{path.name}: could not be read")
    return result


def merge_notes(current: list[Note], incoming: list[Note]) -> tuple[int, int, int]:
    """Merge incoming into `current` in place -> (added, updated, skipped)."""
    by_id = {n.id: n for n in current}
    added = updated = skipped = 0
    for note in incoming:
        existing = by_id.get(note.id)
        if existing is None:
            note.deleted_at = ""   # imported notes are never in Trash
            current.append(note)
            by_id[note.id] = note
            added += 1
        elif note.updated_at > existing.updated_at:
            existing.title = note.title
            existing.content = note.content
            existing.updated_at = note.updated_at
            existing.pinned = note.pinned
            existing.tags = list(note.tags)
            existing.archived = note.archived
            existing.folder = note.folder
            updated += 1
        else:
            skipped += 1
    return added, updated, skipped