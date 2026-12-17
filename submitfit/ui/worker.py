"""Runs a compression job on a background thread and relays progress as Qt signals."""

from __future__ import annotations

import time

from PySide6.QtCore import QThread, Signal

from ..core import engine
from ..core.common import CancelToken
from ..core.models import FileResult, InputFile, Settings


class _Relay(engine.Callbacks):
    def __init__(self, worker: "CompressWorker"):
        self.w = worker
        self._last: dict[int, float] = {}

    def file_started(self, index: int, target: int) -> None:
        self.w.file_started.emit(index, target)

    def file_progress(self, index: int, fraction: float) -> None:
        now = time.monotonic()
        if fraction < 1.0 and now - self._last.get(index, 0) < 0.05:
            return  # throttle: at most ~20 updates/s per file
        self._last[index] = now
        self.w.file_progress.emit(index, fraction)

    def file_finished(self, result: FileResult) -> None:
        self.w.file_finished.emit(result)

    def stage(self, text: str) -> None:
        self.w.stage.emit(text)


class CompressWorker(QThread):
    file_started = Signal(int, int)
    file_progress = Signal(int, float)
    file_finished = Signal(object)
    stage = Signal(str)
    done = Signal(object)     # Report
    crashed = Signal(str)

    def __init__(self, files: list[InputFile], settings: Settings, parent=None):
        super().__init__(parent)
        self.files = files
        self.settings = settings
        self.token = CancelToken()

    def cancel(self) -> None:
        self.token.cancel()

    def run(self) -> None:  # noqa: D401 (Qt override)
        try:
            report = engine.run(self.files, self.settings, self.token, _Relay(self))
            self.done.emit(report)
        except Exception as exc:  # pragma: no cover - last-resort guard
            self.crashed.emit(f"{exc.__class__.__name__}: {exc}")
