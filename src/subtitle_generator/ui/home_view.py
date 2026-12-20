"""HOME screen: Folder references bar, latest 3 recent subtitle files, and MORE / VIEW ALL button."""

from __future__ import annotations

from pathlib import Path

from PySide6.QtCore import Qt, Signal
from PySide6.QtWidgets import (
    QFrame,
    QHBoxLayout,
    QLabel,
    QPushButton,
    QVBoxLayout,
    QWidget,
)

from subtitle_generator.core.settings import AppSettings, RecentSubtitleEntry


class HomeView(QWidget):
    """Minimalist Home screen displaying up to the latest 3 subtitle files plus MORE."""

    open_subtitle_requested = Signal(str)
    open_in_vlc_requested = Signal(str, str)  # (video_path, subtitle_path)
    view_all_requested = Signal()
    go_add_requested = Signal()
    configure_folders_requested = Signal()

    def __init__(self, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        root = QVBoxLayout(self)
        root.setContentsMargins(28, 22, 28, 22)
        root.setSpacing(18)

        # Folder Reference Bar
        folder_card = QFrame()
        folder_card.setProperty("card", True)
        f_layout = QHBoxLayout(folder_card)
        f_layout.setContentsMargins(14, 10, 14, 10)
        f_layout.setSpacing(16)

        self.video_folder_lbl = QLabel("Video Folder: Not set")
        self.video_folder_lbl.setProperty("role", "muted")
        self.output_folder_lbl = QLabel("Output: Next to Video (VLC Auto-Load)")
        self.output_folder_lbl.setProperty("role", "muted")

        change_folders_btn = QPushButton("Change Folders")
        change_folders_btn.setProperty("compact", True)
        change_folders_btn.clicked.connect(self.configure_folders_requested.emit)

        f_layout.addWidget(self.video_folder_lbl, 1)
        f_layout.addWidget(self.output_folder_lbl, 1)
        f_layout.addWidget(change_folders_btn)
        root.addWidget(folder_card)

        # Header Row
        hdr = QHBoxLayout()
        title = QLabel("Recent Subtitle Files")
        title.setProperty("role", "title")
        self.count_pill = QLabel("Latest 3")
        self.count_pill.setProperty("badge", "pill")
        new_btn = QPushButton("+ Create New Subtitles")
        new_btn.setProperty("accent", "primary")
        new_btn.clicked.connect(self.go_add_requested.emit)

        hdr.addWidget(title)
        hdr.addWidget(self.count_pill)
        hdr.addStretch(1)
        hdr.addWidget(new_btn)
        root.addLayout(hdr)

        # Latest 3 container
        self.list_container = QVBoxLayout()
        self.list_container.setSpacing(10)
        root.addLayout(self.list_container)

        # MORE / VIEW ALL button
        self.more_btn = QPushButton("MORE / VIEW ALL")
        self.more_btn.setMinimumHeight(38)
        self.more_btn.clicked.connect(self.view_all_requested.emit)
        root.addWidget(self.more_btn)

        root.addStretch(1)

    def refresh(self, settings: AppSettings) -> None:
        vdir = settings.video_source_dir or "Not set"
        if settings.save_next_to_video:
            odir = "Next to Video (VLC Auto-Load)"
        else:
            odir = settings.srt_output_dir or "Not set"
        self.video_folder_lbl.setText(f"Video Folder: {vdir}")
        self.output_folder_lbl.setText(f"Output: {odir}")

        while self.list_container.count():
            item = self.list_container.takeAt(0)
            widget = item.widget()
            if widget:
                widget.deleteLater()

        total = len(settings.recent_subtitles)
        latest = settings.get_latest_recents(3)
        self.more_btn.setText(f"MORE / VIEW ALL ({total})")
        self.more_btn.setVisible(total > 0)

        if not latest:
            empty_card = QFrame()
            empty_card.setProperty("card", True)
            ec_lay = QVBoxLayout(empty_card)
            ec_lay.setContentsMargins(28, 32, 28, 32)
            ec_lay.setSpacing(8)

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
            sub.setMinimumHeight(36)

            ec_lay.addWidget(msg)
            ec_lay.addWidget(sub)
            self.list_container.addWidget(empty_card)
            return

        for entry in latest:
            self.list_container.addWidget(self._build_entry_card(entry))

    def _build_entry_card(self, entry: RecentSubtitleEntry) -> QFrame:
        card = QFrame()
        card.setProperty("card", True)
        lay = QHBoxLayout(card)
        lay.setContentsMargins(16, 12, 16, 12)
        lay.setSpacing(12)

        info_col = QVBoxLayout()
        info_col.setSpacing(3)

        top_line = QHBoxLayout()
        name_lbl = QLabel(entry.filename)
        name_lbl.setProperty("role", "subtitle")
        mode_pill = QLabel("Video Editing" if entry.mode == "editor" else "Movie")
        mode_pill.setProperty("badge", "pill")
        lang_pill = QLabel(entry.language)
        lang_pill.setProperty("badge", "pill")

        top_line.addWidget(name_lbl)
        top_line.addWidget(mode_pill)
        top_line.addWidget(lang_pill)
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
