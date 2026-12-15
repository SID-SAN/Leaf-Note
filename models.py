import uuid
from dataclasses import asdict, dataclass, field
from datetime import datetime, timezone
import re

def _now() -> str:
    return datetime.now(timezone.utc).isoformat(timespec="seconds")

_PREFIX = re.compile(r"^(?:(?:#{1,6}|[-*+>])(?:\s+|$))+")
def derive_title(content: str, limit: int = 60) -> str:
    """First non-empty line of a note, minus Markdown markers; '' if none."""
    for line in content.splitlines():
        line = _PREFIX.sub("", line.strip()).strip()
        if line:
            return line[:limit].rstrip()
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