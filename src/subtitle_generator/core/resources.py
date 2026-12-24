"""Asset path resolution, multi-size Qt icon loading, and Win32 taskbar icon binding."""

from __future__ import annotations

import ctypes
import sys
from pathlib import Path

ICON_SIZES: tuple[int, ...] = (16, 24, 32, 48, 64, 128, 256)


def get_assets_dir() -> Path:
    """Return the ./assets directory for both dev runs and frozen PyInstaller builds."""
    meipass = getattr(sys, "_MEIPASS", None)
    if meipass:
        candidate = Path(meipass) / "assets"
        if candidate.exists():
            return candidate
    # Source checkout: <repo>/src/subtitle_generator/core/resources.py -> <repo>/assets
    return Path(__file__).resolve().parents[3] / "assets"


def get_asset_path(filename: str) -> Path:
    """Return full path to a bundled asset inside ./assets/."""
    return get_assets_dir() / filename


def get_app_icon_path() -> Path | None:
    """Return the preferred app icon path (.ico on Windows, .png fallback)."""
    order = (
        ("app_icon.ico", "app_icon.png")
        if sys.platform == "win32"
        else ("app_icon.png", "app_icon.ico")
    )
    for name in order:
        p = get_asset_path(name)
        if p.exists():
            return p
    return None


def build_app_qicon():
    """Build a crisp multi-resolution QIcon (16..256px) from app_icon.png (fallback .ico)."""
    from PySide6.QtCore import Qt
    from PySide6.QtGui import QIcon, QPixmap

    png_path = get_asset_path("app_icon.png")
    if png_path.exists():
        base = QPixmap(str(png_path))
        if not base.isNull():
            icon = QIcon()
            for size in ICON_SIZES:
                scaled = base.scaled(
                    size,
                    size,
                    Qt.AspectRatioMode.KeepAspectRatio,
                    Qt.TransformationMode.SmoothTransformation,
                )
                icon.addPixmap(scaled)
            return icon

    ico_path = get_asset_path("app_icon.ico")
    if ico_path.exists():
        return QIcon(str(ico_path))
    return QIcon()


def apply_win32_window_icon(hwnd: int) -> tuple[int, int] | None:
    """Explicitly bind ICON_BIG (48px) and ICON_SMALL (16px) to a Windows HWND.

    Ensures Windows 10/11 taskbar and Alt+Tab render our custom scroll icon even when
    running unpackaged via python.exe with a custom AppUserModelID.
    """
    if sys.platform != "win32" or not hwnd:
        return None
    ico_path = get_asset_path("app_icon.ico")
    if not ico_path.exists():
        return None

    try:
        user32 = ctypes.windll.user32
        user32.LoadImageW.argtypes = [
            ctypes.c_void_p,
            ctypes.c_wchar_p,
            ctypes.c_uint,
            ctypes.c_int,
            ctypes.c_int,
            ctypes.c_uint,
        ]
        user32.LoadImageW.restype = ctypes.c_void_p

        user32.SendMessageW.argtypes = [
            ctypes.c_void_p,
            ctypes.c_uint,
            ctypes.c_size_t,
            ctypes.c_void_p,
        ]
        user32.SendMessageW.restype = ctypes.c_ssize_t

        set_class_long = getattr(user32, "SetClassLongPtrW", user32.SetClassLongW)
        set_class_long.argtypes = [ctypes.c_void_p, ctypes.c_int, ctypes.c_void_p]
        set_class_long.restype = ctypes.c_void_p

        IMAGE_ICON = 1
        LR_LOADFROMFILE = 0x0010
        WM_SETICON = 0x0080
        ICON_SMALL = 0
        ICON_BIG = 1
        GCLP_HICON = -14
        GCLP_HICONSM = -34

        hicon_big = user32.LoadImageW(None, str(ico_path), IMAGE_ICON, 48, 48, LR_LOADFROMFILE)
        hicon_small = user32.LoadImageW(None, str(ico_path), IMAGE_ICON, 16, 16, LR_LOADFROMFILE)

        hwnd_ptr = ctypes.c_void_p(int(hwnd))
        if hicon_big:
            user32.SendMessageW(hwnd_ptr, WM_SETICON, ICON_BIG, ctypes.c_void_p(hicon_big))
            set_class_long(hwnd_ptr, GCLP_HICON, ctypes.c_void_p(hicon_big))
        if hicon_small:
            user32.SendMessageW(hwnd_ptr, WM_SETICON, ICON_SMALL, ctypes.c_void_p(hicon_small))
            set_class_long(hwnd_ptr, GCLP_HICONSM, ctypes.c_void_p(hicon_small))

        return (int(hicon_big or 0), int(hicon_small or 0))
    except Exception:
        return None


def destroy_win32_icons(handles: tuple[int, int] | None) -> None:
    """Release Win32 HICON handles cleanly on window close."""
    if sys.platform != "win32" or not handles:
        return
    try:
        user32 = ctypes.windll.user32
        user32.DestroyIcon.argtypes = [ctypes.c_void_p]
        for h in handles:
            if h:
                user32.DestroyIcon(ctypes.c_void_p(h))
    except Exception:
        pass


def get_asset_qss_url(filename: str) -> str:
    """Return a forward-slash file path for Qt QSS url(...) in dev and frozen builds."""
    candidates: list[Path] = []
    if getattr(sys, "frozen", False):
        meipass = getattr(sys, "_MEIPASS", None)
        if meipass:
            candidates.append(Path(meipass) / "subtitle_generator" / "assets" / filename)
        candidates.append(Path(sys.executable).resolve().parent / "assets" / filename)
    candidates.append(Path(__file__).resolve().parent.parent / "assets" / filename)
    for path in candidates:
        if path.exists():
            return path.resolve().as_posix()
    return (Path(__file__).resolve().parent.parent / "assets" / filename).resolve().as_posix()
