"""ABOUT view: Placeholder app info, repository link, creator socials, and offline stack credits."""

from __future__ import annotations

from PySide6.QtCore import Qt, QUrl
from PySide6.QtGui import QDesktopServices
from PySide6.QtWidgets import (
    QApplication,
    QFrame,
    QHBoxLayout,
    QLabel,
    QMessageBox,
    QPushButton,
    QScrollArea,
    QVBoxLayout,
    QWidget,
)

from subtitle_generator.core import about_info
from subtitle_generator.services.uninstaller import (
    clear_models_and_cache,
    execute_uninstall,
    format_bytes,
    inspect_uninstall_targets,
)
from subtitle_generator.ui.dialogs import UninstallConfirmDialog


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

        # Uninstall & App Data Cleanup Card
        cleanup_card = QFrame()
        cleanup_card.setProperty("card", True)
        u_lay = QVBoxLayout(cleanup_card)
        u_lay.setContentsMargins(24, 18, 24, 18)
        u_lay.setSpacing(10)

        u_title = QLabel("Uninstall & App Data Cleanup")
        u_title.setProperty("role", "subtitle")
        u_lay.addWidget(u_title)

        self.storage_summary_lbl = QLabel("")
        self.storage_summary_lbl.setProperty("role", "mono")
        u_lay.addWidget(self.storage_summary_lbl)

        reassurance = QLabel(
            "Your movies, generated .srt/.ass subtitles, VLC Media Player, "
            "and any pre-existing Python or system programs on your PC will NOT be touched."
        )
        reassurance.setWordWrap(True)
        reassurance.setProperty("role", "muted")
        u_lay.addWidget(reassurance)

        u_btns = QHBoxLayout()
        u_btns.setSpacing(10)
        self.clear_cache_btn = QPushButton("Clear Downloaded Models & Cache...")
        self.clear_cache_btn.clicked.connect(self._on_clear_models_clicked)
        self.uninstall_btn = QPushButton("Uninstall Subtitle Generator...")
        self.uninstall_btn.setProperty("accent", "danger")
        self.uninstall_btn.clicked.connect(self._on_uninstall_clicked)
        u_btns.addWidget(self.clear_cache_btn)
        u_btns.addWidget(self.uninstall_btn)
        u_btns.addStretch(1)
        u_lay.addLayout(u_btns)
        layout.addWidget(cleanup_card)

        self.refresh_storage_summary()

        layout.addStretch(1)
        outer_center.addStretch(1)
        outer_center.addWidget(column, 1)
        outer_center.addStretch(1)
        scroll.setWidget(inner)
        outer.addWidget(scroll)

    def refresh_storage_summary(self) -> None:
        """Refresh the live disk space readout for app-owned models and data."""
        plan = inspect_uninstall_targets()
        self.storage_summary_lbl.setText(
            f"App-owned storage: {format_bytes(plan.total_bytes)} total "
            f"(Downloaded models & packs: {format_bytes(plan.models_bytes)})"
        )

    def _on_clear_models_clicked(self) -> None:
        plan = inspect_uninstall_targets()
        if plan.models_bytes == 0:
            QMessageBox.information(
                self,
                "No Downloaded Models",
                "No downloaded Whisper models or Argos language packs were found.",
            )
            return
        reply = QMessageBox.question(
            self,
            "Clear Downloaded Models & Cache",
            f"Remove {format_bytes(plan.models_bytes)} of downloaded AI models and language packs?\n\n"
            "The app itself and your subtitles will remain intact.",
            QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.No,
            QMessageBox.StandardButton.No,
        )
        if reply != QMessageBox.StandardButton.Yes:
            return
        result = clear_models_and_cache()
        self.refresh_storage_summary()
        QMessageBox.information(
            self,
            "Models Cleared",
            f"Freed {format_bytes(result.freed_bytes)} of app-owned model storage.",
        )

    def _on_uninstall_clicked(self) -> None:
        plan = inspect_uninstall_targets()
        dlg = UninstallConfirmDialog(plan, self)
        if dlg.exec() != UninstallConfirmDialog.DialogCode.Accepted:
            return
        selected = dlg.selected_targets()
        if not selected:
            return
        result = execute_uninstall(selected, app_data_dir=plan.app_data_dir)
        self.refresh_storage_summary()
        if result.refused:
            QMessageBox.warning(
                self,
                "Protected Paths Skipped",
                "Some paths were skipped by safety checks:\n"
                + "\n".join(f"{p}: {reason}" for p, reason in result.refused),
            )
        QMessageBox.information(
            self,
            "Uninstall Complete",
            f"Removed {len(result.removed)} app-owned item(s) "
            f"({format_bytes(result.freed_bytes)}). The application will now close.",
        )
        app = QApplication.instance()
        if app is not None:
            app.quit()
