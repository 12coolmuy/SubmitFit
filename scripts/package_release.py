"""Assemble release artifacts from dist/SubmitFit.exe.

    python scripts/package_release.py --ffmpeg-dir path/to/ffmpeg/bin --ffmpeg-license path/to/LICENSE.txt

Produces in dist/release/:
  SubmitFit-windows-x64.exe              standalone app (video/audio need FFmpeg on PATH)
  SubmitFit-windows-x64-with-ffmpeg.zip  app + bundled FFmpeg (recommended download)
  SHA256SUMS.txt
"""

from __future__ import annotations

import argparse
import hashlib
import shutil
import sys
import zipfile
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
from submitfit import __version__  # noqa: E402

FFMPEG_NOTE = """FFmpeg is bundled unmodified, as separate programs that SubmitFit runs.

Build: {build}
License: GNU General Public License v3 (see LICENSE.txt in this folder). FFmpeg is NOT covered by
SubmitFit's MIT license.

Corresponding source code:
  FFmpeg source releases:   https://ffmpeg.org/download.html#releases
  Build scripts & sources:  https://github.com/BtbN/FFmpeg-Builds
If you cannot obtain the source from those locations, open an issue at
https://github.com/12coolmuy/SubmitFit/issues and the maintainers will provide it.
"""

README_TXT = """SubmitFit {version}
==================

Double-click SubmitFit.exe to start. No installation, no account, works offline.

The "ffmpeg" folder must stay next to SubmitFit.exe: it is used for video and audio.
Images, PDFs and documents work without it.

Windows may show a SmartScreen prompt because the app is not code-signed:
choose "More info" -> "Run anyway".

Project page, source code and documentation:
https://github.com/12coolmuy/SubmitFit
"""


def sha256(path: Path) -> str:
    h = hashlib.sha256()
    with open(path, "rb") as f:
        for chunk in iter(lambda: f.read(1 << 20), b""):
            h.update(chunk)
    return h.hexdigest()


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--ffmpeg-dir", required=True, type=Path)
    ap.add_argument("--ffmpeg-license", required=True, type=Path)
    ap.add_argument("--ffmpeg-build", default="BtbN FFmpeg-Builds, win64 GPL")
    args = ap.parse_args()

    exe = ROOT / "dist" / "SubmitFit.exe"
    out = ROOT / "dist" / "release"
    if out.exists():
        shutil.rmtree(out)
    out.mkdir(parents=True)

    plain = out / "SubmitFit-windows-x64.exe"
    shutil.copy2(exe, plain)

    bundle = out / "SubmitFit-windows-x64-with-ffmpeg.zip"
    with zipfile.ZipFile(bundle, "w", zipfile.ZIP_DEFLATED, compresslevel=9) as z:
        z.write(exe, "SubmitFit/SubmitFit.exe")
        for tool in ("ffmpeg.exe", "ffprobe.exe"):
            z.write(args.ffmpeg_dir / tool, f"SubmitFit/ffmpeg/{tool}")
        for dll in sorted(args.ffmpeg_dir.glob("*.dll")):  # shared-library builds
            z.write(dll, f"SubmitFit/ffmpeg/{dll.name}")
        z.write(args.ffmpeg_license, "SubmitFit/ffmpeg/LICENSE.txt")
        z.writestr("SubmitFit/ffmpeg/SOURCE.txt", FFMPEG_NOTE.format(build=args.ffmpeg_build))
        z.write(ROOT / "LICENSE", "SubmitFit/LICENSE.txt")
        z.write(ROOT / "THIRD_PARTY_NOTICES.md", "SubmitFit/THIRD_PARTY_NOTICES.md")
        z.writestr("SubmitFit/README.txt", README_TXT.format(version=__version__))

    sums = "".join(f"{sha256(p)}  {p.name}\n" for p in (plain, bundle))
    (out / "SHA256SUMS.txt").write_text(sums, encoding="utf-8")
    for p in sorted(out.iterdir()):
        print(f"{p.name:45} {p.stat().st_size / 1e6:8.1f} MB")


if __name__ == "__main__":
    main()
