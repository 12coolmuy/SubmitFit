from __future__ import annotations

import threading
from typing import Callable, Optional

ProgressFn = Optional[Callable[[float], None]]


class Cancelled(Exception):
    """Raised inside a compressor when the user cancels the job."""


class CompressionError(Exception):
    """A user-presentable failure (bad file, missing FFmpeg, encrypted PDF, ...)."""


class CancelToken:
    def __init__(self) -> None:
        self._event = threading.Event()

    def cancel(self) -> None:
        self._event.set()

    @property
    def cancelled(self) -> bool:
        return self._event.is_set()

    def check(self) -> None:
        if self._event.is_set():
            raise Cancelled()


def report(progress: ProgressFn, value: float) -> None:
    if progress is not None:
        progress(max(0.0, min(1.0, value)))
