"""Office documents (.docx/.pptx/.xlsx and OpenDocument).

These are ZIP containers. Text/XML parts are re-packed with maximum Deflate; embedded
JPEG/PNG pictures are re-encoded in place (same format and file name, so no relationship
or manifest edits are needed). Author fields can be blanked.
"""

from __future__ import annotations

import io
import re
import zipfile
from pathlib import Path

from PIL import Image

from .common import CancelToken, CompressionError, ProgressFn, report
from .models import CompressOutcome

MEDIA_DIRS = ("word/media/", "ppt/media/", "xl/media/", "Pictures/")
LADDER = [(88, 1.0), (80, 1.0), (74, 0.9), (68, 0.8), (62, 0.7), (55, 0.6), (48, 0.5), (42, 0.42), (36, 0.34),
          (30, 0.26), (26, 0.2)]


def floor_bytes(src: Path) -> int:
    """Rough smallest size: non-media parts, deflated, plus a sliver per picture."""
    try:
        with zipfile.ZipFile(src) as zf:
            total = 0
            for info in zf.infolist():
                if info.filename.startswith(MEDIA_DIRS):
                    total += 2_000
                else:
                    total += info.compress_size + 60 + len(info.filename)
            return total + 200
    except Exception:
        return Path(src).stat().st_size


def _is_picture(name: str) -> bool:
    return name.startswith(MEDIA_DIRS) and name.lower().endswith((".jpg", ".jpeg", ".png"))


def _recompress_picture(data: bytes, name: str, quality: int, scale: float) -> bytes:
    try:
        with Image.open(io.BytesIO(data)) as im:
            im.load()
            img = im
            if scale < 1.0:
                w, h = max(8, round(img.width * scale)), max(8, round(img.height * scale))
                img = img.resize((w, h), Image.Resampling.LANCZOS)
            buf = io.BytesIO()
            if name.lower().endswith(".png"):
                if scale >= 1.0 and quality >= 80:
                    img.save(buf, "PNG", optimize=True)
                else:
                    colors = 256 if quality >= 55 else 128
                    q = img.convert("RGBA").quantize(colors=colors, method=Image.Quantize.FASTOCTREE) \
                        if img.mode in ("RGBA", "LA", "P") else img.convert("RGB").quantize(colors=colors)
                    q.save(buf, "PNG", optimize=True)
            else:
                rgb = img.convert("RGB") if img.mode not in ("RGB", "L") else img
                rgb.save(buf, "JPEG", quality=quality, optimize=True, progressive=True)
            new = buf.getvalue()
            return new if len(new) < len(data) else data
    except Exception:
        return data


_AUTHOR_RE = re.compile(rb"(<(dc:creator|cp:lastModifiedBy|meta:initial-creator|dc:creator)[^>]*>)(.*?)(</\2>)", re.S)


def _strip_core(data: bytes) -> bytes:
    return _AUTHOR_RE.sub(lambda m: m.group(1) + m.group(4), data)


def _build(src: Path, out: Path, quality: int, scale: float, strip: bool, cancel: CancelToken) -> int:
    with zipfile.ZipFile(src) as zin, zipfile.ZipFile(out, "w") as zout:
        for info in zin.infolist():
            cancel.check()
            data = zin.read(info.filename)
            if _is_picture(info.filename) and (quality < 100):
                data = _recompress_picture(data, info.filename, quality, scale)
            if strip and info.filename in ("docProps/core.xml", "meta.xml"):
                data = _strip_core(data)
            ni = zipfile.ZipInfo(info.filename, date_time=info.date_time)
            ni.external_attr = info.external_attr
            if info.filename == "mimetype":  # OpenDocument requires it first & stored
                ni.compress_type = zipfile.ZIP_STORED
                zout.writestr(ni, data)
            else:
                ni.compress_type = zipfile.ZIP_DEFLATED
                zout.writestr(ni, data, compresslevel=9)
    return out.stat().st_size


def compress_office(src: Path, dst_stem: Path, target: int, *, strip_metadata: bool = True,
                    cancel: CancelToken | None = None, progress: ProgressFn = None) -> CompressOutcome:
    cancel = cancel or CancelToken()
    src = Path(src)
    if not zipfile.is_zipfile(src):
        raise CompressionError("This document is not in a modern (zip-based) format; it will be copied as-is.")
    ext = src.suffix.lower()
    out = dst_stem.with_suffix(ext)
    original = src.stat().st_size
    if original <= target and not strip_metadata:
        out.write_bytes(src.read_bytes())
        report(progress, 1.0)
        return CompressOutcome(out, ext, "Already within limit — original kept", kept_original=True)

    size = _build(src, out, 100, 1.0, strip_metadata, cancel)
    report(progress, 0.15)
    if size <= target:
        if size >= original and not strip_metadata:
            out.write_bytes(src.read_bytes())
            return CompressOutcome(out, ext, "Already within limit — original kept", kept_original=True)
        return CompressOutcome(out, ext, "Repacked losslessly")

    tmp = dst_stem.with_name(dst_stem.name + ".try" + ext)
    best = None
    smallest = (None, size)
    lo, hi, steps = 0, len(LADDER) - 1, 0
    try:
        while lo <= hi:
            mid = (lo + hi) // 2
            q, s = LADDER[mid]
            sz = _build(src, tmp, q, s, strip_metadata, cancel)
            steps += 1
            report(progress, min(0.15 + 0.22 * steps, 0.95))
            if sz < smallest[1]:
                smallest = (mid, sz)
            if sz <= target:
                best = mid
                tmp.replace(out)
                hi = mid - 1
            else:
                lo = mid + 1
        if best is None and smallest[0] is not None:
            q, s = LADDER[smallest[0]]
            _build(src, out, q, s, strip_metadata, cancel)
            best = smallest[0]
    finally:
        tmp.unlink(missing_ok=True)
    report(progress, 1.0)
    if best is None:
        return CompressOutcome(out, ext, "Repacked losslessly (no compressible pictures)")
    q, s = LADDER[best]
    return CompressOutcome(out, ext, f"Pictures re-encoded · quality {q} · {int(s * 100)}% resolution")
