"""Headless UI smoke tests (Qt offscreen platform)."""
import os

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

import pytest

pytest.importorskip("PySide6")

from PySide6.QtCore import QEventLoop, QSettings, QTimer
from PySide6.QtWidgets import QApplication

from submitfit.core.models import Status
from submitfit.ui.main_window import COL_STATUS, COL_TARGET, MainWindow

from .conftest import make_photo


@pytest.fixture(scope="module")
def app():
    a = QApplication.instance() or QApplication([])
    yield a


@pytest.fixture
def window(app, tmp_path, monkeypatch):
    monkeypatch.setenv("SUBMITFIT_SETTINGS_FILE", str(tmp_path / "settings.ini"))
    w = MainWindow()
    yield w
    w.close()


def test_empty_state(window):
    assert window.stack.currentIndex() == 0
    assert "Add files" in window.go_btn.text()


def test_add_plan_run(window, tmp_path):
    src = tmp_path / "in"
    src.mkdir()
    files = [make_photo(src / f"p{i}.jpg", seed=i) for i in range(2)]
    window.add_paths([str(src)])
    assert window.stack.currentIndex() == 1
    assert window.table.rowCount() == 2
    window._set_limit_widgets(window.per_sw, window.per_spin, window.per_unit, None)
    window._set_limit_widgets(window.tot_sw, window.tot_spin, window.tot_unit, 500_000)
    window.output_dir = tmp_path / "out"
    window.refresh_plan()
    assert window.plan is not None
    assert all(e.target < e.size for e in window.plan.entries)
    assert window.table.cellWidget(0, COL_TARGET).text()

    loop = QEventLoop()
    window.start_or_cancel()
    window.worker.done.connect(lambda _r: QTimer.singleShot(0, loop.quit))
    QTimer.singleShot(60_000, loop.quit)
    loop.exec()
    rep = window.report
    assert rep is not None and not rep.cancelled
    assert all(r.status == Status.FITS for r in rep.results)
    assert rep.final_total <= 500_000
    assert window.banner.isVisible() or not window.isVisible()
    assert "Fits" in window.table.cellWidget(0, COL_STATUS).chip.text()


def test_theme_toggle_and_preset(window):
    before = window.theme.name
    window.toggle_theme()
    assert window.theme.name != before
    idx = window.preset.findData("government")
    window.preset.setCurrentIndex(idx)
    s = window.current_settings()
    assert s.per_file_limit == 2_000_000 and s.total_limit == 10_000_000
    window.per_spin.setValue(3)
    assert window.preset.currentData() == "custom"
