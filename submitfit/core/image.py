"""Image compression with Pillow.

Strategy: find the highest encoder quality that fits the target at full resolution
(binary search). If even the lowest acceptable quality is too large, shrink the pixel
dimensions by the estimated ratio and search again. Repeats until it fits or the image
would become unusably small.
"""

from __future__ import annotations

import io
import math
import shutil
from dataclasses import dataclass
from pathlib import Path

from PIL import Image, ImageOps

from .common import CancelToken, CompressionError, ProgressFn, report
from .models import CompressOutcome, ImageFormat

Image.MAX_IMAGE_PIXELS = 300_000_000  # allow big scans, still guard against decompression bombs

Q_MAX = 92
Q_MIN = 38
MIN_SIDE = 48

_EXT = {"JPEG": ".jpg", "WEBP": ".webp", "PNG": ".png"}


@dataclass
class _Encoded:
    data: bytes
    fmt: str
    quality: int | None
    size: tuple[int, int]
    colors: int | None = None


def _has_alpha(im: Image.Image) -> bool:
    if im.mode in ("RGBA", "LA", "PA"):
        alpha = im.getchannel("A")
        return alpha.getextrema()[0] < 255
    if im.mode == "P" and "transparency" in im.info:
        return True
    return False


def _choose_format(src_fmt: str, alpha: bool, wanted: ImageFormat) -> list[str]:
    """Ordered list of formats to try."""
    if wanted == ImageFormat.JPEG:
        return ["JPEG"]
    if wanted == ImageFormat.WEBP:
        return ["WEBP"]
    if wanted == ImageFormat.PNG:
        return ["PNG"]
    # AUTO: keep the original format when that is reasonable, fall back to a smaller one.
    if src_fmt in ("JPEG", "MPO"):
        return ["JPEG"]
    if src_fmt == "WEBP":
        return ["WEBP"]
    if alpha:
        return ["PNG", "WEBP"]  # keep transparency
    if src_fmt == "PNG" or src_fmt == "GIF":
        return ["PNG", "JPEG"]  # lossless first (screenshots, diagrams), then photo-style
    return ["JPEG"]  # BMP, TIFF, ... -> widely accepted JPEG


def _prepare(im: Image.Image, fmt: str) -> Image.Image:
    if fmt == "JPEG":
        if im.mode in ("RGBA", "LA", "PA") or (im.mode == "P" and "transparency" in im.info):
            rgba = im.convert("RGBA")
            bg = Image.new("RGB", rgba.size, (255, 255, 255))
            bg.paste(rgba, mask=rgba.getchannel("A"))
            return bg
        if im.mode not in ("RGB", "L"):
            return im.convert("RGB")
        return im
    if fmt == "WEBP":
        if im.mode not in ("RGB", "RGBA"):
            return im.convert("RGBA" if _has_alpha(im) else "RGB")
        return im
    # PNG
    if im.mode in ("I;16", "I", "F", "CMYK", "YCbCr", "LAB", "HSV"):
        return im.convert("RGB")
    return im


def _encode(im: Image.Image, fmt: str, quality: int | None, extra: dict, colors: int | None = None) -> bytes:
    buf = io.BytesIO()
    if fmt == "JPEG":
        im.save(buf, "JPEG", quality=quality, optimize=True, progressive=True,
                subsampling=0 if quality and quality >= 90 else 2, **extra)
    elif fmt == "WEBP":
        im.save(buf, "WEBP", quality=quality, method=4, **extra)
    else:
        target = im
        if colors:
            if im.mode in ("RGBA", "LA", "PA") or (im.mode == "P" and "transparency" in im.info):
                target = im.convert("RGBA").quantize(colors=colors, method=Image.Quantize.FASTOCTREE)
            else:
                target = im.convert("RGB").quantize(colors=colors, method=Image.Quantize.MEDIANCUT)
        target.save(buf, "PNG", optimize=True, **extra)
    return buf.getvalue()


def _search_lossy(im: Image.Image, fmt: str, target: int, extra: dict, cancel: CancelToken) -> _Encoded | None:
    """Highest quality in [Q_MIN, Q_MAX] that fits; None if Q_MIN is too big."""
    lo, hi = Q_MIN, Q_MAX
    best: _Encoded | None = None
    smallest: bytes | None = None
    # Quick check at the top quality.
    data = _encode(im, fmt, hi, extra)
    if len(data) <= target:
        return _Encoded(data, fmt, hi, im.size)
    while lo <= hi:
        cancel.check()
        mid = (lo + hi) // 2
        data = _encode(im, fmt, mid, extra)
        if len(data) <= target:
            best = _Encoded(data, fmt, mid, im.size)
            lo = mid + 1
        else:
            smallest = data
            hi = mid - 1
    return best


def _search_png(im: Image.Image, target: int, extra: dict, cancel: CancelToken) -> _Encoded | None:
    data = _encode(im, "PNG", None, extra)
    if len(data) <= target:
        return _Encoded(data, "PNG", None, im.size)
    for colors in (256, 128, 64):
        cancel.check()
        data = _encode(im, "PNG", None, extra, colors=colors)
        if len(data) <= target:
            return _Encoded(data, "PNG", None, im.size, colors)
    return None


def _smallest_size(im: Image.Image, fmt: str, extra: dict) -> int:
    if fmt == "PNG":
        return len(_encode(im, "PNG", None, extra, colors=64))
    return len(_encode(im, fmt, Q_MIN, extra))


def _fit_format(im: Image.Image, fmt: str, target: int, extra: dict, cancel: CancelToken,
                progress: ProgressFn, p0: float, p1: float) -> _Encoded | None:
    work = _prepare(im, fmt)
    scale = 1.0
    w0, h0 = work.size
    for attempt in range(12):
        cancel.check()
        report(progress, p0 + (p1 - p0) * min(attempt / 6, 0.95))
        if scale < 1.0:
            size = (max(1, round(w0 * scale)), max(1, round(h0 * scale)))
            cur = work.resize(size, Image.Resampling.LANCZOS)
        else:
            cur = work
        found = _search_png(cur, target, extra, cancel) if fmt == "PNG" else _search_lossy(cur, fmt, target, extra, cancel)
        if found is not None:
            return found
        if min(cur.size) <= MIN_SIDE:
            return None
        smallest = _smallest_size(cur, fmt, extra)
        # Encoded size is roughly proportional to pixel count.
        ratio = math.sqrt(target / max(smallest, 1)) * 0.95
        ratio = min(ratio, 0.9)  # always make real progress
        scale *= max(ratio, 0.25)
        if min(w0, h0) * scale < MIN_SIDE:
            scale = MIN_SIDE / min(w0, h0)
    return None


def _metadata_args(im: Image.Image, strip: bool, fmt: str) -> dict:
    extra: dict = {}
    icc = im.info.get("icc_profile")
    if icc and fmt in ("JPEG", "WEBP", "PNG"):
        extra["icc_profile"] = icc  # colour profile is not personal data; keep colours right
    if not strip and fmt in ("JPEG", "WEBP", "PNG"):
        try:
            exif = im.getexif()
            if len(exif):
                extra["exif"] = exif.tobytes()
        except Exception:
            pass
    return extra


def compress_image(src: Path, dst_stem: Path, target: int, *, image_format: ImageFormat = ImageFormat.AUTO,
                   strip_metadata: bool = True, cancel: CancelToken | None = None,
                   progress: ProgressFn = None) -> CompressOutcome:
    cancel = cancel or CancelToken()
    src = Path(src)
    original_size = src.stat().st_size
    try:
        with Image.open(src) as opened:
            src_fmt = opened.format or ""
            opened.load()
            im = ImageOps.exif_transpose(opened) or opened
            im.info.setdefault("icc_profile", opened.info.get("icc_profile"))
            if im.info.get("icc_profile") is None:
                im.info.pop("icc_profile", None)
            if "transparency" in opened.info:
                im.info["transparency"] = opened.info["transparency"]
    except Image.DecompressionBombError as exc:
        raise CompressionError("Image is too large to process safely.") from exc
    except Exception as exc:
        raise CompressionError(f"Not a readable image ({exc.__class__.__name__}).") from exc

    alpha = _has_alpha(im)
    formats = _choose_format(src_fmt, alpha, image_format)
    same_format = (src_fmt in ("JPEG", "MPO") and formats[0] == "JPEG") or src_fmt == formats[0]

    # Already fits and nothing to change: keep the original bytes untouched.
    if original_size <= target and same_format and not strip_metadata:
        out = dst_stem.with_suffix(src.suffix.lower())
        shutil.copyfile(src, out)
        report(progress, 1.0)
        return CompressOutcome(out, out.suffix, "Already within limit — original kept", kept_original=True)

    # Already fits but metadata must go: re-save at (near) original quality.
    if original_size <= target and same_format and strip_metadata:
        fmt = formats[0]
        extra = _metadata_args(im, True, fmt)
        prepared = _prepare(im, fmt)
        data = None
        if fmt == "JPEG":
            try:
                data = _encode_keep(opened_path=src, extra=extra) if im.size == _size_of(src) else None
            except Exception:
                data = None
            if data is None:
                data = _encode(prepared, "JPEG", 95, extra)
        elif fmt == "PNG":
            data = _encode(prepared, "PNG", None, extra)
        else:
            data = _encode(prepared, fmt, 95, extra)
        if len(data) <= target:
            out = dst_stem.with_suffix(_EXT[fmt] if fmt != "JPEG" else _jpeg_ext(src))
            out.write_bytes(data)
            report(progress, 1.0)
            return CompressOutcome(out, out.suffix, "Metadata removed, quality kept")

    best: _Encoded | None = None
    span = 1.0 / len(formats)
    for i, fmt in enumerate(formats):
        extra = _metadata_args(im, strip_metadata, fmt)
        found = _fit_format(im, fmt, target, extra, cancel, progress, i * span, (i + 1) * span)
        if found is not None:
            best = found
            break

    if best is None:
        # Report the smallest thing we could make so the UI can show how far off it is.
        fmt = formats[-1]
        work = _prepare(im, fmt)
        scale = MIN_SIDE / max(1, min(work.size))
        small = work.resize((max(1, round(work.width * scale)), max(1, round(work.height * scale))),
                            Image.Resampling.LANCZOS) if scale < 1 else work
        extra = _metadata_args(im, strip_metadata, fmt)
        data = _encode(small, fmt, Q_MIN if fmt != "PNG" else None, extra, colors=64 if fmt == "PNG" else None)
        best = _Encoded(data, fmt, Q_MIN, small.size)

    ext = _jpeg_ext(src) if best.fmt == "JPEG" else _EXT[best.fmt]
    out = dst_stem.with_suffix(ext)
    out.write_bytes(best.data)
    report(progress, 1.0)
    w, h = best.size
    parts = [best.fmt if best.fmt != "JPEG" else "JPEG"]
    if best.quality is not None and best.fmt != "PNG":
        parts.append(f"quality {best.quality}")
    if best.colors:
        parts.append(f"{best.colors} colours")
    parts.append(f"{w}×{h}")
    if (w, h) != im.size:
        parts.append(f"(was {im.width}×{im.height})")
    return CompressOutcome(out, ext, " · ".join(parts))


def _jpeg_ext(src: Path) -> str:
    ext = src.suffix.lower()
    return ext if ext in (".jpg", ".jpeg") else ".jpg"


def _size_of(path: Path) -> tuple[int, int]:
    with Image.open(path) as im:
        transposed = ImageOps.exif_transpose(im)
        return (transposed or im).size


def _encode_keep(opened_path: Path, extra: dict) -> bytes | None:
    """Re-save a JPEG with its original quantisation tables (minimal generation loss).

    Only valid when no EXIF rotation is needed (otherwise the pixels change)."""
    with Image.open(opened_path) as im:
        if im.format != "JPEG":
            return None
        orientation = im.getexif().get(0x0112, 1)
        if orientation not in (0, 1):
            return None
        buf = io.BytesIO()
        im.save(buf, "JPEG", quality="keep", subsampling="keep", qtables="keep", optimize=True, **extra)
        return buf.getvalue()
