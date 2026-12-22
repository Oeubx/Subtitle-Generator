"""EDIT screen: Left Bond Paper view + Right Zoom-In Cue Inspector & Video Editing Style tab."""

from __future__ import annotations

import copy
from pathlib import Path

from PySide6.QtCore import Qt, QUrl, Signal
from PySide6.QtGui import QColor, QFont, QFontDatabase, QKeySequence, QShortcut
from PySide6.QtWidgets import (
    QCheckBox,
    QColorDialog,
    QComboBox,
    QDoubleSpinBox,
    QFileDialog,
    QFrame,
    QGridLayout,
    QHBoxLayout,
    QLabel,
    QLineEdit,
    QListView,
    QListWidget,
    QListWidgetItem,
    QMessageBox,
    QPlainTextEdit,
    QPushButton,
    QScrollArea,
    QSpinBox,
    QSplitter,
    QTabWidget,
    QVBoxLayout,
    QWidget,
)

from subtitle_generator.core.consistency import (
    ConsistencyReport,
    auto_fix_document,
    check_consistency,
)
from subtitle_generator.core.font_manager import FontManager
from subtitle_generator.core.glossary import ReplacementRule, apply_replacements
from subtitle_generator.core.srt_model import (
    STYLE_PRESETS,
    SubtitleCue,
    SubtitleDocument,
    SubtitleStyle,
    load_subtitle,
    ms_to_srt_timestamp,
    parse_timestamp,
    save_subtitle,
)
from subtitle_generator.services.translator import OfflineTranslationService
from subtitle_generator.ui.dialogs import (
    FindReplaceDialog,
    ShiftTimeDialog,
    TranslateDocumentDialog,
)
from subtitle_generator.ui.workers import SegmentRetranscribeWorker, TranslationWorker


class _CueCardWidget(QFrame):
    """Single clickable cue block rendered on the Bond Paper sheet."""

    clicked = Signal(int)

    def __init__(self, position: int, cue: SubtitleCue, has_issue: bool = False, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self.position = position
        self.setProperty("cueCard", True)
        self.setProperty("selected", False)
        self.setCursor(Qt.CursorShape.PointingHandCursor)

        lay = QVBoxLayout(self)
        lay.setContentsMargins(12, 8, 12, 8)
        lay.setSpacing(2)

        hdr = QHBoxLayout()
        idx_lbl = QLabel(f"#{cue.index}")
        idx_lbl.setProperty("role", "mono")
        ts_lbl = QLabel(
            f"{ms_to_srt_timestamp(cue.start_ms)}  -->  {ms_to_srt_timestamp(cue.end_ms)}"
        )
        ts_lbl.setProperty("role", "mono")
        hdr.addWidget(idx_lbl)
        hdr.addWidget(ts_lbl)
        if has_issue:
            warn_lbl = QLabel("!")
            warn_lbl.setProperty("badge", "pill")
            hdr.addWidget(warn_lbl)
        if cue.confidence is not None and cue.confidence < 0.55:
            unc_lbl = QLabel("?")
            unc_lbl.setProperty("badge", "pill")
            unc_lbl.setToolTip(f"Low recognition confidence ({cue.confidence:.0%}) — review recommended")
            hdr.addWidget(unc_lbl)
        if cue.style_override is not None:
            st_lbl = QLabel("Styled")
            st_lbl.setProperty("badge", "pill")
            hdr.addWidget(st_lbl)
        hdr.addStretch(1)

        text_lbl = QLabel(cue.plain_text or "(empty)")
        text_lbl.setWordWrap(True)

        lay.addLayout(hdr)
        lay.addWidget(text_lbl)

    def set_selected(self, selected: bool) -> None:
        self.setProperty("selected", selected)
        self.style().unpolish(self)
        self.style().polish(self)

    def mousePressEvent(self, event) -> None:  # noqa: N802
        self.clicked.emit(self.position)
        super().mousePressEvent(event)


class EditView(QWidget):
    """Bond Paper (left) + Zoom-In Cue & Video Editing Style Inspector (right)."""

    document_saved = Signal(object, str)  # (SubtitleDocument, saved_path)
    replacement_rule_added = Signal(object)  # ReplacementRule
    open_in_vlc_requested = Signal(str, str)

    def __init__(
        self,
        font_manager: FontManager,
        translator: OfflineTranslationService,
        parent: QWidget | None = None,
    ) -> None:
        super().__init__(parent)
        self.font_manager = font_manager
        self.translator = translator

        self.document = SubtitleDocument()
        self._selected_pos: int = -1
        self._undo_stack: list[SubtitleDocument] = []
        self._redo_stack: list[SubtitleDocument] = []
        self._dirty: bool = False
        self._updating_inspector: bool = False
        self._cue_cards: list[_CueCardWidget] = []
        self._last_report = ConsistencyReport()
        self._aspect_ratio: str = "16:9"
        self._retranscribe_worker: SegmentRetranscribeWorker | None = None
        self._translate_worker: TranslationWorker | None = None
        self._media_player = None
        self._audio_output = None

        root = QVBoxLayout(self)
        root.setContentsMargins(18, 14, 18, 14)
        root.setSpacing(10)

        # --- Top Editor Action Bar ---
        top_card = QFrame()
        top_card.setProperty("card", True)
        top_bar = QHBoxLayout(top_card)
        top_bar.setContentsMargins(12, 8, 12, 8)
        top_bar.setSpacing(8)

        load_btn = QPushButton("Load .srt / .ass")
        load_btn.setProperty("compact", True)
        load_btn.clicked.connect(self._browse_open_file)

        self.mode_combo = QComboBox()
        self.mode_combo.addItem("Movie (.srt)", "movie")
        self.mode_combo.addItem("Video Editing (.ass)", "editor")
        self.mode_combo.currentIndexChanged.connect(self._on_mode_switched)

        self.check_fix_btn = QPushButton("Check && Fix Issues")
        self.check_fix_btn.setProperty("compact", True)
        self.check_fix_btn.clicked.connect(self.run_auto_fix)

        self.issues_pill = QLabel("All good ✓")
        self.issues_pill.setProperty("badge", "pill")

        shift_btn = QPushButton("Shift Time")
        shift_btn.setProperty("compact", True)
        shift_btn.clicked.connect(self._open_shift_dialog)

        replace_btn = QPushButton("Find && Replace...")
        replace_btn.setProperty("compact", True)
        replace_btn.clicked.connect(self.open_find_replace_dialog)

        self.uncertain_btn = QPushButton("Next Uncertain")
        self.uncertain_btn.setProperty("compact", True)
        self.uncertain_btn.setToolTip("Jump to next low-confidence cue (Alt+U)")
        self.uncertain_btn.clicked.connect(self.jump_to_next_uncertain)

        self.undo_btn = QPushButton("Undo")
        self.undo_btn.setProperty("compact", True)
        self.undo_btn.setEnabled(False)
        self.undo_btn.clicked.connect(self.undo)

        self.redo_btn = QPushButton("Redo")
        self.redo_btn.setProperty("compact", True)
        self.redo_btn.setEnabled(False)
        self.redo_btn.clicked.connect(self.redo)

        self.file_lbl = QLabel("Untitled")
        self.file_lbl.setProperty("role", "muted")

        top_bar.addWidget(load_btn)
        top_bar.addWidget(self.mode_combo)
        top_bar.addWidget(self._make_vsep())
        top_bar.addWidget(self.check_fix_btn)
        top_bar.addWidget(self.issues_pill)
        top_bar.addWidget(self.uncertain_btn)
        top_bar.addWidget(self._make_vsep())
        top_bar.addWidget(shift_btn)
        top_bar.addWidget(replace_btn)
        top_bar.addWidget(self.undo_btn)
        top_bar.addWidget(self.redo_btn)
        top_bar.addStretch(1)
        top_bar.addWidget(self.file_lbl)
        root.addWidget(top_card)

        # --- Main Splitter: Left Bond Paper | Right Zoom-In Inspector ---
        splitter = QSplitter(Qt.Orientation.Horizontal)

        # Left Pane: Bond Paper Sheet
        bond_container = QFrame()
        bond_container.setObjectName("bondPaperContainer")
        bc_lay = QVBoxLayout(bond_container)
        bc_lay.setContentsMargins(16, 16, 16, 16)

        self.bond_scroll = QScrollArea()
        self.bond_scroll.setWidgetResizable(True)

        self.bond_sheet = QFrame()
        self.bond_sheet.setObjectName("bondPaperSheet")
        self.bond_sheet_layout = QVBoxLayout(self.bond_sheet)
        self.bond_sheet_layout.setContentsMargins(20, 20, 20, 20)
        self.bond_sheet_layout.setSpacing(8)
        self.bond_sheet_layout.addStretch(1)

        self.bond_scroll.setWidget(self.bond_sheet)
        bc_lay.addWidget(self.bond_scroll)
        splitter.addWidget(bond_container)

        # Right Pane: Tabbed Zoom-In Cue & Video Editing Style Inspector
        self.right_tabs = QTabWidget()
        self.cue_tab = self._build_cue_inspector_tab()
        self.style_tab = self._build_style_inspector_tab()
        self.right_tabs.addTab(self.cue_tab, "Cue Inspector")
        self.right_tabs.addTab(self.style_tab, "Style (Video Editing)")
        splitter.addWidget(self.right_tabs)

        splitter.setSizes([540, 440])
        root.addWidget(splitter, 1)

        # Keyboard shortcuts
        QShortcut(QKeySequence.StandardKey.Save, self, activated=self.save_current)
        QShortcut(QKeySequence.StandardKey.Undo, self, activated=self.undo)
        QShortcut(QKeySequence.StandardKey.Redo, self, activated=self.redo)
        QShortcut(QKeySequence("Alt+Up"), self, activated=lambda: self.select_cue(self._selected_pos - 1))
        QShortcut(QKeySequence("Alt+Down"), self, activated=lambda: self.select_cue(self._selected_pos + 1))
        QShortcut(QKeySequence("Alt+Left"), self, activated=lambda: self._nudge_selected("start", -100))
        QShortcut(QKeySequence("Alt+Right"), self, activated=lambda: self._nudge_selected("start", 100))
        QShortcut(QKeySequence("Alt+U"), self, activated=self.jump_to_next_uncertain)

        self.set_preview_aspect_ratio("16:9")
        self._render_bond_paper()
        self._sync_cue_action_states()
        self._update_style_preview()

    @staticmethod
    def _make_vsep() -> QFrame:
        sep = QFrame()
        sep.setFrameShape(QFrame.Shape.VLine)
        sep.setFrameShadow(QFrame.Shadow.Sunken)
        return sep

    def _sync_cue_action_states(self) -> None:
        has_cues = bool(self.document.cues)
        for widget in (
            self.save_btn,
            self.retranscript_btn,
            self.split_btn,
            self.merge_btn,
            self.del_btn,
            self.start_edit,
            self.end_edit,
            self.cue_text_edit,
        ):
            widget.setEnabled(has_cues)

    # ------------------------------------------------------------------
    # Right Pane Builders
    # ------------------------------------------------------------------
    def _build_cue_inspector_tab(self) -> QWidget:
        scroll = QScrollArea()
        scroll.setWidgetResizable(True)
        panel = QWidget()
        lay = QVBoxLayout(panel)
        lay.setContentsMargins(14, 14, 14, 14)
        lay.setSpacing(10)

        self.cue_header_lbl = QLabel("Select a subtitle cue on the left")
        self.cue_header_lbl.setProperty("role", "subtitle")
        self.cue_metrics_lbl = QLabel("")
        self.cue_metrics_lbl.setProperty("role", "muted")
        lay.addWidget(self.cue_header_lbl)
        lay.addWidget(self.cue_metrics_lbl)

        # Start Timestamp + Earlier/Later Nudges
        start_row = QHBoxLayout()
        start_row.addWidget(QLabel("Start:"))
        self.start_edit = QLineEdit()
        self.start_edit.setPlaceholderText("00:00:00,000")
        self.start_edit.editingFinished.connect(self._apply_inspector_edit)
        s_earlier = QPushButton("Earlier -0.1s")
        s_earlier.setProperty("compact", True)
        s_earlier.clicked.connect(lambda: self._nudge_selected("start", -100))
        s_later = QPushButton("Later +0.1s")
        s_later.setProperty("compact", True)
        s_later.clicked.connect(lambda: self._nudge_selected("start", 100))
        start_row.addWidget(self.start_edit, 1)
        start_row.addWidget(s_earlier)
        start_row.addWidget(s_later)
        lay.addLayout(start_row)

        # End Timestamp + Earlier/Later Nudges
        end_row = QHBoxLayout()
        end_row.addWidget(QLabel("End:  "))
        self.end_edit = QLineEdit()
        self.end_edit.setPlaceholderText("00:00:02,000")
        self.end_edit.editingFinished.connect(self._apply_inspector_edit)
        e_earlier = QPushButton("Earlier -0.1s")
        e_earlier.setProperty("compact", True)
        e_earlier.clicked.connect(lambda: self._nudge_selected("end", -100))
        e_later = QPushButton("Later +0.1s")
        e_later.setProperty("compact", True)
        e_later.clicked.connect(lambda: self._nudge_selected("end", 100))
        end_row.addWidget(self.end_edit, 1)
        end_row.addWidget(e_earlier)
        end_row.addWidget(e_later)
        lay.addLayout(end_row)

        # Zoomed-in Subtitle Text Box
        self.cue_text_edit = QPlainTextEdit()
        self.cue_text_edit.setPlaceholderText("Edit subtitle text here...")
        self.cue_text_edit.setMinimumHeight(96)
        self.cue_text_edit.setMaximumHeight(130)
        self.cue_text_edit.textChanged.connect(self._on_cue_text_changed)
        lay.addWidget(self.cue_text_edit)

        # Collapsible Mini Video Preview (with graceful MKV fallback)
        self.toggle_preview_btn = QPushButton("▶ Show Video Preview (Optional)")
        self.toggle_preview_btn.setProperty("compact", True)
        self.toggle_preview_btn.clicked.connect(self._toggle_video_preview)
        lay.addWidget(self.toggle_preview_btn)

        self.video_preview_box = QFrame()
        self.video_preview_box.setProperty("card", True)
        self.video_preview_box.setVisible(False)
        vp_lay = QVBoxLayout(self.video_preview_box)
        vp_lay.setContentsMargins(8, 8, 8, 8)
        self.video_status_lbl = QLabel("Attach or open a paired video to preview.")
        self.video_status_lbl.setProperty("role", "muted")
        self.video_status_lbl.setWordWrap(True)
        vp_ctrl = QHBoxLayout()
        self.play_pause_btn = QPushButton("Play / Pause")
        self.play_pause_btn.setProperty("compact", True)
        self.play_pause_btn.clicked.connect(self._toggle_play_pause)
        attach_vid_btn = QPushButton("Link Video...")
        attach_vid_btn.setProperty("compact", True)
        attach_vid_btn.clicked.connect(self._link_video_file)
        vp_ctrl.addWidget(self.play_pause_btn)
        vp_ctrl.addWidget(attach_vid_btn)
        vp_ctrl.addStretch(1)
        self.video_holder_layout = QVBoxLayout()
        vp_lay.addLayout(self.video_holder_layout)
        vp_lay.addWidget(self.video_status_lbl)
        vp_lay.addLayout(vp_ctrl)
        lay.addWidget(self.video_preview_box)

        # Primary Action Buttons: Save, Retranscript, Check & Fix, Translate
        row1 = QHBoxLayout()
        self.save_btn = QPushButton("Save")
        self.save_btn.setProperty("accent", "primary")
        self.save_btn.clicked.connect(self.save_current)

        self.retranscript_btn = QPushButton("Retranscript")
        self.retranscript_btn.clicked.connect(self._retranscript_selected_cue)

        row1.addWidget(self.save_btn, 1)
        row1.addWidget(self.retranscript_btn, 1)
        lay.addLayout(row1)

        row2 = QHBoxLayout()
        autofix_btn = QPushButton("Check && Fix All")
        autofix_btn.clicked.connect(self.run_auto_fix)
        translate_btn = QPushButton("Translate Offline")
        translate_btn.clicked.connect(self._open_translate_dialog)
        row2.addWidget(autofix_btn, 1)
        row2.addWidget(translate_btn, 1)
        lay.addLayout(row2)

        # Cue Operations: Add, Split, Merge, Delete
        row3 = QHBoxLayout()
        add_btn = QPushButton("+ Add")
        add_btn.setProperty("compact", True)
        add_btn.clicked.connect(self.add_cue_after_selected)
        self.split_btn = QPushButton("Split")
        self.split_btn.setProperty("compact", True)
        self.split_btn.clicked.connect(self.split_selected_cue)
        self.merge_btn = QPushButton("Merge Next")
        self.merge_btn.setProperty("compact", True)
        self.merge_btn.clicked.connect(self.merge_with_next_cue)
        self.del_btn = QPushButton("Delete")
        self.del_btn.setProperty("accent", "danger")
        self.del_btn.setProperty("compact", True)
        self.del_btn.clicked.connect(self.delete_selected_cue)
        row3.addWidget(add_btn)
        row3.addWidget(self.split_btn)
        row3.addWidget(self.merge_btn)
        row3.addWidget(self.del_btn)
        lay.addLayout(row3)

        self.vlc_btn = QPushButton("Open in VLC")
        self.vlc_btn.setProperty("accent", "success")
        self.vlc_btn.clicked.connect(self._launch_vlc)
        lay.addWidget(self.vlc_btn)

        # Consistency Issues List
        issues_hdr = QLabel("Consistency Issues (Click to jump)")
        issues_hdr.setProperty("role", "muted")
        lay.addWidget(issues_hdr)
        self.issues_list = QListWidget()
        self.issues_list.setMaximumHeight(110)
        self.issues_list.itemClicked.connect(self._on_issue_clicked)
        lay.addWidget(self.issues_list)

        lay.addStretch(1)
        scroll.setWidget(panel)
        return scroll

    def _build_style_inspector_tab(self) -> QWidget:
        scroll = QScrollArea()
        scroll.setWidgetResizable(True)
        panel = QWidget()
        lay = QVBoxLayout(panel)
        lay.setContentsMargins(14, 14, 14, 14)
        lay.setSpacing(10)

        # Scope & Preset
        scope_row = QHBoxLayout()
        scope_row.addWidget(QLabel("Scope:"))
        self.style_scope_combo = QComboBox()
        self.style_scope_combo.addItem("All Subtitles (Global)", "global")
        self.style_scope_combo.addItem("Selected Cue Override", "cue")
        self.style_scope_combo.currentIndexChanged.connect(self._sync_style_controls_from_active)
        self.clear_override_btn = QPushButton("Clear Override")
        self.clear_override_btn.setProperty("compact", True)
        self.clear_override_btn.clicked.connect(self._clear_cue_override)
        scope_row.addWidget(self.style_scope_combo, 1)
        scope_row.addWidget(self.clear_override_btn)
        lay.addLayout(scope_row)

        preset_row = QHBoxLayout()
        preset_row.addWidget(QLabel("Preset:"))
        self.style_preset_combo = QComboBox()
        self.style_preset_combo.addItem("Custom", "")
        for name in STYLE_PRESETS:
            self.style_preset_combo.addItem(name, name)
        self.style_preset_combo.currentIndexChanged.connect(self._apply_style_preset)
        preset_row.addWidget(self.style_preset_combo, 1)
        lay.addLayout(preset_row)

        # Font Family + Upload .ttf/.otf
        font_row = QHBoxLayout()
        self.font_combo = QComboBox()
        font_view = QListView()
        font_view.setMaximumHeight(260)
        font_view.setVerticalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAsNeeded)
        self.font_combo.setView(font_view)
        self.font_combo.setMaxVisibleItems(10)
        self.font_combo.addItems(sorted(QFontDatabase.families()))
        self.font_combo.currentTextChanged.connect(self._on_style_control_changed)
        upload_btn = QPushButton("Upload .ttf/.otf")
        upload_btn.setProperty("compact", True)
        upload_btn.clicked.connect(self._upload_font_in_editor)
        font_row.addWidget(self.font_combo, 1)
        font_row.addWidget(upload_btn)
        lay.addLayout(font_row)

        # Size, Bold, Italic, Underline
        typo_row = QHBoxLayout()
        typo_row.addWidget(QLabel("Size:"))
        self.font_size_spin = QSpinBox()
        self.font_size_spin.setRange(12, 120)
        self.font_size_spin.setValue(48)
        self.font_size_spin.valueChanged.connect(self._on_style_control_changed)
        self.bold_cb = QCheckBox("Bold")
        self.italic_cb = QCheckBox("Italic")
        self.underline_cb = QCheckBox("Underline")
        for cb in (self.bold_cb, self.italic_cb, self.underline_cb):
            cb.toggled.connect(self._on_style_control_changed)
        typo_row.addWidget(self.font_size_spin)
        typo_row.addWidget(self.bold_cb)
        typo_row.addWidget(self.italic_cb)
        typo_row.addWidget(self.underline_cb)
        typo_row.addStretch(1)
        lay.addLayout(typo_row)

        # Colors Row + Outline/Shadow Row (split cleanly to prevent horizontal overflow)
        color_row = QHBoxLayout()
        self.text_color_btn = QPushButton("Text Color")
        self.text_color_btn.setProperty("compact", True)
        self.text_color_btn.clicked.connect(lambda: self._pick_color("primary"))
        self.outline_color_btn = QPushButton("Outline Color")
        self.outline_color_btn.setProperty("compact", True)
        self.outline_color_btn.clicked.connect(lambda: self._pick_color("outline"))
        color_row.addWidget(self.text_color_btn, 1)
        color_row.addWidget(self.outline_color_btn, 1)
        lay.addLayout(color_row)

        stroke_row = QHBoxLayout()
        self.outline_spin = QDoubleSpinBox()
        self.outline_spin.setRange(0.0, 10.0)
        self.outline_spin.setSingleStep(0.5)
        self.outline_spin.setPrefix("Outline: ")
        self.outline_spin.valueChanged.connect(self._on_style_control_changed)
        self.shadow_spin = QDoubleSpinBox()
        self.shadow_spin.setRange(0.0, 10.0)
        self.shadow_spin.setSingleStep(0.5)
        self.shadow_spin.setPrefix("Shadow: ")
        self.shadow_spin.valueChanged.connect(self._on_style_control_changed)
        stroke_row.addWidget(self.outline_spin, 1)
        stroke_row.addWidget(self.shadow_spin, 1)
        lay.addLayout(stroke_row)

        # 9-Point Alignment Grid + Margins
        align_hdr = QHBoxLayout()
        align_hdr.addWidget(QLabel("Placement (9-Point Grid):"))
        self.margin_v_spin = QSpinBox()
        self.margin_v_spin.setRange(0, 300)
        self.margin_v_spin.setPrefix("Margin V: ")
        self.margin_v_spin.valueChanged.connect(self._on_style_control_changed)
        align_hdr.addStretch(1)
        align_hdr.addWidget(self.margin_v_spin)
        lay.addLayout(align_hdr)

        grid = QGridLayout()
        grid.setSpacing(4)
        self._align_buttons: dict[int, QPushButton] = {}
        # ASS alignment mapping: top=7,8,9 | mid=4,5,6 | bottom=1,2,3
        layout_map = [
            (7, "TL"), (8, "TC"), (9, "TR"),
            (4, "ML"), (5, "MC"), (6, "MR"),
            (1, "BL"), (2, "BC"), (3, "BR"),
        ]
        for idx, (ass_code, label) in enumerate(layout_map):
            btn = QPushButton(label)
            btn.setProperty("compact", True)
            btn.setCheckable(True)
            btn.clicked.connect(lambda _=False, c=ass_code: self._set_alignment(c))
            self._align_buttons[ass_code] = btn
            grid.addWidget(btn, idx // 3, idx % 3)
        lay.addLayout(grid)

        # Live Preview Box with 16:9 | 9:16 toggle
        prev_hdr = QHBoxLayout()
        prev_hdr.addWidget(QLabel("Live Style Preview:"))
        self.ratio_16_9_btn = QPushButton("16:9")
        self.ratio_16_9_btn.setProperty("compact", True)
        self.ratio_16_9_btn.setCheckable(True)
        self.ratio_16_9_btn.clicked.connect(lambda: self.set_preview_aspect_ratio("16:9"))
        self.ratio_9_16_btn = QPushButton("9:16")
        self.ratio_9_16_btn.setProperty("compact", True)
        self.ratio_9_16_btn.setCheckable(True)
        self.ratio_9_16_btn.clicked.connect(lambda: self.set_preview_aspect_ratio("9:16"))
        prev_hdr.addStretch(1)
        prev_hdr.addWidget(self.ratio_16_9_btn)
        prev_hdr.addWidget(self.ratio_9_16_btn)
        lay.addLayout(prev_hdr)

        self.preview_frame = QFrame()
        self.preview_frame.setStyleSheet("background-color: #0E0E0E; border: 1px solid #333333; border-radius: 6px;")
        self.preview_frame.setFixedHeight(160)
        pf_lay = QVBoxLayout(self.preview_frame)
        pf_lay.setContentsMargins(14, 10, 14, 10)
        self.preview_text_lbl = QLabel("Sample Subtitle Preview")
        self.preview_text_lbl.setWordWrap(True)
        self.preview_text_lbl.setAlignment(Qt.AlignmentFlag.AlignHCenter | Qt.AlignmentFlag.AlignBottom)
        pf_lay.addWidget(self.preview_text_lbl, 1)
        lay.addWidget(self.preview_frame, alignment=Qt.AlignmentFlag.AlignHCenter)

        self.export_companion_srt_cb = QCheckBox("Also export plain .srt when saving .ass")
        self.copy_font_cb = QCheckBox("Copy custom font file into ./fonts/ alongside .ass")
        self.copy_font_cb.setChecked(True)
        lay.addWidget(self.export_companion_srt_cb)
        lay.addWidget(self.copy_font_cb)

        lay.addStretch(1)
        scroll.setWidget(panel)
        return scroll

    # ------------------------------------------------------------------
    # Document Loading, Saving & Undo/Redo
    # ------------------------------------------------------------------
    def is_busy(self) -> bool:
        retrans = self._retranscribe_worker is not None and self._retranscribe_worker.isRunning()
        transl = self._translate_worker is not None and self._translate_worker.isRunning()
        return retrans or transl

    def cancel_and_wait(self, timeout_ms: int = 3_000) -> None:
        if self._translate_worker is not None and self._translate_worker.isRunning():
            self._translate_worker.request_cancel()
            self._translate_worker.wait(timeout_ms)
        if self._retranscribe_worker is not None and self._retranscribe_worker.isRunning():
            self._retranscribe_worker.wait(timeout_ms)

    def load_file(self, path: str | Path, *, video_path: str | None = None) -> None:
        doc = load_subtitle(path)
        if video_path:
            doc.video_path = Path(video_path)
        self.set_document(doc)

    def set_document(self, doc: SubtitleDocument) -> None:
        self.document = doc
        self._undo_stack.clear()
        self._redo_stack.clear()
        self._dirty = False
        self._selected_pos = 0 if doc.cues else -1

        idx = self.mode_combo.findData(doc.mode)
        self._updating_inspector = True
        if idx >= 0:
            self.mode_combo.setCurrentIndex(idx)
        self._updating_inspector = False

        self.file_lbl.setText(doc.source_path.name if doc.source_path else "Untitled")
        self._sync_undo_buttons()
        self._sync_cue_action_states()
        self._refresh_consistency()
        self._render_bond_paper()
        self._sync_inspector_from_selection()
        self._sync_style_controls_from_active()
        self._update_save_button_label()

    def _push_undo_snapshot(self) -> None:
        self._undo_stack.append(self.document.clone())
        if len(self._undo_stack) > 50:
            self._undo_stack.pop(0)
        self._redo_stack.clear()
        self._dirty = True
        self._sync_undo_buttons()
        self._update_save_button_label()

    def undo(self) -> None:
        if not self._undo_stack:
            return
        self._redo_stack.append(self.document.clone())
        self.document = self._undo_stack.pop()
        self._selected_pos = min(self._selected_pos, len(self.document.cues) - 1)
        self._sync_undo_buttons()
        self._refresh_consistency()
        self._render_bond_paper()
        self._sync_inspector_from_selection()
        self._sync_style_controls_from_active()

    def redo(self) -> None:
        if not self._redo_stack:
            return
        self._undo_stack.append(self.document.clone())
        self.document = self._redo_stack.pop()
        self._selected_pos = min(self._selected_pos, len(self.document.cues) - 1)
        self._sync_undo_buttons()
        self._refresh_consistency()
        self._render_bond_paper()
        self._sync_inspector_from_selection()
        self._sync_style_controls_from_active()

    def _sync_undo_buttons(self) -> None:
        self.undo_btn.setEnabled(bool(self._undo_stack))
        self.redo_btn.setEnabled(bool(self._redo_stack))

    def _update_save_button_label(self) -> None:
        self.save_btn.setText("Save •" if self._dirty else "Save")

    def save_current(self) -> Path | None:
        target = self.document.source_path
        ext = ".ass" if self.document.mode == "editor" else ".srt"
        if target is None:
            chosen, _ = QFileDialog.getSaveFileName(
                self,
                "Save Subtitle File",
                f"subtitles{ext}",
                "ASS Subtitle (*.ass);;SRT Subtitle (*.srt)" if ext == ".ass" else "SRT Subtitle (*.srt);;ASS Subtitle (*.ass)",
            )
            if not chosen:
                return None
            target = Path(chosen)
        elif target.suffix.lower() != ext:
            target = target.with_suffix(ext)

        written = save_subtitle(
            self.document,
            target,
            also_export_srt=(self.document.mode == "editor" and self.export_companion_srt_cb.isChecked()),
        )
        if self.document.mode == "editor" and self.copy_font_cb.isChecked() and self.document.style.font_path:
            self.font_manager.copy_font_alongside(self.document.style.font_path, written[0])

        self._dirty = False
        self.file_lbl.setText(written[0].name)
        self._update_save_button_label()
        self.document_saved.emit(self.document, str(written[0]))
        return written[0]

    # ------------------------------------------------------------------
    # Bond Paper Rendering & Selection
    # ------------------------------------------------------------------
    def _refresh_consistency(self) -> None:
        self._last_report = check_consistency(self.document)
        self.issues_list.clear()
        total = len(self._last_report.issues)
        if total == 0:
            self.issues_pill.setText("All good ✓")
            self.check_fix_btn.setProperty("accent", "")
        else:
            self.issues_pill.setText(f"{total} issue(s)")
            self.check_fix_btn.setProperty("accent", "warning")
            for issue in self._last_report.issues:
                item = QListWidgetItem(f"[#{issue.cue_number}] {issue.rule_id}: {issue.message}")
                item.setData(Qt.ItemDataRole.UserRole, issue.cue_position)
                self.issues_list.addItem(item)
        self.check_fix_btn.style().unpolish(self.check_fix_btn)
        self.check_fix_btn.style().polish(self.check_fix_btn)

    def _render_bond_paper(self) -> None:
        while self.bond_sheet_layout.count() > 1:
            item = self.bond_sheet_layout.takeAt(0)
            w = item.widget()
            if w:
                w.deleteLater()
        self._cue_cards.clear()

        if not self.document.cues:
            empty = QLabel("No subtitle cues loaded.\nClick 'Load .srt / .ass' or '+ Add' to begin.")
            empty.setProperty("role", "muted")
            empty.setAlignment(Qt.AlignmentFlag.AlignCenter)
            self.bond_sheet_layout.insertWidget(0, empty)
            return

        issue_positions = {issue.cue_position for issue in self._last_report.issues}
        for pos, cue in enumerate(self.document.cues):
            card = _CueCardWidget(pos, cue, has_issue=(pos in issue_positions))
            card.clicked.connect(self.select_cue)
            card.set_selected(pos == self._selected_pos)
            self._cue_cards.append(card)
            self.bond_sheet_layout.insertWidget(pos, card)

    def select_cue(self, position: int) -> None:
        if position < 0 or position >= len(self.document.cues):
            return
        self._selected_pos = position
        for i, card in enumerate(self._cue_cards):
            card.set_selected(i == position)
        self._sync_inspector_from_selection()
        self._sync_style_controls_from_active()
        if self._media_player is not None and self.video_preview_box.isVisible():
            self._media_player.setPosition(self.document.cues[position].start_ms)

    def _sync_inspector_from_selection(self) -> None:
        self._updating_inspector = True
        try:
            if 0 <= self._selected_pos < len(self.document.cues):
                cue = self.document.cues[self._selected_pos]
                self.cue_header_lbl.setText(f"Zoomed-In Cue (#{cue.index})")
                dur_sec = cue.duration_ms / 1000.0
                if self.document.mode == "editor":
                    self.cue_metrics_lbl.setText(f"Duration: {dur_sec:.2f}s  •  {cue.cps:.1f} CPS")
                else:
                    self.cue_metrics_lbl.setText(f"Duration: {dur_sec:.2f}s")
                self.start_edit.setText(ms_to_srt_timestamp(cue.start_ms))
                self.end_edit.setText(ms_to_srt_timestamp(cue.end_ms))
                self.cue_text_edit.setPlainText(cue.text)
                self.cue_text_edit.setEnabled(True)
            else:
                self.cue_header_lbl.setText("No cue selected")
                self.cue_metrics_lbl.setText("")
                self.start_edit.setText("")
                self.end_edit.setText("")
                self.cue_text_edit.setPlainText("")
                self.cue_text_edit.setEnabled(False)
        finally:
            self._updating_inspector = False
        self._update_style_preview()

    # ------------------------------------------------------------------
    # Manual Editing Actions
    # ------------------------------------------------------------------
    def _on_cue_text_changed(self) -> None:
        if self._updating_inspector or not (0 <= self._selected_pos < len(self.document.cues)):
            return
        new_text = self.cue_text_edit.toPlainText()
        cue = self.document.cues[self._selected_pos]
        if new_text == cue.text:
            return
        self._push_undo_snapshot()
        self.document.cues[self._selected_pos].text = new_text
        self._refresh_consistency()
        self._render_bond_paper()
        self._update_style_preview()

    def _apply_inspector_edit(self) -> None:
        if self._updating_inspector or not (0 <= self._selected_pos < len(self.document.cues)):
            return
        try:
            new_start = parse_timestamp(self.start_edit.text())
            new_end = parse_timestamp(self.end_edit.text())
        except ValueError:
            self._sync_inspector_from_selection()
            return
        cue = self.document.cues[self._selected_pos]
        if new_start == cue.start_ms and new_end == cue.end_ms:
            return
        self._push_undo_snapshot()
        self.document.cues[self._selected_pos].start_ms = new_start
        self.document.cues[self._selected_pos].end_ms = new_end
        self._refresh_consistency()
        self._render_bond_paper()
        self._sync_inspector_from_selection()

    def _nudge_selected(self, which: str, delta_ms: int) -> None:
        if not (0 <= self._selected_pos < len(self.document.cues)):
            return
        self._push_undo_snapshot()
        cue = self.document.cues[self._selected_pos]
        if which == "start":
            cue.start_ms = max(0, cue.start_ms + delta_ms)
            if cue.end_ms <= cue.start_ms:
                cue.end_ms = cue.start_ms + 500
        else:
            cue.end_ms = max(cue.start_ms + 100, cue.end_ms + delta_ms)
        self._refresh_consistency()
        self._render_bond_paper()
        self._sync_inspector_from_selection()

    def run_auto_fix(self) -> None:
        if not self.document.cues:
            return
        self._push_undo_snapshot()
        self.document = auto_fix_document(self.document)
        self._selected_pos = min(self._selected_pos, len(self.document.cues) - 1)
        self._refresh_consistency()
        self._render_bond_paper()
        self._sync_inspector_from_selection()

    def add_cue_after_selected(self) -> None:
        self._push_undo_snapshot()
        if 0 <= self._selected_pos < len(self.document.cues):
            prev = self.document.cues[self._selected_pos]
            start_ms = prev.end_ms + 50
            insert_at = self._selected_pos + 1
        else:
            start_ms = 0
            insert_at = len(self.document.cues)
        self.document.cues.insert(
            insert_at,
            SubtitleCue(index=insert_at + 1, start_ms=start_ms, end_ms=start_ms + 2_000, text="New subtitle line"),
        )
        self.document.renumber()
        self._selected_pos = insert_at
        self._refresh_consistency()
        self._render_bond_paper()
        self._sync_inspector_from_selection()

    def split_selected_cue(self) -> None:
        if not (0 <= self._selected_pos < len(self.document.cues)):
            return
        self._push_undo_snapshot()
        cue = self.document.cues[self._selected_pos]
        mid = cue.start_ms + max(250, cue.duration_ms // 2)
        words = cue.text.split()
        half = max(1, len(words) // 2)
        left_txt = " ".join(words[:half]) if words else cue.text
        right_txt = " ".join(words[half:]) if len(words) > 1 else cue.text

        cue.text = left_txt
        old_end = cue.end_ms
        cue.end_ms = max(cue.start_ms + 200, mid - 40)
        new_cue = SubtitleCue(
            index=cue.index + 1,
            start_ms=mid,
            end_ms=max(mid + 500, old_end),
            text=right_txt,
            style_override=copy.deepcopy(cue.style_override),
        )
        self.document.cues.insert(self._selected_pos + 1, new_cue)
        self.document.renumber()
        self._refresh_consistency()
        self._render_bond_paper()
        self._sync_inspector_from_selection()

    def merge_with_next_cue(self) -> None:
        if not (0 <= self._selected_pos < len(self.document.cues) - 1):
            return
        self._push_undo_snapshot()
        curr = self.document.cues[self._selected_pos]
        nxt = self.document.cues.pop(self._selected_pos + 1)
        curr.end_ms = max(curr.end_ms, nxt.end_ms)
        curr.text = f"{curr.text}\n{nxt.text}".strip()
        self.document.renumber()
        self._refresh_consistency()
        self._render_bond_paper()
        self._sync_inspector_from_selection()

    def delete_selected_cue(self) -> None:
        if not (0 <= self._selected_pos < len(self.document.cues)):
            return
        self._push_undo_snapshot()
        self.document.cues.pop(self._selected_pos)
        self.document.renumber()
        self._selected_pos = min(self._selected_pos, len(self.document.cues) - 1)
        self._refresh_consistency()
        self._render_bond_paper()
        self._sync_inspector_from_selection()

    def _on_issue_clicked(self, item: QListWidgetItem) -> None:
        pos = item.data(Qt.ItemDataRole.UserRole)
        if isinstance(pos, int):
            self.select_cue(pos)

    def jump_to_next_uncertain(self) -> None:
        """Select the next cue with low recognition confidence (< 0.55), wrapping around."""
        if not self.document.cues:
            return
        total = len(self.document.cues)
        start = (self._selected_pos + 1) % total
        for offset in range(total):
            idx = (start + offset) % total
            conf = self.document.cues[idx].confidence
            if conf is not None and conf < 0.55:
                self.select_cue(idx)
                return

    def apply_find_replace(self, rule: ReplacementRule, *, remember: bool = False) -> int:
        """Apply a ReplacementRule across all cues as one undoable edit."""
        if not rule.find.strip() or not self.document.cues:
            return 0
        self._push_undo_snapshot()
        total_hits = 0
        for cue in self.document.cues:
            updated, count = apply_replacements(cue.text, [rule])
            if count > 0:
                cue.text = updated
                total_hits += count
        if total_hits == 0:
            self._undo_stack.pop()
            self._sync_undo_buttons()
            return 0
        if remember:
            self.replacement_rule_added.emit(rule)
        self._refresh_consistency()
        self._render_bond_paper()
        self._sync_inspector_from_selection()
        return total_hits

    def open_find_replace_dialog(self) -> None:
        if not self.document.cues:
            return
        dlg = FindReplaceDialog(self)
        if dlg.exec():
            rule = dlg.to_rule()
            hits = self.apply_find_replace(rule, remember=dlg.remember_rule)
            QMessageBox.information(
                self,
                "Find & Replace",
                f"Updated {hits} occurrence(s)." if hits > 0 else "No matching words found.",
            )

    def _open_shift_dialog(self) -> None:
        if not self.document.cues:
            return
        dlg = ShiftTimeDialog(self)
        if dlg.exec() and dlg.delta_ms != 0:
            self._push_undo_snapshot()
            self.document.shift_all(dlg.delta_ms)
            self._refresh_consistency()
            self._render_bond_paper()
            self._sync_inspector_from_selection()

    def _open_translate_dialog(self) -> None:
        if not self.document.cues:
            return
        dlg = TranslateDocumentDialog(self.translator, self)
        if not dlg.exec():
            return
        self._translate_worker = TranslationWorker(
            document=self.document,
            from_code=dlg.from_code,
            to_code=dlg.to_code,
            target_language_name=dlg.target_name,
            translator=self.translator,
            parent=self,
        )
        self._translate_worker.finished_ok.connect(self._on_translated_doc)
        self._translate_worker.failed.connect(lambda err: QMessageBox.warning(self, "Translation Failed", err))
        self._translate_worker.start()

    def _on_translated_doc(self, new_doc: SubtitleDocument) -> None:
        self._push_undo_snapshot()
        self.document = new_doc
        self._refresh_consistency()
        self._render_bond_paper()
        self._sync_inspector_from_selection()

    def _retranscript_selected_cue(self) -> None:
        if not (0 <= self._selected_pos < len(self.document.cues)):
            return
        if self.document.video_path is None or not self.document.video_path.exists():
            self._link_video_file()
            if self.document.video_path is None:
                return
        cue = self.document.cues[self._selected_pos]
        self.retranscript_btn.setEnabled(False)
        self.retranscript_btn.setText("Retranscribing...")
        self._retranscribe_worker = SegmentRetranscribeWorker(
            video_path=self.document.video_path,
            start_ms=cue.start_ms,
            end_ms=cue.end_ms,
            parent=self,
        )
        self._retranscribe_worker.finished_ok.connect(self._on_retranscribe_done)
        self._retranscribe_worker.failed.connect(self._on_retranscribe_fail)
        self._retranscribe_worker.start()

    def _on_retranscribe_done(self, text: str) -> None:
        self.retranscript_btn.setEnabled(True)
        self.retranscript_btn.setText("Retranscript")
        if text and 0 <= self._selected_pos < len(self.document.cues):
            self._push_undo_snapshot()
            self.document.cues[self._selected_pos].text = text
            self._refresh_consistency()
            self._render_bond_paper()
            self._sync_inspector_from_selection()

    def _on_retranscribe_fail(self, err: str) -> None:
        self.retranscript_btn.setEnabled(True)
        self.retranscript_btn.setText("Retranscript")
        QMessageBox.warning(self, "Retranscript Failed", err)

    def _browse_open_file(self) -> None:
        chosen, _ = QFileDialog.getOpenFileName(
            self,
            "Open Subtitle File",
            "",
            "Subtitle Files (*.srt *.ass);;All Files (*.*)",
        )
        if chosen:
            self.load_file(chosen)

    def _on_mode_switched(self) -> None:
        if self._updating_inspector:
            return
        new_mode = str(self.mode_combo.currentData() or "movie")
        self.document.mode = new_mode
        self._dirty = True
        self._update_save_button_label()
        self._sync_inspector_from_selection()
        if new_mode == "editor":
            self.right_tabs.setCurrentWidget(self.style_tab)

    # ------------------------------------------------------------------
    # Video Editing Style Controls & 16:9 / 9:16 Live Preview
    # ------------------------------------------------------------------
    def _active_style(self, *, create_override: bool = False) -> SubtitleStyle:
        if self.style_scope_combo.currentData() == "cue" and 0 <= self._selected_pos < len(self.document.cues):
            cue = self.document.cues[self._selected_pos]
            if cue.style_override is None and create_override:
                cue.style_override = copy.deepcopy(self.document.style)
            return cue.style_override or self.document.style
        return self.document.style

    def _sync_style_controls_from_active(self) -> None:
        self._updating_inspector = True
        try:
            st = self._active_style(create_override=False)
            idx = self.font_combo.findText(st.font_family)
            if idx >= 0:
                self.font_combo.setCurrentIndex(idx)
            else:
                self.font_combo.addItem(st.font_family)
                self.font_combo.setCurrentText(st.font_family)
            self.font_size_spin.setValue(st.font_size)
            self.bold_cb.setChecked(st.bold)
            self.italic_cb.setChecked(st.italic)
            self.underline_cb.setChecked(st.underline)
            self.outline_spin.setValue(st.outline_width)
            self.shadow_spin.setValue(st.shadow_depth)
            self.margin_v_spin.setValue(st.margin_v)
            for code, btn in self._align_buttons.items():
                btn.setChecked(code == st.alignment)
        finally:
            self._updating_inspector = False
        self._update_style_preview()

    def _on_style_control_changed(self) -> None:
        if self._updating_inspector:
            return
        self._push_undo_snapshot()
        self.document.mode = "editor"
        st = self._active_style(create_override=True)
        st.font_family = self.font_combo.currentText()
        st.font_size = self.font_size_spin.value()
        st.bold = self.bold_cb.isChecked()
        st.italic = self.italic_cb.isChecked()
        st.underline = self.underline_cb.isChecked()
        st.outline_width = self.outline_spin.value()
        st.shadow_depth = self.shadow_spin.value()
        st.margin_v = self.margin_v_spin.value()
        self._render_bond_paper()
        self._update_style_preview()

    def _apply_style_preset(self) -> None:
        preset_key = str(self.style_preset_combo.currentData() or "")
        if not preset_key or preset_key not in STYLE_PRESETS:
            return
        self._push_undo_snapshot()
        self.document.mode = "editor"
        cloned = SubtitleStyle.from_dict(STYLE_PRESETS[preset_key].to_dict())
        if self.style_scope_combo.currentData() == "cue" and 0 <= self._selected_pos < len(self.document.cues):
            self.document.cues[self._selected_pos].style_override = cloned
        else:
            self.document.style = cloned
        self._sync_style_controls_from_active()
        self._render_bond_paper()

    def _clear_cue_override(self) -> None:
        if 0 <= self._selected_pos < len(self.document.cues):
            self._push_undo_snapshot()
            self.document.cues[self._selected_pos].style_override = None
            self._sync_style_controls_from_active()
            self._render_bond_paper()

    def _upload_font_in_editor(self) -> None:
        chosen, _ = QFileDialog.getOpenFileName(
            self, "Upload Custom Font", "", "Font Files (*.ttf *.otf)"
        )
        if not chosen:
            return
        try:
            imported = self.font_manager.import_font(chosen)
            self._push_undo_snapshot()
            self.document.mode = "editor"
            st = self._active_style(create_override=True)
            st.font_family = imported.family
            st.font_path = str(imported.path)
            self._sync_style_controls_from_active()
        except Exception as exc:
            QMessageBox.warning(self, "Font Upload Failed", str(exc))

    def _pick_color(self, target: str) -> None:
        st = self._active_style(create_override=False)
        initial = QColor(st.primary_color if target == "primary" else st.outline_color)
        chosen = QColorDialog.getColor(initial, self, "Choose Subtitle Color")
        if not chosen.isValid():
            return
        self._push_undo_snapshot()
        self.document.mode = "editor"
        active = self._active_style(create_override=True)
        if target == "primary":
            active.primary_color = chosen.name().upper()
        else:
            active.outline_color = chosen.name().upper()
        self._update_style_preview()

    def _set_alignment(self, ass_code: int) -> None:
        self._push_undo_snapshot()
        self.document.mode = "editor"
        st = self._active_style(create_override=True)
        st.alignment = ass_code
        for code, btn in self._align_buttons.items():
            btn.setChecked(code == ass_code)
        self._update_style_preview()

    def set_preview_aspect_ratio(self, ratio: str) -> None:
        self._aspect_ratio = "9:16" if ratio == "9:16" else "16:9"
        self.ratio_16_9_btn.setChecked(self._aspect_ratio == "16:9")
        self.ratio_9_16_btn.setChecked(self._aspect_ratio == "9:16")
        if self._aspect_ratio == "9:16":
            self.preview_frame.setFixedSize(160, 240)
        else:
            self.preview_frame.setFixedSize(300, 168)
        self._update_style_preview()

    def _update_style_preview(self) -> None:
        st = self._active_style(create_override=False)
        sample = (
            self.document.cues[self._selected_pos].plain_text
            if 0 <= self._selected_pos < len(self.document.cues)
            else "Sample Subtitle Preview"
        )
        self.preview_text_lbl.setText(sample or "Sample Subtitle Preview")

        # Scale font size visually for preview box
        preview_pt = max(9, min(30, int(st.font_size * 0.35)))
        font = QFont(st.font_family, preview_pt)
        font.setBold(st.bold)
        font.setItalic(st.italic)
        font.setUnderline(st.underline)
        self.preview_text_lbl.setFont(font)

        h_map = {
            1: Qt.AlignmentFlag.AlignLeft, 4: Qt.AlignmentFlag.AlignLeft, 7: Qt.AlignmentFlag.AlignLeft,
            2: Qt.AlignmentFlag.AlignHCenter, 5: Qt.AlignmentFlag.AlignHCenter, 8: Qt.AlignmentFlag.AlignHCenter,
            3: Qt.AlignmentFlag.AlignRight, 6: Qt.AlignmentFlag.AlignRight, 9: Qt.AlignmentFlag.AlignRight,
        }
        v_map = {
            1: Qt.AlignmentFlag.AlignBottom, 2: Qt.AlignmentFlag.AlignBottom, 3: Qt.AlignmentFlag.AlignBottom,
            4: Qt.AlignmentFlag.AlignVCenter, 5: Qt.AlignmentFlag.AlignVCenter, 6: Qt.AlignmentFlag.AlignVCenter,
            7: Qt.AlignmentFlag.AlignTop, 8: Qt.AlignmentFlag.AlignTop, 9: Qt.AlignmentFlag.AlignTop,
        }
        self.preview_text_lbl.setAlignment(
            h_map.get(st.alignment, Qt.AlignmentFlag.AlignHCenter)
            | v_map.get(st.alignment, Qt.AlignmentFlag.AlignBottom)
        )
        self.preview_text_lbl.setStyleSheet(
            f"color: {st.primary_color}; background: transparent; border: none;"
        )

    # ------------------------------------------------------------------
    # Optional Mini Video Preview & VLC Launch
    # ------------------------------------------------------------------
    def _toggle_video_preview(self) -> None:
        visible = not self.video_preview_box.isVisible()
        self.video_preview_box.setVisible(visible)
        self.toggle_preview_btn.setText(
            "▼ Hide Video Preview" if visible else "▶ Show Video Preview (Optional)"
        )
        if visible and self._media_player is None:
            self._init_media_player()
        if visible and self.document.video_path and self._media_player is not None:
            self._media_player.setSource(QUrl.fromLocalFile(str(self.document.video_path)))

    def _init_media_player(self) -> None:
        try:
            from PySide6.QtMultimedia import QAudioOutput, QMediaPlayer
            from PySide6.QtMultimediaWidgets import QVideoWidget

            vw = QVideoWidget()
            vw.setMinimumHeight(140)
            self._audio_output = QAudioOutput(self)
            self._media_player = QMediaPlayer(self)
            self._media_player.setAudioOutput(self._audio_output)
            self._media_player.setVideoOutput(vw)
            self._media_player.errorOccurred.connect(
                lambda _err, msg: self.video_status_lbl.setText(
                    f"Codec preview unavailable ({msg}). Editing still works 100% — use 'Open in VLC' to watch."
                )
            )
            self.video_holder_layout.addWidget(vw)
            self.video_status_lbl.setText("Video preview ready.")
        except Exception as exc:
            self.video_status_lbl.setText(
                f"In-app video preview unavailable ({exc}). Use 'Open in VLC' to watch with subtitles."
            )

    def _toggle_play_pause(self) -> None:
        if self._media_player is None:
            return
        from PySide6.QtMultimedia import QMediaPlayer

        if self._media_player.playbackState() == QMediaPlayer.PlaybackState.PlayingState:
            self._media_player.pause()
        else:
            self._media_player.play()

    def _link_video_file(self) -> None:
        chosen, _ = QFileDialog.getOpenFileName(
            self, "Link Video File", "", "Video Files (*.mkv *.mp4);;All Files (*.*)"
        )
        if chosen:
            self.document.video_path = Path(chosen)
            self.video_status_lbl.setText(f"Linked: {self.document.video_path.name}")
            if self._media_player is not None:
                self._media_player.setSource(QUrl.fromLocalFile(str(self.document.video_path)))

    def _launch_vlc(self) -> None:
        saved = self.save_current() if (self._dirty or self.document.source_path is None) else self.document.source_path
        if saved is None:
            return
        if self.document.video_path is None or not self.document.video_path.exists():
            self._link_video_file()
            if self.document.video_path is None:
                return
        self.open_in_vlc_requested.emit(str(self.document.video_path), str(saved))
