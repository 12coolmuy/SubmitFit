"""Locating and running FFmpeg / FFprobe as subprocesses (never linked)."""

from __future__ import annotations

import json
import os
import shutil
import subprocess
import sys
import threading
from collections import deque
from functools import lru_cache
from pathlib import Path

from .common import CancelToken, Cancelled, CompressionError
from .models import ProbeInfo

_NO_WINDOW = getattr(subprocess, "CREATE_NO_WINDOW", 0)


def _candidates(name: str) -> list[Path]:
    exe = name + (".exe" if os.name == "nt" else "")
    dirs: list[Path] = []
    env = os.environ.get("SUBMITFIT_FFMPEG_DIR")
    if env:
        dirs.append(Path(env))
    if getattr(sys, "frozen", False):
        base = Path(sys.executable).parent
        dirs += [base, base / "ffmpeg", base / "ffmpeg" / "bin"]
        meipass = getattr(sys, "_MEIPASS", None)
        if meipass:
            dirs += [Path(meipass), Path(meipass) / "ffmpeg"]
    out = [d / exe for d in dirs]
    found = shutil.which(name)
    if found:
        out.append(Path(found))
    return out


@lru_cache(maxsize=None)
def find_tool(name: str) -> Path | None:
    for c in _candidates(name):
        if c.is_file():
            return c
    return None


def ffmpeg_path() -> Path | None:
    return find_tool("ffmpeg")


def ffprobe_path() -> Path | None:
    return find_tool("ffprobe")


def available() -> bool:
    return ffmpeg_path() is not None and ffprobe_path() is not None


def require() -> tuple[Path, Path]:
    ff, fp = ffmpeg_path(), ffprobe_path()
    if ff is None or fp is None:
        raise CompressionError(
            "FFmpeg was not found. Use the SubmitFit download that bundles FFmpeg, or install "
            "FFmpeg and make sure 'ffmpeg' and 'ffprobe' are on your PATH."
        )
    return ff, fp


@lru_cache(maxsize=None)
def encoders() -> frozenset[str]:
    ff = ffmpeg_path()
    if ff is None:
        return frozenset()
    try:
        out = subprocess.run([str(ff), "-hide_banner", "-encoders"], capture_output=True, text=True,
                             timeout=20, creationflags=_NO_WINDOW, encoding="utf-8", errors="replace").stdout
    except Exception:
        return frozenset()
    names = set()
    for line in out.splitlines():
        parts = line.split()
        if len(parts) >= 2 and len(parts[0]) == 6 and parts[0][0] in "VAS":
            names.add(parts[1])
    return frozenset(names)


_probe_cache: dict[tuple[str, int, int], ProbeInfo] = {}


def probe(path: Path) -> ProbeInfo:
    """ffprobe a file (cached by path, size and modification time)."""
    st = Path(path).stat()
    key = (os.path.normcase(str(Path(path).resolve())), st.st_size, st.st_mtime_ns)
    hit = _probe_cache.get(key)
    if hit is None:
        hit = _probe_uncached(Path(path))
        _probe_cache[key] = hit
    return ProbeInfo(**vars(hit))


def _probe_uncached(path: Path) -> ProbeInfo:
    _, fp = require()
    try:
        res = subprocess.run(
            [str(fp), "-v", "error", "-print_format", "json", "-show_format", "-show_streams", str(path)],
            capture_output=True, text=True, timeout=60, creationflags=_NO_WINDOW, encoding="utf-8", errors="replace",
        )
    except subprocess.TimeoutExpired as exc:
        raise CompressionError("Timed out reading media information.") from exc
    if res.returncode != 0:
        raise CompressionError("FFmpeg could not read this file — it may be damaged or unsupported.")
    data = json.loads(res.stdout or "{}")
    info = ProbeInfo()
    try:
        info.duration = float(data.get("format", {}).get("duration") or 0)
    except ValueError:
        info.duration = 0.0
    for s in data.get("streams", []):
        if s.get("codec_type") == "video" and not (s.get("disposition") or {}).get("attached_pic"):
            if not info.has_video:
                info.has_video = True
                info.width = int(s.get("width") or 0)
                info.height = int(s.get("height") or 0)
                info.fps = _parse_rate(s.get("avg_frame_rate") or s.get("r_frame_rate") or "0/1")
                if not info.duration:
                    try:
                        info.duration = float(s.get("duration") or 0)
                    except ValueError:
                        pass
        elif s.get("codec_type") == "audio":
            info.has_audio = True
            if not info.duration:
                try:
                    info.duration = float(s.get("duration") or 0)
                except ValueError:
                    pass
    return info


def _parse_rate(text: str) -> float:
    try:
        num, _, den = text.partition("/")
        d = float(den or 1)
        return float(num) / d if d else 0.0
    except ValueError:
        return 0.0


def run(args: list[str], *, duration: float, cancel: CancelToken, on_progress=None) -> None:
    """Run ffmpeg with machine-readable progress; raise on failure or cancellation."""
    ff, _ = require()
    cmd = [str(ff), "-hide_banner", "-nostdin", "-y", "-progress", "pipe:1", "-nostats", *args]
    proc = subprocess.Popen(cmd, stdout=subprocess.PIPE, stderr=subprocess.PIPE, stdin=subprocess.DEVNULL,
                            creationflags=_NO_WINDOW, text=True, encoding="utf-8", errors="replace")
    tail: deque[str] = deque(maxlen=25)

    def _drain() -> None:
        assert proc.stderr is not None
        for line in proc.stderr:
            tail.append(line.rstrip())

    t = threading.Thread(target=_drain, daemon=True)
    t.start()

    def _killer() -> None:
        while proc.poll() is None:
            if cancel.cancelled:
                proc.kill()
                return
            cancel_wait.wait(0.1)

    cancel_wait = threading.Event()
    k = threading.Thread(target=_killer, daemon=True)
    k.start()
    try:
        assert proc.stdout is not None
        for line in proc.stdout:
            if line.startswith("out_time_us=") or line.startswith("out_time_ms="):
                try:
                    us = int(line.split("=", 1)[1])
                except ValueError:
                    continue
                if on_progress and duration > 0:
                    on_progress(min(1.0, us / 1_000_000 / duration))
        proc.wait()
    finally:
        cancel_wait.set()
        if proc.poll() is None:
            proc.kill()
            proc.wait()
        t.join(timeout=2)
    if cancel.cancelled:
        raise Cancelled()
    if proc.returncode != 0:
        detail = next((l for l in reversed(tail) if l and not l.startswith("[")), "") or (tail[-1] if tail else "")
        raise CompressionError(f"FFmpeg failed: {detail[:300]}")
