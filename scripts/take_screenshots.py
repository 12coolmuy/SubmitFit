"""Capture real screenshots of the running app for the README and website.

Usage: python scripts/take_screenshots.py [output_dir]
"""

from __future__ import annotations

import os
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ROOT / "scripts"))

from PySide6.QtCore import QEventLoop, QTimer  # noqa: E402
from PySide6.QtWidgets import QApplication  # noqa: E402

import sample_files  # noqa: E402
from submitfit.app import app_icon  # noqa: E402
from submitfit.core.models import Priority  # noqa: E402
from submitfit.ui.main_window import MainWindow  # noqa: E402
from submitfit.ui.theme import DARK, LIGHT, ui_font  # noqa: E402


def pump(ms: int = 250) -> None:
    loop = QEventLoop()
    QTimer.singleShot(ms, loop.quit)
    loop.exec()


def main() -> None:
    out_dir = Path(sys.argv[1] if len(sys.argv) > 1 else ROOT / "docs" / "img")
    out_dir.mkdir(parents=True, exist_ok=True)
    tmp = Path(tempfile.mkdtemp(prefix="submitfit-shots-"))
    os.environ["SUBMITFIT_SETTINGS_FILE"] = str(tmp / "settings.ini")
    demo = tmp / "Coursework"
    sample_files.make(demo)

    app = QApplication(sys.argv[:1])
    app.setStyle("Fusion")
    app.setFont(ui_font(10))
    app.setWindowIcon(app_icon())
    w = MainWindow()
    w.resize(1280, 800)
    w.output_dir = tmp / "out"
    w.show()
    w.apply_theme(LIGHT)
    pump(500)
    w.grab().save(str(out_dir / "empty-light.png"))

    w.add_paths([str(demo)])
    w.preset.setCurrentIndex(w.preset.findData("university"))
    w._set_limit_widgets(w.per_sw, w.per_spin, w.per_unit, None)
    w._set_limit_widgets(w.tot_sw, w.tot_spin, w.tot_unit, 15_000_000)
    w.preset.blockSignals(True)
    w.preset.setCurrentIndex(w.preset.findData("custom"))
    w.preset.blockSignals(False)
    w._update_preset_desc()
    # Mark the scan as critical so it keeps more quality.
    for r, f in enumerate(w.files):
        if f.path.suffix == ".pdf":
            w.table.cellWidget(r, 4).findChild(type(w.preset)).setCurrentIndex(int(Priority.CRITICAL))
    w.mode.set_value("zip")
    w._settings_changed()
    w.refresh_plan()
    pump(400)
    w.apply_theme(DARK)
    pump(300)
    w.grab().save(str(out_dir / "plan-dark.png"))
    w.apply_theme(LIGHT)
    pump(300)
    w.grab().save(str(out_dir / "plan-light.png"))

    loop = QEventLoop()
    w.start_or_cancel()
    shot_taken = {"done": False}

    def mid_progress(i, frac):
        if not shot_taken["done"] and w.files[i].path.suffix == ".mp4" and frac > 0.3:
            shot_taken["done"] = True
            QTimer.singleShot(0, lambda: w.grab().save(str(out_dir / "progress-light.png")))

    w.worker.file_progress.connect(mid_progress)
    w.worker.done.connect(lambda _r: QTimer.singleShot(300, loop.quit))
    loop.exec()
    pump(400)
    w.grab().save(str(out_dir / "result-light.png"))
    w.apply_theme(DARK)
    pump(300)
    w.grab().save(str(out_dir / "result-dark.png"))
    rep = w.report
    print("report:", rep.total_before, "->", rep.final_total, "limit", rep.total_limit,
          [(r.source.name, r.status.value, r.after) for r in rep.results])
    w.apply_theme(LIGHT)
    w.close()


if __name__ == "__main__":
    main()
