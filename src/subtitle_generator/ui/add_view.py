"""ADD screen: Two-Card Movie vs Video Editing selector, 3-step flow, 3-tier offline languages."""

from __future__ import annotations

from pathlib import Path

from PySide6.QtCore import Qt, QTimer, Signal
from PySide6.QtGui import QCursor, QTextCursor
from PySide6.QtWidgets import (
    QButtonGroup,
    QCheckBox,
    QComboBox,
    QFileDialog,
    QFrame,
    QHBoxLayout,
    QLabel,
    QLineEdit,
    QListView,
    QListWidget,
    QListWidgetItem,
    QMessageBox,
    QPlainTextEdit,
    QProgressBar,
    QPushButton,
    QRadioButton,
    QScrollArea,
    QToolTip,
    QVBoxLayout,
    QWidget,
)

from subtitle_generator.core.font_manager import FontManager
from subtitle_generator.core.glossary import (
    ReplacementRule,
    extract_title_hints,
    parse_glossary_input,
)
from subtitle_generator.core.model_catalog import get_model_spec
from subtitle_generator.core.progress import (
    EtaEstimator,
    ProgressUpdate,
    format_duration_short,
    format_media_clock,
)
from subtitle_generator.core.settings import AppSettings
from subtitle_generator.core.srt_model import (
    STYLE_PRESETS,
    SubtitleCue,
    SubtitleStyle,
    build_output_subtitle_path,
)
from subtitle_generator.services.hardware import detect_hardware, resolve_model_for_quality
from subtitle_generator.services.model_manager import ModelManager
from subtitle_generator.services.model_validation import validate_model_for_device
from subtitle_generator.services.system_probe import probe_system
from subtitle_generator.services.transcriber import LANGUAGE_NAMES, TranscriptionOptions
from subtitle_generator.services.translator import OfflineTranslationService
from subtitle_generator.ui.workers import TranscriptionWorker

VIDEO_EXTENSIONS = {".mkv", ".mp4"}


class _ModeCardFrame(QFrame):
    """Clickable mode selector card."""

    clicked = Signal()

    def mousePressEvent(self, event) -> None:  # noqa: N802
        self.clicked.emit()
        super().mousePressEvent(event)


class _InfoBadgeButton(QPushButton):
    """Compact '?' info button that shows its description immediately on hover or click."""

    def __init__(self, info_text: str, parent: QWidget | None = None) -> None:
        super().__init__("?", parent)
        self._info_text = info_text
        self.setProperty("infoBadge", True)
        self.setToolTip(info_text)
        self.setCursor(QCursor(Qt.CursorShape.PointingHandCursor))
        self.clicked.connect(self._show_info_tooltip)

    def _show_info_tooltip(self) -> None:
        QToolTip.showText(self.mapToGlobal(self.rect().bottomLeft()), self._info_text, self)

    def enterEvent(self, event) -> None:  # noqa: N802
        self._show_info_tooltip()
        super().enterEvent(event)

    def leaveEvent(self, event) -> None:  # noqa: N802
        QToolTip.hideText()
        super().leaveEvent(event)


class AddView(QWidget):
    """Dual-audience ADD screen serving basic movie watchers and video editors."""

    generation_completed = Signal(object, str)  # (list[tuple[SubtitleDocument, Path]], video_path)
    generation_failed = Signal(str)
    busy_status_changed = Signal(bool, str)  # (is_busy, short_label)
    import_existing_requested = Signal(str)
    open_in_vlc_requested = Signal(str, str)
    open_pack_manager_requested = Signal()

    def __init__(
        self,
        font_manager: FontManager,
        translator: OfflineTranslationService,
        parent: QWidget | None = None,
    ) -> None:
        super().__init__(parent)
        self.font_manager = font_manager
        self.translator = translator
        self._settings: AppSettings | None = None
        self._mode: str = "movie"
        self._custom_font_path: str = ""
        self._cached_offline_langs: list | None = None
        self._worker: TranscriptionWorker | None = None
        self._last_exported: list[tuple[object, Path]] = []
        self._last_video_path: str = ""
        self._eta: EtaEstimator | None = None
        self._current_stage: str = ""
        self._current_stage_msg: str = ""
        self._live_expanded: bool = False
        self._more_options_expanded: bool = False
        self._live_cue_count: int = 0
        self._spinner_frames = ("⠋", "⠙", "⠹", "⠸", "⠼", "⠴", "⠦", "⠧", "⠇", "⠏")
        self._spinner_idx: int = 0
        self._anim_timer = QTimer(self)
        self._anim_timer.setInterval(120)
        self._anim_timer.timeout.connect(self._tick_loading_animation)

        outer = QVBoxLayout(self)
        outer.setContentsMargins(0, 0, 0, 0)

        scroll = QScrollArea()
        scroll.setWidgetResizable(True)
        inner = QWidget()
        root = QVBoxLayout(inner)
        root.setContentsMargins(28, 22, 28, 28)
        root.setSpacing(18)

        # --- Two-Card Intent Selector ---
        mode_row = QHBoxLayout()
        mode_row.setSpacing(14)

        self.movie_card, self.movie_select_btn = self._build_mode_card(
            icon="🎬",
            badge_text=".SRT • VLC Ready",
            title="Movie Subtitles (For VLC & Watching)",
            desc="Simple, clean .srt subtitles that auto-load in VLC Media Player. Pick a movie and click Create.",
            mode_key="movie",
        )
        self.editor_card, self.editor_select_btn = self._build_mode_card(
            icon="✂",
            badge_text=".ASS • Styled Fonts",
            title="Video Editing (For Creators & Editors)",
            desc="Styled .ass subtitles with custom .ttf/.otf fonts, sizing, colors, outlines, placement & presets.",
            mode_key="editor",
        )
        mode_row.addWidget(self.movie_card, 1)
        mode_row.addWidget(self.editor_card, 1)
        root.addLayout(mode_row)

        # --- Step 1: Pick Video ---
        step1 = QFrame()
        step1.setProperty("card", True)
        s1_lay = QVBoxLayout(step1)
        s1_lay.setContentsMargins(18, 14, 18, 14)
        s1_lay.setSpacing(10)

        s1_hdr = QHBoxLayout()
        s1_title = QLabel("1. Pick Video (.mkv or .mp4)")
        s1_title.setProperty("role", "subtitle")
        import_srt_btn = QPushButton("Open Existing .srt / .ass...")
        import_srt_btn.setProperty("compact", True)
        import_srt_btn.clicked.connect(self._browse_existing_subtitle)
        s1_hdr.addWidget(s1_title)
        s1_hdr.addStretch(1)
        s1_hdr.addWidget(import_srt_btn)
        s1_lay.addLayout(s1_hdr)

        path_row = QHBoxLayout()
        self.video_path_edit = QLineEdit()
        self.video_path_edit.setPlaceholderText("Select a video from your Video Folder below, or click Browse...")
        self.video_path_edit.textChanged.connect(self._update_filename_preview)
        browse_btn = QPushButton("Browse Video...")
        browse_btn.clicked.connect(self._browse_video)
        path_row.addWidget(self.video_path_edit, 1)
        path_row.addWidget(browse_btn)
        s1_lay.addLayout(path_row)

        self.folder_videos_list = QListWidget()
        self.folder_videos_list.setMaximumHeight(110)
        self.folder_videos_list.itemClicked.connect(self._on_quick_video_clicked)
        s1_lay.addWidget(self.folder_videos_list)
        root.addWidget(step1)

        # --- Step 2: Language & Save Mode ---
        step2 = QFrame()
        step2.setProperty("card", True)
        s2_lay = QVBoxLayout(step2)
        s2_lay.setContentsMargins(18, 14, 18, 14)
        s2_lay.setSpacing(10)

        s2_title = QLabel("2. Language & Output Files (100% Offline)")
        s2_title.setProperty("role", "subtitle")
        s2_lay.addWidget(s2_title)

        self.lang_group = QButtonGroup(self)
        self.rb_english = QRadioButton("English (Default) — Offline speech-to-English")
        self.rb_original = QRadioButton("Original Video Language — Keep spoken language (e.g., Japanese)")
        self.rb_translate = QRadioButton("Translate to Other Languages (Strictly Offline)")
        self.rb_english.setChecked(True)
        for rb in (self.rb_english, self.rb_original, self.rb_translate):
            self.lang_group.addButton(rb)
            rb.toggled.connect(self._on_language_tier_changed)
            s2_lay.addWidget(rb)

        # Original spoken language dropdown
        self.orig_lang_row = QWidget()
        ol_lay = QHBoxLayout(self.orig_lang_row)
        ol_lay.setContentsMargins(24, 0, 0, 0)
        ol_lay.addWidget(QLabel("Spoken Language:"))
        self.orig_lang_combo = QComboBox()
        orig_view = QListView()
        orig_view.setMaximumHeight(260)
        self.orig_lang_combo.setView(orig_view)
        self.orig_lang_combo.setMaxVisibleItems(12)
        self.orig_lang_combo.addItem("Auto-Detect", "")
        for code, name in sorted(LANGUAGE_NAMES.items(), key=lambda x: x[1]):
            self.orig_lang_combo.addItem(f"{name} ({code})", code)
        self.orig_lang_combo.currentIndexChanged.connect(self._update_filename_preview)
        ol_lay.addWidget(self.orig_lang_combo)
        ol_lay.addStretch(1)
        s2_lay.addWidget(self.orig_lang_row)

        # Offline target language selector (tier 3)
        self.translate_box = QWidget()
        tl_lay = QVBoxLayout(self.translate_box)
        tl_lay.setContentsMargins(24, 0, 0, 0)
        tl_lay.setSpacing(6)
        tl_hdr = QHBoxLayout()
        tl_hdr.addWidget(QLabel("Select Offline Target Languages:"))
        packs_btn = QPushButton("Manage Offline Packs...")
        packs_btn.setProperty("compact", True)
        packs_btn.clicked.connect(self.open_pack_manager_requested.emit)
        tl_hdr.addStretch(1)
        tl_hdr.addWidget(packs_btn)
        tl_lay.addLayout(tl_hdr)

        self.target_lang_list = QListWidget()
        self.target_lang_list.setMaximumHeight(92)
        self.target_lang_list.itemChanged.connect(self._update_filename_preview)
        tl_lay.addWidget(self.target_lang_list)
        s2_lay.addWidget(self.translate_box)

        # Save Mode: One File (Default) vs Multiple File-Languages
        save_row = QHBoxLayout()
        save_row.addWidget(QLabel("Save Mode:"))
        self.rb_one_file = QRadioButton("One File (Default)")
        self.rb_multi_file = QRadioButton("Multiple File-Languages")
        self.rb_one_file.setChecked(True)
        self.save_mode_group = QButtonGroup(self)
        self.save_mode_group.addButton(self.rb_one_file)
        self.save_mode_group.addButton(self.rb_multi_file)
        self.rb_one_file.toggled.connect(self._update_filename_preview)
        save_row.addWidget(self.rb_one_file)
        save_row.addWidget(self.rb_multi_file)
        save_row.addStretch(1)
        s2_lay.addLayout(save_row)

        self.preview_lbl = QLabel("Output preview: <video-name>-english.srt")
        self.preview_lbl.setProperty("role", "mono")
        self.preview_lbl.setWordWrap(True)
        s2_lay.addWidget(self.preview_lbl)
        root.addWidget(step2)

        # --- Step 3: Quality & (Video Editing Only) Quick Style ---
        step3 = QFrame()
        step3.setProperty("card", True)
        s3_lay = QVBoxLayout(step3)
        s3_lay.setContentsMargins(18, 14, 18, 14)
        s3_lay.setSpacing(10)

        s3_title = QLabel("3. Quality & Create")
        s3_title.setProperty("role", "subtitle")
        s3_lay.addWidget(s3_title)

        q_row = QHBoxLayout()
        q_row.addWidget(QLabel("Speed / Accuracy:"))
        self.quality_combo = QComboBox()
        self.quality_combo.addItem("Fastest — Basic (tiny)", "tiny")
        self.quality_combo.addItem("Fast — Basic (base)", "base")
        self.quality_combo.addItem("Balanced — Basic (small)", "balanced")
        self.quality_combo.addItem("Best Accuracy — Enhanced (medium)", "best")
        self.quality_combo.addItem("Ultra — Enhanced (large-v3-turbo)", "ultra")
        self.quality_combo.addItem("Maximum GPU — Enhanced (large-v3)", "max")
        self.quality_combo.setCurrentIndex(2)
        self.quality_combo.currentIndexChanged.connect(self._on_quality_changed)
        q_row.addWidget(self.quality_combo)

        q_row.addSpacing(16)
        q_row.addWidget(QLabel("CPU Usage:"))
        self.cpu_usage_combo = QComboBox()
        self.cpu_usage_combo.addItem("Low (Quiet / Slow)", "low")
        self.cpu_usage_combo.addItem("Medium (Recommended)", "medium")
        self.cpu_usage_combo.addItem("High (Fast — Heavy Device Load)", "high")
        self.cpu_usage_combo.setCurrentIndex(1)
        self.cpu_usage_combo.setToolTip(
            "Low: ~1,500–2,200 RPM typical fan speed (cool & quiet, slower)\n"
            "Medium: ~2,200–3,200 RPM typical fan speed (recommended balance)\n"
            "High: ~3,800–5,000+ RPM / 80–100% fan speed recommended (heavy CPU & thermal load)"
        )
        self.cpu_usage_combo.currentIndexChanged.connect(self._on_cpu_usage_changed)
        q_row.addWidget(self.cpu_usage_combo)
        q_row.addStretch(1)
        self.more_options_btn = QPushButton("▸ More Options (Default: Off)")
        self.more_options_btn.setProperty("compact", True)
        self.more_options_btn.clicked.connect(self._toggle_more_options)
        q_row.addWidget(self.more_options_btn)
        s3_lay.addLayout(q_row)

        self.cpu_warning_lbl = QLabel(
            "⚠ High CPU Usage Warning: Runs sustained heavy multi-core load that may heavily "
            "affect your device (high heat, thermal stress, and rapid battery drain). "
            "Suggested cooling: set fans to ~3,800–5,000+ RPM (80–100% fan speed / Performance "
            "cooling mode), keep vents clear on a hard flat surface, and stay plugged into AC power."
        )
        self.cpu_warning_lbl.setWordWrap(True)
        self.cpu_warning_lbl.setProperty("role", "muted")
        self.cpu_warning_lbl.setVisible(False)
        s3_lay.addWidget(self.cpu_warning_lbl)

        # Collapsible More Options (Basic Default: Everything Off)
        self.more_options_box = QFrame()
        self.more_options_box.setProperty("subCard", True)
        self.more_options_box.setVisible(False)
        mo_lay = QVBoxLayout(self.more_options_box)
        mo_lay.setContentsMargins(14, 12, 14, 12)
        mo_lay.setSpacing(10)

        mo_hdr = QHBoxLayout()
        mo_note = QLabel("Basic Default: All extra processing options are turned OFF.")
        mo_note.setProperty("role", "muted")
        self.reset_more_options_btn = QPushButton("Reset to Default (All Off)")
        self.reset_more_options_btn.setProperty("compact", True)
        self.reset_more_options_btn.clicked.connect(self.reset_more_options_to_default)
        mo_hdr.addWidget(mo_note, 1)
        mo_hdr.addWidget(self.reset_more_options_btn)
        mo_lay.addLayout(mo_hdr)

        # All 4 processing checkboxes on a single horizontal row
        self.more_checks_row = QHBoxLayout()
        self.more_checks_row.setSpacing(6)

        self.boost_dialogue_cb = QCheckBox("Boost quiet / movie dialogue")
        self.boost_dialogue_cb.setChecked(False)
        self.boost_dialogue_cb.toggled.connect(self._update_more_options_label)
        boost_info = self._make_info_btn(
            "Boost quiet / movie dialogue:\n"
            "Applies gentle voice-band normalization so whispered or quiet movie dialogue "
            "is heard clearly even in action-heavy scenes."
        )

        self.disable_vad_cb = QCheckBox("Capture all audio")
        self.disable_vad_cb.setChecked(False)
        self.disable_vad_cb.toggled.connect(self._update_more_options_label)
        vad_info = self._make_info_btn(
            "Capture all audio (disable silence filter for noisy/HDTS rips):\n"
            "Disables Whisper's silence filter (VAD). Useful for noisy/cam/HDTS rips "
            "where background noise would otherwise hide quiet speech."
        )

        self.recover_gaps_cb = QCheckBox("Recover missed quiet gaps")
        self.recover_gaps_cb.setChecked(False)
        self.recover_gaps_cb.toggled.connect(self._update_more_options_label)
        gaps_info = self._make_info_btn(
            "Recover missed quiet gaps:\n"
            "Scans uncovered audio gaps (>= 3s) for voice-band energy and runs a targeted "
            "second pass to catch missed quiet dialogue."
        )

        self.refine_uncertain_cb = QCheckBox("Double-check uncertain lines")
        self.refine_uncertain_cb.setChecked(False)
        self.refine_uncertain_cb.setEnabled(False)
        self.refine_uncertain_cb.toggled.connect(self._update_more_options_label)
        refine_info = self._make_info_btn(
            "Double-check uncertain lines (Enhanced model required):\n"
            "Re-runs low-confidence cues using an installed Enhanced model "
            "(medium / large-v3-turbo / large-v3) for cleaner phrasing."
        )

        self.more_checks_row.addWidget(self.boost_dialogue_cb)
        self.more_checks_row.addWidget(boost_info)
        self.more_checks_row.addSpacing(12)
        self.more_checks_row.addWidget(self.disable_vad_cb)
        self.more_checks_row.addWidget(vad_info)
        self.more_checks_row.addSpacing(12)
        self.more_checks_row.addWidget(self.recover_gaps_cb)
        self.more_checks_row.addWidget(gaps_info)
        self.more_checks_row.addSpacing(12)
        self.more_checks_row.addWidget(self.refine_uncertain_cb)
        self.more_checks_row.addWidget(refine_info)
        self.more_checks_row.addStretch(1)
        mo_lay.addLayout(self.more_checks_row)

        # Names / Glossary hints placed directly below the checkboxes
        self.gloss_row = QHBoxLayout()
        self.gloss_row.addWidget(QLabel("Names / Glossary hints:"))
        self.glossary_edit = QLineEdit()
        self.glossary_edit.setPlaceholderText("Optional: e.g., Avengers, Thanos, Wakanda (auto-hints from filename)")
        self.glossary_edit.editingFinished.connect(self._on_glossary_edited)
        self.glossary_edit.textChanged.connect(self._update_more_options_label)
        gloss_info = self._make_info_btn(
            "Names / Glossary hints:\n"
            "Biases speech recognition toward specific character names, places, or jargon "
            "(comma-separated) to prevent misheard proper nouns."
        )
        self.gloss_row.addWidget(self.glossary_edit, 1)
        self.gloss_row.addWidget(gloss_info)
        mo_lay.addLayout(self.gloss_row)

        # Video Editing quick options (hidden in Movie mode for zero clutter)
        self.editor_options_box = QWidget()
        eo_lay = QVBoxLayout(self.editor_options_box)
        eo_lay.setContentsMargins(0, 4, 0, 0)
        eo_lay.setSpacing(8)

        preset_row = QHBoxLayout()
        preset_row.addWidget(QLabel("Style Preset:"))
        self.preset_combo = QComboBox()
        for preset_name in STYLE_PRESETS:
            self.preset_combo.addItem(preset_name)
        preset_row.addWidget(self.preset_combo)

        self.upload_font_btn = QPushButton("Upload Custom Font (.ttf / .otf)")
        self.upload_font_btn.clicked.connect(self._upload_custom_font)
        self.custom_font_lbl = QLabel("Using preset font")
        self.custom_font_lbl.setProperty("role", "muted")
        preset_info = self._make_info_btn(
            "Style Preset & Custom Font:\n"
            "Applies an .ass subtitle visual preset and optional .ttf/.otf font "
            "when generating Video Editing subtitles."
        )
        preset_row.addWidget(self.upload_font_btn)
        preset_row.addWidget(self.custom_font_lbl, 1)
        preset_row.addWidget(preset_info)
        eo_lay.addLayout(preset_row)

        also_row = QHBoxLayout()
        also_row.setSpacing(8)
        self.also_srt_cb = QCheckBox("Also export a companion plain .srt file (for Premiere / CapCut)")
        self.also_srt_cb.setChecked(False)
        self.also_srt_cb.toggled.connect(self._update_more_options_label)
        also_info = self._make_info_btn(
            "Companion .srt export:\n"
            "Saves a plain .srt file alongside the styled .ass file for editors "
            "that prefer importing unstyled captions."
        )
        also_row.addWidget(self.also_srt_cb)
        also_row.addWidget(also_info)
        also_row.addStretch(1)
        eo_lay.addLayout(also_row)
        mo_lay.addWidget(self.editor_options_box)

        s3_lay.addWidget(self.more_options_box)

        # Progress & Live ETA Area (placed above Create / Cancel buttons)
        self.progress_bar = QProgressBar()
        self.progress_bar.setRange(0, 100)
        self.progress_bar.setVisible(False)
        self.status_lbl = QLabel("")
        self.status_lbl.setProperty("role", "muted")
        self.eta_lbl = QLabel("")
        self.eta_lbl.setProperty("role", "mono")
        self.eta_lbl.setVisible(False)
        s3_lay.addWidget(self.progress_bar)
        s3_lay.addWidget(self.status_lbl)
        s3_lay.addWidget(self.eta_lbl)

        # Action Row anchored cleanly at the bottom of Step 3
        act_row = QHBoxLayout()
        self.create_btn = QPushButton("Create Subtitles")
        self.create_btn.setProperty("accent", "primary")
        self.create_btn.setMinimumHeight(38)
        self.create_btn.clicked.connect(self._start_generation)

        self.cancel_btn = QPushButton("Cancel")
        self.cancel_btn.setProperty("accent", "danger")
        self.cancel_btn.setMinimumHeight(38)
        self.cancel_btn.setVisible(False)
        self.cancel_btn.clicked.connect(self._cancel_generation)

        act_row.addWidget(self.create_btn)
        act_row.addWidget(self.cancel_btn)
        act_row.addStretch(1)
        s3_lay.addLayout(act_row)
        root.addWidget(step3)

        # --- Collapsible Live Transcript Preview (Below Step 3, Initially Minimized, Fixed Height & Read-Only) ---
        self.live_card = QFrame()
        self.live_card.setProperty("card", True)
        live_lay = QVBoxLayout(self.live_card)
        live_lay.setContentsMargins(18, 12, 18, 12)
        live_lay.setSpacing(8)

        live_hdr = QHBoxLayout()
        self.live_toggle_btn = QPushButton("▸ Live Transcript Preview")
        self.live_toggle_btn.setProperty("compact", True)
        self.live_toggle_btn.clicked.connect(self._toggle_live_preview_expanded)

        self.live_count_lbl = QLabel("0 lines")
        self.live_count_lbl.setProperty("role", "muted")

        self.live_enable_cb = QCheckBox("Enable live view")
        self.live_enable_cb.setChecked(True)
        self.live_enable_cb.toggled.connect(self._on_live_enable_toggled)

        self.live_autoscroll_cb = QCheckBox("Auto-scroll")
        self.live_autoscroll_cb.setChecked(True)
        self.live_autoscroll_cb.toggled.connect(self._on_autoscroll_toggled)

        live_hdr.addWidget(self.live_toggle_btn)
        live_hdr.addWidget(self.live_count_lbl)
        live_hdr.addStretch(1)
        live_hdr.addWidget(self.live_autoscroll_cb)
        live_hdr.addWidget(self.live_enable_cb)
        live_lay.addLayout(live_hdr)

        self.live_preview_body = QWidget()
        live_body_lay = QVBoxLayout(self.live_preview_body)
        live_body_lay.setContentsMargins(0, 0, 0, 0)
        live_body_lay.setSpacing(0)

        self.live_text_edit = QPlainTextEdit()
        self.live_text_edit.setReadOnly(True)
        self.live_text_edit.setFixedHeight(170)
        self.live_text_edit.setMaximumBlockCount(10_000)
        self.live_text_edit.setPlaceholderText(
            "Transcribed lines will appear here in real time while subtitles are being created..."
        )
        live_body_lay.addWidget(self.live_text_edit)
        self.live_preview_body.setVisible(False)
        live_lay.addWidget(self.live_preview_body)
        root.addWidget(self.live_card)

        # --- Completion Card (Shown after generation succeeds) ---
        self.done_card = QFrame()
        self.done_card.setProperty("card", True)
        self.done_card.setVisible(False)
        dc_lay = QHBoxLayout(self.done_card)
        dc_lay.setContentsMargins(18, 14, 18, 14)
        self.done_msg_lbl = QLabel("Subtitles created!")
        self.done_msg_lbl.setProperty("role", "subtitle")
        self.done_vlc_btn = QPushButton("Open in VLC")
        self.done_vlc_btn.setProperty("accent", "success")
        self.done_vlc_btn.clicked.connect(self._open_last_in_vlc)
        self.done_edit_btn = QPushButton("Edit Subtitles")
        self.done_edit_btn.setProperty("accent", "primary")
        self.done_edit_btn.clicked.connect(self._open_last_in_editor)
        dc_lay.addWidget(self.done_msg_lbl, 1)
        dc_lay.addWidget(self.done_vlc_btn)
        dc_lay.addWidget(self.done_edit_btn)
        root.addWidget(self.done_card)

        root.addStretch(1)
        scroll.setWidget(inner)
        outer.addWidget(scroll)

        self.set_mode("movie")
        self._on_language_tier_changed()

    def _make_info_btn(self, tooltip_text: str) -> QPushButton:
        return _InfoBadgeButton(tooltip_text, self)

    def _toggle_more_options(self) -> None:
        self._more_options_expanded = not self._more_options_expanded
        self.more_options_box.setVisible(self._more_options_expanded)
        self._update_more_options_label()

    def _update_more_options_label(self) -> None:
        active = sum(
            [
                int(self.boost_dialogue_cb.isChecked()),
                int(self.disable_vad_cb.isChecked()),
                int(self.recover_gaps_cb.isChecked()),
                int(self.refine_uncertain_cb.isChecked()),
                int(bool(self.glossary_edit.text().strip())),
                int(self.also_srt_cb.isChecked()),
            ]
        )
        arrow = "▾" if self._more_options_expanded else "▸"
        suffix = f"({active} Active)" if active > 0 else "(Default: Off)"
        self.more_options_btn.setText(f"{arrow} More Options {suffix}")

    def reset_more_options_to_default(self) -> None:
        """Reset all More Options controls to Basic Default (everything off)."""
        self.boost_dialogue_cb.setChecked(False)
        self.disable_vad_cb.setChecked(False)
        self.recover_gaps_cb.setChecked(False)
        self.refine_uncertain_cb.setChecked(False)
        self.glossary_edit.clear()
        self.also_srt_cb.setChecked(False)
        self._update_more_options_label()

    def _build_mode_card(
        self,
        *,
        icon: str,
        badge_text: str,
        title: str,
        desc: str,
        mode_key: str,
    ) -> tuple[_ModeCardFrame, QPushButton]:
        card = _ModeCardFrame()
        card.setProperty("modeCard", True)
        card.setProperty("modeSelected", False)
        card.setCursor(QCursor(Qt.CursorShape.PointingHandCursor))
        card.clicked.connect(lambda: self.set_mode(mode_key))

        outer_lay = QHBoxLayout(card)
        outer_lay.setContentsMargins(16, 14, 16, 14)
        outer_lay.setSpacing(14)

        icon_lbl = QLabel(icon)
        icon_lbl.setFixedSize(44, 44)
        icon_lbl.setAlignment(Qt.AlignmentFlag.AlignCenter)
        icon_lbl.setProperty("badge", "pill")
        outer_lay.addWidget(icon_lbl, alignment=Qt.AlignmentFlag.AlignTop)

        lay = QVBoxLayout()
        lay.setSpacing(6)

        hdr = QHBoxLayout()
        t_lbl = QLabel(title)
        t_lbl.setProperty("role", "subtitle")
        fmt_pill = QLabel(badge_text)
        fmt_pill.setProperty("badge", "pill")
        hdr.addWidget(t_lbl)
        hdr.addWidget(fmt_pill)
        hdr.addStretch(1)

        d_lbl = QLabel(desc)
        d_lbl.setWordWrap(True)
        d_lbl.setProperty("role", "muted")
        btn = QPushButton("Select")
        btn.setProperty("compact", True)
        btn.clicked.connect(lambda: self.set_mode(mode_key))

        lay.addLayout(hdr)
        lay.addWidget(d_lbl, 1)
        lay.addWidget(btn, alignment=Qt.AlignmentFlag.AlignLeft)
        outer_lay.addLayout(lay, 1)
        return card, btn

    def set_mode(self, mode: str) -> None:
        self._mode = "editor" if mode == "editor" else "movie"
        for card, btn, is_sel in (
            (self.movie_card, self.movie_select_btn, self._mode == "movie"),
            (self.editor_card, self.editor_select_btn, self._mode == "editor"),
        ):
            card.setProperty("modeSelected", is_sel)
            card.style().unpolish(card)
            card.style().polish(card)
            btn.setText("Selected ✓" if is_sel else "Select")

        self.editor_options_box.setVisible(self._mode == "editor")
        self._update_filename_preview()

    def is_busy(self) -> bool:
        return self._worker is not None and self._worker.isRunning()

    def cancel_and_wait(self, timeout_ms: int = 3_000) -> None:
        if self._worker is not None and self._worker.isRunning():
            self._worker.request_cancel()
            self._worker.wait(timeout_ms)
        self._stop_loading_ui()

    def refresh(self, settings: AppSettings, *, force_reload_packs: bool = False) -> None:
        self._settings = settings
        # Never reset form/progress state if a background job is actively running
        if self.is_busy():
            return
        self.set_mode(settings.default_subtitle_mode)
        if settings.default_save_mode == "multiple":
            self.rb_multi_file.setChecked(True)
        else:
            self.rb_one_file.setChecked(True)

        q_idx = self.quality_combo.findData(settings.default_quality)
        if q_idx >= 0:
            self.quality_combo.setCurrentIndex(q_idx)

        cpu_idx = self.cpu_usage_combo.findData(settings.default_cpu_usage)
        if cpu_idx >= 0:
            self.cpu_usage_combo.setCurrentIndex(cpu_idx)
        self._update_cpu_warning_visibility()

        self.live_enable_cb.setChecked(bool(settings.live_transcript_enabled))

        # Populate quick video picker from configured Video Source Folder safely
        self.folder_videos_list.clear()
        vdir = Path(settings.video_source_dir) if settings.video_source_dir else None
        if vdir:
            try:
                if vdir.exists() and vdir.is_dir():
                    videos = sorted(
                        p
                        for p in vdir.iterdir()
                        if p.is_file() and p.suffix.lower() in VIDEO_EXTENSIONS
                    )
                    if videos:
                        for vp in videos:
                            item = QListWidgetItem(vp.name)
                            item.setData(Qt.ItemDataRole.UserRole, str(vp))
                            self.folder_videos_list.addItem(item)
                    else:
                        self.folder_videos_list.addItem(
                            "No .mkv or .mp4 files found in your Video Folder."
                        )
                else:
                    self.folder_videos_list.addItem(
                        "Configured Video Folder was not found. Use 'Browse Video...' or update 'Folders'."
                    )
            except OSError as exc:
                self.folder_videos_list.addItem(
                    f"Cannot read Video Folder ({exc.strerror or 'access denied'}). "
                    "Use 'Browse Video...' or pick another folder in 'Folders'."
                )
        else:
            self.folder_videos_list.addItem(
                "Configure a Video Folder (top-right 'Folders') for 1-click movie picking."
            )

        # Populate installed offline Argos languages (cached so switching to ADD is instant)
        if force_reload_packs or self._cached_offline_langs is None:
            self._cached_offline_langs = self.translator.list_installed_languages()

        self.target_lang_list.clear()
        installed = self._cached_offline_langs
        if not installed:
            placeholder = QListWidgetItem(
                "No offline language packs installed yet — click 'Manage Offline Packs...'"
            )
            placeholder.setFlags(Qt.ItemFlag.NoItemFlags)
            self.target_lang_list.addItem(placeholder)
        else:
            for lang in installed:
                item = QListWidgetItem(f"{lang.name} ({lang.code})")
                item.setData(Qt.ItemDataRole.UserRole, (lang.code, lang.name))
                item.setFlags(item.flags() | Qt.ItemFlag.ItemIsUserCheckable)
                item.setCheckState(Qt.CheckState.Unchecked)
                self.target_lang_list.addItem(item)

        if settings.glossary_terms and not self.glossary_edit.text().strip():
            self.glossary_edit.setText(", ".join(settings.glossary_terms))
        self._refresh_refine_availability()
        self._update_filename_preview()

    def set_video_path(self, path: str) -> None:
        self.video_path_edit.setText(path)

    def _on_quick_video_clicked(self, item: QListWidgetItem) -> None:
        data = item.data(Qt.ItemDataRole.UserRole)
        if data:
            self.video_path_edit.setText(str(data))

    def _browse_video(self) -> None:
        start_dir = self._settings.video_source_dir if self._settings else ""
        chosen, _ = QFileDialog.getOpenFileName(
            self,
            "Select Video File",
            start_dir,
            "Video Files (*.mkv *.mp4);;All Files (*.*)",
        )
        if chosen:
            self.video_path_edit.setText(chosen)

    def _browse_existing_subtitle(self) -> None:
        start_dir = self._settings.srt_output_dir if self._settings else ""
        chosen, _ = QFileDialog.getOpenFileName(
            self,
            "Open Existing Subtitle File",
            start_dir,
            "Subtitle Files (*.srt *.ass);;All Files (*.*)",
        )
        if chosen:
            self.import_existing_requested.emit(chosen)

    def _upload_custom_font(self) -> None:
        chosen, _ = QFileDialog.getOpenFileName(
            self,
            "Upload Custom Font",
            "",
            "Font Files (*.ttf *.otf)",
        )
        if not chosen:
            return
        try:
            imported = self.font_manager.import_font(chosen)
            self._custom_font_path = str(imported.path)
            self.custom_font_lbl.setText(f"Uploaded: {imported.family} ({imported.path.name})")
        except Exception as exc:
            QMessageBox.warning(self, "Font Upload Failed", str(exc))

    def _on_language_tier_changed(self) -> None:
        self.orig_lang_row.setVisible(self.rb_original.isChecked())
        self.translate_box.setVisible(self.rb_translate.isChecked())
        self._update_filename_preview()

    def _on_quality_changed(self) -> None:
        quality = str(self.quality_combo.currentData() or "balanced")
        profile = detect_hardware(cpu_usage=str(self.cpu_usage_combo.currentData() or "medium"))
        model_name = resolve_model_for_quality(quality, profile)
        spec = get_model_spec(model_name)

        if spec.tier == "enhanced":
            mgr = ModelManager()
            sys_info = probe_system(mgr.cache_dir)
            verdict = validate_model_for_device(spec, sys_info, profile)
            if verdict.is_blocked:
                QMessageBox.warning(
                    self,
                    "Model Locked on This Device",
                    f"{spec.label} cannot run safely on this device:\n\n{verdict.summary}\n\n"
                    "Reverting to Balanced (small).",
                )
                self._revert_quality_to_balanced()
                return
            if not mgr.is_installed(model_name):
                box = QMessageBox(self)
                box.setWindowTitle("Optional Enhanced Model Not Installed")
                box.setIcon(QMessageBox.Icon.Information)
                box.setText(f"{spec.label} (~{spec.download_mb} MB) is not downloaded yet.")
                box.setInformativeText(
                    "Basic models cover initial necessities automatically. "
                    "You can optionally download Enhanced models from Offline Models & Language Packs."
                )
                open_btn = box.addButton("Open Models Manager", QMessageBox.ButtonRole.AcceptRole)
                box.addButton("Use Balanced (small)", QMessageBox.ButtonRole.RejectRole)
                box.exec()
                self._revert_quality_to_balanced()
                if box.clickedButton() is open_btn:
                    self.open_pack_manager_requested.emit()
                return
            if verdict.status == "warn":
                QMessageBox.information(
                    self,
                    "CPU Enhanced Mode Notice",
                    verdict.summary,
                )

        if self._settings is not None:
            self._settings.default_quality = quality

    def _revert_quality_to_balanced(self) -> None:
        bal_idx = self.quality_combo.findData("balanced")
        if bal_idx >= 0:
            self.quality_combo.blockSignals(True)
            self.quality_combo.setCurrentIndex(bal_idx)
            self.quality_combo.blockSignals(False)
        if self._settings is not None:
            self._settings.default_quality = "balanced"

    def _on_glossary_edited(self) -> None:
        if self._settings is not None:
            self._settings.glossary_terms = parse_glossary_input(self.glossary_edit.text())

    def _refresh_refine_availability(self) -> None:
        mgr = ModelManager()
        installed = mgr.installed_models()
        profile = detect_hardware(cpu_usage=str(self.cpu_usage_combo.currentData() or "medium"))
        sys_info = probe_system(mgr.cache_dir)
        has_valid_enhanced = False
        for name in ("medium", "large-v3-turbo", "large-v3"):
            if name in installed:
                v = validate_model_for_device(get_model_spec(name), sys_info, profile)
                if not v.is_blocked:
                    has_valid_enhanced = True
                    break
        self.refine_uncertain_cb.setEnabled(has_valid_enhanced)
        if not has_valid_enhanced:
            self.refine_uncertain_cb.setChecked(False)
            self.refine_uncertain_cb.setToolTip(
                "Requires an installed & device-validated Enhanced model (medium / large-v3-turbo / large-v3)."
            )
        else:
            self.refine_uncertain_cb.setToolTip(
                "Re-runs low-confidence lines on your installed Enhanced model."
            )

    def _on_cpu_usage_changed(self) -> None:
        mode = str(self.cpu_usage_combo.currentData() or "medium")
        if self._settings is not None:
            self._settings.default_cpu_usage = mode
        self._update_cpu_warning_visibility()

    def _update_cpu_warning_visibility(self) -> None:
        mode = str(self.cpu_usage_combo.currentData() or "medium")
        self.cpu_warning_lbl.setVisible(mode == "high")

    def _toggle_live_preview_expanded(self) -> None:
        self.set_live_preview_expanded(not self._live_expanded)

    def set_live_preview_expanded(self, expanded: bool) -> None:
        self._live_expanded = bool(expanded)
        self.live_preview_body.setVisible(self._live_expanded)
        arrow = "▾" if self._live_expanded else "▸"
        self.live_toggle_btn.setText(f"{arrow} Live Transcript Preview")
        if self._live_expanded and self.live_autoscroll_cb.isChecked():
            self._scroll_live_to_bottom()

    def _on_live_enable_toggled(self, checked: bool) -> None:
        if self._settings is not None:
            self._settings.live_transcript_enabled = bool(checked)

    def _on_autoscroll_toggled(self, checked: bool) -> None:
        if checked:
            self._scroll_live_to_bottom()

    def _scroll_live_to_bottom(self) -> None:
        self.live_text_edit.moveCursor(QTextCursor.MoveOperation.End)
        self.live_text_edit.ensureCursorVisible()
        scrollbar = self.live_text_edit.verticalScrollBar()
        scrollbar.setValue(scrollbar.maximum())

    def _on_live_cue(self, cue: SubtitleCue) -> None:
        self._live_cue_count += 1
        suffix = "line" if self._live_cue_count == 1 else "lines"
        self.live_count_lbl.setText(f"{self._live_cue_count} {suffix}")
        if not self.live_enable_cb.isChecked():
            return
        ts = format_media_clock(cue.start_ms / 1000.0)
        single_line = " / ".join(
            part.strip() for part in cue.plain_text.splitlines() if part.strip()
        )
        if not single_line:
            return
        scrollbar = self.live_text_edit.verticalScrollBar()
        prev_scroll = scrollbar.value()
        self.live_text_edit.appendPlainText(f"[{ts}]  {single_line}")
        if self.live_autoscroll_cb.isChecked():
            self._scroll_live_to_bottom()
        else:
            scrollbar.setValue(prev_scroll)

    def _selected_target_languages(self) -> list[tuple[str, str]]:
        if not self.rb_translate.isChecked():
            return []
        selected: list[tuple[str, str]] = []
        for i in range(self.target_lang_list.count()):
            item = self.target_lang_list.item(i)
            if item.checkState() == Qt.CheckState.Checked:
                data = item.data(Qt.ItemDataRole.UserRole)
                if data:
                    selected.append(tuple(data))
        return selected

    def _resolve_output_dir(self, video_path: Path) -> Path:
        if self._settings and not self._settings.save_next_to_video and self._settings.srt_output_dir:
            return Path(self._settings.srt_output_dir)
        return video_path.parent

    def _update_filename_preview(self) -> None:
        raw_video = self.video_path_edit.text().strip() or "movie.mkv"
        vpath = Path(raw_video)
        out_dir = self._resolve_output_dir(vpath)
        save_mode = "multiple" if self.rb_multi_file.isChecked() else "single"

        if self.rb_original.isChecked():
            code = str(self.orig_lang_combo.currentData() or "")
            base_lang = LANGUAGE_NAMES.get(code, "original") if code else "original"
        else:
            base_lang = "English"

        targets = self._selected_target_languages()
        names: list[str] = []
        if save_mode == "multiple" and targets:
            names.append(build_output_subtitle_path(out_dir, vpath, base_lang, self._mode).name)
            for _, label in targets:
                names.append(build_output_subtitle_path(out_dir, vpath, label, self._mode).name)
        elif targets:
            names.append(build_output_subtitle_path(out_dir, vpath, targets[0][1], self._mode).name)
        else:
            names.append(build_output_subtitle_path(out_dir, vpath, base_lang, self._mode).name)

        self.preview_lbl.setText("Output preview: " + ", ".join(names))
        if raw_video != "movie.mkv" and not self.glossary_edit.text().strip():
            hints = extract_title_hints(vpath)
            if hints:
                self.glossary_edit.setPlaceholderText(f"Auto-hints from title: {', '.join(hints)}")

    def _start_generation(self) -> None:
        raw_video = self.video_path_edit.text().strip()
        if not raw_video or not Path(raw_video).exists():
            QMessageBox.warning(self, "No Video Selected", "Please select a valid .mkv or .mp4 file first.")
            return

        vpath = Path(raw_video)
        out_dir = self._resolve_output_dir(vpath)
        style: SubtitleStyle | None = None
        if self._mode == "editor":
            preset_name = self.preset_combo.currentText()
            base_preset = STYLE_PRESETS.get(preset_name, SubtitleStyle())
            style = SubtitleStyle.from_dict(base_preset.to_dict())
            if self._custom_font_path:
                style.font_path = self._custom_font_path
                style.font_family = self.font_manager.register_font(self._custom_font_path)

        lang_mode = "original" if self.rb_original.isChecked() else "english"
        src_lang = str(self.orig_lang_combo.currentData() or "") or None if lang_mode == "original" else None
        saved_rules = (
            [ReplacementRule.from_dict(r) for r in self._settings.replacement_rules]
            if self._settings is not None
            else []
        )
        opts = TranscriptionOptions(
            language_mode=lang_mode,
            source_language=src_lang,
            quality=str(self.quality_combo.currentData() or "balanced"),
            cpu_usage=str(self.cpu_usage_combo.currentData() or "medium"),
            vad_filter=not self.disable_vad_cb.isChecked(),
            boost_dialogue=self.boost_dialogue_cb.isChecked(),
            recover_gaps=self.recover_gaps_cb.isChecked(),
            refine_low_confidence=(
                self.refine_uncertain_cb.isEnabled() and self.refine_uncertain_cb.isChecked()
            ),
            glossary_terms=parse_glossary_input(self.glossary_edit.text()),
            replacement_rules=saved_rules,
            subtitle_mode=self._mode,
            style=style,
        )

        self.live_text_edit.clear()
        self._live_cue_count = 0
        self.live_count_lbl.setText("0 lines")

        self.done_card.setVisible(False)
        self.create_btn.setEnabled(False)
        self.cancel_btn.setEnabled(True)
        self.cancel_btn.setText("Cancel")
        self.cancel_btn.setVisible(True)
        self.progress_bar.setVisible(True)
        self.progress_bar.setRange(0, 0)  # Indeterminate moving pulse until segments start
        self.eta_lbl.setVisible(True)
        self.eta_lbl.setText("Elapsed: 0s  •  Estimating remaining time...")
        self._eta = EtaEstimator()
        self._current_stage = "loading"
        self._current_stage_msg = "Starting offline transcription..."
        self._spinner_idx = 0
        self._anim_timer.start()
        self._tick_loading_animation()
        self._last_video_path = str(vpath)
        self.busy_status_changed.emit(True, "Preparing...")

        self._worker = TranscriptionWorker(
            video_path=vpath,
            output_dir=out_dir,
            options=opts,
            target_languages=self._selected_target_languages(),
            save_mode="multiple" if self.rb_multi_file.isChecked() else "single",
            also_export_srt=(self._mode == "editor" and self.also_srt_cb.isChecked()),
            translator=self.translator,
            parent=self,
        )
        self._worker.progress_update.connect(self.apply_progress_update)
        self._worker.cue_received.connect(self._on_live_cue)
        self._worker.finished_ok.connect(self._on_finished)
        self._worker.failed.connect(self._on_failed)
        self._worker.cancelled.connect(self._on_cancelled)
        self._worker.start()

    def _cancel_generation(self) -> None:
        if not self._worker:
            return
        answer = QMessageBox.question(
            self,
            "Cancel Subtitle Creation?",
            "Are you sure you want to cancel?\nCurrent transcription progress will be lost.",
            QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.No,
            QMessageBox.StandardButton.No,
        )
        if answer != QMessageBox.StandardButton.Yes:
            return
        self.cancel_btn.setEnabled(False)
        self.cancel_btn.setText("Cancelling...")
        self._worker.request_cancel()
        self._current_stage_msg = "Cancelling..."
        self._tick_loading_animation()

    def _stop_loading_ui(self, *, keep_bar: bool = False) -> None:
        self._anim_timer.stop()
        self.create_btn.setEnabled(True)
        self.cancel_btn.setEnabled(True)
        self.cancel_btn.setText("Cancel")
        self.cancel_btn.setVisible(False)
        if not keep_bar:
            self.progress_bar.setRange(0, 100)
            self.progress_bar.setValue(0)
            self.progress_bar.setVisible(False)
            self.eta_lbl.setVisible(False)
        self.busy_status_changed.emit(False, "")

    def _tick_loading_animation(self) -> None:
        glyph = self._spinner_frames[self._spinner_idx % len(self._spinner_frames)]
        self._spinner_idx += 1
        elapsed_str = format_duration_short(self._eta.elapsed_total) if self._eta else "0s"
        self.status_lbl.setText(f"{glyph}  {self._current_stage_msg}  (Elapsed: {elapsed_str})")
        if self.progress_bar.maximum() == 0:
            self.eta_lbl.setText(f"Elapsed: {elapsed_str}  •  Waiting for first segments to estimate finish time...")

    def apply_progress_update(self, update: ProgressUpdate) -> None:
        """Apply a structured ProgressUpdate to the moving progress bar and live ETA readout."""
        if self._eta is None:
            self._eta = EtaEstimator()

        if update.stage != self._current_stage:
            self._current_stage = update.stage
            if update.stage in ("transcribing", "translating"):
                self._eta.reset_stage()

        self._current_stage_msg = update.message
        elapsed_str = format_duration_short(self._eta.elapsed_total)

        if update.fraction is None:
            self.progress_bar.setRange(0, 0)
            self.eta_lbl.setVisible(True)
            self.eta_lbl.setText(
                f"Elapsed: {elapsed_str}  •  Working in background (safe to switch tabs or minimize)"
            )
            self.busy_status_changed.emit(True, f"{update.stage.capitalize()}...")
        else:
            if self.progress_bar.maximum() == 0:
                self.progress_bar.setRange(0, 100)
            pct = max(0, min(100, int(round(update.fraction * 100))))
            self.progress_bar.setValue(pct)

            snap = self._eta.update(update.processed, update.total)
            parts = [f"Elapsed: {elapsed_str}"]
            if snap.remaining_sec is not None:
                parts.append(f"Est. remaining: ~{format_duration_short(snap.remaining_sec)}")
            if snap.eta_clock:
                parts.append(f"Est. finish: {snap.eta_clock}")
            if update.stage == "transcribing" and snap.speed_x is not None:
                parts.append(f"{snap.speed_x:.1f}x")
            if update.stage == "transcribing" and update.total > 0:
                parts.append(
                    f"{format_media_clock(update.processed)} / {format_media_clock(update.total)}"
                )
            if update.cues_count > 0:
                parts.append(f"{update.cues_count} cues")

            self.eta_lbl.setVisible(True)
            self.eta_lbl.setText("  •  ".join(parts))
            self.busy_status_changed.emit(True, f"Generating {pct}%")

        self._tick_loading_animation()

    def _on_finished(self, exported: list) -> None:
        self._stop_loading_ui(keep_bar=True)
        self.progress_bar.setRange(0, 100)
        self.progress_bar.setValue(100)
        elapsed_str = format_duration_short(self._eta.elapsed_total) if self._eta else "0s"
        self.status_lbl.setText(f"Completed in {elapsed_str}.")
        self.eta_lbl.setVisible(False)
        self._last_exported = exported

        if self._mode == "editor" and self._custom_font_path and exported:
            self.font_manager.copy_font_alongside(self._custom_font_path, exported[0][1])

        names = ", ".join(p.name for _, p in exported)
        self.done_msg_lbl.setText(f"Done! Created: {names}")
        self.done_card.setVisible(True)
        self.generation_completed.emit(exported, self._last_video_path)

    def _on_failed(self, err: str) -> None:
        self._stop_loading_ui(keep_bar=False)
        self.status_lbl.setText("")
        self.generation_failed.emit(err)
        QMessageBox.critical(self, "Transcription Failed", err)

    def _on_cancelled(self) -> None:
        self._stop_loading_ui(keep_bar=False)
        self.status_lbl.setText("Cancelled.")

    def _open_last_in_vlc(self) -> None:
        if self._last_exported and self._last_video_path:
            self.open_in_vlc_requested.emit(self._last_video_path, str(self._last_exported[0][1]))

    def _open_last_in_editor(self) -> None:
        if self._last_exported:
            self.import_existing_requested.emit(str(self._last_exported[0][1]))
