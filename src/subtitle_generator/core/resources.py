"""Asset path resolution supporting both source checkouts and PyInstaller bundles."""

from __future__ import annotations

import sys
from pathlib import Path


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
    order = ("app_icon.ico", "app_icon.png") if sys.platform == "win32" else ("app_icon.png", "app_icon.ico")
    for name in order:
        p = get_asset_path(name)
        if p.exists():
            return p
    return None
