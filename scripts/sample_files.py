"""Generate a realistic demo collection (used for screenshots and manual QA).

All content is synthetic: procedurally generated pictures, a test-pattern video and a tone.
"""

from __future__ import annotations

import io
import random
import subprocess
import sys
import zipfile
from pathlib import Path

from PIL import Image, ImageDraw, ImageFilter

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from submitfit.core import ffmpeg  # noqa: E402


def photo(size, seed) -> Image.Image:
    rnd = random.Random(seed)
    w, h = size
    sky = Image.linear_gradient("L").resize(size)
    im = Image.merge("RGB", (sky.point(lambda v: 60 + v // 3), sky.point(lambda v: 110 + v // 3),
                             sky.point(lambda v: 170 + v // 4)))
    d = ImageDraw.Draw(im)
    for _ in range(90):
        x, y = rnd.randrange(w), rnd.randrange(h // 3, h)
        r = rnd.randrange(30, w // 5)
        d.ellipse((x - r, y - r, x + r, y + r), fill=(rnd.randrange(30, 120), rnd.randrange(90, 170), rnd.randrange(30, 90)))
    im = im.filter(ImageFilter.GaussianBlur(2))
    return Image.blend(im, Image.effect_noise(size, 50).convert("RGB"), 0.16)


def make(dest: Path) -> list[Path]:
    dest.mkdir(parents=True, exist_ok=True)
    out = []
    for i, name in enumerate(["site-visit-01.jpg", "site-visit-02.jpg"]):
        p = dest / name
        photo((4032, 3024), i).save(p, "JPEG", quality=96)
        out.append(p)
    p = dest / "diagram.png"
    photo((2200, 1400), 7).save(p, "PNG")
    out.append(p)

    pages = [photo((2480, 3508), 20 + i) for i in range(4)]
    p = dest / "signed-application-scan.pdf"
    pages[0].save(p, "PDF", save_all=True, append_images=pages[1:], resolution=300, quality=95)
    out.append(p)

    p = dest / "group-presentation.pptx"
    with zipfile.ZipFile(p, "w", zipfile.ZIP_DEFLATED) as zf:
        zf.writestr("[Content_Types].xml", '<?xml version="1.0"?><Types xmlns="http://schemas.openxmlformats.org/package/2006/content-types"/>')
        zf.writestr("ppt/presentation.xml", "<p:presentation/>")
        for i in range(6):
            buf = io.BytesIO()
            photo((2400, 1600), 40 + i).save(buf, "JPEG", quality=95)
            zf.writestr(f"ppt/media/image{i + 1}.jpeg", buf.getvalue(), compress_type=zipfile.ZIP_STORED)
    out.append(p)

    ff = ffmpeg.ffmpeg_path()
    if ff:
        p = dest / "interview-recording.wav"
        subprocess.run([str(ff), "-loglevel", "error", "-y", "-f", "lavfi", "-i", "sine=frequency=220:duration=90",
                        "-ac", "2", "-ar", "48000", str(p)], check=True)
        out.append(p)
        p = dest / "lab-demo.mp4"
        subprocess.run([str(ff), "-loglevel", "error", "-y", "-f", "lavfi", "-i", "testsrc2=size=1920x1080:rate=30:duration=25",
                        "-f", "lavfi", "-i", "sine=frequency=440:duration=25", "-shortest", "-c:v", "libx264",
                        "-b:v", "12M", "-c:a", "aac", "-b:a", "192k", str(p)], check=True)
        out.append(p)
    return out


if __name__ == "__main__":
    for f in make(Path(sys.argv[1] if len(sys.argv) > 1 else "demo-files")):
        print(f, f.stat().st_size)
