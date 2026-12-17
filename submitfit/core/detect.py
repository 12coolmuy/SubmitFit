from __future__ import annotations

import os
from pathlib import Path

from .models import Kind

IMAGE_EXT = {".jpg", ".jpeg", ".jfif", ".png", ".webp", ".bmp", ".tif", ".tiff", ".gif"}
VIDEO_EXT = {".mp4", ".mov", ".m4v", ".mkv", ".avi", ".webm", ".wmv", ".flv", ".3gp", ".mpg", ".mpeg", ".ts", ".mts", ".m2ts"}
AUDIO_EXT = {".mp3", ".wav", ".m4a", ".aac", ".flac", ".ogg", ".oga", ".opus", ".wma", ".aif", ".aiff"}
PDF_EXT = {".pdf"}
OFFICE_EXT = {".docx", ".pptx", ".xlsx", ".odt", ".odp", ".ods"}


def detect_kind(path: Path) -> Kind:
    ext = Path(path).suffix.lower()
    if ext in IMAGE_EXT:
        if ext == ".gif" and _is_animated(path):
            return Kind.OTHER  # animated GIFs are copied as-is (see limitations)
        return Kind.IMAGE
    if ext in VIDEO_EXT:
        return Kind.VIDEO
    if ext in AUDIO_EXT:
        return Kind.AUDIO
    if ext in PDF_EXT:
        return Kind.PDF
    if ext in OFFICE_EXT:
        return Kind.OFFICE
    return Kind.OTHER


def _is_animated(path: Path) -> bool:
    try:
        from PIL import Image

        with Image.open(path) as im:
            return bool(getattr(im, "is_animated", False))
    except Exception:
        return False


def expand_paths(paths: list[str | Path]) -> list[tuple[Path, str]]:
    """Expand dropped files/folders into (file, relative sub-folder) pairs.

    Folders are walked recursively; hidden files and folders are skipped. The relative
    sub-folder starts with the dropped folder's own name, so its structure can be
    recreated in the output.
    """
    out: list[tuple[Path, str]] = []
    seen: set[str] = set()
    for raw in paths:
        p = Path(raw)
        if p.is_file():
            key = os.path.normcase(str(p.resolve()))
            if key not in seen:
                seen.add(key)
                out.append((p, ""))
        elif p.is_dir():
            root_name = p.name
            for dirpath, dirnames, filenames in os.walk(p):
                dirnames[:] = sorted(d for d in dirnames if not d.startswith("."))
                for fn in sorted(filenames):
                    if fn.startswith(".") or fn.lower() in ("thumbs.db", "desktop.ini"):
                        continue
                    fp = Path(dirpath) / fn
                    key = os.path.normcase(str(fp.resolve()))
                    if key in seen:
                        continue
                    seen.add(key)
                    rel = Path(dirpath).relative_to(p)
                    rel_dir = root_name if str(rel) == "." else str(Path(root_name) / rel)
                    out.append((fp, rel_dir.replace("\\", "/")))
    return out
