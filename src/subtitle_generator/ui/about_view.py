"""ABOUT view: Placeholder app info, repository link, creator socials, and offline stack credits."""

from __future__ import annotations

from PySide6.QtCore import Qt, QUrl
from PySide6.QtGui import QDesktopServices
from PySide6.QtWidgets import (
    QFrame,
    QHBoxLayout,
    QLabel,
    QPushButton,
    QScrollArea,
    QVBoxLayout,
    QWidget,
)

from subtitle_generator.core import about_info


class AboutView(QWidget):
    """Centered monochrome About card backed by core/about_info.py placeholders."""

    def __init__(self, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        outer = QVBoxLayout(self)
        outer.setContentsMargins(28, 22, 28, 22)

        scroll = QScrollArea()
        scroll.setWidgetResizable(True)
        inner = QWidget()
        outer_center = QHBoxLayout(inner)
        outer_center.setContentsMargins(0, 0, 0, 0)

        column = QWidget()
        column.setMaximumWidth(720)
        layout = QVBoxLayout(column)
        layout.setAlignment(Qt.AlignmentFlag.AlignTop)
        layout.setSpacing(16)

        # App Info Card
        app_card = QFrame()
        app_card.setProperty("card", True)
        a_lay = QVBoxLayout(app_card)
        a_lay.setContentsMargins(24, 20, 24, 20)
        a_lay.setSpacing(10)

        hdr = QHBoxLayout()
        title = QLabel(about_info.APP_NAME)
        title.setProperty("role", "title")
        ver = QLabel(f"v{about_info.APP_VERSION}")
        ver.setProperty("badge", "pill")
        hdr.addWidget(title)
        hdr.addWidget(ver)
        hdr.addStretch(1)
        a_lay.addLayout(hdr)

        tagline = QLabel(about_info.APP_TAGLINE)
        tagline.setWordWrap(True)
        tagline.setProperty("role", "muted")
        a_lay.addWidget(tagline)

        repo_row = QHBoxLayout()
        repo_btn = QPushButton(about_info.REPOSITORY_LABEL)
        repo_btn.setProperty("accent", "primary")
        repo_btn.clicked.connect(lambda: QDesktopServices.openUrl(QUrl(about_info.REPOSITORY_URL)))
        repo_url_lbl = QLabel(about_info.REPOSITORY_URL)
        repo_url_lbl.setProperty("role", "mono")
        repo_row.addWidget(repo_btn)
        repo_row.addWidget(repo_url_lbl, 1)
        a_lay.addLayout(repo_row)
        layout.addWidget(app_card)

        # Creator & Socials Placeholder Card
        creator_card = QFrame()
        creator_card.setProperty("card", True)
        c_lay = QVBoxLayout(creator_card)
        c_lay.setContentsMargins(24, 20, 24, 20)
        c_lay.setSpacing(10)

        c_title = QLabel(f"Creator — {about_info.CREATOR_NAME}")
        c_title.setProperty("role", "subtitle")
        c_lay.addWidget(c_title)

        c_bio = QLabel(about_info.CREATOR_BIO)
        c_bio.setWordWrap(True)
        c_bio.setProperty("role", "muted")
        c_lay.addWidget(c_bio)

        socials_row = QHBoxLayout()
        socials_row.setSpacing(8)
        for social in about_info.CREATOR_SOCIALS:
            btn = QPushButton(social.label)
            btn.setToolTip(f"{social.handle} ({social.url})")
            btn.clicked.connect(lambda _=False, u=social.url: QDesktopServices.openUrl(QUrl(u)))
            socials_row.addWidget(btn)
        socials_row.addStretch(1)
        c_lay.addLayout(socials_row)
        layout.addWidget(creator_card)

        # Offline Tech Credits Card
        tech_card = QFrame()
        tech_card.setProperty("card", True)
        t_lay = QVBoxLayout(tech_card)
        t_lay.setContentsMargins(24, 18, 24, 18)
        t_lay.setSpacing(6)

        t_title = QLabel("100% Offline Open-Source Stack")
        t_title.setProperty("role", "subtitle")
        t_lay.addWidget(t_title)

        for credit in about_info.TECH_CREDITS:
            lbl = QLabel(f"•  {credit}")
            lbl.setProperty("role", "muted")
            t_lay.addWidget(lbl)
        layout.addWidget(tech_card)

        layout.addStretch(1)
        outer_center.addStretch(1)
        outer_center.addWidget(column, 1)
        outer_center.addStretch(1)
        scroll.setWidget(inner)
        outer.addWidget(scroll)
