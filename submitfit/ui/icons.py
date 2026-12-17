"""Original stroke icons (24×24 grid), rendered from inline SVG and tinted per theme."""

from __future__ import annotations

from functools import lru_cache

from PySide6.QtCore import QByteArray, QRectF, QSize, Qt
from PySide6.QtGui import QColor, QIcon, QPainter, QPixmap
from PySide6.QtSvg import QSvgRenderer

_S = 'fill="none" stroke="currentColor" stroke-width="1.8" stroke-linecap="round" stroke-linejoin="round"'

PATHS: dict[str, str] = {
    "upload": f'<path {_S} d="M12 15V4M7.5 8.5 12 4l4.5 4.5"/><path {_S} d="M4 14v3.5A2.5 2.5 0 0 0 6.5 20h11a2.5 2.5 0 0 0 2.5-2.5V14"/>',
    "file": f'<path {_S} d="M14 3H7a2 2 0 0 0-2 2v14a2 2 0 0 0 2 2h10a2 2 0 0 0 2-2V8z"/><path {_S} d="M14 3v5h5"/>',
    "image": f'<rect {_S} x="3.5" y="4.5" width="17" height="15" rx="2.5"/><circle {_S} cx="9" cy="10" r="1.7"/><path {_S} d="m20 16-4.5-4.5L7 20"/>',
    "video": f'<rect {_S} x="3" y="6" width="13" height="12" rx="2.5"/><path {_S} d="m16 10.5 5-3v9l-5-3"/>',
    "audio": f'<path {_S} d="M9 18V6l11-2v12"/><circle {_S} cx="6.5" cy="18" r="2.5"/><circle {_S} cx="17.5" cy="16" r="2.5"/>',
    "pdf": f'<path {_S} d="M14 3H7a2 2 0 0 0-2 2v14a2 2 0 0 0 2 2h10a2 2 0 0 0 2-2V8z"/><path {_S} d="M14 3v5h5M8.5 13h7M8.5 16.5h5"/>',
    "doc": f'<path {_S} d="M14 3H7a2 2 0 0 0-2 2v14a2 2 0 0 0 2 2h10a2 2 0 0 0 2-2V8z"/><path {_S} d="M14 3v5h5M8 12l1.5 5 2.5-4 2.5 4 1.5-5"/>',
    "folder": f'<path {_S} d="M3.5 7.5A2 2 0 0 1 5.5 5.5h3.6l2 2.2h7.4a2 2 0 0 1 2 2v7.8a2 2 0 0 1-2 2h-13a2 2 0 0 1-2-2z"/>',
    "folder-open": f'<path {_S} d="M4 18.5V7a1.5 1.5 0 0 1 1.5-1.5h3.6l2 2.2h6.4A1.5 1.5 0 0 1 19 9.2V11"/><path {_S} d="M4 18.5 6.6 12h15l-2.6 6.5z"/>',
    "zip": f'<rect {_S} x="4" y="3.5" width="16" height="17" rx="2.5"/><path {_S} d="M12 3.5v2M12 7.5v2M12 11.5v2"/><rect {_S} x="10.2" y="14" width="3.6" height="3.5" rx="1"/>',
    "sun": f'<circle {_S} cx="12" cy="12" r="4"/><path {_S} d="M12 2.5v2M12 19.5v2M4.6 4.6 6 6M18 18l1.4 1.4M2.5 12h2M19.5 12h2M4.6 19.4 6 18M18 6l1.4-1.4"/>',
    "moon": f'<path {_S} d="M20 14.5A8 8 0 1 1 9.5 4a6.5 6.5 0 0 0 10.5 10.5z"/>',
    "x": f'<path {_S} d="M6.5 6.5l11 11M17.5 6.5l-11 11"/>',
    "check": f'<path {_S} d="m5 12.5 4.5 4.5L19 7.5"/>',
    "alert": f'<path {_S} d="M10.3 4.2 2.8 17.5A2 2 0 0 0 4.5 20.5h15a2 2 0 0 0 1.7-3L13.7 4.2a2 2 0 0 0-3.4 0z"/><path {_S} d="M12 9.5v4M12 17h.01"/>',
    "info": f'<circle {_S} cx="12" cy="12" r="9"/><path {_S} d="M12 11v5.5M12 7.5h.01"/>',
    "plus": f'<path {_S} d="M12 5v14M5 12h14"/>',
    "trash": f'<path {_S} d="M4.5 7h15M9.5 7V4.5h5V7M6.5 7l1 13h9l1-13"/>',
    "arrow-right": f'<path {_S} d="M5 12h14M13 6l6 6-6 6"/>',
    "lock": f'<rect {_S} x="5" y="10.5" width="14" height="10" rx="2.5"/><path {_S} d="M8 10.5V7.5a4 4 0 0 1 8 0v3"/>',
    "spark": f'<path {_S} d="M12 3.5 13.8 10.2 20.5 12 13.8 13.8 12 20.5 10.2 13.8 3.5 12 10.2 10.2z"/>',
    "stop": f'<rect {_S} x="6" y="6" width="12" height="12" rx="2.5"/>',
    "external": f'<path {_S} d="M14 4h6v6M20 4l-8.5 8.5M18 14v4a2 2 0 0 1-2 2H6a2 2 0 0 1-2-2V8a2 2 0 0 1 2-2h4"/>',
    "shield": f'<path {_S} d="M12 3 4.5 6v5.5c0 4.5 3.2 8 7.5 9.5 4.3-1.5 7.5-5 7.5-9.5V6z"/><path {_S} d="m8.8 12 2.2 2.2 4.3-4.4"/>',
}


@lru_cache(maxsize=512)
def pixmap(name: str, color: str, size: int, dpr: float = 2.0) -> QPixmap:
    svg = f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 24 24">{PATHS[name]}</svg>'
    svg = svg.replace("currentColor", color)
    renderer = QSvgRenderer(QByteArray(svg.encode()))
    px = QPixmap(int(size * dpr), int(size * dpr))
    px.fill(Qt.transparent)
    p = QPainter(px)
    p.setRenderHint(QPainter.Antialiasing)
    renderer.render(p, QRectF(0, 0, size * dpr, size * dpr))
    p.end()
    px.setDevicePixelRatio(dpr)
    return px


def icon(name: str, color: str, size: int = 18) -> QIcon:
    ic = QIcon()
    ic.addPixmap(pixmap(name, color, size))
    return ic


def badge(name: str, fg: str, bg: str, size: int = 36, radius: float = 10, dpr: float = 2.0) -> QPixmap:
    """A rounded tinted square with an icon — used for file-type badges."""
    px = QPixmap(int(size * dpr), int(size * dpr))
    px.fill(Qt.transparent)
    p = QPainter(px)
    p.setRenderHint(QPainter.Antialiasing)
    p.setPen(Qt.NoPen)
    p.setBrush(QColor(bg))
    p.drawRoundedRect(QRectF(0, 0, size * dpr, size * dpr), radius * dpr, radius * dpr)
    inner_size = size * 0.5 * dpr
    off = (size * dpr - inner_size) / 2
    svg = f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 24 24">{PATHS[name]}</svg>'.replace("currentColor", fg)
    QSvgRenderer(QByteArray(svg.encode())).render(p, QRectF(off, off, inner_size, inner_size))
    p.end()
    px.setDevicePixelRatio(dpr)
    return px


def chevron_file(color: str) -> str:
    """Write a small chevron PNG for QSS (stylesheets need a file path) and return its path."""
    import os
    import tempfile

    folder = os.path.join(tempfile.gettempdir(), "submitfit-ui")
    os.makedirs(folder, exist_ok=True)
    path = os.path.join(folder, f"chevron-{color.strip('#')}.png")
    if not os.path.exists(path):
        svg = (f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 24 24"><path fill="none" stroke="{color}" '
               'stroke-width="2.2" stroke-linecap="round" stroke-linejoin="round" d="m6 9 6 6 6-6"/></svg>')
        px = QPixmap(48, 48)
        px.fill(Qt.transparent)
        p = QPainter(px)
        p.setRenderHint(QPainter.Antialiasing)
        QSvgRenderer(QByteArray(svg.encode())).render(p, QRectF(0, 0, 48, 48))
        p.end()
        px.save(path, "PNG")
    return path.replace("\\", "/")


def qsize(n: int) -> QSize:
    return QSize(n, n)
