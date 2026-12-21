"""Markdown formatting helpers for the editor. Pure functions, no UI code.

Flet reports text selections in UTF-16 code units (like Flutter/JavaScript);
Python strings are indexed by code point. The two helpers below convert, so
text with emoji keeps working.
"""


def utf16_to_index(text: str, offset: int) -> int:
    units = 0
    for i, ch in enumerate(text):
        if units >= offset:
            return i
        units += 2 if ord(ch) > 0xFFFF else 1
    return len(text)


def index_to_utf16(text: str, index: int) -> int:
    return sum(2 if ord(ch) > 0xFFFF else 1 for ch in text[:index])


def _stars(text: str, start: int, end: int) -> int:
    """How many '*' (up to 3) sit directly on both sides of text[start:end]."""
    before = 0
    while before < 3 and start - before - 1 >= 0 and text[start - before - 1] == "*":
        before += 1
    after = 0
    while after < 3 and end + after < len(text) and text[end + after] == "*":
        after += 1
    return min(before, after)


def toggle_emphasis(text: str, start: int, end: int, bold: bool):
    """Bold (**) or italic (*) on the selection; applying it again removes it.

    Returns (new_text, new_start, new_end).
    """
    n = 2 if bold else 1
    mark = "*" * n
    sel = text[start:end]
    around = _stars(text, start, end)
    already = around >= 2 if bold else around % 2 == 1

    if already:  # markers just outside the selection: remove them
        new = text[: start - n] + sel + text[end + n:]
        return new, start - n, end - n

    # markers inside the selection (it was selected including them)
    if len(sel) >= 2 * n + 1 and sel.startswith(mark) and sel.endswith(mark):
        if bold or not sel.startswith("**"):
            inner = sel[n:-n]
            return text[:start] + inner + text[end:], start, start + len(inner)

    if start == end:  # nothing selected: drop in a pair and sit between them
        return text[:start] + mark + mark + text[end:], start + n, start + n
    return text[:start] + mark + sel + mark + text[end:], start + n, end + n


def make_link(text: str, start: int, end: int):
    """Turn the selection into a Markdown link, leaving the part to type selected."""
    sel = text[start:end]
    if sel.lower().startswith(("http://", "https://")):
        label = "link text"
        new = text[:start] + f"[{label}]({sel})" + text[end:]
        return new, start + 1, start + 1 + len(label)
    if sel:
        new = text[:start] + f"[{sel}](url)" + text[end:]
        a = start + len(sel) + 3  # just after "[selection]("
        return new, a, a + 3
    label = "link text"
    return text[:start] + f"[{label}](url)" + text[end:], start + 1, start + 1 + len(label)


def apply_format(key: str, text: str, start: int, end: int):
    """key: 'B' bold, 'I' italic, 'K' link."""
    start = max(0, min(start, len(text)))
    end = max(start, min(end, len(text)))
    if key == "B":
        return toggle_emphasis(text, start, end, bold=True)
    if key == "I":
        return toggle_emphasis(text, start, end, bold=False)
    if key == "K":
        return make_link(text, start, end)
    return text, start, end


# ---------- checklists ----------
import re as _re

_CHECK_RE = _re.compile(r"^([ \t]*)([-*+]) \[([ xX])\] ?(.*)$")
_BULLET_RE = _re.compile(r"^([ \t]*)([-*+]) (.*)$")


def _line_bounds(text: str, pos: int):
    pos = max(0, min(pos, len(text)))
    start = text.rfind("\n", 0, pos) + 1
    end = text.find("\n", pos)
    if end == -1:
        end = len(text)
    return start, end


def cycle_checklist(text: str, pos: int):
    """plain/bullet -> unchecked -> checked -> plain. Returns (new_text, new_pos)."""
    start, end = _line_bounds(text, pos)
    line = text[start:end]
    m = _CHECK_RE.match(line)
    if m:
        indent, bullet, mark, rest = m.groups()
        if mark == " ":
            new = f"{indent}{bullet} [x] {rest}"
        else:
            new = f"{indent}{rest}"
    else:
        b = _BULLET_RE.match(line)
        if b:
            indent, bullet, rest = b.groups()
            new = f"{indent}{bullet} [ ] {rest}"
        else:
            indent = line[: len(line) - len(line.lstrip(" \t"))]
            new = f"{indent}- [ ] {line[len(indent):]}"
    delta = len(new) - len(line)
    new_pos = max(start + min(len(new), len(new) - len(new.lstrip(" \t"))), pos + delta)
    new_pos = min(new_pos, start + len(new))
    return text[:start] + new + text[end:], new_pos


def continue_checklist(prev: str, new: str):
    """If `new` is `prev` plus one Enter typed at the end of a checklist item,
    return (text, caret) with the next item started (or the empty item removed).
    Otherwise return None."""
    if len(new) != len(prev) + 1:
        return None
    p = 0
    while p < len(prev) and prev[p] == new[p]:
        p += 1
    p = min(p, len(new) - 1)
    # several newlines in a row make the exact position ambiguous: try each one
    for q in range(p, -1, -1):
        if new[q] != "\n" or new[:q] + new[q + 1:] != prev:
            continue
        start, end = _line_bounds(prev, q)
        if q != end:
            continue
        m = _CHECK_RE.match(prev[start:end])
        if m:
            p = q
            break
    else:
        return None
    indent, bullet, _mark, rest = m.groups()
    if rest.strip() == "":   # empty item: remove it and end the list
        return prev[:start] + prev[end:], start
    ins = f"{indent}{bullet} [ ] "
    return new[: p + 1] + ins + new[p + 1:], p + 1 + len(ins)
