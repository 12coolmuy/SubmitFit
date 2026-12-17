# Third-party notices

SubmitFit's own source code is released under the [MIT License](LICENSE). It is built on the
open-source components below, which keep their own licenses. The versions listed are the ones
used for the 1.0.0 release build (`requirements.txt`). `python scripts/check_licenses.py`
re-checks the whole runtime dependency tree against this allow-list, and CI runs it on every push.

| Component | Version | License | Used for | Project |
|---|---|---|---|---|
| Qt for Python (PySide6-Essentials, shiboken6) | 6.12.1 | LGPL-3.0-only (also GPL-2.0/3.0) | User interface | https://www.qt.io/qt-for-python |
| Qt 6 libraries (shipped inside PySide6) | 6.12 | LGPL-3.0-only | User interface | https://www.qt.io |
| Pillow | 13.0.0 | MIT-CMU (HPND) | Image compression & conversion | https://python-pillow.org |
| pikepdf | 10.18.4 | MPL-2.0 | PDF optimisation | https://github.com/pikepdf/pikepdf |
| qpdf (shipped inside pikepdf wheels) | bundled | Apache-2.0 | PDF engine | https://qpdf.sourceforge.io |
| lxml (pikepdf dependency) | 6.2.1 | BSD-3-Clause | XML (PDF metadata) | https://lxml.de |
| packaging (pikepdf dependency) | 26.4 | Apache-2.0 OR BSD-2-Clause | Version handling | https://github.com/pypa/packaging |
| FFmpeg (separate programs, only in the `-with-ffmpeg` download) | 9.1 (BtbN win64 GPL build) | GPL-3.0-or-later | Video & audio compression | https://ffmpeg.org |
| CPython runtime (bundled by PyInstaller) | 3.12 | PSF-2.0 | Runtime | https://www.python.org |
| PyInstaller bootloader (bundled in the .exe) | 6.22.3 | GPL-2.0-or-later with bootloader exception | Packaging | https://pyinstaller.org |

Libraries that Pillow, pikepdf and Qt ship inside their wheels (libjpeg-turbo, zlib, libpng,
libwebp, libtiff, FreeType, HarfBuzz, OpenJPEG and others) come under their own permissive
licenses. Those are documented in each wheel's license files.

## Notes on specific licenses

**Qt / PySide6 (LGPL-3.0).** SubmitFit uses Qt unmodified, through its dynamic libraries. You
can replace them: the complete SubmitFit source is public, so you can run it from source
against any compatible PySide6/Qt build (`pip install PySide6-Essentials==<version>`) or
rebuild the executable with `pyinstaller SubmitFit.spec`. Qt source code:
https://download.qt.io/official_releases/qt/ and PySide6 source:
https://code.qt.io/cgit/pyside/pyside-setup.git/

**FFmpeg (GPL-3.0).** The `SubmitFit-windows-x64-with-ffmpeg.zip` download ships unmodified
`ffmpeg.exe`, `ffprobe.exe` and their FFmpeg DLLs (shared-library build) from [BtbN/FFmpeg-Builds](https://github.com/BtbN/FFmpeg-Builds).
They are separate programs that SubmitFit starts as subprocesses; SubmitFit does not link to
them. The GPL text is in `ffmpeg/LICENSE.txt` inside the zip, and `ffmpeg/SOURCE.txt` explains
where to get the corresponding source. The standalone `SubmitFit-windows-x64.exe` contains no
FFmpeg code: it uses an FFmpeg you install yourself.

**pikepdf (MPL-2.0).** Used unmodified. Source: https://github.com/pikepdf/pikepdf

## Original artwork

The application icon, the line icons used in the interface (drawn as inline SVG in
`submitfit/ui/icons.py`), the banner and the screenshots were all made for this project and
are covered by the MIT License. No third-party icon sets or fonts are bundled. The interface
uses the operating system's own fonts (Segoe UI on Windows).
