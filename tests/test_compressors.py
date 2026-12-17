import zipfile
from pathlib import Path

import pikepdf
import pytest
from PIL import Image

from submitfit.core import ffmpeg, media
from submitfit.core.common import CancelToken, Cancelled
from submitfit.core.image import compress_image
from submitfit.core.models import ImageFormat
from submitfit.core.office import compress_office
from submitfit.core.pdf import compress_pdf

from .conftest import make_photo, needs_ffmpeg


@pytest.mark.parametrize("target", [800_000, 300_000, 120_000, 40_000])
def test_jpeg_hits_target(photo: Path, tmp_path: Path, target: int):
    before = photo.stat().st_size
    assert before > target
    out = compress_image(photo, tmp_path / "out", target)
    size = out.path.stat().st_size
    assert size <= target
    assert size >= target * 0.5, "should use the budget, not waste it"
    with Image.open(out.path) as im:
        assert im.format == "JPEG"


def test_quality_preferred_over_downscale(photo: Path, tmp_path: Path):
    out = compress_image(photo, tmp_path / "out", int(photo.stat().st_size * 0.5))
    with Image.open(out.path) as im:
        assert im.size == (2400, 1600)


def test_tiny_target_downscales(photo: Path, tmp_path: Path):
    out = compress_image(photo, tmp_path / "out", 25_000)
    assert out.path.stat().st_size <= 25_000
    with Image.open(out.path) as im:
        assert im.width < 2400


def test_png_with_alpha_stays_transparent(tmp_path: Path):
    src = tmp_path / "logo.png"
    im = Image.open(make_photo(tmp_path / "base.png", size=(1200, 900))).convert("RGBA")
    alpha = Image.new("L", im.size, 0)
    alpha.paste(255, (100, 100, 1100, 800))
    im.putalpha(alpha)
    im.save(src)
    out = compress_image(src, tmp_path / "out", int(src.stat().st_size * 0.3))
    assert out.path.stat().st_size <= int(src.stat().st_size * 0.3)
    with Image.open(out.path) as res:
        assert res.format in ("PNG", "WEBP")
        assert res.convert("RGBA").getchannel("A").getextrema()[0] == 0


def test_bmp_converted_to_jpeg(tmp_path: Path):
    src = make_photo(tmp_path / "scan.bmp", size=(1000, 800))
    out = compress_image(src, tmp_path / "out", 200_000)
    assert out.ext == ".jpg" and out.path.stat().st_size <= 200_000


def test_forced_webp(photo: Path, tmp_path: Path):
    out = compress_image(photo, tmp_path / "out", 200_000, image_format=ImageFormat.WEBP)
    assert out.ext == ".webp" and out.path.stat().st_size <= 200_000


def test_metadata_stripped_or_kept(tmp_path: Path):
    src = make_photo(tmp_path / "exif.jpg", size=(1600, 1200), exif=True)
    stripped = compress_image(src, tmp_path / "a", 200_000, strip_metadata=True)
    kept = compress_image(src, tmp_path / "b", 200_000, strip_metadata=False)
    with Image.open(stripped.path) as im:
        assert 0x013B not in im.getexif()
    with Image.open(kept.path) as im:
        assert im.getexif().get(0x013B) == "Jane Example"


def test_already_fits_keeps_original_bytes(photo: Path, tmp_path: Path):
    out = compress_image(photo, tmp_path / "out", photo.stat().st_size + 10, strip_metadata=False)
    assert out.kept_original
    assert out.path.read_bytes() == photo.read_bytes()


def test_unreadable_image_raises(tmp_path: Path):
    from submitfit.core.common import CompressionError
    bad = tmp_path / "bad.jpg"
    bad.write_bytes(b"not an image")
    with pytest.raises(CompressionError):
        compress_image(bad, tmp_path / "out", 1000)


def test_cancel_image(photo: Path, tmp_path: Path):
    tok = CancelToken()
    tok.cancel()
    with pytest.raises(Cancelled):
        compress_image(photo, tmp_path / "out", 30_000, cancel=tok)


def test_pdf_shrinks_to_target(make_pdf, tmp_path: Path):
    src = make_pdf()
    before = src.stat().st_size
    target = int(before * 0.25)
    out = compress_pdf(src, tmp_path / "out", target)
    assert out.path.stat().st_size <= target
    with pikepdf.open(out.path) as pdf:
        assert len(pdf.pages) == 3


def test_pdf_metadata_removed(make_pdf, tmp_path: Path):
    src = make_pdf(pages=1, size=(400, 400))
    with pikepdf.open(src, allow_overwriting_input=True) as pdf:
        pdf.docinfo["/Author"] = "Jane Example"
        pdf.save(src)
    out = compress_pdf(src, tmp_path / "out", src.stat().st_size * 2, strip_metadata=True)
    assert b"Jane Example" not in out.path.read_bytes()


def test_pdf_encrypted_is_reported(tmp_path: Path, make_pdf):
    from submitfit.core.common import CompressionError
    src = make_pdf(pages=1, size=(300, 300))
    enc = tmp_path / "locked.pdf"
    with pikepdf.open(src) as pdf:
        pdf.save(enc, encryption=pikepdf.Encryption(owner="o", user="u"))
    with pytest.raises(CompressionError, match="password"):
        compress_pdf(enc, tmp_path / "out", 1000)


def test_docx_pictures_recompressed(make_docx, tmp_path: Path):
    src = make_docx()
    target = int(src.stat().st_size * 0.3)
    out = compress_office(src, tmp_path / "out", target, strip_metadata=True)
    assert out.path.stat().st_size <= target
    with zipfile.ZipFile(out.path) as zf:
        assert zf.testzip() is None
        assert "word/document.xml" in zf.namelist()
        assert b"Jane Example" not in zf.read("docProps/core.xml")
        with Image.open(zf.open("word/media/image1.jpeg")) as im:
            im.load()


@needs_ffmpeg
def test_video_hits_target(make_video, tmp_path: Path):
    src = make_video()
    info = ffmpeg.probe(src)
    assert info.has_video and info.has_audio and 5.5 < info.duration < 6.5
    target = 600_000
    out = media.compress_video(src, tmp_path / "out", target, info)
    assert out.ext == ".mp4"
    assert out.path.stat().st_size <= target
    res = ffmpeg.probe(out.path)
    assert res.has_video and res.has_audio


@needs_ffmpeg
def test_video_cancel(make_video, tmp_path: Path):
    src = make_video(seconds=4)
    info = ffmpeg.probe(src)
    tok = CancelToken()
    calls = []

    def progress(p):
        calls.append(p)
        if p > 0.05:
            tok.cancel()

    with pytest.raises(Cancelled):
        media.compress_video(src, tmp_path / "out", 200_000, info, cancel=tok, progress=progress)


@needs_ffmpeg
def test_audio_wav_to_m4a(make_audio, tmp_path: Path):
    src = make_audio()
    info = ffmpeg.probe(src)
    target = 120_000
    out = media.compress_audio(src, tmp_path / "out", target, info)
    assert out.ext == ".m4a"
    assert out.path.stat().st_size <= target


@needs_ffmpeg
def test_video_warning_for_impossible_target(make_video):
    info = ffmpeg.probe(make_video(seconds=6))
    assert "cannot" in (media.video_quality_warning(info, 5_000) or "")
