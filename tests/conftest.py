from __future__ import annotations

import io
import os
import random
import subprocess
import zipfile
from pathlib import Path

import pytest
from PIL import Image, ImageDraw, ImageFilter

from submitfit.core import ffmpeg

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")


def make_photo(path: Path, size=(2400, 1600), seed=1, fmt=None, quality=95, exif=False) -> Path:
    """A photo-like image: gradients + shapes + fine noise (compresses like a real photo)."""
    rnd = random.Random(seed)
    w, h = size
    base = Image.linear_gradient("L").resize(size).convert("RGB")
    r = Image.linear_gradient("L").rotate(90).resize(size)
    im = Image.merge("RGB", (base.getchannel(0), r, Image.new("L", size, 120)))
    d = ImageDraw.Draw(im)
    for _ in range(60):
        x, y = rnd.randrange(w), rnd.randrange(h)
        rad = rnd.randrange(20, max(21, w // 6))
        d.ellipse((x - rad, y - rad, x + rad, y + rad), fill=tuple(rnd.randrange(256) for _ in range(3)))
    im = im.filter(ImageFilter.GaussianBlur(3))
    noise = Image.effect_noise(size, 40).convert("RGB")
    im = Image.blend(im, noise, 0.18)
    kwargs = {}
    if exif:
        ex = Image.Exif()
        ex[0x010F] = "TestCamera"  # Make
        ex[0x013B] = "Jane Example"  # Artist
        kwargs["exif"] = ex.tobytes()
    fmt = fmt or {".jpg": "JPEG", ".jpeg": "JPEG", ".png": "PNG", ".webp": "WEBP", ".bmp": "BMP", ".tif": "TIFF"}[path.suffix.lower()]
    if fmt in ("JPEG", "WEBP"):
        kwargs["quality"] = quality
    im.save(path, fmt, **kwargs)
    return path


@pytest.fixture
def photo(tmp_path: Path) -> Path:
    return make_photo(tmp_path / "photo.jpg")


@pytest.fixture
def make_pdf(tmp_path: Path):
    def _make(name="scan.pdf", pages=3, size=(2000, 2600)) -> Path:
        imgs = []
        for i in range(pages):
            p = tmp_path / f"_page{i}.jpg"
            make_photo(p, size=size, seed=10 + i, quality=95)
            imgs.append(Image.open(p).convert("RGB"))
        out = tmp_path / name
        imgs[0].save(out, "PDF", save_all=True, append_images=imgs[1:], resolution=200, quality=95)
        for im in imgs:
            im.close()
        return out
    return _make


@pytest.fixture
def make_docx(tmp_path: Path):
    def _make(name="report.docx", pictures=3) -> Path:
        out = tmp_path / name
        with zipfile.ZipFile(out, "w", zipfile.ZIP_DEFLATED) as zf:
            zf.writestr("[Content_Types].xml", '<?xml version="1.0"?><Types xmlns="http://schemas.openxmlformats.org/package/2006/content-types"/>')
            zf.writestr("word/document.xml", "<w:document>" + "<w:p>Hello world</w:p>" * 200 + "</w:document>")
            zf.writestr("docProps/core.xml", '<cp:coreProperties><dc:creator>Jane Example</dc:creator>'
                                             '<cp:lastModifiedBy>Jane Example</cp:lastModifiedBy></cp:coreProperties>')
            for i in range(pictures):
                buf = io.BytesIO()
                p = tmp_path / f"_pic{i}.jpg"
                make_photo(p, size=(1800, 1200), seed=30 + i)
                zf.write(p, f"word/media/image{i + 1}.jpeg", compress_type=zipfile.ZIP_STORED)
        return out
    return _make


needs_ffmpeg = pytest.mark.skipif(not ffmpeg.available(), reason="FFmpeg not installed")


def _ff(*args: str) -> None:
    subprocess.run([str(ffmpeg.ffmpeg_path()), "-hide_banner", "-loglevel", "error", "-y", *args], check=True)


@pytest.fixture
def make_video(tmp_path: Path):
    def _make(name="clip.mp4", seconds=6, size="1280x720", audio=True) -> Path:
        out = tmp_path / name
        args = ["-f", "lavfi", "-i", f"testsrc2=size={size}:rate=30:duration={seconds}"]
        if audio:
            args += ["-f", "lavfi", "-i", f"sine=frequency=440:duration={seconds}"]
        args += ["-c:v", "libx264" if "libx264" in ffmpeg.encoders() else "mpeg4", "-b:v", "8M"]
        if audio:
            args += ["-c:a", "aac", "-b:a", "192k"]
        args += ["-metadata", "title=Secret title", "-shortest", str(out)]
        _ff(*args)
        return out
    return _make


@pytest.fixture
def make_audio(tmp_path: Path):
    def _make(name="voice.wav", seconds=20) -> Path:
        out = tmp_path / name
        _ff("-f", "lavfi", "-i", f"sine=frequency=330:duration={seconds}", "-ac", "2", "-ar", "44100", str(out))
        return out
    return _make
