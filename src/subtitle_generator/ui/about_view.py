"""ABOUT view: 4-card layout (App & Offline Base Model, App Updates, Creator Info, Installation & Uninstallation)."""

from __future__ import annotations

from PySide6.QtCore import Qt, QTimer, QUrl, Signal
from PySide6.QtGui import QDesktopServices
from PySide6.QtWidgets import (
    QApplication,
    QCheckBox,
    QFileDialog,
    QFrame,
    QHBoxLayout,
    QLabel,
    QMessageBox,
    QProgressBar,
    QPushButton,
    QScrollArea,
    QVBoxLayout,
    QWidget,
)

from subtitle_generator.core import about_info
from subtitle_generator.core.model_catalog import MODEL_CATALOG, ModelSpec, list_model_specs
from subtitle_generator.core.progress import (
    EtaEstimator,
    ModelDownloadUpdate,
    format_duration_short,
)
from subtitle_generator.services.hardware import detect_hardware
from subtitle_generator.services.model_manager import ModelManager
from subtitle_generator.services.model_validation import validate_model_for_device
from subtitle_generator.services.system_probe import probe_system
from subtitle_generator.services.translator import OfflineTranslationService
from subtitle_generator.services.uninstaller import (
    clear_models_and_cache,
    execute_uninstall,
    format_bytes,
    inspect_uninstall_targets,
)
from subtitle_generator.ui.dialogs import OfflinePackManagerDialog, UninstallConfirmDialog
from subtitle_generator.ui.workers import ModelDownloadWorker


class AboutView(QWidget):
    """Centered 4-card About & Installation/Uninstallation hub."""

    busy_status_changed = Signal(bool, str)
    download_completed = Signal(str)

    def __init__(
        self,
        translator: OfflineTranslationService | None = None,
        parent: QWidget | None = None,
    ) -> None:
        super().__init__(parent)
        self.translator = translator or OfflineTranslationService()
        self.model_manager = ModelManager()
        self._dl_worker: ModelDownloadWorker | None = None
        self._dl_eta: EtaEstimator | None = None
        self._dl_model_name: str = ""
        self._dl_stage_msg: str = ""
        self._spinner_frames = ("⠋", "⠙", "⠹", "⠸", "⠼", "⠴", "⠦", "⠧", "⠇", "⠏")
        self._spinner_idx: int = 0
        self._dl_anim_timer = QTimer(self)
        self._dl_anim_timer.setInterval(120)
        self._dl_anim_timer.timeout.connect(self._tick_dl_animation)
        self._model_checks: dict[str, QCheckBox] = {}
        self._argos_checks: dict[tuple[str, str], QCheckBox] = {}
        self._row_action_buttons: list[QPushButton] = []

        outer = QVBoxLayout(self)
        outer.setContentsMargins(28, 22, 28, 22)

        scroll = QScrollArea()
        scroll.setWidgetResizable(True)
        inner = QWidget()
        outer_center = QHBoxLayout(inner)
        outer_center.setContentsMargins(0, 0, 0, 0)

        column = QWidget()
        column.setMaximumWidth(760)
        layout = QVBoxLayout(column)
        layout.setAlignment(Qt.AlignmentFlag.AlignTop)
        layout.setSpacing(16)

        # 1. App Info, 100% Offline & Default Base Model Card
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
        offline_pill = QLabel("100% Offline")
        offline_pill.setProperty("badge", "pill")
        hdr.addWidget(title)
        hdr.addWidget(ver)
        hdr.addWidget(offline_pill)
        hdr.addStretch(1)
        a_lay.addLayout(hdr)

        tagline = QLabel(about_info.APP_TAGLINE)
        tagline.setWordWrap(True)
        tagline.setProperty("role", "muted")
        a_lay.addWidget(tagline)

        engine_box = QFrame()
        engine_box.setProperty("subCard", True)
        eb_lay = QVBoxLayout(engine_box)
        eb_lay.setContentsMargins(14, 10, 14, 10)
        eb_lay.setSpacing(6)
        offline_lbl = QLabel(about_info.DEFAULT_ENGINE_SUMMARY)
        offline_lbl.setWordWrap(True)
        base_lbl = QLabel(about_info.DEFAULT_BASE_MODEL_DETAILS)
        base_lbl.setWordWrap(True)
        base_lbl.setProperty("role", "muted")
        eb_lay.addWidget(offline_lbl)
        eb_lay.addWidget(base_lbl)
        for credit in about_info.TECH_CREDITS:
            lbl = QLabel(f"•  {credit}")
            lbl.setProperty("role", "muted")
            eb_lay.addWidget(lbl)
        a_lay.addWidget(engine_box)
        layout.addWidget(app_card)

        # 2. App Updates Card
        updates_card = QFrame()
        updates_card.setProperty("card", True)
        up_lay = QVBoxLayout(updates_card)
        up_lay.setContentsMargins(24, 20, 24, 20)
        up_lay.setSpacing(10)

        up_hdr = QHBoxLayout()
        up_title = QLabel("App Updates")
        up_title.setProperty("role", "subtitle")
        up_ver = QLabel(about_info.LATEST_UPDATE_VERSION)
        up_ver.setProperty("badge", "pill")
        up_hdr.addWidget(up_title)
        up_hdr.addWidget(up_ver)
        up_hdr.addStretch(1)
        up_lay.addLayout(up_hdr)

        for note in about_info.LATEST_UPDATE_NOTES:
            nlbl = QLabel(f"•  {note}")
            nlbl.setWordWrap(True)
            nlbl.setProperty("role", "muted")
            up_lay.addWidget(nlbl)

        drive_row = QHBoxLayout()
        self.drive_btn = QPushButton(about_info.GOOGLE_DRIVE_EXE_LABEL)
        self.drive_btn.setProperty("accent", "primary")
        self.drive_btn.clicked.connect(
            lambda: QDesktopServices.openUrl(QUrl(about_info.GOOGLE_DRIVE_EXE_URL))
        )
        drive_url_lbl = QLabel(about_info.GOOGLE_DRIVE_EXE_URL)
        drive_url_lbl.setProperty("role", "mono")
        drive_url_lbl.setWordWrap(True)
        drive_row.addWidget(self.drive_btn)
        drive_row.addWidget(drive_url_lbl, 1)
        up_lay.addLayout(drive_row)
        layout.addWidget(updates_card)

        # 3. Creator Information Card (with GitHub Repository hyperlink)
        creator_card = QFrame()
        creator_card.setProperty("card", True)
        c_lay = QVBoxLayout(creator_card)
        c_lay.setContentsMargins(24, 20, 24, 20)
        c_lay.setSpacing(10)

        c_title = QLabel(f"Creator Information — {about_info.CREATOR_NAME}")
        c_title.setProperty("role", "subtitle")
        c_lay.addWidget(c_title)

        c_bio = QLabel(about_info.CREATOR_BIO)
        c_bio.setWordWrap(True)
        c_bio.setProperty("role", "muted")
        c_lay.addWidget(c_bio)

        repo_row = QHBoxLayout()
        self.repo_btn = QPushButton(about_info.REPOSITORY_LABEL)
        self.repo_btn.clicked.connect(
            lambda: QDesktopServices.openUrl(QUrl(about_info.REPOSITORY_URL))
        )
        repo_url_lbl = QLabel(about_info.REPOSITORY_URL)
        repo_url_lbl.setProperty("role", "mono")
        repo_row.addWidget(self.repo_btn)
        repo_row.addWidget(repo_url_lbl, 1)
        c_lay.addLayout(repo_row)

        socials_row = QHBoxLayout()
        socials_row.setSpacing(8)
        for social in about_info.CREATOR_SOCIALS:
            is_link = social.url.startswith(("http://", "https://", "mailto:"))
            btn = QPushButton(social.label if is_link else f"{social.label} ({social.url})")
            btn.setToolTip(f"{social.handle} ({social.url})" if is_link else social.url)
            if is_link:
                btn.clicked.connect(lambda _=False, u=social.url: QDesktopServices.openUrl(QUrl(u)))
            else:
                btn.setEnabled(False)
            socials_row.addWidget(btn)
        socials_row.addStretch(1)
        c_lay.addLayout(socials_row)
        layout.addWidget(creator_card)

        # 4. Installation / Uninstallation Hub Card
        cleanup_card = QFrame()
        cleanup_card.setProperty("card", True)
        u_lay = QVBoxLayout(cleanup_card)
        u_lay.setContentsMargins(24, 20, 24, 20)
        u_lay.setSpacing(12)

        u_title = QLabel("Installation & Uninstallation")
        u_title.setProperty("role", "subtitle")
        u_lay.addWidget(u_title)

        # Separate App Filesize vs Downloaded Models & Packs Filesize
        size_row = QHBoxLayout()
        size_row.setSpacing(12)

        app_size_box = QFrame()
        app_size_box.setProperty("subCard", True)
        as_lay = QVBoxLayout(app_size_box)
        as_lay.setContentsMargins(12, 8, 12, 8)
        as_lbl = QLabel("App Filesize")
        as_lbl.setProperty("role", "muted")
        self.app_size_val = QLabel("0 B")
        self.app_size_val.setProperty("role", "mono")
        as_lay.addWidget(as_lbl)
        as_lay.addWidget(self.app_size_val)

        models_size_box = QFrame()
        models_size_box.setProperty("subCard", True)
        ms_lay = QVBoxLayout(models_size_box)
        ms_lay.setContentsMargins(12, 8, 12, 8)
        ms_lbl = QLabel("Downloaded Models & Packs")
        ms_lbl.setProperty("role", "muted")
        self.models_size_val = QLabel("0 B")
        self.models_size_val.setProperty("role", "mono")
        ms_lay.addWidget(ms_lbl)
        ms_lay.addWidget(self.models_size_val)

        size_row.addWidget(app_size_box, 1)
        size_row.addWidget(models_size_box, 1)
        u_lay.addLayout(size_row)

        reassurance = QLabel(
            "Install or remove speech models and offline translation packs individually or in groups. "
            "Your movies, generated .srt/.ass subtitles, VLC Media Player, "
            "and any pre-existing Python or system programs on your PC will NOT be touched."
        )
        reassurance.setWordWrap(True)
        reassurance.setProperty("role", "muted")
        u_lay.addWidget(reassurance)

        self.models_list_layout = QVBoxLayout()
        self.models_list_layout.setSpacing(8)
        u_lay.addLayout(self.models_list_layout)

        dl_row = QHBoxLayout()
        self.dl_progress = QProgressBar()
        self.dl_progress.setRange(0, 100)
        self.dl_progress.setVisible(False)
        self.dl_cancel_btn = QPushButton("Cancel Download")
        self.dl_cancel_btn.setProperty("accent", "danger")
        self.dl_cancel_btn.setProperty("compact", True)
        self.dl_cancel_btn.setVisible(False)
        self.dl_cancel_btn.clicked.connect(self._cancel_model_download)
        dl_row.addWidget(self.dl_progress, 1)
        dl_row.addWidget(self.dl_cancel_btn)
        u_lay.addLayout(dl_row)

        self.dl_status_lbl = QLabel("")
        self.dl_status_lbl.setProperty("role", "muted")
        self.dl_status_lbl.setVisible(False)
        u_lay.addWidget(self.dl_status_lbl)

        self.dl_eta_lbl = QLabel("")
        self.dl_eta_lbl.setProperty("role", "mono")
        self.dl_eta_lbl.setVisible(False)
        u_lay.addWidget(self.dl_eta_lbl)

        # Spaced bottom action bar
        u_btns = QHBoxLayout()
        u_btns.setSpacing(12)
        self.group_uninstall_btn = QPushButton("Uninstall Selected (0)")
        self.group_uninstall_btn.setEnabled(False)
        self.group_uninstall_btn.clicked.connect(self._on_group_uninstall_clicked)

        self.clear_cache_btn = QPushButton("Clear Downloaded Models && Cache...")
        self.clear_cache_btn.clicked.connect(self._on_clear_models_clicked)

        self.uninstall_btn = QPushButton("Uninstall Subtitle Generator...")
        self.uninstall_btn.setProperty("accent", "danger")
        self.uninstall_btn.clicked.connect(self._on_uninstall_clicked)

        u_btns.addWidget(self.group_uninstall_btn)
        u_btns.addWidget(self.clear_cache_btn)
        u_btns.addStretch(1)
        u_btns.addSpacing(24)
        u_btns.addWidget(self.uninstall_btn)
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
        """Refresh the live App/Models filesizes and the individual/group model list."""
        plan = inspect_uninstall_targets()
        self.app_size_val.setText(format_bytes(plan.app_runtime_bytes))
        self.models_size_val.setText(format_bytes(plan.models_bytes))
        self._rebuild_models_management_list()

    def _rebuild_models_management_list(self) -> None:
        while self.models_list_layout.count():
            item = self.models_list_layout.takeAt(0)
            w = item.widget()
            if w:
                w.deleteLater()
        self._model_checks.clear()
        self._argos_checks.clear()
        self._row_action_buttons.clear()

        installed_models = self.model_manager.installed_models()
        profile = detect_hardware()
        sys_info = probe_system(self.model_manager.cache_dir)

        for spec in list_model_specs():
            self.models_list_layout.addWidget(
                self._build_model_row(spec, spec.name in installed_models, sys_info, profile)
            )

        self.models_list_layout.addWidget(self._build_argos_row())
        self._update_group_uninstall_button()

    def _build_model_row(self, spec: ModelSpec, is_inst: bool, sys_info, profile) -> QFrame:
        row = QFrame()
        row.setProperty("subCard", True)
        lay = QHBoxLayout(row)
        lay.setContentsMargins(12, 8, 12, 8)
        lay.setSpacing(10)

        cb = QCheckBox()
        cb.setEnabled(is_inst)
        cb.toggled.connect(self._update_group_uninstall_button)
        self._model_checks[spec.name] = cb
        lay.addWidget(cb)

        icon_lbl = QLabel(spec.icon or "⚖")
        icon_lbl.setFixedSize(28, 28)
        icon_lbl.setAlignment(Qt.AlignmentFlag.AlignCenter)
        icon_lbl.setProperty("badge", "pill")
        lay.addWidget(icon_lbl)

        col = QVBoxLayout()
        col.setSpacing(3)
        top = QHBoxLayout()
        top.setSpacing(10)
        name_lbl = QLabel(spec.display_name or spec.name)
        name_lbl.setProperty("role", "subtitle")
        tier_pill = QLabel("Basic Default" if spec.tier == "basic" else "Enhanced")
        tier_pill.setProperty("badge", "pill")
        size_pill = QLabel(f"~{spec.download_mb} MB")
        size_pill.setProperty("badge", "pill")
        top.addWidget(name_lbl)
        top.addSpacing(4)
        top.addWidget(tier_pill, 0, Qt.AlignmentFlag.AlignVCenter)
        top.addWidget(size_pill, 0, Qt.AlignmentFlag.AlignVCenter)
        top.addStretch(1)

        verdict = validate_model_for_device(spec, sys_info, profile, for_download=True)
        if is_inst:
            status_txt = "Installed ✓"
        elif verdict.is_blocked:
            status_txt = f"Locked — {verdict.summary}"
        else:
            status_txt = spec.purpose or spec.description
        sub_lbl = QLabel(status_txt)
        sub_lbl.setWordWrap(True)
        sub_lbl.setProperty("role", "muted")
        col.addLayout(top)
        col.addWidget(sub_lbl)
        lay.addLayout(col, 1)

        if is_inst:
            btn = QPushButton("Uninstall")
            btn.setProperty("accent", "danger")
            btn.setProperty("compact", True)
            btn.setEnabled(not self.is_busy())
            btn.clicked.connect(lambda _=False, n=spec.name: self._on_uninstall_single_model(n))
            self._row_action_buttons.append(btn)
        elif verdict.is_blocked:
            btn = QPushButton("Locked")
            btn.setProperty("compact", True)
            btn.setEnabled(False)
            btn.setToolTip(verdict.summary)
        else:
            btn = QPushButton("Install")
            btn.setProperty("accent", "primary")
            btn.setProperty("compact", True)
            btn.setEnabled(not self.is_busy())
            btn.clicked.connect(lambda _=False, n=spec.name: self._on_install_model(n))
            self._row_action_buttons.append(btn)
        lay.addWidget(btn)
        return row

    def _build_argos_row(self) -> QFrame:
        row = QFrame()
        row.setProperty("subCard", True)
        lay = QVBoxLayout(row)
        lay.setContentsMargins(12, 10, 12, 10)
        lay.setSpacing(6)

        hdr = QHBoxLayout()
        title = QLabel("🌐  Argos Offline Translation Packs (.argosmodel)")
        title.setProperty("role", "subtitle")
        import_btn = QPushButton("Import .argosmodel...")
        import_btn.setProperty("compact", True)
        import_btn.clicked.connect(self._import_argos_pack)
        mgr_btn = QPushButton("Manage Translation Packs...")
        mgr_btn.setProperty("compact", True)
        mgr_btn.clicked.connect(self._open_pack_manager)
        hdr.addWidget(title, 1)
        hdr.addWidget(import_btn)
        hdr.addWidget(mgr_btn)
        lay.addLayout(hdr)

        pkgs = self.translator.list_installed_packages()
        if not pkgs:
            empty = QLabel("No offline translation packs installed yet.")
            empty.setProperty("role", "muted")
            lay.addWidget(empty)
        else:
            for from_code, to_code, label in pkgs:
                p_row = QHBoxLayout()
                cb = QCheckBox(label)
                cb.toggled.connect(self._update_group_uninstall_button)
                self._argos_checks[(from_code, to_code)] = cb
                u_btn = QPushButton("Uninstall")
                u_btn.setProperty("accent", "danger")
                u_btn.setProperty("compact", True)
                u_btn.clicked.connect(
                    lambda _=False, f=from_code, t=to_code, lb=label: self._on_uninstall_argos_pack(f, t, lb)
                )
                p_row.addWidget(cb, 1)
                p_row.addWidget(u_btn)
                lay.addLayout(p_row)
        return row

    def _update_group_uninstall_button(self) -> None:
        count = sum(1 for cb in self._model_checks.values() if cb.isChecked()) + sum(
            1 for cb in self._argos_checks.values() if cb.isChecked()
        )
        self.group_uninstall_btn.setText(f"Uninstall Selected ({count})")
        self.group_uninstall_btn.setEnabled(count > 0 and not self.is_busy())

    def is_busy(self) -> bool:
        return self._dl_worker is not None and self._dl_worker.isRunning()

    def cancel_and_wait(self, timeout_ms: int = 3_000) -> None:
        if self._dl_worker is not None and self._dl_worker.isRunning():
            self._dl_worker.request_cancel()
            self._dl_worker.wait(timeout_ms)
        self._stop_dl_ui()

    def _set_controls_locked(self, locked: bool) -> None:
        for btn in self._row_action_buttons:
            btn.setEnabled(not locked)
        for cb in self._model_checks.values():
            if locked:
                cb.setEnabled(False)
        for cb in self._argos_checks.values():
            cb.setEnabled(not locked)
        self.clear_cache_btn.setEnabled(not locked)
        self.uninstall_btn.setEnabled(not locked)
        self._update_group_uninstall_button()

    def _on_install_model(self, model_name: str) -> None:
        if self.is_busy():
            return
        self._dl_model_name = model_name
        self._dl_eta = EtaEstimator()
        self._dl_stage_msg = f"Connecting & starting download for {model_name}..."
        self._spinner_idx = 0
        self.dl_progress.setVisible(True)
        self.dl_progress.setRange(0, 0)
        self.dl_cancel_btn.setVisible(True)
        self.dl_cancel_btn.setEnabled(True)
        self.dl_cancel_btn.setText("Cancel Download")
        self.dl_status_lbl.setVisible(True)
        self.dl_eta_lbl.setVisible(True)
        self.dl_eta_lbl.setText("Elapsed: 0s  •  Waiting for data stream to estimate finish time...")
        self._set_controls_locked(True)
        self._dl_anim_timer.start()
        self._tick_dl_animation()
        self.busy_status_changed.emit(True, f"Downloading {model_name}...")

        self._dl_worker = ModelDownloadWorker(
            model_name=model_name,
            model_manager=self.model_manager,
            parent=self,
        )
        self._dl_worker.progress_update.connect(self.apply_download_update)
        self._dl_worker.finished_ok.connect(self._on_dl_finished)
        self._dl_worker.failed.connect(self._on_dl_failed)
        self._dl_worker.cancelled.connect(self._on_dl_cancelled)
        self._dl_worker.start()

    def _cancel_model_download(self) -> None:
        if not self.is_busy() or self._dl_worker is None:
            return
        model_label = self._dl_model_name or self._dl_worker.model_name
        answer = QMessageBox.question(
            self,
            "Cancel Model Download?",
            f"Are you sure you want to cancel downloading '{model_label}'?\n\n"
            "Stopping now will abort the installation.",
            QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.No,
            QMessageBox.StandardButton.No,
        )
        if answer != QMessageBox.StandardButton.Yes:
            return
        self.dl_cancel_btn.setEnabled(False)
        self.dl_cancel_btn.setText("Cancelling...")
        self._dl_worker.request_cancel()
        self._dl_stage_msg = "Cancelling download..."
        self._tick_dl_animation()

    def _tick_dl_animation(self) -> None:
        glyph = self._spinner_frames[self._spinner_idx % len(self._spinner_frames)]
        self._spinner_idx += 1
        elapsed_str = format_duration_short(self._dl_eta.elapsed_total) if self._dl_eta else "0s"
        self.dl_status_lbl.setText(f"{glyph}  {self._dl_stage_msg}  (Elapsed: {elapsed_str})")
        if self.dl_progress.maximum() == 0:
            self.dl_eta_lbl.setText(
                f"Elapsed: {elapsed_str}  •  Waiting for data stream to estimate finish time..."
            )

    def apply_download_update(self, upd: ModelDownloadUpdate) -> None:
        """Apply byte-level progress update to the moving progress bar and live download ETA."""
        if self._dl_eta is None:
            self._dl_eta = EtaEstimator()
        self._dl_model_name = upd.model_name
        self._dl_stage_msg = upd.message
        elapsed_str = format_duration_short(self._dl_eta.elapsed_total)

        self.dl_progress.setVisible(True)
        self.dl_status_lbl.setVisible(True)
        self.dl_eta_lbl.setVisible(True)

        if upd.fraction is None:
            self.dl_progress.setRange(0, 0)
            self.dl_eta_lbl.setText(
                f"Elapsed: {elapsed_str}  •  Waiting for data stream to estimate finish time..."
            )
            self.busy_status_changed.emit(True, f"Downloading {upd.model_name}...")
        else:
            if self.dl_progress.maximum() == 0:
                self.dl_progress.setRange(0, 100)
            pct = max(0, min(100, int(round(upd.fraction * 100))))
            self.dl_progress.setValue(pct)

            snap = self._dl_eta.update(upd.downloaded_mb, upd.total_mb)
            parts = [f"Elapsed: {elapsed_str}"]
            if snap.speed_x is not None and snap.speed_x > 0.01:
                parts.append(f"{snap.speed_x:.1f} MB/s")
            if snap.remaining_sec is not None:
                parts.append(f"Est. remaining: ~{format_duration_short(snap.remaining_sec)}")
            if snap.eta_clock:
                parts.append(f"Est. finish: {snap.eta_clock}")
            self.dl_eta_lbl.setText("  •  ".join(parts))
            self.busy_status_changed.emit(True, f"Downloading {upd.model_name} {pct}%")

        self._tick_dl_animation()

    def _stop_dl_ui(self) -> None:
        self._dl_anim_timer.stop()
        self.dl_progress.setRange(0, 100)
        self.dl_progress.setValue(0)
        self.dl_progress.setVisible(False)
        self.dl_cancel_btn.setEnabled(True)
        self.dl_cancel_btn.setText("Cancel Download")
        self.dl_cancel_btn.setVisible(False)
        self.dl_eta_lbl.setVisible(False)
        self._set_controls_locked(False)
        self.busy_status_changed.emit(False, "")

    def _on_dl_finished(self, model_name: str) -> None:
        elapsed_str = format_duration_short(self._dl_eta.elapsed_total) if self._dl_eta else "0s"
        self._stop_dl_ui()
        self.dl_status_lbl.setVisible(True)
        self.dl_status_lbl.setText(f"Installed {model_name} ✓  (Completed in {elapsed_str})")
        self.refresh_storage_summary()
        self.download_completed.emit(model_name)

    def _on_dl_failed(self, err: str) -> None:
        self._stop_dl_ui()
        self.dl_status_lbl.setVisible(True)
        self.dl_status_lbl.setText(err)
        self.refresh_storage_summary()
        QMessageBox.warning(self, "Model Download", err)

    def _on_dl_cancelled(self) -> None:
        self._stop_dl_ui()
        self.dl_status_lbl.setVisible(True)
        self.dl_status_lbl.setText("Model download cancelled.")
        self.refresh_storage_summary()

    def _prompt_basic_model_uninstall(self, has_optional_items: bool, model_label: str = "this speech model") -> str:
        """Prompt user to uninstall the entire app when removing the last installed speech model."""
        box = QMessageBox(self)
        box.setWindowTitle("Speech Model Required")
        box.setIcon(QMessageBox.Icon.Warning)
        box.setText(
            f"Removing {model_label} will leave Subtitle Generator with no installed speech model."
        )
        box.setInformativeText(
            "Without at least one offline speech model, the app cannot transcribe audio. "
            "Would you like to uninstall the entire app instead?"
        )
        app_btn = box.addButton("Uninstall Entire App...", QMessageBox.ButtonRole.AcceptRole)
        opt_btn = (
            box.addButton("Remove Extra Models Only", QMessageBox.ButtonRole.ActionRole)
            if has_optional_items
            else None
        )
        box.addButton("Keep Model", QMessageBox.ButtonRole.RejectRole)
        box.exec()
        clicked = box.clickedButton()
        if clicked is app_btn:
            return "uninstall_app"
        if opt_btn is not None and clicked is opt_btn:
            return "optional_only"
        return "cancel"

    def _on_uninstall_single_model(self, model_name: str) -> None:
        installed = self.model_manager.installed_models()
        remaining_after = installed - {model_name}
        spec = MODEL_CATALOG.get(model_name)
        is_last_model = len(remaining_after) == 0 and (
            model_name in installed or (spec is not None and spec.is_initial_default)
        )
        if is_last_model:
            label = spec.display_name if spec and spec.display_name else model_name
            choice = self._prompt_basic_model_uninstall(has_optional_items=False, model_label=label)
            if choice == "uninstall_app":
                self._on_uninstall_clicked()
            return
        reply = QMessageBox.question(
            self,
            "Uninstall Model",
            f"Remove {model_name} from Subtitle Generator's local cache?",
            QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.No,
            QMessageBox.StandardButton.No,
        )
        if reply == QMessageBox.StandardButton.Yes:
            self.model_manager.delete_model(model_name)
            self.refresh_storage_summary()

    def _on_uninstall_argos_pack(self, from_code: str, to_code: str, label: str) -> None:
        reply = QMessageBox.question(
            self,
            "Uninstall Translation Pack",
            f"Remove offline translation pack '{label}'?",
            QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.No,
            QMessageBox.StandardButton.No,
        )
        if reply == QMessageBox.StandardButton.Yes:
            self.translator.uninstall_package(from_code, to_code)
            self.refresh_storage_summary()

    def _on_group_uninstall_clicked(self) -> None:
        selected_models = [n for n, cb in self._model_checks.items() if cb.isChecked()]
        selected_argos = [pair for pair, cb in self._argos_checks.items() if cb.isChecked()]
        if not selected_models and not selected_argos:
            return

        installed = self.model_manager.installed_models()
        remaining_after = installed - set(selected_models)
        leaves_no_models = bool(selected_models) and len(remaining_after) == 0

        if leaves_no_models:
            keep_model = "small" if "small" in selected_models else selected_models[0]
            optional_models = [n for n in selected_models if n != keep_model]
            has_opt = bool(optional_models or selected_argos)
            choice = self._prompt_basic_model_uninstall(
                has_optional_items=has_opt,
                model_label="all installed speech models",
            )
            if choice == "uninstall_app":
                self._on_uninstall_clicked()
                return
            if choice != "optional_only":
                return
            selected_models = optional_models

        for name in selected_models:
            self.model_manager.delete_model(name)
        for from_code, to_code in selected_argos:
            self.translator.uninstall_package(from_code, to_code)
        self.refresh_storage_summary()

    def _import_argos_pack(self) -> None:
        chosen, _ = QFileDialog.getOpenFileName(
            self,
            "Import Offline Argos Language Pack",
            "",
            "Argos Model (*.argosmodel)",
        )
        if not chosen:
            return
        try:
            self.translator.install_package_from_file(chosen)
            self.refresh_storage_summary()
        except Exception as exc:
            QMessageBox.warning(self, "Import Failed", str(exc))

    def _open_pack_manager(self) -> None:
        OfflinePackManagerDialog(self.translator, self).exec()
        self.refresh_storage_summary()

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
