"""Headless pytest-qt smoke tests for MainWindow, navigation, theme toggle, Add, Edit/Style, and About."""

from __future__ import annotations

from pathlib import Path

from subtitle_generator.core.font_manager import FontManager
from subtitle_generator.core.settings import SettingsStore
from subtitle_generator.core.srt_model import load_subtitle
from subtitle_generator.ui.main_window import MainWindow


def test_navigation_theme_and_home_latest_3_to_view_all(qtbot, tmp_path: Path, monkeypatch) -> None:
    store = SettingsStore(config_path=tmp_path / "settings.json")
    settings = store.load()
    settings.first_run_completed = True
    for i in range(1, 5):
        p = tmp_path / f"movie0{i}-english.srt"
        p.write_text("1\n00:00:01,000 --> 00:00:03,000\nHello\n", encoding="utf-8")
        settings.add_recent(p, mode="movie", language="English", cue_count=1)
    store.save(settings)

    win = MainWindow(
        settings_store=store,
        font_manager=FontManager(fonts_dir=tmp_path / "fonts"),
        prompt_first_run=False,
    )
    qtbot.addWidget(win)

    # Light -> Dark toggle persists
    assert win.settings.theme == "light"
    win.toggle_theme()
    assert win.settings.theme == "dark"
    assert store.load().theme == "dark"

    # Home shows All count on header, Latest 3 • MORE / VIEW ALL next to + Create New Subtitles,
    # and read-only models inside bounded scrollable models_box linking to ABOUT
    assert win.home_nav_btn.text() == "HOME"
    assert win.home_view.count_pill.text() == "All: 4"
    assert "Latest 3" in win.home_view.more_btn.text()
    assert "MORE / VIEW ALL" in win.home_view.more_btn.text()
    assert win.home_view.recent_header_layout.indexOf(win.home_view.more_btn) >= 0
    assert win.home_view.recent_header_layout.indexOf(win.home_view.new_btn) == (
        win.home_view.recent_header_layout.indexOf(win.home_view.more_btn) + 1
    )
    assert hasattr(win.home_view, "models_box")
    assert hasattr(win.home_view, "models_scroll")
    assert win.home_view.models_container.count() >= 7
    assert win.home_view.auto_vlc_pill.isHidden() is False

    # Clicking Manage Installations in ABOUT switches to ABOUT
    win.home_view.manage_in_about_btn.click()
    assert win.stack.currentWidget() is win.about_view
    win.home_nav_btn.click()

    # Clicking MORE switches top nav button to BACK TO HOME
    win.home_view.more_btn.click()
    assert win.stack.currentWidget() is win.view_all_view
    assert win.home_nav_btn.text() == "← BACK TO HOME"

    # Clicking BACK TO HOME returns to HOME
    win.home_nav_btn.click()
    assert win.stack.currentWidget() is win.home_view
    assert win.home_nav_btn.text() == "HOME"

    # ABOUT view navigation
    win.about_nav_btn.click()
    assert win.stack.currentWidget() is win.about_view

    # ADD view Movie vs Video Editing mode toggle & More Options (Basic Default: All Off)
    win.add_nav_btn.click()
    assert win.stack.currentWidget() is win.add_view
    assert win.add_view.more_options_box.isHidden() is True
    assert win.add_view.boost_dialogue_cb.isChecked() is False
    assert win.add_view.disable_vad_cb.isChecked() is False
    assert win.add_view.recover_gaps_cb.isChecked() is False
    assert win.add_view.refine_uncertain_cb.isChecked() is False
    assert win.add_view.also_srt_cb.isChecked() is False
    assert "Default: Off" in win.add_view.more_options_btn.text()

    win.add_view.more_options_btn.click()
    assert win.add_view.more_options_box.isHidden() is False
    # All 4 processing checkboxes sit on the single more_checks_row above gloss_row
    for cb in (
        win.add_view.boost_dialogue_cb,
        win.add_view.disable_vad_cb,
        win.add_view.recover_gaps_cb,
        win.add_view.refine_uncertain_cb,
    ):
        assert win.add_view.more_checks_row.indexOf(cb) >= 0
    assert win.add_view.gloss_row.indexOf(win.add_view.glossary_edit) >= 0
    assert win.add_view.editor_options_box.isHidden() is True

    # Active model download on ABOUT engages MainWindow.has_active_jobs() and busy pill routing
    monkeypatch.setattr(win.about_view, "is_busy", lambda: True)
    assert win.has_active_jobs() is True
    win.about_view.busy_status_changed.emit(True, "Downloading medium 25%")
    assert win.busy_pill_btn.isHidden() is False
    win.busy_pill_btn.click()
    assert win.stack.currentWidget() is win.about_view
    monkeypatch.setattr(win.about_view, "is_busy", lambda: False)
    win.about_view.busy_status_changed.emit(False, "")
    win.add_nav_btn.click()
    win.add_view.set_mode("editor")
    assert win.add_view.editor_options_box.isHidden() is False
    win.add_view.boost_dialogue_cb.setChecked(True)
    assert "1 Active" in win.add_view.more_options_btn.text()
    win.add_view.reset_more_options_to_default()
    assert win.add_view.boost_dialogue_cb.isChecked() is False
    assert "Default: Off" in win.add_view.more_options_btn.text()

    # Theme QSS includes green-check SVG indicator, QToolTip styling, and bounded combobox-popup
    from subtitle_generator.ui.theme import get_theme_qss

    for mode_theme in ("light", "dark"):
        qss = get_theme_qss(mode_theme)
        assert "combobox-popup: 0" in qss
        assert "check_green_" in qss
        assert "QToolTip" in qss

    # _InfoBadgeButton shows tooltip immediately on hover enterEvent
    from PySide6.QtCore import QEvent, QPointF
    from PySide6.QtGui import QEnterEvent
    from PySide6.QtWidgets import QToolTip

    shown_tips: list[str] = []
    monkeypatch.setattr(QToolTip, "showText", lambda _pos, text, _w=None: shown_tips.append(text))
    info_btn = win.add_view._make_info_btn("Test hover description")
    ev = QEnterEvent(QPointF(5, 5), QPointF(5, 5), QPointF(5, 5))
    info_btn.enterEvent(ev)
    assert shown_tips == ["Test hover description"]


def test_edit_view_bond_paper_autofix_undo_and_ass_style(qtbot, tmp_path: Path) -> None:
    srt_path = tmp_path / "messy-english.srt"
    srt_path.write_text(
        "5\n00:00:04,000 --> 00:00:06,000\nSecond cue\n\n"
        "2\n00:00:01,000 --> 00:00:04,500\nFirst cue overlaps\n",
        encoding="utf-8",
    )

    store = SettingsStore(config_path=tmp_path / "settings.json")
    win = MainWindow(
        settings_store=store,
        font_manager=FontManager(fonts_dir=tmp_path / "fonts"),
        prompt_first_run=False,
    )
    qtbot.addWidget(win)

    win.open_subtitle_in_editor(str(srt_path))
    assert win.stack.currentWidget() is win.edit_view
    assert len(win.edit_view.document.cues) == 2
    assert win.edit_view.issues_list.count() > 0

    # Auto-fix resolves all structural issues
    win.edit_view.run_auto_fix()
    assert win.edit_view.issues_list.count() == 0
    assert win.edit_view.document.cues[0].text == "First cue overlaps"

    # Edit text & nudge timestamp on right Zoom-In inspector
    win.edit_view.select_cue(0)
    win.edit_view.cue_text_edit.setPlainText("Edited subtitle text")
    assert win.edit_view.document.cues[0].text == "Edited subtitle text"

    # Undo restores pre-edit text
    win.edit_view.undo()
    assert win.edit_view.document.cues[0].text == "First cue overlaps"

    # Video Editing style controls + 9:16 preview toggle + save as .ass
    win.edit_view.set_preview_aspect_ratio("9:16")
    assert win.edit_view.preview_frame.width() < win.edit_view.preview_frame.height()
    win.edit_view.font_size_spin.setValue(60)
    assert win.edit_view.document.mode == "editor"
    assert win.edit_view.document.style.font_size == 60

    saved_path = win.edit_view.save_current()
    assert saved_path is not None
    assert saved_path.suffix == ".ass"
    reloaded = load_subtitle(saved_path)
    assert reloaded.mode == "editor"
    assert reloaded.style.font_size == 60
    # Verify Check && Fix escaped ampersand, bounded font dropdown, and active ratio state
    assert "&&" in win.edit_view.check_fix_btn.text()
    assert win.edit_view.font_combo.maxVisibleItems() <= 10
    assert win.edit_view.font_combo.view().maximumHeight() <= 260
    assert win.edit_view.save_btn.isEnabled() is True
    assert win.edit_view.ratio_9_16_btn.isChecked() is True
    assert win.edit_view.ratio_16_9_btn.isChecked() is False


def test_add_navigation_survives_inaccessible_video_folder(qtbot, tmp_path: Path, monkeypatch) -> None:
    store = SettingsStore(config_path=tmp_path / "settings.json")
    settings = store.load()
    settings.first_run_completed = True
    settings.video_source_dir = str(tmp_path / "restricted_movies")
    store.save(settings)

    win = MainWindow(
        settings_store=store,
        font_manager=FontManager(fonts_dir=tmp_path / "fonts"),
        prompt_first_run=False,
    )
    qtbot.addWidget(win)

    orig_exists = Path.exists

    def deny_restricted(self: Path) -> bool:
        if self.name == "restricted_movies":
            raise PermissionError("Access is denied")
        return orig_exists(self)

    monkeypatch.setattr(Path, "exists", deny_restricted)

    # Clicking ADD and + Create New Subtitles must still navigate cleanly to AddView
    win.add_nav_btn.click()
    assert win.stack.currentWidget() is win.add_view
    assert "Cannot read Video Folder" in win.add_view.folder_videos_list.item(0).text()

    win.show_home()
    win.home_view.go_add_requested.emit()
    assert win.stack.currentWidget() is win.add_view


def test_moving_progress_eta_close_blocker_and_background_toast(qtbot, tmp_path: Path, monkeypatch) -> None:
    from PySide6.QtGui import QCloseEvent
    from PySide6.QtWidgets import QMessageBox

    from subtitle_generator.core.progress import ProgressUpdate

    store = SettingsStore(config_path=tmp_path / "settings.json")
    win = MainWindow(
        settings_store=store,
        font_manager=FontManager(fonts_dir=tmp_path / "fonts"),
        prompt_first_run=False,
    )
    qtbot.addWidget(win)

    # 1. Indeterminate moving pulse -> determinate % + ETA
    win.add_view.apply_progress_update(
        ProgressUpdate(stage="downloading", fraction=None, message="Downloading model...")
    )
    assert win.add_view.progress_bar.minimum() == 0
    assert win.add_view.progress_bar.maximum() == 0
    assert win.busy_pill_btn.isHidden() is False

    win.add_view.apply_progress_update(
        ProgressUpdate(
            stage="transcribing",
            fraction=0.5,
            message="Transcribing...",
            processed=30.0,
            total=60.0,
            cues_count=12,
        )
    )
    assert win.add_view.progress_bar.maximum() == 100
    assert win.add_view.progress_bar.value() == 50
    assert "12 cues" in win.add_view.eta_lbl.text()

    # 2. Close blocker prevents accidental exit when a job is active
    monkeypatch.setattr(win, "has_active_jobs", lambda: True)
    monkeypatch.setattr(QMessageBox, "exec", lambda self: 0)  # user keeps running
    ev = QCloseEvent()
    win.closeEvent(ev)
    assert ev.isAccepted() is False

    # 3. Background toast stays silent when active on ADD, fires DesktopToastPopup when minimized/background
    sent_toasts: list[tuple[str, str]] = []
    if win._tray_icon is not None:
        monkeypatch.setattr(win._tray_icon, "supportsMessages", lambda: True)
        monkeypatch.setattr(
            win._tray_icon,
            "showMessage",
            lambda title, body, *a, **kw: sent_toasts.append((title, body)),
        )

    win.show_add()
    monkeypatch.setattr(win, "isMinimized", lambda: False)
    monkeypatch.setattr(win, "isActiveWindow", lambda: True)
    assert win.notify_if_background("Subtitle Generator", "Done") is False

    demo_srt = tmp_path / "demo-english-1.srt"
    demo_srt.write_text("1\n00:00:01,000 --> 00:00:02,500\nHello!\n", encoding="utf-8")

    monkeypatch.setattr(win, "isMinimized", lambda: True)
    fired = win.notify_if_background(
        "Subtitles Finished",
        "demo-english-1.srt (1 cues)",
        subtitle_path=str(demo_srt),
    )
    assert fired is True
    assert win._toast_popup.isVisible() is True
    assert win._toast_popup.title_lbl.text() == "Subtitles Finished"
    assert win._toast_popup.edit_btn.isHidden() is False
    if win._tray_icon is not None:
        assert len(sent_toasts) == 1

    # Clicking 'Edit Subtitles' on the toast opens the generated subtitle directly in EditView
    win._toast_popup.edit_btn.click()
    assert win._toast_popup.isVisible() is False
    assert win.stack.currentWidget() is win.edit_view
    assert len(win.edit_view.document.cues) == 1

    # 4. Custom scroll app icon builds all multi-resolution sizes cleanly
    from subtitle_generator.core.resources import ICON_SIZES, build_app_qicon, get_app_icon_path

    icon_path = get_app_icon_path()
    assert icon_path is not None and icon_path.exists()
    qicon = build_app_qicon()
    assert qicon.isNull() is False
    assert len(qicon.availableSizes()) >= len(ICON_SIZES)
    assert win.windowIcon().isNull() is False

    # 5. EditView Find & Replace + Remember rule + Next Uncertain (Alt+U)
    from subtitle_generator.core.glossary import ReplacementRule
    from subtitle_generator.core.srt_model import SubtitleCue, SubtitleDocument

    doc = SubtitleDocument(
        cues=[
            SubtitleCue(1, 1_000, 2_500, "We are adventures.", confidence=0.90),
            SubtitleCue(2, 3_000, 4_500, "Low conf line", confidence=0.40),
        ]
    )
    win.edit_view.set_document(doc)
    hits = win.edit_view.apply_find_replace(
        ReplacementRule(find="adventures", replace="Avengers"),
        remember=True,
    )
    assert hits == 1
    assert win.edit_view.document.cues[0].text == "We are Avengers."
    assert len(win.settings.replacement_rules) == 1

    win.edit_view.select_cue(0)
    win.edit_view.jump_to_next_uncertain()
    assert win.edit_view._selected_pos == 1


def test_add_view_cpu_warning_live_transcript_preview_and_cancel_blocker(
    qtbot, tmp_path: Path, monkeypatch
) -> None:
    from PySide6.QtWidgets import QMessageBox

    from subtitle_generator.core.srt_model import SubtitleCue

    store = SettingsStore(config_path=tmp_path / "settings.json")
    win = MainWindow(
        settings_store=store,
        font_manager=FontManager(fonts_dir=tmp_path / "fonts"),
        prompt_first_run=False,
    )
    qtbot.addWidget(win)
    add_view = win.add_view

    # 1. CPU Usage defaults to Medium with warning hidden; High reveals fan RPM & device-impact warning
    assert add_view.cpu_usage_combo.currentData() == "medium"
    assert add_view.cpu_warning_lbl.isHidden() is True

    high_idx = add_view.cpu_usage_combo.findData("high")
    add_view.cpu_usage_combo.setCurrentIndex(high_idx)
    assert add_view.cpu_warning_lbl.isHidden() is False
    assert "3,800–5,000+ RPM" in add_view.cpu_warning_lbl.text()
    assert "may heavily affect your device" in add_view.cpu_warning_lbl.text()
    assert win.settings.default_cpu_usage == "high"

    low_idx = add_view.cpu_usage_combo.findData("low")
    add_view.cpu_usage_combo.setCurrentIndex(low_idx)
    assert add_view.cpu_warning_lbl.isHidden() is True
    assert win.settings.default_cpu_usage == "low"

    # 2. Collapsible Live Transcript Preview: starts minimized, fixed height, read-only, toggleable On/Off
    assert add_view.live_preview_body.isHidden() is True
    assert add_view.live_text_edit.isReadOnly() is True
    assert add_view.live_text_edit.minimumHeight() == 170
    assert add_view.live_text_edit.maximumHeight() == 170
    assert add_view.live_enable_cb.isChecked() is True

    add_view.live_toggle_btn.click()
    assert add_view.live_preview_body.isHidden() is False
    assert "▾" in add_view.live_toggle_btn.text()

    add_view._on_live_cue(SubtitleCue(1, 65_000, 67_000, "Watch out!"))
    assert "1 line" in add_view.live_count_lbl.text()
    assert "[00:01:05]  Watch out!" in add_view.live_text_edit.toPlainText()
    assert add_view.live_autoscroll_cb.isChecked() is True
    assert add_view.boost_dialogue_cb.isChecked() is False
    assert add_view.disable_vad_cb.isChecked() is False

    # Auto-scroll keeps the scrollbar pinned at the bottom as many lines arrive
    for idx in range(2, 30):
        add_view._on_live_cue(SubtitleCue(idx, idx * 2_000, idx * 2_000 + 1_500, f"Line {idx}"))
    sb = add_view.live_text_edit.verticalScrollBar()
    assert sb.value() == sb.maximum()

    # Turning off live view stops text insertion while keeping count accurate
    add_view.live_enable_cb.setChecked(False)
    add_view._on_live_cue(SubtitleCue(30, 70_000, 72_000, "Hidden while disabled"))
    assert "30 lines" in add_view.live_count_lbl.text()
    assert "Hidden while disabled" not in add_view.live_text_edit.toPlainText()

    # 3. Cancel confirmation guard blocks accidental click ('No') and proceeds on 'Yes'
    class _DummyWorker:
        def __init__(self) -> None:
            self.cancelled = False

        def request_cancel(self) -> None:
            self.cancelled = True

    dummy = _DummyWorker()
    add_view._worker = dummy  # type: ignore[assignment]
    add_view.cancel_btn.setVisible(True)
    add_view.cancel_btn.setEnabled(True)

    monkeypatch.setattr(
        QMessageBox,
        "question",
        lambda *a, **kw: QMessageBox.StandardButton.No,
    )
    add_view._cancel_generation()
    assert dummy.cancelled is False
    assert add_view.cancel_btn.isEnabled() is True

    monkeypatch.setattr(
        QMessageBox,
        "question",
        lambda *a, **kw: QMessageBox.StandardButton.Yes,
    )
    add_view._cancel_generation()
    assert dummy.cancelled is True
    assert add_view.cancel_btn.isEnabled() is False
    assert add_view.cancel_btn.text() == "Cancelling..."
    add_view._worker = None
