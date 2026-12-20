import uuid
from dataclasses import asdict, dataclass, field
from datetime import datetime, timezone
import re

def _now() -> str:
    return datetime.now(timezone.utc).isoformat(timespec="seconds")

# Markdown pieces that should not show up in one-line previews and titles.
_PREFIX = re.compile(r"^(?:(?:#{1,6}|[-*+>]|\d{1,3}[.)])(?:\s+|$))+")
_CHECKBOX = re.compile(r"^\[[ xX]\]\s+")
_SKIP_LINE = re.compile(r"^(?:`{3,}.*|~{3,}.*|[-*_=]{3,})$")   # code fences, rules
_IMAGE = re.compile(r"!\[([^\]]*)\]\([^)]*\)")
_LINK = re.compile(r"\[([^\]]+)\]\([^)]*\)")
_CODE = re.compile(r"`([^`]+)`")
_BOLD = re.compile(r"(\*\*|__)(?=\S)(.+?)(?<=\S)\1")
_STRIKE = re.compile(r"~~(?=\S)(.+?)(?<=\S)~~")
_ITALIC_STAR = re.compile(r"(?<![*\w])\*(?=\S)([^*]+?)(?<=\S)\*(?![*\w])")
_ITALIC_UNDER = re.compile(r"(?<!\w)_(?=\S)([^_]+?)(?<=\S)_(?!\w)")


def strip_markdown(line: str) -> str:
    """One line of Markdown as plain text; '' for lines that carry no text."""
    line = line.strip()
    if _SKIP_LINE.match(line):
        return ""
    line = _PREFIX.sub("", line).strip()
    line = _CHECKBOX.sub("", line)
    line = _IMAGE.sub(r"\1", line)
    line = _LINK.sub(r"\1", line)
    line = _CODE.sub(r"\1", line)
    line = _BOLD.sub(r"\2", line)
    line = _STRIKE.sub(r"\1", line)
    line = _ITALIC_STAR.sub(r"\1", line)
    line = _ITALIC_UNDER.sub(r"\1", line)
    return line.strip()


def derive_title(content: str, limit: int = 60) -> str:
    """First line of a note that has text, as plain text; '' if none."""
    for line in content.splitlines():
        text = strip_markdown(line)
        if text:
            return text[:limit].rstrip()
    return ""

@dataclass
class Note:
    id: str = field(default_factory=lambda: uuid.uuid4().hex)
    title: str = ""
    content: str = ""
    updated_at: str = field(default_factory=_now)
    created_at: str = field(default_factory=_now)
    pinned: bool = False

    def touch(self) -> None:
        self.updated_at = _now()

    def to_dict(self) -> dict:
        return asdict(self)

    @classmethod
    def from_dict(cls, data: dict) -> "Note":
        updated = data.get("updated_at") or _now()
        return cls(
            id=data.get("id") or uuid.uuid4().hex,
            title=data.get("title", ""),
            content=data.get("content", ""),
            updated_at=updated,
            created_at=data.get("created_at") or updated,
            pinned=bool(data.get("pinned", False)),
        )