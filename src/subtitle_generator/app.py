"""Application bootstrap and entry point for Subtitle Generator."""

from __future__ import annotations

import ctypes
import sys

from PySide6.QtWidgets import QApplication

from subtitle_generator.core.resources import build_app_qicon
from subtitle_generator.ui.main_window import MainWindow


def _configure_windows_taskbar_id() -> None:
    """Ensure Windows taskbar & toast notifications use Subtitle Generator's custom icon."""
    if sys.platform != "win32":
        return
    try:
        ctypes.windll.shell32.SetCurrentProcessExplicitAppUserModelID(
            "SubtitleGenerator.DesktopApp"
        )
    except Exception:
        pass


def main() -> int:
    _configure_windows_taskbar_id()
    app = QApplication(sys.argv)
    app.setApplicationName("Subtitle Generator")
    app.setStyle("Fusion")

    app_icon = build_app_qicon()
    if not app_icon.isNull():
        app.setWindowIcon(app_icon)

    window = MainWindow()
    window.show()
    return app.exec()


if __name__ == "__main__":
    raise SystemExit(main())
