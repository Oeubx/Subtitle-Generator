"""Main desktop window: Top navigation shell (HOME/BACK TO HOME | ADD | EDIT | ABOUT | Theme)."""

from __future__ import annotations

from pathlib import Path

from PySide6.QtCore import Qt, QTimer
from PySide6.QtGui import QCloseEvent, QDragEnterEvent, QDropEvent, QShowEvent
from PySide6.QtWidgets import (
    QApplication,
    QFrame,
    QHBoxLayout,
    QMainWindow,
    QMessageBox,
    QPushButton,
    QStackedWidget,
    QStyle,
    QSystemTrayIcon,
    QVBoxLayout,
    QWidget,
)

from subtitle_generator.core.font_manager import FontManager
from subtitle_generator.core.resources import (
    apply_win32_window_icon,
    build_app_qicon,
    destroy_win32_icons,
)
from subtitle_generator.core.settings import SettingsStore
from subtitle_generator.services.hardware import model_to_quality_preset
from subtitle_generator.services.translator import OfflineTranslationService
from subtitle_generator.services.vlc_helper import launch_in_vlc
from subtitle_generator.ui.about_view import AboutView
from subtitle_generator.ui.add_view import AddView
from subtitle_generator.ui.dialogs import (
    FolderSetupDialog,
    InitialModelSetupDialog,
    OfflinePackManagerDialog,
    ShortcutsDialog,
)
from subtitle_generator.ui.edit_view import EditView
from subtitle_generator.ui.home_view import HomeView
from subtitle_generator.ui.theme import get_theme_qss
from subtitle_generator.ui.toast import DesktopToastPopup
from subtitle_generator.ui.view_all_view import ViewAllView


class MainWindow(QMainWindow):
    """Top-level monochrome Light/Dark PySide6 desktop window for Subtitle Generator."""

    def __init__(
        self,
        *,
        settings_store: SettingsStore | None = None,
        font_manager: FontManager | None = None,
        translator: OfflineTranslationService | None = None,
        prompt_first_run: bool = True,
    ) -> None:
        super().__init__()
        self.setWindowTitle("Subtitle Generator")
        self.resize(1120, 740)
        self.setMinimumSize(860, 580)
        self.setAcceptDrops(True)

        self._app_icon = build_app_qicon()
        self._win32_icon_handles: tuple[int, int] | None = None
        if not self._app_icon.isNull():
            self.setWindowIcon(self._app_icon)

        self.settings_store = settings_store or SettingsStore()
        self.settings = self.settings_store.load()
        self.font_manager = font_manager or FontManager()
        self.font_manager.load_all_local_fonts()
        self.translator = translator or OfflineTranslationService()

        central = QWidget()
        self.setCentralWidget(central)
        root = QVBoxLayout(central)
        root.setContentsMargins(0, 0, 0, 0)
        root.setSpacing(0)

        # --- Top Navigation Bar ---
        nav_bar = QFrame()
        nav_bar.setObjectName("topNavBar")
        nav_lay = QHBoxLayout(nav_bar)
        nav_lay.setContentsMargins(18, 10, 18, 10)
        nav_lay.setSpacing(8)

        self.home_nav_btn = QPushButton("HOME")
        self.add_nav_btn = QPushButton("ADD")
        self.edit_nav_btn = QPushButton("EDIT")
        self.about_nav_btn = QPushButton("ABOUT")
        for btn in (self.home_nav_btn, self.add_nav_btn, self.edit_nav_btn, self.about_nav_btn):
            btn.setProperty("navBtn", True)
            btn.setProperty("navActive", False)
            nav_lay.addWidget(btn)

        self.home_nav_btn.clicked.connect(self.show_home)
        self.add_nav_btn.clicked.connect(self.show_add)
        self.edit_nav_btn.clicked.connect(self.show_edit)
        self.about_nav_btn.clicked.connect(self.show_about)

        nav_lay.addStretch(1)

        self.busy_pill_btn = QPushButton("")
        self.busy_pill_btn.setProperty("accent", "primary")
        self.busy_pill_btn.setProperty("compact", True)
        self.busy_pill_btn.setVisible(False)
        self.busy_pill_btn.setToolTip("Background job running — click to view progress")
        self.busy_pill_btn.clicked.connect(self._on_busy_pill_clicked)
        nav_lay.addWidget(self.busy_pill_btn)

        self.folders_btn = QPushButton("Folders")
        self.folders_btn.setProperty("compact", True)
        self.folders_btn.clicked.connect(self.open_folder_setup)

        self.shortcuts_btn = QPushButton("?")
        self.shortcuts_btn.setProperty("compact", True)
        self.shortcuts_btn.setToolTip("Keyboard Shortcuts")
        self.shortcuts_btn.setFixedWidth(32)
        self.shortcuts_btn.clicked.connect(self.open_shortcuts)

        self.theme_toggle_btn = QPushButton()
        self.theme_toggle_btn.setProperty("compact", True)
        self.theme_toggle_btn.clicked.connect(self.toggle_theme)

        nav_lay.addWidget(self.folders_btn)
        nav_lay.addWidget(self.shortcuts_btn)
        nav_lay.addWidget(self.theme_toggle_btn)
        root.addWidget(nav_bar)

        # --- Stacked Views ---
        self.stack = QStackedWidget()
        self.home_view = HomeView()
        self.view_all_view = ViewAllView()
        self.add_view = AddView(self.font_manager, self.translator)
        self.edit_view = EditView(self.font_manager, self.translator)
        self.about_view = AboutView(self.translator)

        self.stack.addWidget(self.home_view)      # 0
        self.stack.addWidget(self.view_all_view)  # 1
        self.stack.addWidget(self.add_view)       # 2
        self.stack.addWidget(self.edit_view)      # 3
        self.stack.addWidget(self.about_view)     # 4
        root.addWidget(self.stack, 1)

        # --- Wire Cross-View Signals ---
        self.home_view.open_subtitle_requested.connect(self.open_subtitle_in_editor)
        self.home_view.open_in_vlc_requested.connect(self.open_in_vlc)
        self.home_view.view_all_requested.connect(self.show_view_all)
        self.home_view.go_add_requested.connect(self.show_add)
        self.home_view.configure_folders_requested.connect(self.open_folder_setup)
        self.home_view.manage_models_in_about_requested.connect(self.show_about)

        self.view_all_view.open_subtitle_requested.connect(self.open_subtitle_in_editor)
        self.view_all_view.open_in_vlc_requested.connect(self.open_in_vlc)
        self.view_all_view.remove_recent_requested.connect(self._remove_recent)

        self.add_view.generation_completed.connect(self._on_generation_completed)
        self.add_view.generation_failed.connect(self._on_generation_failed)
        self.add_view.busy_status_changed.connect(self._on_busy_status_changed)
        self.add_view.import_existing_requested.connect(self.open_subtitle_in_editor)
        self.add_view.open_in_vlc_requested.connect(self.open_in_vlc)
        self.add_view.open_pack_manager_requested.connect(self.open_pack_manager)

        self.edit_view.document_saved.connect(self._on_document_saved)
        self.edit_view.replacement_rule_added.connect(self._on_replacement_rule_added)
        self.edit_view.open_in_vlc_requested.connect(self.open_in_vlc)

        self.about_view.busy_status_changed.connect(self._on_about_busy_status_changed)
        self.about_view.download_completed.connect(self._on_model_download_completed)

        # Native OS tray icon for bottom-right background toast notifications
        self._tray_icon: QSystemTrayIcon | None = None
        if QSystemTrayIcon.isSystemTrayAvailable():
            self._tray_icon = QSystemTrayIcon(self)
            tray_icon = (
                self._app_icon
                if not self._app_icon.isNull()
                else self.style().standardIcon(QStyle.StandardPixmap.SP_MediaPlay)
            )
            self._tray_icon.setIcon(tray_icon)
            self._tray_icon.setToolTip("Subtitle Generator")
            self._tray_icon.messageClicked.connect(self._restore_from_notification)
            self._tray_icon.show()

        # Reliable Antigravity-style bottom-right desktop toast popup (works even when minimized/DND)
        self._toast_popup = DesktopToastPopup(
            app_icon=self._app_icon,
            theme=self.settings.theme,
            parent=None,
        )
        self._toast_popup.open_app_requested.connect(self._restore_from_notification)
        self._toast_popup.edit_subtitle_requested.connect(self._open_subtitle_from_toast)

        self.apply_theme(self.settings.theme)
        self._refresh_all_views()
        self.show_home()

        if prompt_first_run:
            QTimer.singleShot(150, self._run_first_launch_onboarding)

    # ------------------------------------------------------------------
    # Theme & Navigation
    # ------------------------------------------------------------------
    def apply_theme(self, theme: str) -> None:
        normalized = "dark" if theme == "dark" else "light"
        self.settings.theme = normalized
        self.setStyleSheet(get_theme_qss(normalized))
        self.theme_toggle_btn.setText("☀ Light" if normalized == "dark" else "☾ Dark")
        if hasattr(self, "_toast_popup") and self._toast_popup is not None:
            self._toast_popup.apply_theme(normalized)

    def showEvent(self, event: QShowEvent) -> None:  # noqa: N802
        super().showEvent(event)
        if self._win32_icon_handles is None:
            self._win32_icon_handles = apply_win32_window_icon(int(self.winId()))

    def toggle_theme(self) -> None:
        next_theme = "dark" if self.settings.theme == "light" else "light"
        self.apply_theme(next_theme)
        self.settings_store.save(self.settings)

    def _set_nav_state(self, active_btn: QPushButton | None, *, on_view_all: bool = False) -> None:
        self.home_nav_btn.setText("← BACK TO HOME" if on_view_all else "HOME")
        for btn in (self.home_nav_btn, self.add_nav_btn, self.edit_nav_btn, self.about_nav_btn):
            btn.setProperty("navActive", btn is active_btn)
            btn.style().unpolish(btn)
            btn.style().polish(btn)

    def show_home(self) -> None:
        self.stack.setCurrentWidget(self.home_view)
        self._set_nav_state(self.home_nav_btn, on_view_all=False)
        self.home_view.refresh(self.settings)

    def show_view_all(self) -> None:
        self.stack.setCurrentWidget(self.view_all_view)
        self._set_nav_state(None, on_view_all=True)
        self.view_all_view.refresh(self.settings)

    def show_add(self) -> None:
        self.stack.setCurrentWidget(self.add_view)
        self._set_nav_state(self.add_nav_btn, on_view_all=False)
        self.add_view.refresh(self.settings)

    def show_edit(self) -> None:
        self.stack.setCurrentWidget(self.edit_view)
        self._set_nav_state(self.edit_nav_btn, on_view_all=False)

    def show_about(self) -> None:
        self.stack.setCurrentWidget(self.about_view)
        self._set_nav_state(self.about_nav_btn, on_view_all=False)

    def _refresh_all_views(self) -> None:
        self.home_view.refresh(self.settings)
        self.view_all_view.refresh(self.settings)
        self.add_view.refresh(self.settings)

    # ------------------------------------------------------------------
    # Actions & Dialogs
    # ------------------------------------------------------------------
    def _run_first_launch_onboarding(self) -> None:
        """Prompt for initial speech model on fresh installs, then folder setup if unconfigured."""
        if not self.settings.initial_model_setup_completed:
            installed = self.about_view.model_manager.installed_models()
            if installed:
                self.settings.initial_model_setup_completed = True
                if not self.settings.initial_model:
                    self.settings.initial_model = "small" if "small" in installed else sorted(installed)[0]
                self.settings_store.save(self.settings)
            else:
                dlg = InitialModelSetupDialog(
                    model_manager=self.about_view.model_manager,
                    parent=self,
                )
                if dlg.exec() and dlg.installed_model:
                    self.settings.initial_model = dlg.installed_model
                    self.settings.default_quality = model_to_quality_preset(dlg.installed_model)
                self.settings.initial_model_setup_completed = True
                self.settings_store.save(self.settings)
                self.about_view.refresh_storage_summary()
                self._refresh_all_views()

        if not self.settings.is_folders_configured():
            self.open_folder_setup()

    def open_folder_setup(self) -> None:
        dlg = FolderSetupDialog(self.settings, self)
        if dlg.exec():
            dlg.apply_to(self.settings)
            self.settings_store.save(self.settings)
            self._refresh_all_views()

    def open_shortcuts(self) -> None:
        ShortcutsDialog(self).exec()

    def open_pack_manager(self) -> None:
        OfflinePackManagerDialog(self.translator, self).exec()
        self.add_view.refresh(self.settings, force_reload_packs=True)

    def open_subtitle_in_editor(self, path: str) -> None:
        p = Path(path)
        if not p.exists():
            QMessageBox.warning(self, "File Not Found", f"Subtitle file not found:\n{p}")
            return
        paired_video = None
        for entry in self.settings.recent_subtitles:
            if Path(entry.path) == p and entry.video_path:
                paired_video = entry.video_path
                break
        self.edit_view.load_file(p, video_path=paired_video)
        self.settings.add_recent(
            p,
            mode=self.edit_view.document.mode,
            language=self.edit_view.document.language,
            cue_count=len(self.edit_view.document.cues),
            video_path=paired_video,
        )
        self.settings_store.save(self.settings)
        self.show_edit()

    def _on_busy_pill_clicked(self) -> None:
        if self.about_view.is_busy() and not self.add_view.is_busy():
            self.show_about()
        else:
            self.show_add()

    def _on_busy_status_changed(self, is_busy: bool, label: str) -> None:
        if is_busy:
            self.busy_pill_btn.setVisible(True)
            self.busy_pill_btn.setText(f"● {label}")
        elif not self.about_view.is_busy():
            self.busy_pill_btn.setVisible(False)

    def _on_about_busy_status_changed(self, is_busy: bool, label: str) -> None:
        if is_busy:
            self.busy_pill_btn.setVisible(True)
            self.busy_pill_btn.setText(f"● {label}")
        elif not self.add_view.is_busy():
            self.busy_pill_btn.setVisible(False)

    def _on_model_download_completed(self, model_name: str) -> None:
        self.home_view.refresh(self.settings)
        self.add_view.refresh(self.settings, force_reload_packs=True)
        on_other_tab = self.stack.currentWidget() is not self.about_view
        if self.isMinimized() or not self.isActiveWindow() or on_other_tab:
            self._toast_popup.show_notification(
                "Offline Model Installed",
                f"Whisper '{model_name}' is now ready for 100% offline use.",
                theme=self.settings.theme,
            )

    def has_active_jobs(self) -> bool:
        return self.add_view.is_busy() or self.edit_view.is_busy() or self.about_view.is_busy()

    def _restore_from_notification(self) -> None:
        self.setWindowState(self.windowState() & ~Qt.WindowState.WindowMinimized | Qt.WindowState.WindowActive)
        self.show()
        self.raise_()
        self.activateWindow()

    def _open_subtitle_from_toast(self, path: str) -> None:
        self._restore_from_notification()
        self.open_subtitle_in_editor(path)

    def notify_if_background(
        self,
        title: str,
        body: str,
        *,
        subtitle_path: str | None = None,
        force_toast: bool = False,
    ) -> bool:
        """Show a bottom-right desktop toast + OS alert when minimized, inactive, or on another tab."""
        on_other_tab = self.stack.currentWidget() is not self.add_view
        if not (force_toast or self.isMinimized() or not self.isActiveWindow() or on_other_tab):
            return False

        self._toast_popup.show_notification(
            title,
            body,
            subtitle_path=subtitle_path,
            theme=self.settings.theme,
        )
        QApplication.alert(self)
        if self._tray_icon is not None and self._tray_icon.supportsMessages():
            self._tray_icon.showMessage(
                title,
                body,
                QSystemTrayIcon.MessageIcon.Information,
                8_000,
            )
        return True

    def _on_generation_completed(self, exported: list, video_path: str) -> None:
        for doc, path in exported:
            self.settings.add_recent(
                path,
                mode=doc.mode,
                language=doc.language,
                cue_count=len(doc.cues),
                video_path=video_path,
            )
        self.settings_store.save(self.settings)
        self.home_view.refresh(self.settings)
        self.view_all_view.refresh(self.settings)

        if exported:
            names = ", ".join(p.name for _, p in exported)
            cue_count = len(exported[0][0].cues)
            first_path = str(exported[0][1])
            self.notify_if_background(
                "Subtitles Finished",
                f"{names} ({cue_count} cues)",
                subtitle_path=first_path,
                force_toast=True,
            )

    def _on_generation_failed(self, err: str) -> None:
        self.notify_if_background(
            "Subtitle Generation Stopped",
            err[:140],
            force_toast=False,
        )

    def closeEvent(self, event: QCloseEvent) -> None:  # noqa: N802
        if self.has_active_jobs():
            box = QMessageBox(self)
            box.setWindowTitle("Subtitle Generation In Progress")
            box.setIcon(QMessageBox.Icon.Warning)
            box.setText("A subtitle task is currently running in the background.")
            box.setInformativeText(
                "Closing now will cancel the ongoing transcription/translation. "
                "You can safely minimize the app instead."
            )
            keep_btn = box.addButton("Keep Running", QMessageBox.ButtonRole.RejectRole)
            close_btn = box.addButton("Cancel Job && Close", QMessageBox.ButtonRole.DestructiveRole)
            box.setDefaultButton(keep_btn)
            box.exec()
            if box.clickedButton() is not close_btn:
                event.ignore()
                return
            self.add_view.cancel_and_wait()
            self.edit_view.cancel_and_wait()
            self.about_view.cancel_and_wait()

        if self._tray_icon is not None:
            self._tray_icon.hide()
        if hasattr(self, "_toast_popup") and self._toast_popup is not None:
            self._toast_popup.close()
        destroy_win32_icons(self._win32_icon_handles)
        self._win32_icon_handles = None
        event.accept()

    def _on_replacement_rule_added(self, rule) -> None:
        data = rule.to_dict()
        existing = [
            r for r in self.settings.replacement_rules if str(r.get("find", "")).lower() != rule.find.lower()
        ]
        existing.append(data)
        self.settings.replacement_rules = existing
        self.settings_store.save(self.settings)

    def _on_document_saved(self, doc, path: str) -> None:
        self.settings.add_recent(
            path,
            mode=doc.mode,
            language=doc.language,
            cue_count=len(doc.cues),
            video_path=doc.video_path,
        )
        self.settings_store.save(self.settings)
        self.home_view.refresh(self.settings)
        self.view_all_view.refresh(self.settings)

    def _remove_recent(self, path: str) -> None:
        if self.settings.remove_recent(path):
            self.settings_store.save(self.settings)
            self.home_view.refresh(self.settings)
            self.view_all_view.refresh(self.settings)

    def open_in_vlc(self, video_path: str, subtitle_path: str) -> None:
        launched = launch_in_vlc(video_path, subtitle_path)
        if not launched:
            QMessageBox.information(
                self,
                "VLC Not Found",
                "Could not locate VLC Media Player automatically.\n\n"
                f"You can open your video in VLC and load:\n{subtitle_path}",
            )

    # ------------------------------------------------------------------
    # Drag-and-Drop (.mkv, .mp4, .srt, .ass)
    # ------------------------------------------------------------------
    def dragEnterEvent(self, event: QDragEnterEvent) -> None:  # noqa: N802
        if event.mimeData().hasUrls():
            event.acceptProposedAction()

    def dropEvent(self, event: QDropEvent) -> None:  # noqa: N802
        for url in event.mimeData().urls():
            local = Path(url.toLocalFile())
            ext = local.suffix.lower()
            if ext in (".srt", ".ass"):
                self.open_subtitle_in_editor(str(local))
                return
            if ext in (".mkv", ".mp4"):
                self.add_view.set_video_path(str(local))
                self.show_add()
                return
