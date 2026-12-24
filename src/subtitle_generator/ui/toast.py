"""Antigravity-style bottom-right desktop toast notification popup.

Displays reliably above the Windows taskbar even when the main window is minimized,
in the background, or when Windows Action Center suppresses legacy tray balloons.
"""

from __future__ import annotations

from PySide6.QtCore import Qt, QTimer, Signal
from PySide6.QtGui import QIcon
from PySide6.QtWidgets import (
    QApplication,
    QFrame,
    QHBoxLayout,
    QLabel,
    QPushButton,
    QVBoxLayout,
    QWidget,
)


class DesktopToastPopup(QFrame):
    """Frameless, always-on-top, non-focus-stealing side toast popup."""

    open_app_requested = Signal()
    edit_subtitle_requested = Signal(str)

    def __init__(
        self,
        *,
        app_icon: QIcon | None = None,
        theme: str = "dark",
        auto_close_ms: int = 10_000,
        parent: QWidget | None = None,
    ) -> None:
        super().__init__(parent)
        self._subtitle_path: str | None = None
        self._auto_close_ms = auto_close_ms

        self.setWindowFlags(
            Qt.WindowType.Tool
            | Qt.WindowType.FramelessWindowHint
            | Qt.WindowType.WindowStaysOnTopHint
            | Qt.WindowType.WindowDoesNotAcceptFocus
        )
        self.setAttribute(Qt.WidgetAttribute.WA_ShowWithoutActivating, True)
        self.setFixedWidth(360)
        self.setObjectName("desktopToastPopup")

        root = QVBoxLayout(self)
        root.setContentsMargins(16, 12, 14, 14)
        root.setSpacing(8)

        # Header row: Scroll Icon + App Name + Close '×'
        hdr = QHBoxLayout()
        hdr.setSpacing(8)

        self.icon_lbl = QLabel()
        self.icon_lbl.setFixedSize(20, 20)
        if app_icon is not None and not app_icon.isNull():
            self.icon_lbl.setPixmap(app_icon.pixmap(20, 20))
        hdr.addWidget(self.icon_lbl)

        self.app_lbl = QLabel("Subtitle Generator")
        self.app_lbl.setObjectName("toastAppName")
        hdr.addWidget(self.app_lbl, 1)

        self.close_btn = QPushButton("×")
        self.close_btn.setObjectName("toastCloseBtn")
        self.close_btn.setFixedSize(24, 24)
        self.close_btn.setCursor(Qt.CursorShape.PointingHandCursor)
        self.close_btn.clicked.connect(self.hide)
        hdr.addWidget(self.close_btn)
        root.addLayout(hdr)

        # Headline & Body
        self.title_lbl = QLabel("Subtitles Finished")
        self.title_lbl.setObjectName("toastTitle")
        self.title_lbl.setWordWrap(True)
        root.addWidget(self.title_lbl)

        self.body_lbl = QLabel("")
        self.body_lbl.setObjectName("toastBody")
        self.body_lbl.setWordWrap(True)
        root.addWidget(self.body_lbl)

        # Action row
        actions = QHBoxLayout()
        actions.setSpacing(8)

        self.open_btn = QPushButton("Open App")
        self.open_btn.setObjectName("toastSecondaryBtn")
        self.open_btn.setCursor(Qt.CursorShape.PointingHandCursor)
        self.open_btn.clicked.connect(self._on_open_clicked)

        self.edit_btn = QPushButton("Edit Subtitles")
        self.edit_btn.setObjectName("toastPrimaryBtn")
        self.edit_btn.setCursor(Qt.CursorShape.PointingHandCursor)
        self.edit_btn.setVisible(False)
        self.edit_btn.clicked.connect(self._on_edit_clicked)

        actions.addStretch(1)
        actions.addWidget(self.open_btn)
        actions.addWidget(self.edit_btn)
        root.addLayout(actions)

        self._dismiss_timer = QTimer(self)
        self._dismiss_timer.setSingleShot(True)
        self._dismiss_timer.timeout.connect(self.hide)

        self.apply_theme(theme)

    def apply_theme(self, theme: str) -> None:
        if theme == "light":
            bg, border, fg, muted, sec_bg, sec_hover = (
                "#FFFFFF",
                "#BDBDBD",
                "#111111",
                "#4B5563",
                "#F3F4F6",
                "#E5E7EB",
            )
        else:
            bg, border, fg, muted, sec_bg, sec_hover = (
                "#1C1917",
                "#3F3A36",
                "#F5F5F4",
                "#D6D3D1",
                "#292524",
                "#3A3532",
            )

        self.setStyleSheet(
            f"""
            #desktopToastPopup {{
                background-color: {bg};
                border: 1px solid {border};
                border-radius: 10px;
            }}
            QLabel {{
                background-color: transparent;
                color: {fg};
                font-family: "Segoe UI", Arial, sans-serif;
            }}
            #toastAppName {{
                font-size: 12px;
                font-weight: 600;
                color: {muted};
            }}
            #toastTitle {{
                font-size: 14px;
                font-weight: 700;
                color: {fg};
            }}
            #toastBody {{
                font-size: 12px;
                color: {muted};
            }}
            #toastCloseBtn {{
                background-color: transparent;
                color: {muted};
                border: none;
                border-radius: 4px;
                font-size: 16px;
                font-weight: 600;
                padding: 0px;
            }}
            #toastCloseBtn:hover {{
                background-color: {sec_hover};
                color: {fg};
            }}
            #toastSecondaryBtn {{
                background-color: {sec_bg};
                color: {fg};
                border: 1px solid {border};
                border-radius: 6px;
                padding: 5px 12px;
                font-size: 12px;
                font-weight: 600;
            }}
            #toastSecondaryBtn:hover {{
                background-color: {sec_hover};
            }}
            #toastPrimaryBtn {{
                background-color: #2563EB;
                color: #FFFFFF;
                border: 1px solid #1D4ED8;
                border-radius: 6px;
                padding: 5px 12px;
                font-size: 12px;
                font-weight: 600;
            }}
            #toastPrimaryBtn:hover {{
                background-color: #1D4ED8;
            }}
            """
        )

    def show_notification(
        self,
        title: str,
        body: str,
        *,
        subtitle_path: str | None = None,
        theme: str | None = None,
    ) -> None:
        if theme is not None:
            self.apply_theme(theme)
        self.title_lbl.setText(title)
        self.body_lbl.setText(body)
        self._subtitle_path = subtitle_path
        self.edit_btn.setVisible(bool(subtitle_path))

        self.adjustSize()
        self._position_bottom_right()
        self.show()
        self.raise_()
        if self._auto_close_ms > 0:
            self._dismiss_timer.start(self._auto_close_ms)

    def _position_bottom_right(self) -> None:
        screen = QApplication.primaryScreen()
        if screen is None:
            return
        avail = screen.availableGeometry()
        margin = 16
        x = avail.right() - self.width() - margin
        y = avail.bottom() - self.height() - margin
        self.move(max(avail.left(), x), max(avail.top(), y))

    def enterEvent(self, event) -> None:  # noqa: N802
        self._dismiss_timer.stop()
        super().enterEvent(event)

    def leaveEvent(self, event) -> None:  # noqa: N802
        if self._auto_close_ms > 0 and self.isVisible():
            self._dismiss_timer.start(self._auto_close_ms)
        super().leaveEvent(event)

    def mousePressEvent(self, event) -> None:  # noqa: N802
        self._on_open_clicked()
        super().mousePressEvent(event)

    def _on_open_clicked(self) -> None:
        self._dismiss_timer.stop()
        self.hide()
        self.open_app_requested.emit()

    def _on_edit_clicked(self) -> None:
        path = self._subtitle_path
        self._dismiss_timer.stop()
        self.hide()
        if path:
            self.edit_subtitle_requested.emit(path)
        else:
            self.open_app_requested.emit()
