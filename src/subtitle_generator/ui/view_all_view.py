"""MORE / VIEW ALL screen: Full searchable and filterable history of all subtitle files."""

from __future__ import annotations

from pathlib import Path

from PySide6.QtCore import Qt, Signal
from PySide6.QtWidgets import (
    QComboBox,
    QFrame,
    QHBoxLayout,
    QLabel,
    QLineEdit,
    QPushButton,
    QScrollArea,
    QVBoxLayout,
    QWidget,
)

from subtitle_generator.core.settings import AppSettings, RecentSubtitleEntry


class ViewAllView(QWidget):
    """Full list of previously added/generated subtitle files (paired with BACK TO HOME nav)."""

    open_subtitle_requested = Signal(str)
    open_in_vlc_requested = Signal(str, str)
    remove_recent_requested = Signal(str)

    def __init__(self, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self._entries: list[RecentSubtitleEntry] = []

        root = QVBoxLayout(self)
        root.setContentsMargins(28, 22, 28, 22)
        root.setSpacing(14)

        title = QLabel("All Subtitle Files")
        title.setProperty("role", "title")
        root.addWidget(title)

        # Search + mode filter row
        filter_row = QHBoxLayout()
        self.search_edit = QLineEdit()
        self.search_edit.setPlaceholderText("Search by filename or language...")
        self.search_edit.textChanged.connect(self._render_list)

        self.mode_filter = QComboBox()
        self.mode_filter.addItem("All Modes", "all")
        self.mode_filter.addItem("Movie (.srt)", "movie")
        self.mode_filter.addItem("Video Editing (.ass)", "editor")
        self.mode_filter.currentIndexChanged.connect(self._render_list)

        filter_row.addWidget(self.search_edit, 1)
        filter_row.addWidget(self.mode_filter)
        root.addLayout(filter_row)

        scroll = QScrollArea()
        scroll.setWidgetResizable(True)
        self._inner = QWidget()
        self._list_layout = QVBoxLayout(self._inner)
        self._list_layout.setContentsMargins(0, 0, 0, 0)
        self._list_layout.setSpacing(10)
        self._list_layout.addStretch(1)
        scroll.setWidget(self._inner)
        root.addWidget(scroll, 1)

    def refresh(self, settings: AppSettings) -> None:
        self._entries = list(settings.recent_subtitles)
        self._render_list()

    def _render_list(self) -> None:
        while self._list_layout.count() > 1:
            item = self._list_layout.takeAt(0)
            w = item.widget()
            if w:
                w.deleteLater()

        query = self.search_edit.text().strip().lower()
        mode_val = str(self.mode_filter.currentData() or "all")

        matched = [
            e
            for e in self._entries
            if (mode_val == "all" or e.mode == mode_val)
            and (
                not query
                or query in e.filename.lower()
                or query in e.language.lower()
                or query in e.path.lower()
            )
        ]

        if not matched:
            empty = QLabel("No matching subtitle files.")
            empty.setProperty("role", "muted")
            empty.setAlignment(Qt.AlignmentFlag.AlignCenter)
            self._list_layout.insertWidget(0, empty)
            return

        for idx, entry in enumerate(matched):
            self._list_layout.insertWidget(idx, self._build_row_card(entry))

    def _build_row_card(self, entry: RecentSubtitleEntry) -> QFrame:
        card = QFrame()
        card.setProperty("card", True)
        lay = QHBoxLayout(card)
        lay.setContentsMargins(14, 10, 14, 10)
        lay.setSpacing(10)

        col = QVBoxLayout()
        col.setSpacing(2)
        top = QHBoxLayout()
        name_lbl = QLabel(entry.filename)
        name_lbl.setProperty("role", "subtitle")
        mode_pill = QLabel("Video Editing" if entry.mode == "editor" else "Movie")
        mode_pill.setProperty("badge", "pill")
        lang_pill = QLabel(entry.language)
        lang_pill.setProperty("badge", "pill")
        top.addWidget(name_lbl)
        top.addWidget(mode_pill)
        top.addWidget(lang_pill)
        top.addStretch(1)

        sub = QLabel(f"{entry.cue_count} cues  •  {Path(entry.path).parent}")
        sub.setProperty("role", "muted")
        col.addLayout(top)
        col.addWidget(sub)
        lay.addLayout(col, 1)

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

        rm_btn = QPushButton("Remove")
        rm_btn.setProperty("accent", "danger")
        rm_btn.setProperty("compact", True)
        rm_btn.clicked.connect(lambda _=False, p=entry.path: self.remove_recent_requested.emit(p))
        lay.addWidget(rm_btn)
        return card
