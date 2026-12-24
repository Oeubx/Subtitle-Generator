"""Supporting dialogs: Folder Setup, Keyboard Shortcuts, Offline Pack Manager, Shift Time, Translate."""

from __future__ import annotations

from pathlib import Path

from PySide6.QtCore import Qt, QTimer
from PySide6.QtGui import QCloseEvent
from PySide6.QtWidgets import (
    QButtonGroup,
    QCheckBox,
    QComboBox,
    QDialog,
    QDialogButtonBox,
    QFileDialog,
    QFormLayout,
    QFrame,
    QHeaderView,
    QHBoxLayout,
    QLabel,
    QLineEdit,
    QListWidget,
    QMessageBox,
    QProgressBar,
    QPushButton,
    QRadioButton,
    QScrollArea,
    QSpinBox,
    QTableWidget,
    QTableWidgetItem,
    QVBoxLayout,
    QWidget,
)

from subtitle_generator.core.glossary import ReplacementRule
from subtitle_generator.core.model_catalog import list_model_specs
from subtitle_generator.core.progress import (
    EtaEstimator,
    ModelDownloadUpdate,
    format_duration_short,
)
from subtitle_generator.core.settings import AppSettings
from subtitle_generator.services.hardware import HardwareProfile, detect_hardware
from subtitle_generator.services.model_manager import ModelManager
from subtitle_generator.services.model_validation import (
    recommend_initial_model,
    validate_model_for_device,
)
from subtitle_generator.services.system_probe import SystemInfo, probe_system
from subtitle_generator.services.translator import OfflineTranslationService
from subtitle_generator.ui.workers import ModelDownloadWorker, PackInstallWorker


class FolderSetupDialog(QDialog):
    """Configures Video Source Folder, Subtitle Output Folder, and Save-Next-To-Video toggle."""

    def __init__(self, settings: AppSettings, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self.setWindowTitle("Folder References")
        self.setMinimumWidth(520)

        layout = QVBoxLayout(self)
        layout.setSpacing(12)

        intro = QLabel(
            "Choose where your movies/videos live (for quick 1-click picking) "
            "and where generated subtitle files should be saved."
        )
        intro.setWordWrap(True)
        intro.setProperty("role", "muted")
        layout.addWidget(intro)

        form = QFormLayout()
        form.setSpacing(10)

        # Video Source Folder
        vid_row = QHBoxLayout()
        self.video_dir_edit = QLineEdit(settings.video_source_dir)
        self.video_dir_edit.setPlaceholderText("e.g., C:\\Movies or D:\\Videos")
        vid_btn = QPushButton("Browse...")
        vid_btn.clicked.connect(self._browse_video_dir)
        vid_row.addWidget(self.video_dir_edit, 1)
        vid_row.addWidget(vid_btn)
        form.addRow("Video Source Folder:", vid_row)

        # Subtitle Output Folder
        out_row = QHBoxLayout()
        self.output_dir_edit = QLineEdit(settings.srt_output_dir)
        self.output_dir_edit.setPlaceholderText("e.g., C:\\Subtitles")
        out_btn = QPushButton("Browse...")
        out_btn.clicked.connect(self._browse_output_dir)
        out_row.addWidget(self.output_dir_edit, 1)
        out_row.addWidget(out_btn)
        form.addRow("Subtitle Output Folder:", out_row)

        layout.addLayout(form)

        self.save_next_checkbox = QCheckBox(
            "Save right next to the video file (auto-loads in VLC Media Player)"
        )
        self.save_next_checkbox.setChecked(settings.save_next_to_video)
        layout.addWidget(self.save_next_checkbox)

        buttons = QDialogButtonBox(QDialogButtonBox.StandardButton.Save | QDialogButtonBox.StandardButton.Cancel)
        save_btn = buttons.button(QDialogButtonBox.StandardButton.Save)
        if save_btn:
            save_btn.setProperty("accent", "primary")
        buttons.accepted.connect(self.accept)
        buttons.rejected.connect(self.reject)
        layout.addWidget(buttons)

    def _browse_video_dir(self) -> None:
        chosen = QFileDialog.getExistingDirectory(self, "Select Video Source Folder", self.video_dir_edit.text())
        if chosen:
            self.video_dir_edit.setText(chosen)

    def _browse_output_dir(self) -> None:
        chosen = QFileDialog.getExistingDirectory(self, "Select Subtitle Output Folder", self.output_dir_edit.text())
        if chosen:
            self.output_dir_edit.setText(chosen)

    def apply_to(self, settings: AppSettings) -> None:
        settings.video_source_dir = self.video_dir_edit.text().strip()
        settings.srt_output_dir = self.output_dir_edit.text().strip()
        settings.save_next_to_video = self.save_next_checkbox.isChecked()
        settings.first_run_completed = True


class ShortcutsDialog(QDialog):
    """Discreet keyboard shortcuts reference for video editors."""

    def __init__(self, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self.setWindowTitle("Keyboard Shortcuts")
        self.setMinimumWidth(420)

        layout = QVBoxLayout(self)
        layout.setSpacing(10)

        title = QLabel("Editor Shortcuts")
        title.setProperty("role", "subtitle")
        layout.addWidget(title)

        shortcuts = [
            ("Ctrl + S", "Save current subtitle file"),
            ("Ctrl + Z", "Undo last edit or auto-fix"),
            ("Ctrl + Y", "Redo"),
            ("Up / Down", "Select previous / next cue in Edit view"),
            ("Alt + Left / Right", "Nudge selected cue Earlier (-0.1s) / Later (+0.1s)"),
            ("Space", "Play / Pause video preview (when preview is open)"),
        ]
        form = QFormLayout()
        for key, desc in shortcuts:
            k_lbl = QLabel(key)
            k_lbl.setProperty("role", "mono")
            form.addRow(k_lbl, QLabel(desc))
        layout.addLayout(form)

        close_btn = QPushButton("Close")
        close_btn.clicked.connect(self._try_close_dialog)
        layout.addWidget(close_btn, alignment=Qt.AlignmentFlag.AlignRight)


class ShiftTimeDialog(QDialog):
    """Shift all cue timestamps forward or backward by a millisecond offset."""

    def __init__(self, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self.setWindowTitle("Shift All Timestamps")
        self.setMinimumWidth(360)

        layout = QVBoxLayout(self)
        info = QLabel("Shift every cue earlier (negative) or later (positive) in milliseconds.")
        info.setWordWrap(True)
        info.setProperty("role", "muted")
        layout.addWidget(info)

        self.delta_spin = QSpinBox()
        self.delta_spin.setRange(-3_600_000, 3_600_000)
        self.delta_spin.setSingleStep(100)
        self.delta_spin.setSuffix(" ms")
        layout.addWidget(self.delta_spin)

        buttons = QDialogButtonBox(QDialogButtonBox.StandardButton.Ok | QDialogButtonBox.StandardButton.Cancel)
        ok_btn = buttons.button(QDialogButtonBox.StandardButton.Ok)
        if ok_btn:
            ok_btn.setProperty("accent", "primary")
        buttons.accepted.connect(self.accept)
        buttons.rejected.connect(self.reject)
        layout.addWidget(buttons)

    @property
    def delta_ms(self) -> int:
        return int(self.delta_spin.value())


class TranslateDocumentDialog(QDialog):
    """Pick source and target offline Argos language packs to translate the active document."""

    def __init__(
        self,
        translator: OfflineTranslationService,
        parent: QWidget | None = None,
    ) -> None:
        super().__init__(parent)
        self.setWindowTitle("Offline Translate Subtitles")
        self.setMinimumWidth(420)
        self.translator = translator

        layout = QVBoxLayout(self)
        layout.setSpacing(10)

        langs = self.translator.list_installed_languages()
        self.from_combo = QComboBox()
        self.to_combo = QComboBox()
        for lang in langs:
            self.from_combo.addItem(f"{lang.name} ({lang.code})", lang.code)
            self.to_combo.addItem(f"{lang.name} ({lang.code})", lang.code)

        if not langs:
            warn = QLabel(
                "No offline Argos language packs installed yet. "
                "Open 'Offline Packs' to import an .argosmodel file or download packs once."
            )
            warn.setWordWrap(True)
            warn.setProperty("role", "muted")
            layout.addWidget(warn)

        form = QFormLayout()
        form.addRow("From Language:", self.from_combo)
        form.addRow("To Language:", self.to_combo)
        layout.addLayout(form)

        buttons = QDialogButtonBox(QDialogButtonBox.StandardButton.Ok | QDialogButtonBox.StandardButton.Cancel)
        ok_btn = buttons.button(QDialogButtonBox.StandardButton.Ok)
        if ok_btn:
            ok_btn.setText("Translate Offline")
            ok_btn.setProperty("accent", "primary")
            ok_btn.setEnabled(len(langs) >= 2)
        buttons.accepted.connect(self.accept)
        buttons.rejected.connect(self.reject)
        layout.addWidget(buttons)

    @property
    def from_code(self) -> str:
        return str(self.from_combo.currentData() or "en")

    @property
    def to_code(self) -> str:
        return str(self.to_combo.currentData() or "en")

    @property
    def target_name(self) -> str:
        raw = self.to_combo.currentText()
        return raw.split(" (")[0] if " (" in raw else raw


class OfflinePackManagerDialog(QDialog):
    """Manage local Whisper models and strictly offline Argos .argosmodel language packs."""

    def __init__(
        self,
        translator: OfflineTranslationService,
        parent: QWidget | None = None,
    ) -> None:
        super().__init__(parent)
        self.setWindowTitle("Offline Models & Language Packs")
        self.setMinimumSize(680, 540)
        self.translator = translator
        self.model_manager = ModelManager()
        self._worker: PackInstallWorker | None = None
        self._dl_worker: ModelDownloadWorker | None = None
        self._dl_eta: EtaEstimator | None = None
        self._dl_stage_msg: str = ""
        self._spinner_frames = ("⠋", "⠙", "⠹", "⠸", "⠼", "⠴", "⠦", "⠧", "⠇", "⠏")
        self._spinner_idx: int = 0
        self._dl_anim_timer = QTimer(self)
        self._dl_anim_timer.setInterval(120)
        self._dl_anim_timer.timeout.connect(self._tick_dl_animation)

        layout = QVBoxLayout(self)
        layout.setSpacing(10)

        lbl_whisper = QLabel("Speech Recognition Models (Basic Default vs. Optional Enhanced)")
        lbl_whisper.setProperty("role", "subtitle")
        layout.addWidget(lbl_whisper)

        self.model_table = QTableWidget(0, 5)
        self.model_table.setHorizontalHeaderLabels(["Model", "Tier", "Size", "Device Status", "Action"])
        self.model_table.verticalHeader().setVisible(False)
        self.model_table.setEditTriggers(QTableWidget.EditTrigger.NoEditTriggers)
        self.model_table.setSelectionMode(QTableWidget.SelectionMode.NoSelection)
        hdr = self.model_table.horizontalHeader()
        hdr.setSectionResizeMode(0, QHeaderView.ResizeMode.ResizeToContents)
        hdr.setSectionResizeMode(1, QHeaderView.ResizeMode.ResizeToContents)
        hdr.setSectionResizeMode(2, QHeaderView.ResizeMode.ResizeToContents)
        hdr.setSectionResizeMode(3, QHeaderView.ResizeMode.Stretch)
        hdr.setSectionResizeMode(4, QHeaderView.ResizeMode.ResizeToContents)
        self.model_table.setMinimumHeight(210)
        layout.addWidget(self.model_table)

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
        layout.addLayout(dl_row)

        self.dl_eta_lbl = QLabel("")
        self.dl_eta_lbl.setProperty("role", "mono")
        self.dl_eta_lbl.setVisible(False)
        layout.addWidget(self.dl_eta_lbl)

        lbl_argos = QLabel("Installed Offline Translation Languages (Argos Translate)")
        lbl_argos.setProperty("role", "subtitle")
        layout.addWidget(lbl_argos)

        self.lang_list = QListWidget()
        self.lang_list.setMaximumHeight(110)
        layout.addWidget(self.lang_list)

        btn_row = QHBoxLayout()
        self.import_btn = QPushButton("Import .argosmodel from File (Offline)")
        self.import_btn.setProperty("accent", "primary")
        self.import_btn.clicked.connect(self._import_local_pack)
        btn_row.addWidget(self.import_btn)
        btn_row.addStretch(1)
        layout.addLayout(btn_row)

        self.status_label = QLabel("")
        self.status_label.setProperty("role", "muted")
        layout.addWidget(self.status_label)

        close_btn = QPushButton("Close")
        close_btn.clicked.connect(self._try_close_dialog)
        layout.addWidget(close_btn, alignment=Qt.AlignmentFlag.AlignRight)

        self.refresh()

    def refresh(self) -> None:
        self.lang_list.clear()
        installed = self.translator.list_installed_languages()
        if not installed:
            self.lang_list.addItem("No offline language packs installed yet.")
        else:
            for lang in installed:
                self.lang_list.addItem(f"{lang.name} ({lang.code})")

        specs = list_model_specs()
        profile = detect_hardware()
        sys_info = probe_system(self.model_manager.cache_dir)
        installed_models = self.model_manager.installed_models()

        self.model_table.setRowCount(len(specs))
        for row, spec in enumerate(specs):
            is_inst = spec.name in installed_models
            verdict = validate_model_for_device(spec, sys_info, profile, for_download=True)

            self.model_table.setItem(row, 0, QTableWidgetItem(spec.name))
            self.model_table.setItem(row, 1, QTableWidgetItem("Basic" if spec.tier == "basic" else "Enhanced"))
            self.model_table.setItem(row, 2, QTableWidgetItem(f"~{spec.download_mb} MB"))

            if is_inst:
                status_txt = "Installed ✓"
            elif verdict.is_blocked:
                status_txt = f"Locked — {verdict.summary}"
            elif verdict.status == "warn":
                status_txt = f"Available (CPU slow) — {verdict.summary}"
            else:
                status_txt = "Available to Download"
            status_item = QTableWidgetItem(status_txt)
            status_item.setToolTip(status_txt)
            self.model_table.setItem(row, 3, status_item)

            if is_inst:
                act_btn = QPushButton("Remove")
                act_btn.setProperty("accent", "danger")
                act_btn.setProperty("compact", True)
                act_btn.clicked.connect(lambda _=False, n=spec.name: self._delete_model(n))
            else:
                act_btn = QPushButton("Locked" if verdict.is_blocked else "Download")
                act_btn.setProperty("compact", True)
                if not verdict.is_blocked:
                    act_btn.setProperty("accent", "primary")
                    act_btn.clicked.connect(lambda _=False, n=spec.name: self._download_model(n))
                else:
                    act_btn.setEnabled(False)
                    act_btn.setToolTip(verdict.summary)
            self.model_table.setCellWidget(row, 4, act_btn)

    def _download_model(self, model_name: str) -> None:
        if self._dl_worker is not None and self._dl_worker.isRunning():
            return
        self._dl_eta = EtaEstimator()
        self._dl_stage_msg = f"Connecting & starting download for {model_name}..."
        self._spinner_idx = 0
        self.dl_progress.setVisible(True)
        self.dl_progress.setRange(0, 0)
        self.dl_cancel_btn.setVisible(True)
        self.dl_cancel_btn.setEnabled(True)
        self.dl_cancel_btn.setText("Cancel Download")
        self.dl_eta_lbl.setVisible(True)
        self.dl_eta_lbl.setText("Elapsed: 0s  •  Waiting for data stream to estimate finish time...")
        self._dl_anim_timer.start()
        self._tick_dl_animation()

        self._dl_worker = ModelDownloadWorker(
            model_name=model_name,
            model_manager=self.model_manager,
            parent=self,
        )
        self._dl_worker.progress_update.connect(self.apply_download_update)
        self._dl_worker.finished_ok.connect(self._on_dl_ok)
        self._dl_worker.failed.connect(self._on_dl_fail)
        self._dl_worker.cancelled.connect(self._on_dl_cancelled)
        self._dl_worker.start()

    def _cancel_model_download(self) -> None:
        if self._dl_worker is None or not self._dl_worker.isRunning():
            return
        answer = QMessageBox.question(
            self,
            "Cancel Model Download?",
            f"Are you sure you want to cancel downloading '{self._dl_worker.model_name}'?\n\n"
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
        self.status_label.setText(f"{glyph}  {self._dl_stage_msg}  (Elapsed: {elapsed_str})")

    def apply_download_update(self, upd: ModelDownloadUpdate) -> None:
        if self._dl_eta is None:
            self._dl_eta = EtaEstimator()
        self._dl_stage_msg = upd.message
        elapsed_str = format_duration_short(self._dl_eta.elapsed_total)
        self.dl_eta_lbl.setVisible(True)
        if upd.fraction is None:
            self.dl_progress.setRange(0, 0)
            self.dl_eta_lbl.setText(
                f"Elapsed: {elapsed_str}  •  Waiting for data stream to estimate finish time..."
            )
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
        self._tick_dl_animation()

    def _reset_dl_ui(self) -> None:
        self._dl_anim_timer.stop()
        self.dl_progress.setRange(0, 100)
        self.dl_progress.setValue(0)
        self.dl_progress.setVisible(False)
        self.dl_cancel_btn.setEnabled(True)
        self.dl_cancel_btn.setText("Cancel Download")
        self.dl_cancel_btn.setVisible(False)
        self.dl_eta_lbl.setVisible(False)

    def _on_dl_ok(self, model_name: str) -> None:
        self._reset_dl_ui()
        self.status_label.setText(f"Installed offline model: {model_name} ✓")
        self.refresh()

    def _on_dl_fail(self, err: str) -> None:
        self._reset_dl_ui()
        self.status_label.setText("")
        QMessageBox.warning(self, "Download Failed", err)

    def _on_dl_cancelled(self) -> None:
        self._reset_dl_ui()
        self.status_label.setText("Download cancelled.")
        self.refresh()

    def _confirm_abort_active_download(self) -> bool:
        if self._dl_worker is None or not self._dl_worker.isRunning():
            return True
        answer = QMessageBox.question(
            self,
            "Model Download In Progress",
            f"'{self._dl_worker.model_name}' is currently downloading.\n\n"
            "Cancel the download and close this window?",
            QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.No,
            QMessageBox.StandardButton.No,
        )
        if answer != QMessageBox.StandardButton.Yes:
            return False
        self._dl_worker.request_cancel()
        self._dl_worker.wait(3_000)
        self._reset_dl_ui()
        return True

    def _try_close_dialog(self) -> None:
        if self._confirm_abort_active_download():
            self.accept()

    def reject(self) -> None:  # noqa: D401
        if self._confirm_abort_active_download():
            super().reject()

    def closeEvent(self, event: QCloseEvent) -> None:  # noqa: N802
        if not self._confirm_abort_active_download():
            event.ignore()
            return
        super().closeEvent(event)

    def _delete_model(self, model_name: str) -> None:
        if self.model_manager.delete_model(model_name):
            self.status_label.setText(f"Removed cached model: {model_name}")
            self.refresh()

    def _import_local_pack(self) -> None:
        chosen, _ = QFileDialog.getOpenFileName(
            self,
            "Select Offline Argos Language Pack",
            "",
            "Argos Model (*.argosmodel)",
        )
        if not chosen:
            return
        self.import_btn.setEnabled(False)
        self.status_label.setText(f"Installing {Path(chosen).name}...")
        self._worker = PackInstallWorker(local_file=Path(chosen), translator=self.translator, parent=self)
        self._worker.finished_ok.connect(self._on_install_ok)
        self._worker.failed.connect(self._on_install_fail)
        self._worker.start()

    def _on_install_ok(self, message: str) -> None:
        self.import_btn.setEnabled(True)
        self.status_label.setText(message)
        self.refresh()

    def _on_install_fail(self, err: str) -> None:
        self.import_btn.setEnabled(True)
        self.status_label.setText("")
        QMessageBox.warning(self, "Install Failed", err)


class FindReplaceDialog(QDialog):
    """Find and replace words across all cues, with option to remember the rule for future runs."""

    def __init__(self, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self.setWindowTitle("Find & Replace in Subtitles")
        self.setMinimumWidth(420)

        layout = QVBoxLayout(self)
        layout.setSpacing(10)

        form = QFormLayout()
        self.find_edit = QLineEdit()
        self.find_edit.setPlaceholderText("e.g., adventures")
        self.replace_edit = QLineEdit()
        self.replace_edit.setPlaceholderText("e.g., Avengers")
        form.addRow("Find:", self.find_edit)
        form.addRow("Replace with:", self.replace_edit)
        layout.addLayout(form)

        self.whole_word_cb = QCheckBox("Whole word only")
        self.whole_word_cb.setChecked(True)
        self.match_case_cb = QCheckBox("Match exact case")
        self.remember_cb = QCheckBox("Remember this correction for future subtitles")
        self.remember_cb.setChecked(True)
        layout.addWidget(self.whole_word_cb)
        layout.addWidget(self.match_case_cb)
        layout.addWidget(self.remember_cb)

        buttons = QDialogButtonBox(QDialogButtonBox.StandardButton.Ok | QDialogButtonBox.StandardButton.Cancel)
        ok_btn = buttons.button(QDialogButtonBox.StandardButton.Ok)
        if ok_btn:
            ok_btn.setText("Replace All")
            ok_btn.setProperty("accent", "primary")
        buttons.accepted.connect(self.accept)
        buttons.rejected.connect(self.reject)
        layout.addWidget(buttons)

    def to_rule(self) -> ReplacementRule:
        return ReplacementRule(
            find=self.find_edit.text().strip(),
            replace=self.replace_edit.text().strip(),
            whole_word=self.whole_word_cb.isChecked(),
            match_case=self.match_case_cb.isChecked(),
        )

    @property
    def remember_rule(self) -> bool:
        return self.remember_cb.isChecked()


class UninstallConfirmDialog(QDialog):
    """Explicit confirmation dialog listing every app-owned folder and size to remove."""

    def __init__(self, plan, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        from subtitle_generator.services.uninstaller import format_bytes

        self.plan = plan
        self.setWindowTitle("Uninstall Subtitle Generator")
        self.setMinimumWidth(520)

        layout = QVBoxLayout(self)
        layout.setSpacing(12)

        intro = QLabel(
            "Select which Subtitle Generator-owned items to remove. "
            "Your movies, generated .srt/.ass subtitles, VLC Media Player, "
            "and any pre-existing Python or system programs will NOT be touched."
        )
        intro.setWordWrap(True)
        layout.addWidget(intro)

        self._checks: list[tuple[QCheckBox, object]] = []
        for target in plan.targets:
            if not target.exists:
                continue
            size_str = format_bytes(target.size_bytes)
            cb = QCheckBox(f"{target.label} ({size_str})\n{target.path}")
            cb.setChecked(target.default_selected)
            layout.addWidget(cb)
            self._checks.append((cb, target))

        if not self._checks:
            empty = QLabel("No app-owned data or downloaded models were found on disk.")
            empty.setProperty("role", "muted")
            layout.addWidget(empty)

        buttons = QDialogButtonBox(QDialogButtonBox.StandardButton.Ok | QDialogButtonBox.StandardButton.Cancel)
        ok_btn = buttons.button(QDialogButtonBox.StandardButton.Ok)
        if ok_btn:
            ok_btn.setText("Uninstall Selected")
            ok_btn.setProperty("accent", "danger")
        buttons.accepted.connect(self.accept)
        buttons.rejected.connect(self.reject)
        layout.addWidget(buttons)

    def selected_targets(self) -> list:
        """Return only the targets checked by the user."""
        return [target for cb, target in self._checks if cb.isChecked()]


class InitialModelSetupDialog(QDialog):
    """First-run onboarding dialog asking which Whisper model to install first based on storage & graphics."""

    def __init__(
        self,
        *,
        model_manager: ModelManager | None = None,
        system_info: SystemInfo | None = None,
        hardware_profile: HardwareProfile | None = None,
        parent: QWidget | None = None,
    ) -> None:
        super().__init__(parent)
        self.setWindowTitle("Welcome — Choose Your Initial Speech Model")
        self.setMinimumSize(680, 620)
        self.model_manager = model_manager or ModelManager()
        self.hardware_profile = hardware_profile or detect_hardware()
        self.system_info = system_info or probe_system(self.model_manager.cache_dir)
        self.recommendation = recommend_initial_model(self.system_info, self.hardware_profile)
        self.installed_model: str = ""
        self._dl_worker: ModelDownloadWorker | None = None
        self._dl_eta: EtaEstimator | None = None
        self._dl_stage_msg: str = ""
        self._spinner_frames = ("⠋", "⠙", "⠹", "⠸", "⠼", "⠴", "⠦", "⠧", "⠇", "⠏")
        self._spinner_idx: int = 0
        self._dl_anim_timer = QTimer(self)
        self._dl_anim_timer.setInterval(120)
        self._dl_anim_timer.timeout.connect(self._tick_dl_animation)
        self._radio_buttons: dict[str, QRadioButton] = {}
        self._radio_group = QButtonGroup(self)

        layout = QVBoxLayout(self)
        layout.setContentsMargins(20, 18, 20, 18)
        layout.setSpacing(12)

        title = QLabel("Choose Your Initial Offline Speech Model")
        title.setProperty("role", "title")
        layout.addWidget(title)

        intro = QLabel(
            "Subtitle Generator runs 100% offline. Pick which speech recognition model to "
            "install first—we checked your device storage and graphics to highlight the best fit."
        )
        intro.setWordWrap(True)
        intro.setProperty("role", "muted")
        layout.addWidget(intro)

        # Detected Device Storage & Graphics Card
        hw_card = QFrame()
        hw_card.setProperty("subCard", True)
        hw_lay = QVBoxLayout(hw_card)
        hw_lay.setContentsMargins(14, 10, 14, 10)
        hw_lay.setSpacing(4)

        self.graphics_lbl = QLabel(f"Graphics: {self.recommendation.graphics_summary}")
        self.graphics_lbl.setProperty("role", "mono")
        self.graphics_lbl.setWordWrap(True)
        self.storage_lbl = QLabel(f"Storage:  {self.recommendation.storage_summary}")
        self.storage_lbl.setProperty("role", "mono")
        self.ram_lbl = QLabel(f"Memory:   {self.recommendation.ram_summary}")
        self.ram_lbl.setProperty("role", "mono")

        rec_spec = next(
            (s for s in list_model_specs() if s.name == self.recommendation.recommended_model),
            None,
        )
        rec_name = rec_spec.display_name if rec_spec else self.recommendation.recommended_model
        rec_mb = rec_spec.download_mb if rec_spec else 480
        self.recommendation_lbl = QLabel(
            f"★ Recommended for your device: {rec_name} (~{rec_mb} MB) — {self.recommendation.reason}"
        )
        self.recommendation_lbl.setWordWrap(True)

        hw_lay.addWidget(self.graphics_lbl)
        hw_lay.addWidget(self.storage_lbl)
        hw_lay.addWidget(self.ram_lbl)
        hw_lay.addSpacing(4)
        hw_lay.addWidget(self.recommendation_lbl)
        layout.addWidget(hw_card)

        # Scrollable Model Picker Cards
        scroll = QScrollArea()
        scroll.setWidgetResizable(True)
        inner = QWidget()
        list_lay = QVBoxLayout(inner)
        list_lay.setContentsMargins(2, 2, 6, 2)
        list_lay.setSpacing(8)

        for spec in list_model_specs():
            verdict = self.recommendation.verdicts[spec.name]
            is_rec = spec.name == self.recommendation.recommended_model

            card = QFrame()
            card.setProperty("subCard", True)
            c_lay = QHBoxLayout(card)
            c_lay.setContentsMargins(12, 8, 12, 8)
            c_lay.setSpacing(10)

            rb = QRadioButton()
            rb.setEnabled(not verdict.is_blocked)
            if is_rec and not verdict.is_blocked:
                rb.setChecked(True)
            self._radio_group.addButton(rb)
            self._radio_buttons[spec.name] = rb
            c_lay.addWidget(rb)

            icon_lbl = QLabel(spec.icon or "⚖")
            icon_lbl.setFixedSize(28, 28)
            icon_lbl.setAlignment(Qt.AlignmentFlag.AlignCenter)
            icon_lbl.setProperty("badge", "pill")
            c_lay.addWidget(icon_lbl)

            col = QVBoxLayout()
            col.setSpacing(3)
            top = QHBoxLayout()
            top.setSpacing(10)
            name_lbl = QLabel(spec.display_name or spec.name)
            name_lbl.setProperty("role", "subtitle")
            size_pill = QLabel(f"~{spec.download_mb} MB")
            size_pill.setProperty("badge", "pill")
            top.addWidget(name_lbl)
            top.addSpacing(4)
            top.addWidget(size_pill, 0, Qt.AlignmentFlag.AlignVCenter)
            if is_rec:
                rec_pill = QLabel("★ Recommended")
                rec_pill.setProperty("badge", "pill")
                top.addWidget(rec_pill, 0, Qt.AlignmentFlag.AlignVCenter)
            if verdict.is_blocked:
                lock_pill = QLabel("Locked on Device")
                lock_pill.setProperty("badge", "pill")
                top.addWidget(lock_pill, 0, Qt.AlignmentFlag.AlignVCenter)
            top.addStretch(1)

            detail_txt = f"Locked: {verdict.summary}" if verdict.is_blocked else f"{spec.description} {spec.purpose}"
            detail_lbl = QLabel(detail_txt)
            detail_lbl.setWordWrap(True)
            detail_lbl.setProperty("role", "muted")
            col.addLayout(top)
            col.addWidget(detail_lbl)
            c_lay.addLayout(col, 1)
            list_lay.addWidget(card)

        list_lay.addStretch(1)
        scroll.setWidget(inner)
        layout.addWidget(scroll, 1)

        # In-dialog Download Progress + Live ETA + Cancel Blocker
        dl_row = QHBoxLayout()
        self.dl_progress = QProgressBar()
        self.dl_progress.setRange(0, 100)
        self.dl_progress.setVisible(False)
        self.dl_cancel_btn = QPushButton("Cancel Download")
        self.dl_cancel_btn.setProperty("accent", "danger")
        self.dl_cancel_btn.setProperty("compact", True)
        self.dl_cancel_btn.setVisible(False)
        self.dl_cancel_btn.clicked.connect(self._cancel_download)
        dl_row.addWidget(self.dl_progress, 1)
        dl_row.addWidget(self.dl_cancel_btn)
        layout.addLayout(dl_row)

        self.dl_status_lbl = QLabel("")
        self.dl_status_lbl.setProperty("role", "muted")
        self.dl_status_lbl.setVisible(False)
        layout.addWidget(self.dl_status_lbl)

        self.dl_eta_lbl = QLabel("")
        self.dl_eta_lbl.setProperty("role", "mono")
        self.dl_eta_lbl.setVisible(False)
        layout.addWidget(self.dl_eta_lbl)

        # Footer buttons
        footer = QHBoxLayout()
        self.skip_btn = QPushButton("Skip for Now (Install Later in ABOUT)")
        self.skip_btn.clicked.connect(self._on_skip_clicked)
        self.install_btn = QPushButton("Install Selected Model")
        self.install_btn.setProperty("accent", "primary")
        self.install_btn.clicked.connect(self._start_install)
        footer.addWidget(self.skip_btn)
        footer.addStretch(1)
        footer.addWidget(self.install_btn)
        layout.addLayout(footer)

    def selected_model(self) -> str:
        for name, rb in self._radio_buttons.items():
            if rb.isChecked():
                return name
        return self.recommendation.recommended_model

    def _set_selection_locked(self, locked: bool) -> None:
        self.install_btn.setEnabled(not locked)
        self.skip_btn.setEnabled(not locked)
        for name, rb in self._radio_buttons.items():
            if locked:
                rb.setEnabled(False)
            else:
                rb.setEnabled(not self.recommendation.verdicts[name].is_blocked)

    def _start_install(self) -> None:
        if self._dl_worker is not None and self._dl_worker.isRunning():
            return
        chosen = self.selected_model()
        if self.recommendation.verdicts[chosen].is_blocked:
            QMessageBox.warning(
                self,
                "Model Locked on Device",
                self.recommendation.verdicts[chosen].summary,
            )
            return

        self._dl_eta = EtaEstimator()
        self._dl_stage_msg = f"Connecting & starting download for {chosen}..."
        self._spinner_idx = 0
        self._set_selection_locked(True)
        self.dl_progress.setVisible(True)
        self.dl_progress.setRange(0, 0)
        self.dl_cancel_btn.setVisible(True)
        self.dl_cancel_btn.setEnabled(True)
        self.dl_cancel_btn.setText("Cancel Download")
        self.dl_status_lbl.setVisible(True)
        self.dl_eta_lbl.setVisible(True)
        self.dl_eta_lbl.setText("Elapsed: 0s  •  Waiting for data stream to estimate finish time...")
        self._dl_anim_timer.start()
        self._tick_dl_animation()

        self._dl_worker = ModelDownloadWorker(
            model_name=chosen,
            model_manager=self.model_manager,
            parent=self,
        )
        self._dl_worker.progress_update.connect(self.apply_download_update)
        self._dl_worker.finished_ok.connect(self._on_dl_ok)
        self._dl_worker.failed.connect(self._on_dl_failed)
        self._dl_worker.cancelled.connect(self._on_dl_cancelled)
        self._dl_worker.start()

    def _cancel_download(self) -> None:
        if self._dl_worker is None or not self._dl_worker.isRunning():
            return
        answer = QMessageBox.question(
            self,
            "Cancel Model Download?",
            f"Are you sure you want to cancel downloading '{self._dl_worker.model_name}'?\n\n"
            "Stopping now will abort the initial model installation.",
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

    def apply_download_update(self, upd: ModelDownloadUpdate) -> None:
        if self._dl_eta is None:
            self._dl_eta = EtaEstimator()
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
        self._tick_dl_animation()

    def _reset_dl_ui(self) -> None:
        self._dl_anim_timer.stop()
        self.dl_progress.setRange(0, 100)
        self.dl_progress.setValue(0)
        self.dl_progress.setVisible(False)
        self.dl_cancel_btn.setEnabled(True)
        self.dl_cancel_btn.setText("Cancel Download")
        self.dl_cancel_btn.setVisible(False)
        self.dl_eta_lbl.setVisible(False)
        self._set_selection_locked(False)

    def _on_dl_ok(self, model_name: str) -> None:
        self._reset_dl_ui()
        self.installed_model = model_name
        self.accept()

    def _on_dl_failed(self, err: str) -> None:
        self._reset_dl_ui()
        self.dl_status_lbl.setVisible(True)
        self.dl_status_lbl.setText(err)
        QMessageBox.warning(self, "Model Download Failed", err)

    def _on_dl_cancelled(self) -> None:
        self._reset_dl_ui()
        self.dl_status_lbl.setVisible(True)
        self.dl_status_lbl.setText("Download cancelled. You can choose another model or skip for now.")

    def _on_skip_clicked(self) -> None:
        if self._confirm_abort_if_downloading():
            self.reject()

    def _confirm_abort_if_downloading(self) -> bool:
        if self._dl_worker is None or not self._dl_worker.isRunning():
            return True
        answer = QMessageBox.question(
            self,
            "Model Download In Progress",
            f"'{self._dl_worker.model_name}' is currently downloading.\n\n"
            "Cancel the download and close setup?",
            QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.No,
            QMessageBox.StandardButton.No,
        )
        if answer != QMessageBox.StandardButton.Yes:
            return False
        self._dl_worker.request_cancel()
        self._dl_worker.wait(3_000)
        self._reset_dl_ui()
        return True

    def reject(self) -> None:  # noqa: D401
        if self._confirm_abort_if_downloading():
            super().reject()

    def closeEvent(self, event: QCloseEvent) -> None:  # noqa: N802
        if not self._confirm_abort_if_downloading():
            event.ignore()
            return
        super().closeEvent(event)

