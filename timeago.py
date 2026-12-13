"""Human-friendly dates for notes. Timestamps are stored as UTC ISO strings."""
from datetime import datetime, timezone


def _parse(iso: str) -> datetime | None:
    try:
        dt = datetime.fromisoformat(iso)
    except (TypeError, ValueError):
        return None
    if dt.tzinfo is None:
        dt = dt.replace(tzinfo=timezone.utc)
    return dt.astimezone()  # to the user's local time zone


def format_date(iso: str, now: datetime | None = None) -> str:
    """'12 Dec' this year, '12 Dec 2025' otherwise."""
    dt = _parse(iso)
    if dt is None:
        return ""
    now = (now or datetime.now(timezone.utc)).astimezone()
    text = f"{dt.day} {dt:%b}"
    return text if dt.year == now.year else f"{text} {dt.year}"


def relative_time(iso: str, now: datetime | None = None) -> str:
    """'just now', '5 min ago', '2 h ago', 'Yesterday', '3 days ago', '12 Dec'."""
    dt = _parse(iso)
    if dt is None:
        return ""
    now = (now or datetime.now(timezone.utc)).astimezone()
    seconds = (now - dt).total_seconds()
    if seconds < 60:  # also covers small clock differences (negative values)
        return "just now"
    if seconds < 3600:
        return f"{int(seconds // 60)} min ago"
    days = (now.date() - dt.date()).days
    if days == 0:
        return f"{int(seconds // 3600)} h ago"
    if days == 1:
        return "Yesterday"
    if days < 7:
        return f"{days} days ago"
    return format_date(iso, now)