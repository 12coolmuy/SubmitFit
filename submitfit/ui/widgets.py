from __future__ import annotations

from PySide6.QtCore import (Property, QEasingCurve, QPropertyAnimation, QRectF, QSize, Qt, Signal)
from PySide6.QtGui import QColor, QFont, QPainter, QPainterPath, QPen
from PySide6.QtWidgets import (QAbstractButton, QButtonGroup, QFrame, QHBoxLayout, QLabel, QPushButton,
                               QSizePolicy, QVBoxLayout, QWidget)

from . import icons
from .theme import Theme, ui_font


class ElidedLabel(QLabel):
    """A single-line label that elides with … to whatever width it is given."""

    def __init__(self, text: str = "", parent=None):
        super().__init__(parent)
        self._full = text
        self.setSizePolicy(QSizePolicy.Ignored, QSizePolicy.Preferred)
        self.setMinimumWidth(40)
        self.setText(text)

    def setText(self, text: str) -> None:  # noqa: N802
        self._full = text
        self._refresh()

    def full_text(self) -> str:
        return self._full

    def resizeEvent(self, ev):  # noqa: N802
        super().resizeEvent(ev)
        self._refresh()

    def _refresh(self) -> None:
        w = max(self.width(), 40)
        super().setText(self.fontMetrics().elidedText(self._full, Qt.ElideRight, w))


class Card(QFrame):
    def __init__(self, title: str | None = None, parent=None):
        super().__init__(parent)
        self.setObjectName("Card")
        self.body = QVBoxLayout(self)
        self.body.setContentsMargins(18, 14, 18, 16)
        self.body.setSpacing(10)
        if title:
            lbl = QLabel(title.upper())
            lbl.setObjectName("CardTitle")
            self.body.addWidget(lbl)


class Switch(QAbstractButton):
    """An animated on/off switch."""

    def __init__(self, parent=None, theme: Theme | None = None):
        super().__init__(parent)
        self.setCheckable(True)
        self.setCursor(Qt.PointingHandCursor)
        self.setFixedSize(38, 22)
        self._pos = 0.0
        self._theme = theme
        self._anim = QPropertyAnimation(self, b"knob", self)
        self._anim.setDuration(140)
        self._anim.setEasingCurve(QEasingCurve.OutCubic)
        self.toggled.connect(self._animate)

    def set_theme(self, theme: Theme) -> None:
        self._theme = theme
        self.update()

    def _animate(self, on: bool) -> None:
        self._anim.stop()
        self._anim.setStartValue(self._pos)
        self._anim.setEndValue(1.0 if on else 0.0)
        self._anim.start()

    def setChecked(self, on: bool) -> None:  # noqa: N802 (Qt naming)
        super().setChecked(on)
        self._anim.stop()
        self._pos = 1.0 if on else 0.0
        self.update()

    def get_knob(self) -> float:
        return self._pos

    def set_knob(self, v: float) -> None:
        self._pos = v
        self.update()

    knob = Property(float, get_knob, set_knob)

    def sizeHint(self) -> QSize:  # noqa: N802
        return QSize(38, 22)

    def paintEvent(self, _):  # noqa: N802
        t = self._theme
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing)
        off = QColor(t.border_strong if t else "#ccc")
        on = QColor(t.accent if t else "#4F46E5")
        c = QColor(
            int(off.red() + (on.red() - off.red()) * self._pos),
            int(off.green() + (on.green() - off.green()) * self._pos),
            int(off.blue() + (on.blue() - off.blue()) * self._pos),
        )
        if not self.isEnabled():
            c.setAlpha(110)
        p.setPen(Qt.NoPen)
        p.setBrush(c)
        p.drawRoundedRect(QRectF(0, 2, 38, 18), 9, 9)
        p.setBrush(QColor("#FFFFFF"))
        x = 2 + self._pos * 16
        p.drawEllipse(QRectF(x, 4, 14, 14))
        p.end()


class Segmented(QFrame):
    changed = Signal(str)

    def __init__(self, options: list[tuple[str, str]], parent=None):
        super().__init__(parent)
        self.setObjectName("Segmented")
        lay = QHBoxLayout(self)
        lay.setContentsMargins(3, 3, 3, 3)
        lay.setSpacing(2)
        self.group = QButtonGroup(self)
        self.buttons: dict[str, QPushButton] = {}
        for key, label in options:
            b = QPushButton(label)
            b.setCheckable(True)
            b.setCursor(Qt.PointingHandCursor)
            b.setSizePolicy(QSizePolicy.Expanding, QSizePolicy.Fixed)
            self.group.addButton(b)
            self.buttons[key] = b
            lay.addWidget(b)
            b.clicked.connect(lambda _=False, k=key: self.changed.emit(k))
        next(iter(self.buttons.values())).setChecked(True)

    def value(self) -> str:
        for k, b in self.buttons.items():
            if b.isChecked():
                return k
        return next(iter(self.buttons))

    def set_value(self, key: str) -> None:
        if key in self.buttons:
            self.buttons[key].setChecked(True)


class Chip(QLabel):
    def __init__(self, text: str = "", parent=None):
        super().__init__(text, parent)
        self.setObjectName("Chip")
        self.setAlignment(Qt.AlignCenter)

    def set_style(self, text: str, fg: str, bg: str) -> None:
        self.setText(text)
        self.setStyleSheet(f"color: {fg}; background: {bg};")


class DropZone(QWidget):
    """The large empty-state drop target."""

    browse_files = Signal()
    browse_folder = Signal()

    def __init__(self, theme: Theme, parent=None):
        super().__init__(parent)
        self._theme = theme
        self._hover = False
        self.setAcceptDrops(False)  # the main window handles drops for the whole surface
        self.setMinimumHeight(320)
        lay = QVBoxLayout(self)
        lay.setAlignment(Qt.AlignCenter)
        lay.setSpacing(6)
        self.icon = QLabel()
        self.icon.setAlignment(Qt.AlignCenter)
        self.icon.setFixedSize(76, 76)
        self.title = QLabel("Drop files or folders here")
        self.title.setObjectName("H1")
        self.title.setAlignment(Qt.AlignCenter)
        self.sub = QLabel("Images · Video · Audio · PDF · Word, PowerPoint & Excel")
        self.sub.setObjectName("Muted")
        self.sub.setAlignment(Qt.AlignCenter)
        btns = QHBoxLayout()
        btns.setAlignment(Qt.AlignCenter)
        btns.setSpacing(8)
        self.files_btn = QPushButton("Browse files")
        self.files_btn.setObjectName("Primary")
        self.files_btn.setCursor(Qt.PointingHandCursor)
        self.folder_btn = QPushButton("Add a folder")
        self.folder_btn.setCursor(Qt.PointingHandCursor)
        self.files_btn.clicked.connect(self.browse_files)
        self.folder_btn.clicked.connect(self.browse_folder)
        btns.addWidget(self.files_btn)
        btns.addWidget(self.folder_btn)
        self.privacy = QLabel()
        self.privacy.setObjectName("Faint")
        self.privacy.setAlignment(Qt.AlignCenter)
        lay.addWidget(self.icon, 0, Qt.AlignCenter)
        lay.addSpacing(10)
        lay.addWidget(self.title)
        lay.addWidget(self.sub)
        lay.addSpacing(16)
        lay.addLayout(btns)
        lay.addSpacing(18)
        lay.addWidget(self.privacy)
        self.set_theme(theme)

    def set_theme(self, theme: Theme) -> None:
        self._theme = theme
        self.icon.setPixmap(icons.badge("upload", theme.accent, theme.accent_soft, 76, 38))
        self.privacy.setText(
            f'<span style="color:{theme.success}">●</span>&nbsp; Works fully offline — your files never leave this computer.'
            "&nbsp; Originals are never modified."
        )
        self.update()

    def set_hover(self, on: bool) -> None:
        self._hover = on
        self.update()

    def paintEvent(self, _):  # noqa: N802
        t = self._theme
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing)
        r = QRectF(self.rect()).adjusted(1.5, 1.5, -1.5, -1.5)
        path = QPainterPath()
        path.addRoundedRect(r, 18, 18)
        p.fillPath(path, QColor(t.accent_soft if self._hover else t.surface))
        pen = QPen(QColor(t.accent if self._hover else t.border_strong), 1.6)
        pen.setDashPattern([5, 4])
        p.setPen(pen)
        p.drawPath(path)
        p.end()


class BudgetMeter(QWidget):
    """Horizontal bar: used bytes vs. the limit, with an over-limit state."""

    def __init__(self, theme: Theme, parent=None):
        super().__init__(parent)
        self._theme = theme
        self._ratio = 0.0
        self._over = False
        self._pending = False
        self.setFixedHeight(8)
        self.setSizePolicy(QSizePolicy.Expanding, QSizePolicy.Fixed)

    def set_theme(self, theme: Theme) -> None:
        self._theme = theme
        self.update()

    def set_value(self, ratio: float, over: bool = False, pending: bool = False) -> None:
        self._ratio = max(0.0, ratio)
        self._over = over
        self._pending = pending
        self.update()

    def paintEvent(self, _):  # noqa: N802
        t = self._theme
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing)
        r = QRectF(self.rect())
        p.setPen(Qt.NoPen)
        p.setBrush(QColor(t.surface2 if t.name == "light" else t.border))
        p.drawRoundedRect(r, 4, 4)
        w = r.width() * min(self._ratio, 1.0)
        if w > 0:
            col = QColor(t.danger if self._over else (t.accent if self._pending else t.success))
            p.setBrush(col)
            p.drawRoundedRect(QRectF(r.x(), r.y(), max(w, 8), r.height()), 4, 4)
        p.end()


class Stat(QWidget):
    def __init__(self, label: str, parent=None):
        super().__init__(parent)
        lay = QVBoxLayout(self)
        lay.setContentsMargins(0, 0, 0, 0)
        lay.setSpacing(1)
        self.label = QLabel(label.upper())
        self.label.setObjectName("StatLabel")
        self.value = QLabel("—")
        self.value.setObjectName("StatValue")
        lay.addWidget(self.label)
        lay.addWidget(self.value)


def h_line(theme_border: str) -> QFrame:
    f = QFrame()
    f.setFixedHeight(1)
    f.setStyleSheet(f"background: {theme_border}; border: none;")
    return f


def bold(size: float) -> QFont:
    return ui_font(size, QFont.Weight.DemiBold)
