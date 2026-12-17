"""PDF optimisation with pikepdf (qpdf) + Pillow.

1. Lossless pass: recompress streams, pack objects into object streams, drop unused
   objects and (optionally) document metadata.
2. If that is not enough, re-encode embedded raster images as JPEG at progressively lower
   quality / resolution. A ladder of settings is binary-searched for the gentlest step that
   fits. Text, vector graphics and fonts are never touched.
"""

from __future__ import annotations

import io
from pathlib import Path

import pikepdf
from pikepdf import Name, PdfImage
from PIL import Image

from .common import CancelToken, CompressionError, ProgressFn, report
from .models import CompressOutcome

# (JPEG quality, scale factor for image pixel dimensions)
LADDER = [(88, 1.0), (82, 1.0), (76, 0.92), (70, 0.84), (64, 0.75), (58, 0.66), (52, 0.57), (46, 0.48), (40, 0.4),
          (35, 0.33), (30, 0.26), (26, 0.2), (22, 0.15), (20, 0.11)]
MIN_IMAGE_BYTES = 6_000


def _open(src: Path) -> pikepdf.Pdf:
    try:
        return pikepdf.open(src)
    except pikepdf.PasswordError as exc:
        raise CompressionError("This PDF is password-protected. Remove the password first.") from exc
    except pikepdf.PdfError as exc:
        raise CompressionError("This PDF is damaged or not a valid PDF.") from exc


def _strip(pdf: pikepdf.Pdf) -> None:
    if Name.Metadata in pdf.Root:
        del pdf.Root[Name.Metadata]
    try:
        if pdf.trailer.get(Name.Info) is not None:
            del pdf.trailer[Name.Info]
    except Exception:
        pass


def _save(pdf: pikepdf.Pdf, path: Path) -> int:
    pdf.remove_unreferenced_resources()
    pdf.save(path, compress_streams=True, object_stream_mode=pikepdf.ObjectStreamMode.generate,
             recompress_flate=True, stream_decode_level=pikepdf.StreamDecodeLevel.generalized)
    return path.stat().st_size


def _recompress_images(pdf: pikepdf.Pdf, quality: int, scale: float, cancel: CancelToken) -> int:
    changed = 0
    for obj in list(pdf.objects):
        cancel.check()
        if not isinstance(obj, pikepdf.Stream):
            continue
        if obj.get(Name.Subtype) != Name.Image:
            continue
        if obj.get(Name.ImageMask, False) or isinstance(obj.get(Name.Mask), pikepdf.Array):
            continue
        if int(obj.get(Name.BitsPerComponent, 8)) == 1:
            continue
        try:
            raw_len = len(obj.read_raw_bytes())
        except Exception:
            continue
        if raw_len < MIN_IMAGE_BYTES:
            continue
        try:
            pil = PdfImage(obj).as_pil_image()
        except Exception:
            continue  # exotic colour spaces / filters: leave untouched
        if pil.mode in ("1",):
            continue
        if pil.mode == "L":
            pass
        elif pil.mode != "RGB":
            try:
                pil = pil.convert("RGB")
            except Exception:
                continue
        if scale < 1.0:
            w = max(16, round(pil.width * scale))
            h = max(16, round(pil.height * scale))
            if (w, h) != pil.size:
                pil = pil.resize((w, h), Image.Resampling.LANCZOS)
        buf = io.BytesIO()
        pil.save(buf, "JPEG", quality=quality, optimize=True, progressive=True)
        data = buf.getvalue()
        if len(data) >= raw_len:
            continue
        obj.write(data, filter=Name.DCTDecode)
        obj.Width = pil.width
        obj.Height = pil.height
        obj.ColorSpace = Name.DeviceGray if pil.mode == "L" else Name.DeviceRGB
        obj.BitsPerComponent = 8
        for key in (Name.DecodeParms, Name.Decode, Name.Intent):
            if key in obj:
                del obj[key]
        changed += 1
    return changed


def compress_pdf(src: Path, dst_stem: Path, target: int, *, strip_metadata: bool = True,
                 cancel: CancelToken | None = None, progress: ProgressFn = None) -> CompressOutcome:
    cancel = cancel or CancelToken()
    src = Path(src)
    out = dst_stem.with_suffix(".pdf")
    original = src.stat().st_size

    with _open(src) as pdf:
        if strip_metadata:
            _strip(pdf)
        size = _save(pdf, out)
    report(progress, 0.15)
    if size <= target:
        if size >= original and not strip_metadata:
            out.write_bytes(src.read_bytes())
            return CompressOutcome(out, ".pdf", "Already within limit — original kept", kept_original=True)
        return CompressOutcome(out, ".pdf", "Lossless optimisation (streams & structure)")

    lossless_size = size
    tmp = dst_stem.with_name(dst_stem.name + ".try.pdf")
    best: tuple[int, int, int] | None = None   # (ladder index, size, images changed)
    smallest: tuple[int, int, int] | None = None

    def attempt(i: int) -> tuple[int, int]:
        q, s = LADDER[i]
        with _open(src) as pdf:
            if strip_metadata:
                _strip(pdf)
            n = _recompress_images(pdf, q, s, cancel)
            if n == 0:
                return lossless_size, 0
            return _save(pdf, tmp), n

    lo, hi = 0, len(LADDER) - 1
    steps = 0
    try:
        while lo <= hi:
            cancel.check()
            mid = (lo + hi) // 2
            size_i, n = attempt(mid)
            steps += 1
            report(progress, min(0.15 + 0.2 * steps, 0.95))
            if n == 0:
                break  # nothing recompressible
            if smallest is None or size_i < smallest[1]:
                smallest = (mid, size_i, n)
            if size_i <= target:
                best = (mid, size_i, n)
                tmp.replace(out)
                hi = mid - 1
            else:
                lo = mid + 1
        if best is None and smallest is not None and smallest[1] < lossless_size:
            # Nothing fit; keep the smallest attempt so the user sees the best effort.
            idx = smallest[0]
            size_i, n = attempt(idx)
            tmp.replace(out)
            best = (idx, size_i, n)
    finally:
        tmp.unlink(missing_ok=True)

    report(progress, 1.0)
    if best is None:
        return CompressOutcome(out, ".pdf", "No compressible images — text/vector content kept as-is")
    q, s = LADDER[best[0]]
    pct = int(round(s * 100))
    return CompressOutcome(out, ".pdf", f"{best[2]} image(s) re-encoded · JPEG quality {q} · {pct}% resolution")
