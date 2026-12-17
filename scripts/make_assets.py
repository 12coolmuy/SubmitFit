"""Render the app icon (PNG + multi-size ICO) and the promotional banner.

The banner embeds a real screenshot (docs/img/result-light.png), so run
take_screenshots.py first.
"""

from __future__ import annotations

import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent

from PIL import Image  # noqa: E402
from PySide6.QtCore import QByteArray, QPointF, QRectF, Qt  # noqa: E402
from PySide6.QtGui import (QColor, QFont, QGuiApplication, QImage, QLinearGradient, QPainter, QPainterPath,  # noqa: E402
                           QRadialGradient)
from PySide6.QtSvg import QSvgRenderer  # noqa: E402

SVG = ROOT / "submitfit" / "assets" / "icon.svg"


def render_svg(size: int) -> QImage:
    img = QImage(size, size, QImage.Format_ARGB32)
    img.fill(Qt.transparent)
    p = QPainter(img)
    p.setRenderHint(QPainter.Antialiasing)
    QSvgRenderer(QByteArray(SVG.read_bytes())).render(p, QRectF(0, 0, size, size))
    p.end()
    return img


def font(size: float, weight=QFont.Weight.Bold) -> QFont:
    f = QFont()
    f.setFamilies(["Segoe UI Variable Display", "Segoe UI", "Inter", "Arial"])
    f.setPixelSize(int(size))
    f.setWeight(weight)
    return f


def banner(out: Path, shot: Path, w: int = 1280, h: int = 640) -> None:
    img = QImage(w, h, QImage.Format_ARGB32)
    p = QPainter(img)
    p.setRenderHint(QPainter.Antialiasing)
    p.setRenderHint(QPainter.SmoothPixmapTransform)
    g = QLinearGradient(0, 0, w, h)
    g.setColorAt(0, QColor("#15123A"))
    g.setColorAt(1, QColor("#0B0D14"))
    p.fillRect(0, 0, w, h, g)
    glow = QRadialGradient(QPointF(w * 0.78, h * 0.35), w * 0.5)
    glow.setColorAt(0, QColor(124, 124, 255, 90))
    glow.setColorAt(1, QColor(124, 124, 255, 0))
    p.fillRect(0, 0, w, h, glow)

    icon = render_svg(96)
    p.drawImage(64, 72, icon)
    p.setPen(QColor("#FFFFFF"))
    p.setFont(font(58))
    p.drawText(QRectF(64, 190, 600, 80), Qt.AlignLeft | Qt.AlignVCenter, "SubmitFit")
    p.setFont(font(27, QFont.Weight.DemiBold))
    p.setPen(QColor("#D9DBFF"))
    p.drawText(QRectF(64, 270, 520, 120), Qt.AlignLeft | Qt.TextWordWrap,
               "Shrink files to fit any upload limit — one shared size budget for the whole batch.")
    chips = ["Images", "Video", "Audio", "PDF", "Office"]
    x = 64
    p.setFont(font(17, QFont.Weight.DemiBold))
    for c in chips:
        tw = p.fontMetrics().horizontalAdvance(c) + 28
        path = QPainterPath()
        path.addRoundedRect(QRectF(x, 410, tw, 36), 18, 18)
        p.fillPath(path, QColor(255, 255, 255, 22))
        p.setPen(QColor("#E8E9FF"))
        p.drawText(QRectF(x, 410, tw, 36), Qt.AlignCenter, c)
        x += tw + 10
    p.setFont(font(18, QFont.Weight.DemiBold))
    p.setPen(QColor("#6EF0D2"))
    p.drawText(QRectF(64, 480, 560, 40), Qt.AlignLeft | Qt.AlignVCenter,
               "●  Free · Open source · 100% offline · No accounts")
    p.setPen(QColor("#9AA0C8"))
    p.setFont(font(16, QFont.Weight.Normal))
    p.drawText(QRectF(64, 540, 560, 30), Qt.AlignLeft | Qt.AlignVCenter, "Windows · MIT License")

    if shot.exists():
        s = QImage(str(shot))
        target_w = 700
        s = s.scaledToWidth(target_w, Qt.SmoothTransformation)
        sx, sy = 620, 96
        shadow = QPainterPath()
        for i in range(18, 0, -2):
            shadow = QPainterPath()
            shadow.addRoundedRect(QRectF(sx - i, sy - i + 12, s.width() + 2 * i, s.height() + 2 * i), 18 + i, 18 + i)
            p.fillPath(shadow, QColor(0, 0, 0, 10))
        clip = QPainterPath()
        clip.addRoundedRect(QRectF(sx, sy, s.width(), s.height()), 14, 14)
        p.save()
        p.setClipPath(clip)
        p.drawImage(sx, sy, s)
        p.restore()
        p.setPen(QColor(255, 255, 255, 40))
        p.drawPath(clip)
    p.end()
    img.save(str(out))


def main() -> None:
    app = QGuiApplication.instance() or QGuiApplication(sys.argv[:1])  # noqa: F841
    assets = ROOT / "assets"
    assets.mkdir(exist_ok=True)
    pkg_assets = ROOT / "submitfit" / "assets"
    png = render_svg(512)
    png.save(str(assets / "icon-512.png"))
    render_svg(256).save(str(pkg_assets / "icon.png"))
    sizes = [16, 20, 24, 32, 40, 48, 64, 128, 256]
    frames = []
    for s in sizes:
        q = render_svg(s)
        tmp = assets / f"_icon{s}.png"
        q.save(str(tmp))
        frames.append(Image.open(tmp).convert("RGBA"))
    frames[-1].save(assets / "icon.ico", format="ICO", sizes=[(s, s) for s in sizes], append_images=frames[:-1])
    for s in sizes:
        (assets / f"_icon{s}.png").unlink()
    docs = ROOT / "docs"
    (docs / "img").mkdir(parents=True, exist_ok=True)
    render_svg(64).save(str(docs / "img" / "icon-64.png"))
    render_svg(180).save(str(docs / "img" / "apple-touch-icon.png"))
    render_svg(32).save(str(docs / "favicon.png"))
    banner(assets / "banner.png", docs / "img" / "result-light.png")
    banner(docs / "img" / "banner.png", docs / "img" / "result-light.png")
    print("assets written")


if __name__ == "__main__":
    main()
