# PyInstaller spec — builds a single-file, windowed SubmitFit.exe
# Usage: pyinstaller --noconfirm SubmitFit.spec
import sys
from pathlib import Path

ROOT = Path(SPECPATH)
sys.path.insert(0, str(ROOT))
from submitfit import __version__  # noqa: E402

# Write Windows version resource
ver = tuple(int(x) for x in __version__.split(".")) + (0,)
(ROOT / "build").mkdir(exist_ok=True)
version_file = ROOT / "build" / "version_info.txt"
version_file.write_text(f"""
VSVersionInfo(
  ffi=FixedFileInfo(filevers={ver}, prodvers={ver}, mask=0x3f, flags=0x0, OS=0x40004, fileType=0x1, subtype=0x0, date=(0, 0)),
  kids=[
    StringFileInfo([StringTable('040904B0', [
      StringStruct('CompanyName', 'SubmitFit contributors'),
      StringStruct('FileDescription', 'SubmitFit - fit files under upload size limits'),
      StringStruct('FileVersion', '{__version__}'),
      StringStruct('InternalName', 'SubmitFit'),
      StringStruct('LegalCopyright', 'MIT License'),
      StringStruct('OriginalFilename', 'SubmitFit.exe'),
      StringStruct('ProductName', 'SubmitFit'),
      StringStruct('ProductVersion', '{__version__}')])]),
    VarFileInfo([VarStruct('Translation', [1033, 1200])])
  ]
)
""", encoding="utf-8")

EXCLUDES = [
    "tkinter", "unittest", "pydoc_data", "test",
    "PySide6.QtNetwork", "PySide6.QtQml", "PySide6.QtQuick", "PySide6.QtQuickWidgets", "PySide6.QtWebEngineCore",
    "PySide6.QtWebEngineWidgets", "PySide6.Qt3DCore", "PySide6.QtMultimedia", "PySide6.QtCharts",
    "PySide6.QtDataVisualization", "PySide6.QtPdf", "PySide6.QtSql", "PySide6.QtTest", "PySide6.QtOpenGL",
    "PySide6.QtOpenGLWidgets", "PySide6.QtDBus", "PySide6.QtDesigner", "PySide6.QtHelp", "PySide6.QtUiTools",
    "PySide6.QtXml", "PySide6.QtConcurrent", "PySide6.QtPrintSupport",
]

a = Analysis(
    [str(ROOT / "submitfit" / "__main__.py")],
    pathex=[str(ROOT)],
    datas=[(str(ROOT / "submitfit" / "assets"), "submitfit/assets")],
    hiddenimports=["PySide6.QtSvg"],
    excludes=EXCLUDES,
    noarchive=False,
)

# Drop large Qt pieces the app never uses (translations, unused plugins).
def _keep(entry):
    name = entry[0].replace("\\", "/").lower()
    if "/translations/" in name:
        return False
    for bad in ("qt6network", "qt6qml", "qt6quick", "qt6pdf", "qt6opengl", "opengl32sw", "qt6virtualkeyboard"):
        if bad in name:
            return False
    return True

a.binaries = [b for b in a.binaries if _keep(b)]
a.datas = [d for d in a.datas if _keep(d)]

pyz = PYZ(a.pure)
exe = EXE(
    pyz, a.scripts, a.binaries, a.datas, [],
    name="SubmitFit",
    icon=str(ROOT / "assets" / "icon.ico"),
    version=str(version_file),
    console=False,
    upx=False,
    runtime_tmpdir=None,
)
