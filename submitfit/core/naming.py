from __future__ import annotations

import datetime as _dt
import os
import re
from pathlib import Path

_INVALID = re.compile(r'[<>:"/\\|?*\x00-\x1f]')
_RESERVED = {"CON", "PRN", "AUX", "NUL", *(f"COM{i}" for i in range(1, 10)), *(f"LPT{i}" for i in range(1, 10))}

TEMPLATE_HELP = "{name} original name · {n} number · {date} today · {kind} file type"


def sanitize(name: str, fallback: str = "file") -> str:
    name = _INVALID.sub("_", name).strip().rstrip(". ")
    if not name:
        name = fallback
    if name.split(".")[0].upper() in _RESERVED:
        name = "_" + name
    return name[:180]


class _SafeDict(dict):
    def __missing__(self, key: str) -> str:
        return "{" + key + "}"


def render_template(template: str, *, stem: str, index: int, count: int, kind: str) -> str:
    width = max(2, len(str(count)))
    values = _SafeDict(
        name=stem,
        n=str(index + 1).zfill(width),
        date=_dt.date.today().isoformat(),
        kind=kind.lower(),
    )
    try:
        rendered = (template or "{name}").format_map(values)
    except (ValueError, IndexError):
        rendered = template or stem
    return sanitize(rendered, fallback=stem)


def unique_path(path: Path, taken: set[str] | None = None) -> Path:
    """Return a path that does not exist on disk (nor in ``taken``), adding ' (2)', ' (3)'..."""
    taken = taken if taken is not None else set()
    candidate = path
    i = 2
    while candidate.exists() or os.path.normcase(str(candidate)) in taken:
        candidate = path.with_name(f"{path.stem} ({i}){path.suffix}")
        i += 1
    taken.add(os.path.normcase(str(candidate)))
    return candidate


def unique_dir(path: Path) -> Path:
    candidate = path
    i = 2
    while candidate.exists():
        candidate = path.with_name(f"{path.name} ({i})")
        i += 1
    return candidate
