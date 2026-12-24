"""HOME screen: Distinguished folder cards, recent subtitle files, and bounded scrollable Models & Packages catalog."""

from __future__ import annotations

from pathlib import Path

from PySide6.QtCore import Qt, Signal
from PySide6.QtWidgets import (
    QFrame,
    QHBoxLayout,
    QLabel,
    QPushButton,
    QScrollArea,
    QVBoxLayout,
    QWidget,
)

from subtitle_generator.core.model_catalog import ModelSpec, list_model_specs
from subtitle_generator.core.settings import AppSettings, RecentSubtitleEntry
from subtitle_generator.services.hardware import detect_hardware
from subtitle_generator.services.model_manager import ModelManager
from subtitle_generator.services.model_validation import validate_model_for_device
from subtitle_generator.services.system_probe import probe_system
from subtitle_generator.services.translator import OfflineTranslationService


class HomeView(QWidget):
    """Minimalist Home screen displaying distinguished folders, latest 3 subtitles, MORE, and scrollable models."""

    open_subtitle_requested = Signal(str)
    open_in_vlc_requested = Signal(str, str)  # (video_path, subtitle_path)
    view_all_requested = Signal()
    go_add_requested = Signal()
    configure_folders_requested = Signal()
    manage_models_in_about_requested = Signal()

    def __init__(self, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        root = QVBoxLayout(self)
        root.setContentsMargins(28, 18, 28, 20)
        root.setSpacing(14)

        # Distinguished Folder Reference Bar (anchored at top)
        folder_card = QFrame()
        folder_card.setProperty("card", True)
        f_layout = QHBoxLayout(folder_card)
        f_layout.setContentsMargins(14, 10, 14, 10)
        f_layout.setSpacing(12)

        # Video Source Sub-Card
        self.video_subcard = QFrame()
        self.video_subcard.setProperty("subCard", True)
        vs_lay = QVBoxLayout(self.video_subcard)
        vs_lay.setContentsMargins(12, 8, 12, 8)
        vs_lay.setSpacing(4)
        vs_hdr = QHBoxLayout()
        vs_hdr.setSpacing(8)
        vs_badge = QLabel("VIDEO SOURCE")
        vs_badge.setProperty("badge", "pill")
        vs_hdr.addWidget(vs_badge)
        vs_hdr.addStretch(1)
        self.video_folder_lbl = QLabel("Not set")
        self.video_folder_lbl.setProperty("role", "mono")
        self.video_folder_lbl.setWordWrap(False)
        vs_lay.addLayout(vs_hdr)
        vs_lay.addWidget(self.video_folder_lbl)

        # Subtitle Output Sub-Card
        self.output_subcard = QFrame()
        self.output_subcard.setProperty("subCard", True)
        os_lay = QVBoxLayout(self.output_subcard)
        os_lay.setContentsMargins(12, 8, 12, 8)
        os_lay.setSpacing(4)
        os_hdr = QHBoxLayout()
        os_hdr.setSpacing(8)
        os_badge = QLabel("SUBTITLE OUTPUT")
        os_badge.setProperty("badge", "pill")
        self.auto_vlc_pill = QLabel("Auto-VLC")
        self.auto_vlc_pill.setProperty("badge", "pill")
        os_hdr.addWidget(os_badge)
        os_hdr.addWidget(self.auto_vlc_pill)
        os_hdr.addStretch(1)
        self.output_folder_lbl = QLabel("Next to Video (VLC Auto-Load)")
        self.output_folder_lbl.setProperty("role", "mono")
        self.output_folder_lbl.setWordWrap(False)
        os_lay.addLayout(os_hdr)
        os_lay.addWidget(self.output_folder_lbl)

        change_folders_btn = QPushButton("Change Folders")
        change_folders_btn.setProperty("compact", True)
        change_folders_btn.clicked.connect(self.configure_folders_requested.emit)

        f_layout.addWidget(self.video_subcard, 1)
        f_layout.addWidget(self.output_subcard, 1)
        f_layout.addWidget(change_folders_btn, alignment=Qt.AlignmentFlag.AlignVCenter)
        root.addWidget(folder_card)

        # Recent Subtitle Files Header Row (All count + MORE / VIEW ALL next to + Create New Subtitles)
        self.recent_header_layout = QHBoxLayout()
        self.recent_header_layout.setSpacing(10)
        title = QLabel("Recent Subtitle Files")
        title.setProperty("role", "title")
        self.count_pill = QLabel("All: 0")
        self.count_pill.setProperty("badge", "pill")

        self.more_btn = QPushButton("Latest 3  •  MORE / VIEW ALL")
        self.more_btn.clicked.connect(self.view_all_requested.emit)

        self.new_btn = QPushButton("+ Create New Subtitles")
        self.new_btn.setProperty("accent", "primary")
        self.new_btn.clicked.connect(self.go_add_requested.emit)

        self.recent_header_layout.addWidget(title)
        self.recent_header_layout.addWidget(self.count_pill, 0, Qt.AlignmentFlag.AlignVCenter)
        self.recent_header_layout.addStretch(1)
        self.recent_header_layout.addWidget(self.more_btn)
        self.recent_header_layout.addWidget(self.new_btn)
        root.addLayout(self.recent_header_layout)

        # Latest 3 container
        self.list_container = QVBoxLayout()
        self.list_container.setSpacing(8)
        root.addLayout(self.list_container)

        # Read-Only Offline Models & Packages Header
        models_hdr = QHBoxLayout()
        models_hdr.setSpacing(10)
        models_title_col = QVBoxLayout()
        models_title_col.setSpacing(2)
        models_title = QLabel("Offline Models & Packages")
        models_title.setProperty("role", "title")
        models_sub = QLabel(
            "Available speech recognition models and offline translation packs. "
            "Installations and removals are managed in ABOUT."
        )
        models_sub.setProperty("role", "muted")
        models_sub.setWordWrap(True)
        models_title_col.addWidget(models_title)
        models_title_col.addWidget(models_sub)

        self.manage_in_about_btn = QPushButton("Manage Installations in ABOUT →")
        self.manage_in_about_btn.setProperty("compact", True)
        self.manage_in_about_btn.clicked.connect(self.manage_models_in_about_requested.emit)

        models_hdr.addLayout(models_title_col, 1)
        models_hdr.addWidget(self.manage_in_about_btn, alignment=Qt.AlignmentFlag.AlignVCenter)
        root.addLayout(models_hdr)

        # Dedicated Bounded Scrollable Container for Models & Packages
        self.models_box = QFrame()
        self.models_box.setProperty("card", True)
        self.models_box.setMinimumHeight(180)
        mb_lay = QVBoxLayout(self.models_box)
        mb_lay.setContentsMargins(10, 10, 10, 10)
        mb_lay.setSpacing(0)

        self.models_scroll = QScrollArea()
        self.models_scroll.setWidgetResizable(True)
        models_inner = QWidget()
        self.models_container = QVBoxLayout(models_inner)
        self.models_container.setContentsMargins(2, 2, 6, 2)
        self.models_container.setSpacing(8)
        self.models_scroll.setWidget(models_inner)
        mb_lay.addWidget(self.models_scroll)
        root.addWidget(self.models_box, 1)

    def refresh(self, settings: AppSettings) -> None:
        vdir = settings.video_source_dir or "Not set"
        if settings.save_next_to_video:
            odir = "Next to Video (VLC Auto-Load)"
        else:
            odir = settings.srt_output_dir or "Not set"
        self.video_folder_lbl.setText(vdir)
        self.video_folder_lbl.setToolTip(vdir)
        self.output_folder_lbl.setText(odir)
        self.output_folder_lbl.setToolTip(odir)
        self.auto_vlc_pill.setVisible(bool(settings.save_next_to_video))

        while self.list_container.count():
            item = self.list_container.takeAt(0)
            widget = item.widget()
            if widget:
                widget.deleteLater()

        total = len(settings.recent_subtitles)
        latest = settings.get_latest_recents(3)
        self.count_pill.setText(f"All: {total}")
        self.more_btn.setText(f"Latest {len(latest)}  •  MORE / VIEW ALL")
        self.more_btn.setVisible(total > 0)

        if not latest:
            empty_card = QFrame()
            empty_card.setProperty("card", True)
            ec_lay = QVBoxLayout(empty_card)
            ec_lay.setContentsMargins(24, 20, 24, 20)
            ec_lay.setSpacing(6)

            msg = QLabel("No subtitle files yet.")
            msg.setProperty("role", "subtitle")
            msg.setAlignment(Qt.AlignmentFlag.AlignHCenter)
            sub = QLabel(
                "Click 'ADD' to generate subtitles from an .mkv or .mp4 file, "
                "or open an existing .srt / .ass file in 'EDIT'."
            )
            sub.setProperty("role", "muted")
            sub.setAlignment(Qt.AlignmentFlag.AlignHCenter)
            sub.setWordWrap(True)

            ec_lay.addWidget(msg)
            ec_lay.addWidget(sub)
            self.list_container.addWidget(empty_card)
        else:
            for entry in latest:
                self.list_container.addWidget(self._build_entry_card(entry))

        self._refresh_models_catalog()

    def _refresh_models_catalog(self) -> None:
        while self.models_container.count():
            item = self.models_container.takeAt(0)
            widget = item.widget()
            if widget:
                widget.deleteLater()

        mgr = ModelManager()
        installed = mgr.installed_models()
        profile = detect_hardware()
        sys_info = probe_system(mgr.cache_dir)

        for spec in list_model_specs():
            is_inst = spec.name in installed
            verdict = validate_model_for_device(spec, sys_info, profile, for_download=True)
            if is_inst:
                status_text = "Installed ✓"
            elif verdict.is_blocked:
                status_text = "Locked on Device"
            elif spec.tier == "basic":
                status_text = "Basic • Auto-Ready"
            else:
                status_text = "Optional • Not Installed"
            self.models_container.addWidget(self._build_readonly_model_card(spec, status_text))

        # Argos Offline Translation Packs overview card (read-only)
        try:
            langs = OfflineTranslationService().list_installed_languages()
            lang_count = len(langs)
        except Exception:
            lang_count = 0
        self.models_container.addWidget(self._build_argos_overview_card(lang_count))
        self.models_container.addStretch(1)

    def _build_readonly_model_card(self, spec: ModelSpec, status_text: str) -> QFrame:
        card = QFrame()
        card.setProperty("subCard", True)
        lay = QHBoxLayout(card)
        lay.setContentsMargins(14, 10, 14, 10)
        lay.setSpacing(12)

        icon_lbl = QLabel(spec.icon or "⚖")
        icon_lbl.setFixedSize(34, 34)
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

        desc_lbl = QLabel(spec.description)
        desc_lbl.setWordWrap(True)
        desc_lbl.setProperty("role", "muted")

        purpose_lbl = QLabel(f"Purpose: {spec.purpose}")
        purpose_lbl.setWordWrap(True)
        purpose_lbl.setProperty("role", "muted")

        col.addLayout(top)
        col.addWidget(desc_lbl)
        col.addWidget(purpose_lbl)
        lay.addLayout(col, 1)

        status_pill = QLabel(status_text)
        status_pill.setProperty("badge", "pill")
        lay.addWidget(status_pill, alignment=Qt.AlignmentFlag.AlignVCenter)
        return card

    def _build_argos_overview_card(self, lang_count: int) -> QFrame:
        card = QFrame()
        card.setProperty("subCard", True)
        lay = QHBoxLayout(card)
        lay.setContentsMargins(14, 10, 14, 10)
        lay.setSpacing(12)

        icon_lbl = QLabel("🌐")
        icon_lbl.setFixedSize(34, 34)
        icon_lbl.setAlignment(Qt.AlignmentFlag.AlignCenter)
        icon_lbl.setProperty("badge", "pill")
        lay.addWidget(icon_lbl)

        col = QVBoxLayout()
        col.setSpacing(3)
        top = QHBoxLayout()
        top.setSpacing(10)
        name_lbl = QLabel("Argos Offline Translation Packs")
        name_lbl.setProperty("role", "subtitle")
        pkg_pill = QLabel(".argosmodel")
        pkg_pill.setProperty("badge", "pill")
        top.addWidget(name_lbl)
        top.addSpacing(4)
        top.addWidget(pkg_pill, 0, Qt.AlignmentFlag.AlignVCenter)
        top.addStretch(1)

        desc_lbl = QLabel("Strictly offline multi-language subtitle translation powered by CTranslate2.")
        desc_lbl.setWordWrap(True)
        desc_lbl.setProperty("role", "muted")

        purpose_lbl = QLabel("Purpose: Translate generated subtitles into other languages without internet.")
        purpose_lbl.setWordWrap(True)
        purpose_lbl.setProperty("role", "muted")

        col.addLayout(top)
        col.addWidget(desc_lbl)
        col.addWidget(purpose_lbl)
        lay.addLayout(col, 1)

        status_pill = QLabel(f"{lang_count} Installed" if lang_count else "None Installed")
        status_pill.setProperty("badge", "pill")
        lay.addWidget(status_pill, alignment=Qt.AlignmentFlag.AlignVCenter)
        return card

    def _build_entry_card(self, entry: RecentSubtitleEntry) -> QFrame:
        card = QFrame()
        card.setProperty("card", True)
        lay = QHBoxLayout(card)
        lay.setContentsMargins(16, 10, 16, 10)
        lay.setSpacing(12)

        info_col = QVBoxLayout()
        info_col.setSpacing(3)

        top_line = QHBoxLayout()
        top_line.setSpacing(10)
        name_lbl = QLabel(entry.filename)
        name_lbl.setProperty("role", "subtitle")
        mode_pill = QLabel("Video Editing" if entry.mode == "editor" else "Movie")
        mode_pill.setProperty("badge", "pill")
        lang_pill = QLabel(entry.language)
        lang_pill.setProperty("badge", "pill")

        top_line.addWidget(name_lbl)
        top_line.addSpacing(4)
        top_line.addWidget(mode_pill, 0, Qt.AlignmentFlag.AlignVCenter)
        top_line.addWidget(lang_pill, 0, Qt.AlignmentFlag.AlignVCenter)
        top_line.addStretch(1)

        meta_lbl = QLabel(f"{entry.cue_count} cues  •  {Path(entry.path).parent}")
        meta_lbl.setProperty("role", "muted")

        info_col.addLayout(top_line)
        info_col.addWidget(meta_lbl)
        lay.addLayout(info_col, 1)

        if entry.video_path:
            vlc_btn = QPushButton("Open in VLC")
            vlc_btn.setProperty("accent", "success")
            vlc_btn.setProperty("compact", True)
            vlc_btn.clicked.connect(
                lambda _=False, v=entry.video_path, s=entry.path: self.open_in_vlc_requested.emit(v, s)
            )
            lay.addWidget(vlc_btn)

        edit_btn = QPushButton("Edit")
        edit_btn.setProperty("compact", True)
        edit_btn.clicked.connect(lambda _=False, p=entry.path: self.open_subtitle_requested.emit(p))
        lay.addWidget(edit_btn)
        return card
