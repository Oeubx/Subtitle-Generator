"""Plain white & black Light/Dark QSS themes with semantic accents reserved for necessary buttons."""

from __future__ import annotations

from subtitle_generator.core.resources import get_asset_qss_url

_LIGHT_CHECK_URL = get_asset_qss_url("check_green_dark_bg.svg")
_DARK_CHECK_URL = get_asset_qss_url("check_green_light_bg.svg")

_SHARED_RULES = """
* {
    font-family: "Segoe UI", "Inter", "Helvetica Neue", Arial, sans-serif;
    font-size: 13px;
}

QPushButton {
    border-radius: 6px;
    padding: 7px 14px;
    font-weight: 500;
}

QPushButton[compact="true"] {
    padding: 4px 10px;
    font-size: 12px;
}

/* Semantic accents strictly for necessary action/status buttons */
QPushButton[accent="primary"] {
    background-color: #2563EB;
    color: #FFFFFF;
    border: 1px solid #1D4ED8;
    font-weight: 600;
}
QPushButton[accent="primary"]:hover {
    background-color: #1D4ED8;
}
QPushButton[accent="primary"]:disabled {
    background-color: #93C5FD;
    border-color: #93C5FD;
    color: #FFFFFF;
}

QPushButton[accent="success"] {
    background-color: #15803D;
    color: #FFFFFF;
    border: 1px solid #166534;
    font-weight: 600;
}
QPushButton[accent="success"]:hover {
    background-color: #166534;
}

QPushButton[accent="warning"] {
    background-color: #B45309;
    color: #FFFFFF;
    border: 1px solid #92400E;
    font-weight: 600;
}
QPushButton[accent="warning"]:hover {
    background-color: #92400E;
}

QPushButton[accent="danger"] {
    background-color: #B91C1C;
    color: #FFFFFF;
    border: 1px solid #991B1B;
    font-weight: 600;
}
QPushButton[accent="danger"]:hover {
    background-color: #991B1B;
}

QLineEdit, QTextEdit, QPlainTextEdit, QComboBox, QSpinBox, QDoubleSpinBox {
    border-radius: 6px;
    padding: 6px 8px;
}

QComboBox {
    combobox-popup: 0;
}

QPushButton[infoBadge="true"] {
    min-width: 20px;
    max-width: 20px;
    min-height: 20px;
    max-height: 20px;
    padding: 0px;
    border-radius: 10px;
    font-size: 11px;
    font-weight: 700;
}

QProgressBar {
    border: 1px solid #CCCCCC;
    border-radius: 5px;
    text-align: center;
    height: 18px;
}
QProgressBar::chunk {
    background-color: #2563EB;
    border-radius: 4px;
    margin: 1px;
}

QLabel, QCheckBox, QRadioButton {
    background-color: transparent;
}

QScrollArea, QScrollArea > QWidget > QWidget {
    border: none;
    background-color: transparent;
}

QCheckBox, QRadioButton {
    spacing: 6px;
}

QCheckBox::indicator, QRadioButton::indicator {
    width: 15px;
    height: 15px;
}

QLabel[role="title"] {
    font-size: 20px;
    font-weight: 700;
}
QLabel[role="subtitle"] {
    font-size: 14px;
    font-weight: 600;
}
QLabel[role="mono"] {
    font-family: "Cascadia Mono", "Consolas", "Courier New", monospace;
    font-size: 12px;
}
QLabel[badge="pill"] {
    border-radius: 10px;
    padding: 2px 8px;
    font-size: 11px;
    font-weight: 600;
}
"""

LIGHT_THEME_QSS = (
    """
QMainWindow, QDialog, QWidget {
    background-color: #F5F5F5;
    color: #111111;
}

QToolTip {
    background-color: #111111;
    color: #FFFFFF;
    border: 1px solid #333333;
    border-radius: 6px;
    padding: 6px 10px;
}

#topNavBar {
    background-color: #FFFFFF;
    border-bottom: 1px solid #DCDCDC;
}

QPushButton {
    background-color: #FFFFFF;
    color: #111111;
    border: 1px solid #CCCCCC;
}
QPushButton:hover {
    background-color: #EFEFEF;
    border-color: #999999;
}
QPushButton:checked {
    background-color: #111111;
    color: #FFFFFF;
    border-color: #111111;
    font-weight: 600;
}
QPushButton:disabled {
    background-color: #F0F0F0;
    color: #999999;
    border-color: #E0E0E0;
}

QPushButton[navBtn="true"] {
    background-color: transparent;
    border: 1px solid transparent;
    padding: 6px 14px;
    font-weight: 600;
    letter-spacing: 0.5px;
}
QPushButton[navBtn="true"]:hover {
    background-color: #F0F0F0;
}
QPushButton[navBtn="true"][navActive="true"] {
    background-color: #111111;
    color: #FFFFFF;
    border-color: #111111;
}

QFrame[card="true"] {
    background-color: #FFFFFF;
    border: 1px solid #DCDCDC;
    border-radius: 8px;
}

QFrame[subCard="true"] {
    background-color: #F7F7F7;
    border: 1px solid #E2E2E2;
    border-radius: 6px;
}

QFrame[modeCard="true"] {
    background-color: #FFFFFF;
    border: 2px solid #D4D4D4;
    border-radius: 8px;
}
QFrame[modeCard="true"][modeSelected="true"] {
    border: 2px solid #111111;
    background-color: #FAFAFA;
}

#bondPaperContainer {
    background-color: #EBEBEB;
    border: 1px solid #D4D4D4;
    border-radius: 8px;
}
#bondPaperSheet {
    background-color: #FFFFFF;
    border: 1px solid #D0D0D0;
    border-radius: 4px;
}
QFrame[cueCard="true"] {
    background-color: #FFFFFF;
    border: 1px solid transparent;
    border-left: 3px solid transparent;
    border-radius: 4px;
}
QFrame[cueCard="true"]:hover {
    background-color: #F7F7F7;
}
QFrame[cueCard="true"][selected="true"] {
    background-color: #F2F2F2;
    border-left: 4px solid #111111;
}

QLineEdit, QTextEdit, QPlainTextEdit, QComboBox, QSpinBox, QDoubleSpinBox, QListWidget {
    background-color: #FFFFFF;
    color: #111111;
    border: 1px solid #CCCCCC;
}
QLineEdit:focus, QTextEdit:focus, QPlainTextEdit:focus, QComboBox:focus, QSpinBox:focus {
    border: 1px solid #111111;
}

QComboBox QAbstractItemView {
    background-color: #FFFFFF;
    color: #111111;
    border: 1px solid #111111;
    selection-background-color: #111111;
    selection-color: #FFFFFF;
    padding: 4px;
}

QCheckBox::indicator, QListWidget::indicator {
    background-color: #FFFFFF;
    border: 1px solid #555555;
    border-radius: 4px;
}
QCheckBox::indicator:checked, QListWidget::indicator:checked {
    background-color: #111111;
    border: 1px solid #111111;
    image: url("__LIGHT_CHECK_URL__");
}
QRadioButton::indicator {
    background-color: #FFFFFF;
    border: 1px solid #555555;
    border-radius: 8px;
}
QRadioButton::indicator:checked {
    background-color: #111111;
    border: 3px solid #FFFFFF;
    outline: 1px solid #111111;
}

QLabel[role="muted"] {
    color: #555555;
}
QLabel[badge="pill"] {
    background-color: #EAEAEA;
    color: #111111;
    border: 1px solid #CCCCCC;
}

QTabWidget::pane {
    border: 1px solid #DCDCDC;
    background-color: #FFFFFF;
    border-radius: 6px;
}
QTabBar::tab {
    background-color: #EFEFEF;
    color: #333333;
    border: 1px solid #DCDCDC;
    padding: 6px 14px;
    border-top-left-radius: 6px;
    border-top-right-radius: 6px;
    margin-right: 2px;
}
QTabBar::tab:selected {
    background-color: #111111;
    color: #FFFFFF;
    border-color: #111111;
}
QScrollArea {
    border: none;
    background-color: transparent;
}
"""
    + _SHARED_RULES
)

DARK_THEME_QSS = (
    """
QMainWindow, QDialog, QWidget {
    background-color: #111111;
    color: #F2F2F2;
}

QToolTip {
    background-color: #F2F2F2;
    color: #111111;
    border: 1px solid #CCCCCC;
    border-radius: 6px;
    padding: 6px 10px;
}

#topNavBar {
    background-color: #181818;
    border-bottom: 1px solid #2E2E2E;
}

QPushButton {
    background-color: #1E1E1E;
    color: #F2F2F2;
    border: 1px solid #3A3A3A;
}
QPushButton:hover {
    background-color: #2A2A2A;
    border-color: #555555;
}
QPushButton:checked {
    background-color: #F2F2F2;
    color: #111111;
    border-color: #F2F2F2;
    font-weight: 600;
}
QPushButton:disabled {
    background-color: #181818;
    color: #666666;
    border-color: #282828;
}

QPushButton[navBtn="true"] {
    background-color: transparent;
    border: 1px solid transparent;
    padding: 6px 14px;
    font-weight: 600;
    letter-spacing: 0.5px;
}
QPushButton[navBtn="true"]:hover {
    background-color: #262626;
}
QPushButton[navBtn="true"][navActive="true"] {
    background-color: #F2F2F2;
    color: #111111;
    border-color: #F2F2F2;
}

QFrame[card="true"] {
    background-color: #181818;
    border: 1px solid #2E2E2E;
    border-radius: 8px;
}

QFrame[subCard="true"] {
    background-color: #121212;
    border: 1px solid #2A2A2A;
    border-radius: 6px;
}

QFrame[modeCard="true"] {
    background-color: #181818;
    border: 2px solid #2E2E2E;
    border-radius: 8px;
}
QFrame[modeCard="true"][modeSelected="true"] {
    border: 2px solid #F2F2F2;
    background-color: #202020;
}

#bondPaperContainer {
    background-color: #0D0D0D;
    border: 1px solid #2A2A2A;
    border-radius: 8px;
}
#bondPaperSheet {
    background-color: #1A1A1A;
    border: 1px solid #303030;
    border-radius: 4px;
}
QFrame[cueCard="true"] {
    background-color: #1A1A1A;
    border: 1px solid transparent;
    border-left: 3px solid transparent;
    border-radius: 4px;
}
QFrame[cueCard="true"]:hover {
    background-color: #222222;
}
QFrame[cueCard="true"][selected="true"] {
    background-color: #262626;
    border-left: 4px solid #F2F2F2;
}

QLineEdit, QTextEdit, QPlainTextEdit, QComboBox, QSpinBox, QDoubleSpinBox, QListWidget {
    background-color: #161616;
    color: #F2F2F2;
    border: 1px solid #3A3A3A;
}
QLineEdit:focus, QTextEdit:focus, QPlainTextEdit:focus, QComboBox:focus, QSpinBox:focus {
    border: 1px solid #F2F2F2;
}

QComboBox QAbstractItemView {
    background-color: #181818;
    color: #F2F2F2;
    border: 1px solid #F2F2F2;
    selection-background-color: #F2F2F2;
    selection-color: #111111;
    padding: 4px;
}

QCheckBox::indicator, QListWidget::indicator {
    background-color: #161616;
    border: 1px solid #888888;
    border-radius: 4px;
}
QCheckBox::indicator:checked, QListWidget::indicator:checked {
    background-color: #F2F2F2;
    border: 1px solid #F2F2F2;
    image: url("__DARK_CHECK_URL__");
}
QRadioButton::indicator {
    background-color: #161616;
    border: 1px solid #888888;
    border-radius: 8px;
}
QRadioButton::indicator:checked {
    background-color: #F2F2F2;
    border: 3px solid #161616;
}

QLabel[role="muted"] {
    color: #A0A0A0;
}
QLabel[badge="pill"] {
    background-color: #262626;
    color: #F2F2F2;
    border: 1px solid #3A3A3A;
}

QTabWidget::pane {
    border: 1px solid #2E2E2E;
    background-color: #181818;
    border-radius: 6px;
}
QTabBar::tab {
    background-color: #1E1E1E;
    color: #BBBBBB;
    border: 1px solid #2E2E2E;
    padding: 6px 14px;
    border-top-left-radius: 6px;
    border-top-right-radius: 6px;
    margin-right: 2px;
}
QTabBar::tab:selected {
    background-color: #F2F2F2;
    color: #111111;
    border-color: #F2F2F2;
}
QScrollArea {
    border: none;
    background-color: transparent;
}
"""
    + _SHARED_RULES
)


def get_theme_qss(theme: str) -> str:
    if theme == "dark":
        return DARK_THEME_QSS.replace("__DARK_CHECK_URL__", _DARK_CHECK_URL)
    return LIGHT_THEME_QSS.replace("__LIGHT_CHECK_URL__", _LIGHT_CHECK_URL)
