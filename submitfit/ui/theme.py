"""Light and dark design tokens + the application stylesheet."""

from __future__ import annotations

from dataclasses import dataclass

from PySide6.QtGui import QColor, QFont, QPalette
from PySide6.QtWidgets import QApplication


@dataclass(frozen=True)
class Theme:
    name: str
    bg: str
    surface: str
    surface2: str
    border: str
    border_strong: str
    text: str
    text2: str
    text3: str
    accent: str
    accent_hover: str
    accent_soft: str
    on_accent: str
    success: str
    success_soft: str
    warning: str
    warning_soft: str
    danger: str
    danger_soft: str
    kind_colors: tuple  # (fg, bg) per file kind


LIGHT = Theme(
    name="light", bg="#F4F5F8", surface="#FFFFFF", surface2="#F7F8FA", border="#E4E7EC", border_strong="#D3D8E0",
    text="#111827", text2="#4B5563", text3="#8A93A3", accent="#4F46E5", accent_hover="#4338CA",
    accent_soft="#EEF0FF", on_accent="#FFFFFF", success="#0F9F6E", success_soft="#E6F7F0",
    warning="#B45309", warning_soft="#FEF3E2", danger="#DC2626", danger_soft="#FDECEC",
    kind_colors=(("#4F46E5", "#EEF0FF"), ("#DB2777", "#FDECF4"), ("#0891B2", "#E6F6FA"),
                 ("#DC2626", "#FDECEC"), ("#2563EB", "#E9F0FE"), ("#6B7280", "#F1F2F4")),
)

DARK = Theme(
    name="dark", bg="#0E1015", surface="#161920", surface2="#1C2029", border="#262B36", border_strong="#333A47",
    text="#ECEEF2", text2="#A7AFBD", text3="#6E7787", accent="#7C7CFF", accent_hover="#9594FF",
    accent_soft="#23244A", on_accent="#0E1015", success="#34D399", success_soft="#12302A",
    warning="#FBBF24", warning_soft="#342A12", danger="#F87171", danger_soft="#3A1A1C",
    kind_colors=(("#A5A4FF", "#25264A"), ("#F472B6", "#3A1C2D"), ("#22D3EE", "#10303A"),
                 ("#F87171", "#3A1A1C"), ("#60A5FA", "#162A47"), ("#A7AFBD", "#232833")),
)

KIND_ORDER = ("image", "video", "audio", "pdf", "office", "other")
KIND_ICON = {"image": "image", "video": "video", "audio": "audio", "pdf": "pdf", "office": "doc", "other": "file"}


def kind_colors(theme: Theme, kind: str) -> tuple[str, str]:
    return theme.kind_colors[KIND_ORDER.index(kind)]


def ui_font(size: float = 10.0, weight: QFont.Weight = QFont.Weight.Normal) -> QFont:
    f = QFont()
    f.setFamilies(["Segoe UI Variable Text", "Segoe UI", "Inter", "SF Pro Text", "Helvetica Neue", "Cantarell", "Arial"])
    f.setPointSizeF(size)
    f.setWeight(weight)
    f.setHintingPreference(QFont.PreferNoHinting)
    return f


def stylesheet(t: Theme) -> str:
    from .icons import chevron_file

    chevron = chevron_file(t.text2)
    return f"""
* {{ outline: none; }}
QWidget {{ color: {t.text}; font-size: 10pt; }}
QMainWindow, #Root {{ background: {t.bg}; }}
QToolTip {{ background: {t.surface}; color: {t.text}; border: 1px solid {t.border_strong}; padding: 6px 8px; border-radius: 6px; }}

#TopBar {{ background: {t.surface}; border-bottom: 1px solid {t.border}; }}
#BrandName {{ font-size: 13.5pt; font-weight: 700; letter-spacing: -0.2px; }}
#BrandTag {{ color: {t.success}; background: {t.success_soft}; border-radius: 10px; padding: 0 10px; font-size: 8.5pt; font-weight: 600; min-height: 20px; max-height: 20px; }}

#Card {{ background: {t.surface}; border: 1px solid {t.border}; border-radius: 14px; }}
#CardTitle {{ font-size: 8.5pt; font-weight: 700; color: {t.text3}; letter-spacing: 0.8px; }}
#Muted {{ color: {t.text2}; }}
#Faint {{ color: {t.text3}; font-size: 9pt; }}
#H1 {{ font-size: 17pt; font-weight: 700; letter-spacing: -0.3px; }}
#H2 {{ font-size: 12pt; font-weight: 650; }}
#StatValue {{ font-size: 16pt; font-weight: 700; letter-spacing: -0.3px; }}
#StatLabel {{ color: {t.text3}; font-size: 8.5pt; font-weight: 600; letter-spacing: 0.5px; }}
#Saved {{ color: {t.success}; }}

QPushButton {{ background: {t.surface}; border: 1px solid {t.border_strong}; border-radius: 9px; padding: 7px 14px; font-weight: 600; color: {t.text}; }}
QPushButton:hover {{ background: {t.surface2}; border-color: {t.text3}; }}
QPushButton:pressed {{ background: {t.border}; }}
QPushButton:disabled {{ color: {t.text3}; border-color: {t.border}; }}
QPushButton#Primary {{ background: {t.accent}; color: {t.on_accent}; border: none; padding: 12px 18px; font-size: 11pt; border-radius: 11px; }}
QPushButton#Primary:hover {{ background: {t.accent_hover}; }}
QPushButton#Primary:disabled {{ background: {t.border}; color: {t.text3}; }}
QPushButton#Danger {{ color: {t.danger}; }}
QPushButton#Ghost, QToolButton#Ghost {{ background: transparent; border: none; border-radius: 8px; padding: 6px 8px; color: {t.text2}; }}
QPushButton#Ghost:hover, QToolButton#Ghost:hover {{ background: {t.surface2}; color: {t.text}; }}
QToolButton#RowRemove {{ background: transparent; border: none; border-radius: 6px; padding: 3px; }}
QToolButton#RowRemove:hover {{ background: {t.danger_soft}; }}

#Segmented {{ background: {t.surface2}; border: 1px solid {t.border}; border-radius: 10px; }}
#Segmented QPushButton {{ background: transparent; border: none; border-radius: 7px; padding: 6px 4px; color: {t.text2}; font-weight: 600; }}
#Segmented QPushButton:checked {{ background: {t.surface}; color: {t.text}; border: 1px solid {t.border_strong}; }}
#Segmented QPushButton:hover:!checked {{ color: {t.text}; }}

QLineEdit, QDoubleSpinBox, QSpinBox, QComboBox {{
  background: {t.surface}; border: 1px solid {t.border_strong}; border-radius: 8px; padding: 6px 9px; min-height: 18px;
  selection-background-color: {t.accent}; selection-color: {t.on_accent};
}}
QLineEdit:focus, QDoubleSpinBox:focus, QSpinBox:focus, QComboBox:focus {{ border: 1px solid {t.accent}; }}
QLineEdit:disabled, QDoubleSpinBox:disabled, QComboBox:disabled {{ color: {t.text3}; background: {t.surface2}; border-color: {t.border}; }}
QDoubleSpinBox::up-button, QDoubleSpinBox::down-button {{ width: 0; border: none; }}
QComboBox::drop-down {{ border: none; width: 22px; }}
QComboBox::down-arrow {{ image: url({chevron}); width: 12px; height: 12px; margin-right: 8px; }}
QComboBox QAbstractItemView {{ background: {t.surface}; border: 1px solid {t.border_strong}; border-radius: 8px; padding: 4px; selection-background-color: {t.accent_soft}; selection-color: {t.text}; }}

QCheckBox {{ spacing: 8px; }}
QCheckBox::indicator {{ width: 34px; height: 18px; border-radius: 9px; background: {t.border_strong}; image: none; }}
QCheckBox::indicator:checked {{ background: {t.accent}; }}
QCheckBox::indicator:disabled {{ background: {t.border}; }}

QTableWidget {{ background: {t.surface}; border: none; gridline-color: transparent; selection-background-color: {t.accent_soft}; selection-color: {t.text}; }}
QTableWidget::item {{ border-bottom: 1px solid {t.border}; padding: 0 6px; }}
QHeaderView::section {{ background: {t.surface}; color: {t.text3}; border: none; border-bottom: 1px solid {t.border}; padding: 9px 8px; font-size: 8.5pt; font-weight: 700; }}
QTableCornerButton::section {{ background: {t.surface}; border: none; }}

QScrollBar:vertical {{ background: transparent; width: 10px; margin: 2px; }}
QScrollBar::handle:vertical {{ background: {t.border_strong}; border-radius: 4px; min-height: 30px; }}
QScrollBar::handle:vertical:hover {{ background: {t.text3}; }}
QScrollBar::add-line, QScrollBar::sub-line, QScrollBar::add-page, QScrollBar::sub-page {{ height: 0; background: none; }}
QScrollBar:horizontal {{ height: 0; }}

QProgressBar {{ background: {t.surface2}; border: none; border-radius: 3px; height: 6px; max-height: 6px; text-align: center; color: transparent; }}
QProgressBar::chunk {{ background: {t.accent}; border-radius: 3px; }}

#Chip {{ border-radius: 10px; padding: 0 10px; font-size: 8.5pt; font-weight: 700; min-height: 20px; max-height: 20px; }}
#Banner {{ border-radius: 10px; }}
QMenu {{ background: {t.surface}; border: 1px solid {t.border_strong}; border-radius: 8px; padding: 4px; }}
QMenu::item {{ padding: 6px 14px; border-radius: 6px; }}
QMenu::item:selected {{ background: {t.accent_soft}; }}
QMessageBox {{ background: {t.surface}; }}
"""


def apply(app: QApplication, t: Theme) -> None:
    pal = QPalette()
    pal.setColor(QPalette.Window, QColor(t.bg))
    pal.setColor(QPalette.Base, QColor(t.surface))
    pal.setColor(QPalette.AlternateBase, QColor(t.surface2))
    pal.setColor(QPalette.Text, QColor(t.text))
    pal.setColor(QPalette.WindowText, QColor(t.text))
    pal.setColor(QPalette.Button, QColor(t.surface))
    pal.setColor(QPalette.ButtonText, QColor(t.text))
    pal.setColor(QPalette.Highlight, QColor(t.accent))
    pal.setColor(QPalette.HighlightedText, QColor(t.on_accent))
    pal.setColor(QPalette.PlaceholderText, QColor(t.text3))
    pal.setColor(QPalette.ToolTipBase, QColor(t.surface))
    pal.setColor(QPalette.ToolTipText, QColor(t.text))
    app.setPalette(pal)
    app.setStyleSheet(stylesheet(t))
