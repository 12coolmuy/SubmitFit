from __future__ import annotations

import os
import sys
from pathlib import Path

from PySide6.QtCore import QSettings, Qt, QTimer, QUrl
from PySide6.QtGui import QAction, QDesktopServices, QKeySequence, QShortcut
from PySide6.QtWidgets import (QAbstractItemView, QApplication, QComboBox, QDoubleSpinBox, QFileDialog, QFrame,
                               QHBoxLayout, QHeaderView, QLabel, QLineEdit, QMainWindow, QMessageBox, QProgressBar,
                               QPushButton, QScrollArea, QSizePolicy, QStackedWidget, QTableWidget, QToolButton,
                               QVBoxLayout, QWidget)

from .. import APP_NAME, __version__
from ..core import engine, ffmpeg
from ..core.detect import detect_kind, expand_paths
from ..core.models import (ExportMode, FileResult, ImageFormat, InputFile, Kind, Plan, Priority, Report, Settings,
                           Status)
from ..core.naming import TEMPLATE_HELP, render_template
from ..core.presets import PRESETS
from ..core.units import UNITS, human_size, percent_saved
from . import icons
from .theme import DARK, LIGHT, KIND_ICON, Theme, apply, kind_colors
from .widgets import BudgetMeter, Card, Chip, DropZone, ElidedLabel, Segmented, Stat, Switch
from .worker import CompressWorker

COL_FILE, COL_ORIG, COL_TARGET, COL_RESULT, COL_PRIO, COL_STATUS, COL_DEL = range(7)


class NameCell(QWidget):
    def __init__(self, path: Path, kind: Kind, rel_dir: str, theme: Theme):
        super().__init__()
        self.kind = kind
        lay = QHBoxLayout(self)
        lay.setContentsMargins(10, 6, 6, 6)
        lay.setSpacing(12)
        self.badge = QLabel()
        self.badge.setFixedSize(34, 34)
        col = QVBoxLayout()
        col.setSpacing(1)
        col.setContentsMargins(0, 0, 0, 0)
        self.name = ElidedLabel(path.name)
        self.name.setStyleSheet("font-weight: 600;")
        self.name.setToolTip(str(path))
        self.sub = ElidedLabel()
        self.sub.setObjectName("Faint")
        self.default_sub = kind.label + (f"  ·  {rel_dir}" if rel_dir else "")
        col.addWidget(self.name)
        col.addWidget(self.sub)
        lay.addWidget(self.badge)
        lay.addLayout(col, 1)
        self.name.setMinimumWidth(60)
        self.sub.setMinimumWidth(60)
        self.set_theme(theme)
        self.set_sub(None)

    def set_theme(self, theme: Theme) -> None:
        self.theme = theme
        fg, bg = kind_colors(theme, self.kind.value)
        self.badge.setPixmap(icons.badge(KIND_ICON[self.kind.value], fg, bg, 34, 9))

    def set_sub(self, text: str | None, color: str | None = None) -> None:
        full = text or self.default_sub
        self.sub.setText(full)
        self.sub.setToolTip(full if text else "")
        self.sub.setStyleSheet(f"color: {color};" if color else "")


class StatusCell(QWidget):
    def __init__(self):
        super().__init__()
        self.stack = QStackedWidget(self)
        lay = QHBoxLayout(self)
        lay.setContentsMargins(6, 0, 10, 0)
        lay.addWidget(self.stack)
        self.chip = Chip()
        wrap = QWidget()
        wl = QHBoxLayout(wrap)
        wl.setContentsMargins(0, 0, 0, 0)
        wl.addWidget(self.chip, 0, Qt.AlignVCenter)
        wl.addStretch()
        self.bar = QProgressBar()
        self.bar.setRange(0, 1000)
        self.bar.setTextVisible(False)
        bw = QWidget()
        bl = QVBoxLayout(bw)
        bl.setContentsMargins(0, 0, 0, 0)
        bl.addStretch()
        bl.addWidget(self.bar)
        bl.addStretch()
        self.stack.addWidget(wrap)
        self.stack.addWidget(bw)

    def show_chip(self, text: str, fg: str, bg: str) -> None:
        self.chip.set_style(text, fg, bg)
        self.stack.setCurrentIndex(0)

    def show_progress(self, frac: float) -> None:
        self.bar.setValue(int(frac * 1000))
        self.stack.setCurrentIndex(1)


class MainWindow(QMainWindow):
    def __init__(self, initial_paths: list[str] | None = None):
        super().__init__()
        override = os.environ.get("SUBMITFIT_SETTINGS_FILE")  # used by tests / screenshot tooling
        self.settings_store = QSettings(override, QSettings.IniFormat) if override else QSettings(APP_NAME, APP_NAME)
        self.files: list[InputFile] = []
        self.kinds: list[Kind] = []
        self.plan: Plan | None = None
        self.report: Report | None = None
        self.worker: CompressWorker | None = None
        self.output_dir: Path | None = None
        self.theme = DARK if self.settings_store.value("theme", self._system_theme()) == "dark" else LIGHT

        self.setWindowTitle(APP_NAME)
        self.setAcceptDrops(True)
        self.resize(1240, 780)
        self.setMinimumSize(1000, 640)

        self._replan_timer = QTimer(self)
        self._replan_timer.setSingleShot(True)
        self._replan_timer.setInterval(120)
        self._replan_timer.timeout.connect(self.refresh_plan)

        self._build()
        self._load_settings()
        self.apply_theme(self.theme)
        self._update_state()
        if initial_paths:
            self.add_paths(initial_paths)

    # ------------------------------------------------------------------ build
    @staticmethod
    def _system_theme() -> str:
        try:
            scheme = QApplication.styleHints().colorScheme()
            return "dark" if scheme == Qt.ColorScheme.Dark else "light"
        except Exception:
            return "light"

    def _build(self) -> None:
        root = QWidget()
        root.setObjectName("Root")
        self.setCentralWidget(root)
        outer = QVBoxLayout(root)
        outer.setContentsMargins(0, 0, 0, 0)
        outer.setSpacing(0)
        outer.addWidget(self._build_topbar())

        body = QHBoxLayout()
        body.setContentsMargins(20, 18, 20, 20)
        body.setSpacing(18)
        outer.addLayout(body, 1)

        # Left: drop zone / file table + summary
        left = QVBoxLayout()
        left.setSpacing(14)
        self.banner = QFrame()
        self.banner.setObjectName("Banner")
        bl = QHBoxLayout(self.banner)
        bl.setContentsMargins(14, 10, 10, 10)
        bl.setSpacing(10)
        self.banner_icon = QLabel()
        self.banner_icon.setFixedSize(20, 20)
        self.banner_text = QLabel()
        self.banner_text.setWordWrap(True)
        self.banner_btn = QPushButton("Open folder")
        self.banner_btn.setCursor(Qt.PointingHandCursor)
        self.banner_btn.clicked.connect(self.open_output)
        bl.addWidget(self.banner_icon, 0, Qt.AlignTop)
        bl.addWidget(self.banner_text, 1)
        bl.addWidget(self.banner_btn, 0, Qt.AlignVCenter)
        self.banner.hide()

        self.stack = QStackedWidget()
        self.drop = DropZone(self.theme)
        self.drop.browse_files.connect(self.browse_files)
        self.drop.browse_folder.connect(self.browse_folder)
        self.stack.addWidget(self.drop)

        list_card = Card()
        list_card.body.setContentsMargins(0, 0, 0, 0)
        list_card.body.setSpacing(0)
        header = QHBoxLayout()
        header.setContentsMargins(18, 14, 12, 10)
        self.count_label = QLabel()
        self.count_label.setObjectName("H2")
        self.count_sub = QLabel()
        self.count_sub.setObjectName("Muted")
        header.addWidget(self.count_label)
        header.addSpacing(8)
        header.addWidget(self.count_sub)
        header.addStretch()
        self.add_btn = QPushButton(" Add files")
        self.add_folder_btn = QPushButton(" Add folder")
        self.clear_btn = QPushButton(" Clear")
        for b in (self.add_btn, self.add_folder_btn, self.clear_btn):
            b.setObjectName("Ghost")
            b.setCursor(Qt.PointingHandCursor)
            header.addWidget(b)
        self.add_btn.clicked.connect(self.browse_files)
        self.add_folder_btn.clicked.connect(self.browse_folder)
        self.clear_btn.clicked.connect(self.clear_files)
        list_card.body.addLayout(header)

        self.table = QTableWidget(0, 7)
        self.table.setHorizontalHeaderLabels(["FILE", "ORIGINAL", "TARGET", "RESULT", "PRIORITY", "STATUS", ""])
        self.table.verticalHeader().hide()
        self.table.setShowGrid(False)
        self.table.setSelectionBehavior(QAbstractItemView.SelectRows)
        self.table.setEditTriggers(QAbstractItemView.NoEditTriggers)
        self.table.setFocusPolicy(Qt.NoFocus)
        self.table.verticalHeader().setDefaultSectionSize(56)
        self.table.setHorizontalScrollBarPolicy(Qt.ScrollBarAlwaysOff)
        hh = self.table.horizontalHeader()
        hh.setHighlightSections(False)
        hh.setSectionResizeMode(COL_FILE, QHeaderView.Stretch)
        for col, w in ((COL_ORIG, 84), (COL_TARGET, 84), (COL_RESULT, 132), (COL_PRIO, 112), (COL_STATUS, 112), (COL_DEL, 40)):
            hh.setSectionResizeMode(col, QHeaderView.Fixed)
            self.table.setColumnWidth(col, w)
        hh.setDefaultAlignment(Qt.AlignLeft | Qt.AlignVCenter)
        list_card.body.addWidget(self.table, 1)
        self.stack.addWidget(list_card)

        left.addWidget(self.banner)
        left.addWidget(self.stack, 1)
        left.addWidget(self._build_summary())
        body.addLayout(left, 1)

        # Right: settings sidebar
        side = QWidget()
        side.setFixedWidth(340)
        sl = QVBoxLayout(side)
        sl.setContentsMargins(0, 0, 0, 0)
        sl.setSpacing(14)
        scroll = QScrollArea()
        scroll.setWidgetResizable(True)
        scroll.setFrameShape(QFrame.NoFrame)
        scroll.setHorizontalScrollBarPolicy(Qt.ScrollBarAlwaysOff)
        scroll.setStyleSheet("QScrollArea, QScrollArea > QWidget > QWidget { background: transparent; }")
        inner = QWidget()
        il = QVBoxLayout(inner)
        il.setContentsMargins(0, 0, 4, 0)
        il.setSpacing(14)
        il.addWidget(self._build_limits_card())
        il.addWidget(self._build_output_card())
        il.addStretch()
        scroll.setWidget(inner)
        sl.addWidget(scroll, 1)

        self.go_btn = QPushButton("Compress")
        self.go_btn.setObjectName("Primary")
        self.go_btn.setCursor(Qt.PointingHandCursor)
        self.go_btn.setMinimumHeight(48)
        self.go_btn.clicked.connect(self.start_or_cancel)
        sl.addWidget(self.go_btn)
        self.ff_label = QLabel()
        self.ff_label.setObjectName("Faint")
        self.ff_label.setAlignment(Qt.AlignCenter)
        sl.addWidget(self.ff_label)
        body.addWidget(side)

        QShortcut(QKeySequence.Open, self, self.browse_files)
        QShortcut(QKeySequence.Delete, self, self.remove_selected)

    def _build_topbar(self) -> QWidget:
        bar = QFrame()
        bar.setObjectName("TopBar")
        bar.setFixedHeight(58)
        lay = QHBoxLayout(bar)
        lay.setContentsMargins(20, 0, 14, 0)
        lay.setSpacing(10)
        self.logo = QLabel()
        self.logo.setFixedSize(30, 30)
        from ..app import app_icon
        self.logo.setPixmap(app_icon().pixmap(30, 30))
        name = QLabel(APP_NAME)
        name.setObjectName("BrandName")
        tag = QLabel("100% offline")
        tag.setObjectName("BrandTag")
        lay.addWidget(self.logo)
        lay.addWidget(name)
        lay.addSpacing(4)
        lay.addWidget(tag, 0, Qt.AlignVCenter)
        lay.addStretch()
        self.theme_btn = QToolButton()
        self.theme_btn.setObjectName("Ghost")
        self.theme_btn.setCursor(Qt.PointingHandCursor)
        self.theme_btn.setToolTip("Switch light / dark mode")
        self.theme_btn.setIconSize(icons.qsize(18))
        self.theme_btn.clicked.connect(self.toggle_theme)
        self.about_btn = QToolButton()
        self.about_btn.setObjectName("Ghost")
        self.about_btn.setCursor(Qt.PointingHandCursor)
        self.about_btn.setToolTip("About SubmitFit")
        self.about_btn.setIconSize(icons.qsize(18))
        self.about_btn.clicked.connect(self.show_about)
        lay.addWidget(self.theme_btn)
        lay.addWidget(self.about_btn)
        return bar

    def _limit_row(self, label: str):
        row = QWidget()
        lay = QVBoxLayout(row)
        lay.setContentsMargins(0, 0, 0, 0)
        lay.setSpacing(6)
        top = QHBoxLayout()
        lbl = QLabel(label)
        lbl.setStyleSheet("font-weight: 600;")
        sw = Switch(theme=self.theme)
        top.addWidget(lbl)
        top.addStretch()
        top.addWidget(sw)
        inputs = QHBoxLayout()
        inputs.setSpacing(6)
        spin = QDoubleSpinBox()
        spin.setDecimals(1)
        spin.setRange(1, 99999)
        spin.setButtonSymbols(QDoubleSpinBox.NoButtons)
        spin.setSizePolicy(QSizePolicy.Expanding, QSizePolicy.Fixed)
        unit = QComboBox()
        unit.addItems(["KB", "MB", "GB"])
        unit.setFixedWidth(76)
        inputs.addWidget(spin, 1)
        inputs.addWidget(unit)
        lay.addLayout(top)
        lay.addLayout(inputs)
        sw.toggled.connect(lambda on: (spin.setEnabled(on), unit.setEnabled(on)))
        sw.toggled.connect(self._limits_edited)
        spin.valueChanged.connect(self._limits_edited)
        unit.currentIndexChanged.connect(self._limits_edited)
        return row, sw, spin, unit

    def _build_limits_card(self) -> Card:
        card = Card("Size limits")
        self.preset = QComboBox()
        for p in PRESETS:
            self.preset.addItem(p.name, p.key)
        self.preset.currentIndexChanged.connect(self._preset_chosen)
        card.body.addWidget(self.preset)
        self.preset_desc = QLabel()
        self.preset_desc.setObjectName("Faint")
        self.preset_desc.setWordWrap(True)
        card.body.addWidget(self.preset_desc)
        card.body.addSpacing(4)
        row, self.per_sw, self.per_spin, self.per_unit = self._limit_row("Each file under")
        card.body.addWidget(row)
        row, self.tot_sw, self.tot_spin, self.tot_unit = self._limit_row("All files together under")
        card.body.addWidget(row)
        tip = ("Sizes use 1 MB = 1,000,000 bytes and keep a 2% safety margin, so results fit portals "
               "that count either way.")
        for w in (self.per_sw, self.tot_sw, self.per_spin, self.tot_spin):
            w.setToolTip(tip)
        return card

    def _build_output_card(self) -> Card:
        card = Card("Output")
        self.mode = Segmented([(ExportMode.FOLDER.value, "Folder"), (ExportMode.ZIP.value, "ZIP"),
                               (ExportMode.BESIDE.value, "Beside originals")])
        self.mode.changed.connect(lambda _: self._settings_changed())
        card.body.addWidget(self.mode)

        loc = QHBoxLayout()
        loc.setSpacing(8)
        self.loc_label = QLabel()
        self.loc_label.setObjectName("Muted")
        self.loc_label.setSizePolicy(QSizePolicy.Ignored, QSizePolicy.Preferred)
        self.loc_btn = QPushButton("Change…")
        self.loc_btn.setCursor(Qt.PointingHandCursor)
        self.loc_btn.clicked.connect(self.choose_output)
        loc.addWidget(self.loc_label, 1)
        loc.addWidget(self.loc_btn)
        card.body.addLayout(loc)

        name_row = QHBoxLayout()
        name_row.setSpacing(10)
        self.name_lbl = QLabel("Folder name")
        self.name_lbl.setStyleSheet("font-weight: 600;")
        self.name_lbl.setFixedWidth(96)
        self.archive_name = QLineEdit("SubmitFit")
        self.archive_name.textChanged.connect(lambda _: self._settings_changed(replan=False))
        name_row.addWidget(self.name_lbl)
        name_row.addWidget(self.archive_name, 1)
        card.body.addLayout(name_row)

        rename_row = QHBoxLayout()
        rename_row.setSpacing(10)
        lbl = QLabel("Rename to")
        lbl.setStyleSheet("font-weight: 600;")
        lbl.setFixedWidth(96)
        self.rename = QLineEdit("{name}")
        self.rename.setPlaceholderText("{name}")
        self.rename.setToolTip(TEMPLATE_HELP)
        self.rename.textChanged.connect(lambda _: self._update_rename_preview())
        self.rename_preview = QLabel()
        self.rename_preview.setObjectName("Faint")
        self.rename_preview.setWordWrap(True)
        rename_row.addWidget(lbl)
        rename_row.addWidget(self.rename, 1)
        card.body.addLayout(rename_row)
        card.body.addWidget(self.rename_preview)

        fmt_row = QHBoxLayout()
        flbl = QLabel("Image format")
        flbl.setStyleSheet("font-weight: 600;")
        self.img_fmt = QComboBox()
        for label, val in (("Automatic", ImageFormat.AUTO), ("JPEG", ImageFormat.JPEG), ("WebP", ImageFormat.WEBP),
                           ("PNG", ImageFormat.PNG)):
            self.img_fmt.addItem(label, val.value)
        self.img_fmt.setToolTip("Automatic keeps each image's format when possible; BMP/TIFF become JPEG, "
                                "transparent images stay transparent.")
        self.img_fmt.currentIndexChanged.connect(lambda _: self._settings_changed())
        fmt_row.addWidget(flbl)
        fmt_row.addStretch()
        fmt_row.addWidget(self.img_fmt)
        card.body.addLayout(fmt_row)

        meta_row = QHBoxLayout()
        mcol = QVBoxLayout()
        mcol.setSpacing(1)
        mlbl = QLabel("Remove metadata")
        mlbl.setStyleSheet("font-weight: 600;")
        msub = QLabel("Location, camera, author & dates")
        msub.setObjectName("Faint")
        mcol.addWidget(mlbl)
        mcol.addWidget(msub)
        self.strip = Switch(theme=self.theme)
        self.strip.setChecked(True)
        self.strip.toggled.connect(lambda _: self._settings_changed())
        meta_row.addLayout(mcol, 1)
        meta_row.addWidget(self.strip)
        card.body.addLayout(meta_row)
        return card

    def _build_summary(self) -> QWidget:
        card = Card()
        card.body.setContentsMargins(20, 14, 20, 16)
        card.body.setSpacing(10)
        row = QHBoxLayout()
        row.setSpacing(28)
        self.st_before = Stat("Original")
        self.st_after = Stat("Planned")
        self.st_saved = Stat("Saved")
        self.st_limit = Stat("Limit")
        self.arrow = QLabel()
        for w in (self.st_before,):
            row.addWidget(w)
        row.addWidget(self.arrow)
        for w in (self.st_after, self.st_saved, self.st_limit):
            row.addWidget(w)
        row.addStretch()
        card.body.addLayout(row)
        self.meter = BudgetMeter(self.theme)
        card.body.addWidget(self.meter)
        self.meter_text = QLabel()
        self.meter_text.setObjectName("Faint")
        card.body.addWidget(self.meter_text)
        self.summary_card = card
        return card

    # ------------------------------------------------------------- settings
    def _load_settings(self) -> None:
        s = self.settings_store
        key = s.value("preset", "custom")
        idx = max(0, self.preset.findData(key))
        self.preset.blockSignals(True)
        self.preset.setCurrentIndex(idx)
        self.preset.blockSignals(False)
        self._set_limit_widgets(self.per_sw, self.per_spin, self.per_unit, _int(s.value("per_file")))
        self._set_limit_widgets(self.tot_sw, self.tot_spin, self.tot_unit, _int(s.value("total")))
        if key == "custom" and s.value("per_file") is None and s.value("total") is None:
            self._set_limit_widgets(self.per_sw, self.per_spin, self.per_unit, 10 * UNITS["MB"])
        self.mode.set_value(s.value("mode", ExportMode.FOLDER.value))
        self.rename.setText(s.value("rename", "{name}"))
        self.archive_name.setText(s.value("archive", "SubmitFit"))
        i = self.img_fmt.findData(s.value("img_fmt", ImageFormat.AUTO.value))
        self.img_fmt.setCurrentIndex(max(0, i))
        self.strip.setChecked(str(s.value("strip", "true")).lower() == "true")
        out = s.value("output_dir")
        self.output_dir = Path(out) if out and Path(out).is_dir() else None
        self._update_preset_desc()
        self._update_location_label()
        self._update_rename_preview()

    def _save_settings(self) -> None:
        s = self.settings_store
        s.setValue("theme", self.theme.name)
        s.setValue("preset", self.preset.currentData())
        st = self.current_settings()
        s.setValue("per_file", st.per_file_limit if st.per_file_limit is not None else "")
        s.setValue("total", st.total_limit if st.total_limit is not None else "")
        s.setValue("mode", st.export_mode.value)
        s.setValue("rename", self.rename.text())
        s.setValue("archive", self.archive_name.text())
        s.setValue("img_fmt", self.img_fmt.currentData())
        s.setValue("strip", "true" if self.strip.isChecked() else "false")
        s.setValue("output_dir", str(self.output_dir) if self.output_dir else "")

    def closeEvent(self, ev):  # noqa: N802
        if self.worker and self.worker.isRunning():
            if QMessageBox.question(self, "Cancel compression?", "Compression is still running. Stop it and quit?") \
                    != QMessageBox.Yes:
                ev.ignore()
                return
            self.worker.cancel()
            self.worker.wait(15000)
        self._save_settings()
        super().closeEvent(ev)

    @staticmethod
    def _set_limit_widgets(sw: Switch, spin: QDoubleSpinBox, unit: QComboBox, value: int | None) -> None:
        for w in (sw, spin, unit):
            w.blockSignals(True)
        if value:
            u = "GB" if value >= UNITS["GB"] else "MB" if value >= UNITS["MB"] else "KB"
            unit.setCurrentText(u)
            spin.setValue(value / UNITS[u])
            sw.setChecked(True)
        else:
            sw.setChecked(False)
        spin.setEnabled(bool(value))
        unit.setEnabled(bool(value))
        for w in (sw, spin, unit):
            w.blockSignals(False)

    def current_settings(self) -> Settings:
        per = int(self.per_spin.value() * UNITS[self.per_unit.currentText()]) if self.per_sw.isChecked() else None
        tot = int(self.tot_spin.value() * UNITS[self.tot_unit.currentText()]) if self.tot_sw.isChecked() else None
        return Settings(
            per_file_limit=per, total_limit=tot,
            image_format=ImageFormat(self.img_fmt.currentData()),
            strip_metadata=self.strip.isChecked(),
            rename_template=self.rename.text() or "{name}",
            export_mode=ExportMode(self.mode.value()),
            output_dir=self.output_dir,
            archive_name=self.archive_name.text().strip() or "SubmitFit",
        )

    def _preset_chosen(self, _i: int) -> None:
        key = self.preset.currentData()
        p = next(p for p in PRESETS if p.key == key)
        if key != "custom":
            self._set_limit_widgets(self.per_sw, self.per_spin, self.per_unit, p.per_file)
            self._set_limit_widgets(self.tot_sw, self.tot_spin, self.tot_unit, p.total)
            self.img_fmt.blockSignals(True)
            self.img_fmt.setCurrentIndex(max(0, self.img_fmt.findData(p.image_format.value)))
            self.img_fmt.blockSignals(False)
            self.mode.set_value(p.export_mode.value)
        self._update_preset_desc()
        self._settings_changed()

    def _update_preset_desc(self) -> None:
        key = self.preset.currentData()
        p = next(p for p in PRESETS if p.key == key)
        self.preset_desc.setVisible(key != "custom")
        self.preset_desc.setText(p.description + " Always check the exact limit of the site you're uploading to.")

    def _limits_edited(self, *_):
        if self.preset.currentData() != "custom":
            self.preset.blockSignals(True)
            self.preset.setCurrentIndex(self.preset.findData("custom"))
            self.preset.blockSignals(False)
            self._update_preset_desc()
        self._settings_changed()

    def _settings_changed(self, replan: bool = True) -> None:
        self._update_location_label()
        self._update_rename_preview()
        self._clear_results()
        if replan:
            self._replan_timer.start()

    # ---------------------------------------------------------------- files
    def browse_files(self) -> None:
        start = str(self.files[-1].path.parent) if self.files else str(Path.home())
        paths, _ = QFileDialog.getOpenFileNames(self, "Add files", start, "All files (*.*)")
        if paths:
            self.add_paths(paths)

    def browse_folder(self) -> None:
        d = QFileDialog.getExistingDirectory(self, "Add a folder", str(Path.home()))
        if d:
            self.add_paths([d])

    def add_paths(self, paths: list[str]) -> None:
        if self.worker and self.worker.isRunning():
            return
        existing = {os.path.normcase(str(f.path.resolve())) for f in self.files}
        added = 0
        for p, rel in expand_paths(paths):
            key = os.path.normcase(str(p.resolve()))
            if key in existing:
                continue
            existing.add(key)
            self.files.append(InputFile(p, Priority.NORMAL, rel))
            self.kinds.append(detect_kind(p))
            self._append_row(len(self.files) - 1)
            added += 1
        if added:
            self._clear_results()
            self._update_state()
            self._replan_timer.start()

    def _append_row(self, i: int) -> None:
        f, kind = self.files[i], self.kinds[i]
        r = self.table.rowCount()
        self.table.insertRow(r)
        self.table.setCellWidget(r, COL_FILE, NameCell(f.path, kind, f.rel_dir, self.theme))
        for col in (COL_ORIG, COL_TARGET, COL_RESULT):
            lbl = QLabel()
            lbl.setContentsMargins(8, 0, 8, 0)
            self.table.setCellWidget(r, col, lbl)
        try:
            self.table.cellWidget(r, COL_ORIG).setText(human_size(f.path.stat().st_size))
        except OSError:
            self.table.cellWidget(r, COL_ORIG).setText("—")
        prio = QComboBox()
        for p in Priority:
            prio.addItem(p.label, int(p))
        prio.setCurrentIndex(int(f.priority))
        prio.setToolTip("Higher priority files get a larger share of a shared size limit.")
        prio.currentIndexChanged.connect(lambda idx, cb=prio: self._priority_changed(cb, idx))
        pw = QWidget()
        pl = QHBoxLayout(pw)
        pl.setContentsMargins(4, 0, 8, 0)
        pl.addWidget(prio)
        self.table.setCellWidget(r, COL_PRIO, pw)
        self.table.setCellWidget(r, COL_STATUS, StatusCell())
        rm = QToolButton()
        rm.setObjectName("RowRemove")
        rm.setCursor(Qt.PointingHandCursor)
        rm.setToolTip("Remove from list")
        rm.setIcon(icons.icon("x", self.theme.text3, 16))
        rm.clicked.connect(lambda _=False, b=rm: self._remove_row_of(b))
        self.table.setCellWidget(r, COL_DEL, rm)

    def _row_of_widget(self, widget: QWidget, col: int) -> int:
        for r in range(self.table.rowCount()):
            cw = self.table.cellWidget(r, col)
            if cw is widget or (cw is not None and cw.isAncestorOf(widget)):
                return r
        return -1

    def _priority_changed(self, combo: QComboBox, idx: int) -> None:
        r = self._row_of_widget(combo, COL_PRIO)
        if r >= 0:
            self.files[r].priority = Priority(idx)
            self._clear_results()
            self._replan_timer.start()

    def _remove_row_of(self, btn: QToolButton) -> None:
        if self.worker and self.worker.isRunning():
            return
        r = self._row_of_widget(btn, COL_DEL)
        if r >= 0:
            self._remove_rows([r])

    def remove_selected(self) -> None:
        if self.worker and self.worker.isRunning():
            return
        rows = sorted({i.row() for i in self.table.selectedIndexes()})
        if rows:
            self._remove_rows(rows)

    def _remove_rows(self, rows: list[int]) -> None:
        for r in sorted(rows, reverse=True):
            self.table.removeRow(r)
            del self.files[r]
            del self.kinds[r]
        self._clear_results()
        self._update_state()
        self._replan_timer.start()

    def clear_files(self) -> None:
        if self.worker and self.worker.isRunning():
            return
        self.table.setRowCount(0)
        self.files.clear()
        self.kinds.clear()
        self.plan = None
        self._clear_results()
        self._update_state()

    # ----------------------------------------------------------------- plan
    def refresh_plan(self) -> None:
        if not self.files or (self.worker and self.worker.isRunning()):
            self.plan = None
            self._update_summary()
            return
        QApplication.setOverrideCursor(Qt.BusyCursor)
        try:
            self.plan = engine.plan(self.files, self.current_settings())
        finally:
            QApplication.restoreOverrideCursor()
        t = self.theme
        for e in self.plan.entries:
            r = e.index
            name: NameCell = self.table.cellWidget(r, COL_FILE)
            tgt: QLabel = self.table.cellWidget(r, COL_TARGET)
            status: StatusCell = self.table.cellWidget(r, COL_STATUS)
            if e.error:
                tgt.setText("—")
                name.set_sub(e.error, t.danger)
                status.show_chip("Can't process", t.danger, t.danger_soft)
                continue
            if e.target >= e.size:
                tgt.setText(f"<span style='color:{t.text3}'>no change</span>")
            else:
                tgt.setText(human_size(e.target))
            if e.warnings:
                name.set_sub("⚠  " + e.warnings[0], t.warning)
                name.sub.setToolTip("\n".join(e.warnings))
                status.show_chip("Check", t.warning, t.warning_soft)
            elif not e.compressible:
                name.set_sub("Copied as-is — this format can't be compressed")
                status.show_chip("Copy", t.text2, t.surface2)
            else:
                name.set_sub(None)
                status.show_chip("Ready", t.text2, t.surface2)
            self.table.cellWidget(r, COL_RESULT).setText("")
        self._update_banner_for_plan()
        self._update_summary()

    # ------------------------------------------------------------------ run
    def start_or_cancel(self) -> None:
        if self.worker and self.worker.isRunning():
            self.worker.cancel()
            self.go_btn.setEnabled(False)
            self.go_btn.setText("Cancelling…")
            return
        if not self.files:
            self.browse_files()
            return
        self._replan_timer.stop()
        self.refresh_plan()
        if self.plan and any(e.error is None for e in self.plan.entries):
            pass
        else:
            return
        self._clear_results(keep_plan=True)
        self._done_count = 0
        st = self.current_settings()
        t = self.theme
        for r in range(self.table.rowCount()):
            e = self.plan.entries[r]
            if e.error is None:
                self.table.cellWidget(r, COL_STATUS).show_chip("Queued", t.text3, t.surface2)
        self.worker = CompressWorker(list(self.files), st, self)
        self.worker.file_started.connect(self._on_file_started)
        self.worker.file_progress.connect(self._on_file_progress)
        self.worker.file_finished.connect(self._on_file_finished)
        self.worker.stage.connect(lambda s: self.meter_text.setText(s))
        self.worker.done.connect(self._on_done)
        self.worker.crashed.connect(self._on_crash)
        self.worker.start()
        self._update_state()

    def _on_file_started(self, index: int, target: int) -> None:
        self.table.cellWidget(index, COL_STATUS).show_progress(0)
        if target:
            e = self.plan.entries[index] if self.plan else None
            if e and target < e.size:
                self.table.cellWidget(index, COL_TARGET).setText(human_size(target))
        self.table.scrollTo(self.table.model().index(index, 0))
        self._done_count = getattr(self, "_done_count", 0)
        total = sum(1 for e in self.plan.entries if not e.error) if self.plan else len(self.files)
        self.meter_text.setText(f"Compressing {self.files[index].path.name}…  ({self._done_count + 1} of {total})")

    def _on_file_progress(self, index: int, frac: float) -> None:
        self.table.cellWidget(index, COL_STATUS).show_progress(frac)

    def _on_file_finished(self, res: FileResult) -> None:
        t = self.theme
        if self.worker is not None:
            self._done_count = getattr(self, "_done_count", 0) + 1
        r = res.index
        status: StatusCell = self.table.cellWidget(r, COL_STATUS)
        name: NameCell = self.table.cellWidget(r, COL_FILE)
        result: QLabel = self.table.cellWidget(r, COL_RESULT)
        if res.status in (Status.FITS, Status.KEPT, Status.OVER):
            pct = percent_saved(res.before, res.after)
            color = t.success if pct > 0.5 else t.text3
            pct_txt = f"−{pct:.0f}%" if pct >= 0.5 else ("+" + f"{-pct:.0f}%" if pct < -0.5 else "±0%")
            result.setText(f"<b>{human_size(res.after)}</b> <span style='color:{color}'>{pct_txt}</span>")
            name.set_sub(res.note or None, t.danger if res.status == Status.OVER else None)
        if res.status == Status.FITS:
            status.show_chip("✓  Fits", t.success, t.success_soft)
        elif res.status == Status.KEPT:
            status.show_chip("✓  Kept", t.success, t.success_soft)
        elif res.status == Status.OVER:
            status.show_chip("Over limit", t.danger, t.danger_soft)
        elif res.status == Status.FAILED:
            status.show_chip("Failed", t.danger, t.danger_soft)
            name.set_sub(res.error or "Failed", t.danger)
        elif res.status == Status.CANCELLED:
            status.show_chip("Cancelled", t.text3, t.surface2)

    def _on_done(self, report: Report) -> None:
        self.report = report
        self.worker = None
        self._update_state()
        self._update_summary()
        self._show_report_banner()

    def _on_crash(self, msg: str) -> None:
        self.worker = None
        self._update_state()
        QMessageBox.critical(self, "Something went wrong", f"The job stopped unexpectedly:\n\n{msg}")

    # ------------------------------------------------------------- feedback
    def _set_banner(self, kind: str, html: str, button: bool = False) -> None:
        t = self.theme
        fg, bg, ic = {"ok": (t.success, t.success_soft, "check"), "warn": (t.warning, t.warning_soft, "alert"),
                      "err": (t.danger, t.danger_soft, "alert"), "info": (t.accent, t.accent_soft, "info")}[kind]
        self.banner.setStyleSheet(f"#Banner {{ background: {bg}; border: 1px solid {bg}; }}")
        self.banner_icon.setPixmap(icons.pixmap(ic, fg, 20))
        self.banner_text.setText(html)
        self.banner_text.setStyleSheet(f"color: {t.text};")
        self.banner_btn.setVisible(button)
        self.banner.show()

    def _update_banner_for_plan(self) -> None:
        if self.report:
            return
        if self.plan and self.plan.warnings:
            self._set_banner("warn", "<br>".join(self.plan.warnings))
        else:
            self.banner.hide()

    def _show_report_banner(self) -> None:
        rep = self.report
        if rep is None:
            return
        if rep.cancelled:
            self._set_banner("info", "Cancelled — nothing was saved and your originals are untouched.")
            return
        failed = [r for r in rep.results if r.status == Status.FAILED]
        over = [r for r in rep.results if r.status == Status.OVER]
        where = _short_path(rep.output_path) if rep.output_path else ""
        total_over = rep.total_limit is not None and rep.final_total > rep.total_limit
        if not failed and not over and not total_over:
            n = len(rep.results)
            self._set_banner("ok", f"<b>All {n} file{'s' if n != 1 else ''} fit.</b>  Saved to {where}",
                             button=rep.output_path is not None)
        else:
            parts = []
            if over:
                parts.append(f"{len(over)} file(s) could not reach their target")
            if total_over:
                parts.append(f"the total is {human_size(rep.final_total)}, above the {human_size(rep.total_limit)} limit")
            if failed:
                parts.append(f"{len(failed)} file(s) failed")
            msg = "<b>Done with issues:</b> " + "; ".join(parts) + "."
            if rep.output_path:
                msg += f"  Saved to {where}"
            self._set_banner("warn" if not failed else "err", msg, button=rep.output_path is not None)

    def _update_summary(self) -> None:
        t = self.theme
        st = self.current_settings()
        limit = st.total_limit
        self.arrow.setPixmap(icons.pixmap("arrow-right", t.text3, 18))
        if not self.files:
            for s in (self.st_before, self.st_after, self.st_saved, self.st_limit):
                s.value.setText("—")
            self.meter.set_value(0)
            self.meter_text.setText("Add files to see how they will fit.")
            return
        rep = self.report
        if rep and not rep.cancelled:
            before, after = rep.total_before, rep.final_total
            self.st_after.label.setText("RESULT")
        elif self.plan:
            before = self.plan.total_before
            after = sum(min(e.target, e.size) for e in self.plan.entries if not e.error)
            self.st_after.label.setText("PLANNED")
        else:
            before = sum(_size(f.path) for f in self.files)
            after = before
            self.st_after.label.setText("PLANNED")
        self.st_before.value.setText(human_size(before))
        self.st_after.value.setText(human_size(after))
        saved = percent_saved(before, after)
        self.st_saved.value.setText(f"{saved:.0f}%" if before else "—")
        self.st_saved.value.setStyleSheet(f"color: {t.success};" if saved >= 1 else "")
        if limit:
            self.st_limit.value.setText(human_size(limit))
            ratio = after / limit
            over = after > limit
            self.meter.set_value(ratio, over=over, pending=not (rep and not rep.cancelled))
            self.meter_text.setText(
                f"{human_size(after)} of {human_size(limit)} total limit · {min(ratio, 9.99) * 100:.0f}% used"
                + ("  —  over the limit" if over else ""))
        else:
            per = st.per_file_limit
            self.st_limit.value.setText(f"{human_size(per)} each" if per else "None")
            self.meter.set_value(after / before if before else 0, pending=not (rep and not rep.cancelled))
            if rep and not rep.cancelled:
                self.meter_text.setText(f"Output is {100 - saved:.0f}% of the original size.")
            else:
                self.meter_text.setText("Each file is compressed independently to the per-file limit."
                                        if per else "Set a size limit to start.")

    def _clear_results(self, keep_plan: bool = False) -> None:
        if self.report is None:
            return
        self.report = None
        self.banner.hide()
        if not keep_plan:
            for r in range(self.table.rowCount()):
                self.table.cellWidget(r, COL_RESULT).setText("")
        self._update_summary()

    def _update_state(self) -> None:
        running = bool(self.worker and self.worker.isRunning())
        has = bool(self.files)
        self.stack.setCurrentIndex(1 if has else 0)
        n = len(self.files)
        self.count_label.setText(f"{n} file{'s' if n != 1 else ''}")
        self.count_sub.setText(human_size(sum(_size(f.path) for f in self.files)) if has else "")
        for w in (self.add_btn, self.add_folder_btn, self.clear_btn, self.preset, self.per_sw, self.tot_sw,
                  self.mode, self.loc_btn, self.rename, self.archive_name, self.img_fmt, self.strip):
            w.setEnabled(not running)
        self.per_spin.setEnabled(not running and self.per_sw.isChecked())
        self.per_unit.setEnabled(not running and self.per_sw.isChecked())
        self.tot_spin.setEnabled(not running and self.tot_sw.isChecked())
        self.tot_unit.setEnabled(not running and self.tot_sw.isChecked())
        for r in range(self.table.rowCount()):
            for col in (COL_PRIO, COL_DEL):
                w = self.table.cellWidget(r, col)
                if w:
                    w.setEnabled(not running)
        self.go_btn.setEnabled(True)
        t = self.theme
        if running:
            self.go_btn.setText("  Cancel")
            self.go_btn.setIcon(icons.icon("stop", t.on_accent, 16))
        elif has:
            self.go_btn.setText(f"  Compress {n} file{'s' if n != 1 else ''}")
            self.go_btn.setIcon(icons.icon("spark", t.on_accent, 16))
        else:
            self.go_btn.setText("  Add files to start")
            self.go_btn.setIcon(icons.icon("plus", t.on_accent, 16))
        self.name_lbl.setVisible(self.mode.value() != ExportMode.BESIDE.value)
        self.archive_name.setVisible(self.mode.value() != ExportMode.BESIDE.value)
        self.name_lbl.setText("Archive name" if self.mode.value() == ExportMode.ZIP.value else "Folder name")
        self._update_summary()

    def _update_location_label(self) -> None:
        mode = self.mode.value()
        if mode == ExportMode.BESIDE.value:
            self.loc_label.setText("Next to each original (with _submitfit)")
            self.loc_btn.setVisible(False)
        else:
            self.loc_btn.setVisible(True)
            where = _short_path(self.output_dir) if self.output_dir else "Same folder as the first file"
            self.loc_label.setText(where)
            self.loc_label.setToolTip(str(self.output_dir) if self.output_dir else "")
        if hasattr(self, "go_btn"):
            self._update_state()

    def _update_rename_preview(self) -> None:
        tpl = self.rename.text() or "{name}"
        if self.files:
            f = self.files[0]
            stem, ext, kind = f.path.stem, f.path.suffix.lower(), self.kinds[0].label
        else:
            stem, ext, kind = "essay", ".pdf", "PDF"
        name = render_template(tpl, stem=stem, index=0, count=max(len(self.files), 1), kind=kind)
        self.rename_preview.setText(f"Preview: {name}{ext}  ·  use {{name}} {{n}} {{date}} {{kind}}")

    def choose_output(self) -> None:
        start = str(self.output_dir or (self.files[0].path.parent if self.files else Path.home()))
        d = QFileDialog.getExistingDirectory(self, "Choose where to save", start)
        if d:
            self.output_dir = Path(d)
            self._settings_changed(replan=False)

    def open_output(self) -> None:
        if self.report and self.report.output_path:
            p = self.report.output_path
            if p.is_file():
                _reveal(p)
            else:
                QDesktopServices.openUrl(QUrl.fromLocalFile(str(p)))

    # ---------------------------------------------------------------- theme
    def toggle_theme(self) -> None:
        self.apply_theme(LIGHT if self.theme.name == "dark" else DARK)
        self.settings_store.setValue("theme", self.theme.name)

    def apply_theme(self, theme: Theme) -> None:
        self.theme = theme
        apply(QApplication.instance(), theme)
        self.drop.set_theme(theme)
        self.meter.set_theme(theme)
        for sw in (self.per_sw, self.tot_sw, self.strip):
            sw.set_theme(theme)
        self.theme_btn.setIcon(icons.icon("sun" if theme.name == "dark" else "moon", theme.text2, 18))
        self.about_btn.setIcon(icons.icon("info", theme.text2, 18))
        for b, ic in ((self.add_btn, "plus"), (self.add_folder_btn, "folder"), (self.clear_btn, "trash")):
            b.setIcon(icons.icon(ic, theme.text2, 16))
        for r in range(self.table.rowCount()):
            self.table.cellWidget(r, COL_FILE).set_theme(theme)
            self.table.cellWidget(r, COL_DEL).setIcon(icons.icon("x", theme.text3, 16))
        self._update_ffmpeg_label()
        self._update_state()
        if self.report:
            for res in self.report.results:
                self._on_file_finished(res)
            self._show_report_banner()
        elif self.plan:
            self.refresh_plan()

    def _update_ffmpeg_label(self) -> None:
        t = self.theme
        if ffmpeg.available():
            self.ff_label.setText(f"<span style='color:{t.success}'>●</span> Images, PDF, documents, video & audio ready")
        else:
            self.ff_label.setText(f"<span style='color:{t.warning}'>●</span> FFmpeg not found — video & audio disabled")
            self.ff_label.setToolTip("Install FFmpeg or use the SubmitFit download that bundles it.")

    def show_about(self) -> None:
        ff = ffmpeg.ffmpeg_path()
        QMessageBox.about(
            self, f"About {APP_NAME}",
            f"<h3 style='margin-bottom:2px'>{APP_NAME} {__version__}</h3>"
            "<p>Fit files and whole collections under strict upload-size limits.</p>"
            "<p><b>Private by design:</b> works fully offline. No accounts, telemetry, ads or cloud services — "
            "your files never leave this computer, and originals are never modified.</p>"
            f"<p>FFmpeg: {ff if ff else 'not found (video & audio disabled)'}</p>"
            "<p>Free and open source under the MIT License. Uses Qt for Python (LGPLv3), Pillow, pikepdf/qpdf "
            "and FFmpeg — see THIRD_PARTY_NOTICES.md.</p>"
            "<p><a href='https://github.com/12coolmuy/SubmitFit'>github.com/12coolmuy/SubmitFit</a></p>",
        )

    # ----------------------------------------------------------- drag/drop
    def dragEnterEvent(self, ev):  # noqa: N802
        if ev.mimeData().hasUrls() and not (self.worker and self.worker.isRunning()):
            ev.acceptProposedAction()
            self.drop.set_hover(True)
            self.stack.setCurrentIndex(0) if not self.files else None

    def dragLeaveEvent(self, ev):  # noqa: N802
        self.drop.set_hover(False)

    def dropEvent(self, ev):  # noqa: N802
        self.drop.set_hover(False)
        paths = [u.toLocalFile() for u in ev.mimeData().urls() if u.isLocalFile()]
        if paths:
            self.add_paths(paths)
            ev.acceptProposedAction()


def _int(v) -> int | None:
    try:
        n = int(float(v))
        return n if n > 0 else None
    except (TypeError, ValueError):
        return None


def _size(p: Path) -> int:
    try:
        return p.stat().st_size
    except OSError:
        return 0


def _short_path(p: Path | None, limit: int = 46) -> str:
    if p is None:
        return ""
    s = str(p)
    home = str(Path.home())
    if s.startswith(home):
        s = "~" + s[len(home):]
    if len(s) > limit:
        s = "…" + s[-(limit - 1):]
    return s


def _reveal(path: Path) -> None:
    import subprocess
    if sys.platform == "win32":
        subprocess.Popen(["explorer", "/select,", str(path)])
    elif sys.platform == "darwin":
        subprocess.Popen(["open", "-R", str(path)])
    else:
        QDesktopServices.openUrl(QUrl.fromLocalFile(str(path.parent)))
