from __future__ import annotations

import argparse
import json
import os
import sys
from pathlib import Path

from . import APP_NAME, __version__


def asset_path(name: str) -> Path:
    base = Path(getattr(sys, "_MEIPASS", Path(__file__).resolve().parent.parent))
    for candidate in (base / "submitfit" / "assets" / name, Path(__file__).resolve().parent / "assets" / name):
        if candidate.exists():
            return candidate
    return Path(__file__).resolve().parent / "assets" / name


def app_icon():
    from PySide6.QtGui import QIcon

    ic = QIcon()
    svg = asset_path("icon.svg")
    for size in (16, 24, 32, 48, 64, 128, 256):
        ic.addFile(str(svg), _qsize(size))
    return ic


def _qsize(n: int):
    from PySide6.QtCore import QSize
    return QSize(n, n)


def self_test(out_file: str | None) -> int:
    """Headless end-to-end check used to verify release builds (no window is shown)."""
    import tempfile

    from PIL import Image, ImageDraw

    from .core import engine, ffmpeg
    from .core.models import ExportMode, InputFile, Settings, Status

    result: dict = {"version": __version__, "ok": False, "checks": {}}
    try:
        with tempfile.TemporaryDirectory(prefix="submitfit-selftest-") as tmp:
            tmp_p = Path(tmp)
            files = []
            for i in range(3):
                im = Image.effect_noise((1600, 1200), 60 + i * 10).convert("RGB")
                ImageDraw.Draw(im).ellipse((200, 200, 1200, 1000), fill=(40 * i, 120, 200))
                p = tmp_p / f"photo{i}.png"
                im.save(p)
                files.append(p)
            pdf = tmp_p / "doc.pdf"
            Image.open(files[0]).convert("RGB").save(pdf, "PDF", quality=95)
            files.append(pdf)
            before = {str(p): p.read_bytes() for p in files}
            limit = 600_000
            rep = engine.run([InputFile(p) for p in files],
                             Settings(total_limit=limit, export_mode=ExportMode.ZIP, output_dir=tmp_p / "out"))
            result["checks"]["all_fit"] = all(r.status in (Status.FITS, Status.KEPT) for r in rep.results)
            result["checks"]["archive_under_limit"] = bool(rep.archive_size and rep.archive_size <= limit)
            result["checks"]["originals_untouched"] = all(Path(k).read_bytes() == v for k, v in before.items())
            result["checks"]["ffmpeg_found"] = ffmpeg.available()
            result["sizes"] = {"before": rep.total_before, "archive": rep.archive_size, "limit": limit}
            if ffmpeg.available():
                import subprocess
                clip = tmp_p / "clip.mp4"
                subprocess.run([str(ffmpeg.ffmpeg_path()), "-loglevel", "error", "-f", "lavfi", "-i",
                                "testsrc2=size=640x360:rate=25:duration=3", "-f", "lavfi", "-i",
                                "sine=duration=3", "-shortest", "-b:v", "4M", str(clip)],
                               check=True, creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0))
                vrep = engine.run([InputFile(clip)], Settings(per_file_limit=250_000, output_dir=tmp_p / "vout"))
                result["checks"]["video_fit"] = vrep.results[0].status == Status.FITS
        mandatory = ["all_fit", "archive_under_limit", "originals_untouched"]
        result["ok"] = all(result["checks"][k] for k in mandatory) and result["checks"].get("video_fit", True)
    except Exception as exc:  # pragma: no cover
        result["error"] = f"{exc.__class__.__name__}: {exc}"
    text = json.dumps(result, indent=2)
    if out_file:
        Path(out_file).write_text(text, encoding="utf-8")
    elif sys.stdout:
        print(text)
    return 0 if result["ok"] else 1


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(prog="submitfit", description=f"{APP_NAME} {__version__}")
    parser.add_argument("paths", nargs="*", help="files or folders to add on start")
    parser.add_argument("--self-test", nargs="?", const="", metavar="REPORT.json",
                        help="run a headless end-to-end check and exit")
    parser.add_argument("--version", action="version", version=f"{APP_NAME} {__version__}")
    args = parser.parse_args(argv)

    if args.self_test is not None:
        return self_test(args.self_test or None)

    if sys.platform == "win32":
        try:  # own taskbar group + icon instead of python.exe's
            import ctypes
            ctypes.windll.shell32.SetCurrentProcessExplicitAppUserModelID(f"SubmitFit.App.{__version__}")
        except Exception:
            pass

    from PySide6.QtWidgets import QApplication

    from .ui.main_window import MainWindow
    from .ui.theme import ui_font

    app = QApplication(sys.argv[:1])
    app.setApplicationName(APP_NAME)
    app.setApplicationVersion(__version__)
    app.setOrganizationName(APP_NAME)
    app.setStyle("Fusion")
    app.setFont(ui_font(10))
    app.setWindowIcon(app_icon())
    win = MainWindow([p for p in args.paths if os.path.exists(p)])
    win.show()
    return app.exec()


if __name__ == "__main__":
    raise SystemExit(main())
