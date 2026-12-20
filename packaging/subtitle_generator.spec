# -*- mode: python ; coding: utf-8 -*-
"""PyInstaller specification for standalone Subtitle Generator desktop builds.

Build from repository root:
    pyinstaller ./packaging/subtitle_generator.spec
"""

from pathlib import Path
from PyInstaller.utils.hooks import collect_all, collect_submodules

ROOT = Path(SPECPATH).parent
SRC_ENTRY = ROOT / "src" / "subtitle_generator" / "__main__.py"
ASSETS_DIR = ROOT / "assets"
ICON_FILE = ASSETS_DIR / "app_icon.ico"

datas = []
if ASSETS_DIR.exists():
    datas.append((str(ASSETS_DIR), "assets"))
binaries = []
hiddenimports = [
    "PySide6.QtMultimedia",
    "PySide6.QtMultimediaWidgets",
]

for pkg in ("faster_whisper", "ctranslate2", "av", "argostranslate", "stanza", "sacremoses"):
    try:
        pkg_datas, pkg_binaries, pkg_hidden = collect_all(pkg)
        datas += pkg_datas
        binaries += pkg_binaries
        hiddenimports += pkg_hidden
    except Exception:
        hiddenimports += collect_submodules(pkg)

a = Analysis(
    [str(SRC_ENTRY)],
    pathex=[str(ROOT / "src")],
    binaries=binaries,
    datas=datas,
    hiddenimports=hiddenimports,
    hookspath=[],
    hooksconfig={},
    runtime_hooks=[],
    excludes=["tkinter", "matplotlib", "notebook"],
    noarchive=False,
)

pyz = PYZ(a.pure)

exe = EXE(
    pyz,
    a.scripts,
    [],
    exclude_binaries=True,
    name="SubtitleGenerator",
    debug=False,
    bootloader_ignore_signals=False,
    strip=False,
    upx=False,
    console=False,
    disable_windowed_traceback=False,
    icon=str(ICON_FILE) if ICON_FILE.exists() else None,
)

coll = COLLECT(
    exe,
    a.binaries,
    a.datas,
    strip=False,
    upx=False,
    upx_exclude=[],
    name="SubtitleGenerator",
)
