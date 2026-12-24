"""Tests for safe isolated uninstaller and AboutView cleanup & download ETA/blocker UI."""

from __future__ import annotations

import os
from pathlib import Path

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from PySide6.QtWidgets import QApplication, QMessageBox

from subtitle_generator.core.progress import EtaEstimator, ModelDownloadUpdate
from subtitle_generator.services.uninstaller import (
    UninstallTarget,
    clear_models_and_cache,
    execute_uninstall,
    inspect_uninstall_targets,
    is_safe_app_owned_path,
)
from subtitle_generator.ui.about_view import AboutView
from subtitle_generator.ui.dialogs import UninstallConfirmDialog


def _ensure_qapp() -> QApplication:
    app = QApplication.instance()
    if app is None:
        app = QApplication([])
    return app


def test_uninstaller_sizes_and_removes_app_owned_only(tmp_path: Path) -> None:
    app_dir = tmp_path / "SubtitleGenerator"
    models_dir = app_dir / "models" / "whisper"
    fonts_dir = app_dir / "fonts"
    models_dir.mkdir(parents=True)
    fonts_dir.mkdir(parents=True)
    (models_dir / "model.bin").write_bytes(b"a" * 2048)
    (fonts_dir / "custom.ttf").write_bytes(b"b" * 512)
    (app_dir / "settings.json").write_text("{}", encoding="utf-8")

    plan = inspect_uninstall_targets(app_data_dir=app_dir, project_root=tmp_path, is_frozen=False)
    assert plan.models_bytes == 2048
    assert plan.total_bytes == 2048 + 512 + 2

    res_models = clear_models_and_cache(app_data_dir=app_dir)
    assert res_models.freed_bytes == 2048
    assert not (app_dir / "models").exists()
    assert (app_dir / "settings.json").exists()
    assert (app_dir / "fonts").exists()


def test_uninstaller_refuses_system_python_vlc_and_user_media(tmp_path: Path) -> None:
    app_dir = tmp_path / "SubtitleGenerator"
    app_dir.mkdir(parents=True)
    user_movies = tmp_path / "Movies"
    user_movies.mkdir()
    srt_file = user_movies / "movie-english.srt"
    srt_file.write_text("1\n00:00:01,000 --> 00:00:02,000\nHi\n", encoding="utf-8")

    for bad_path in (
        Path("C:/Python312"),
        Path("C:/Program Files/VideoLAN/VLC"),
        user_movies,
        srt_file,
        tmp_path / "unrelated_folder",
    ):
        safe, _ = is_safe_app_owned_path(
            bad_path,
            app_data_dir=app_dir,
            project_root=tmp_path,
            user_dirs=[user_movies],
        )
        assert not safe

    res = execute_uninstall(
        [
            UninstallTarget(
                category="external",
                label="User Movies",
                path=user_movies,
                size_bytes=10,
                exists=True,
            )
        ],
        app_data_dir=app_dir,
        project_root=tmp_path,
        user_dirs=[user_movies],
    )
    assert len(res.refused) == 1
    assert srt_file.exists()


def test_about_view_uninstall_card_and_dialog(tmp_path: Path, monkeypatch) -> None:
    _ensure_qapp()
    view = AboutView()
    assert hasattr(view, "app_size_val")
    assert hasattr(view, "models_size_val")
    assert hasattr(view, "drive_btn")
    assert hasattr(view, "repo_btn")
    assert hasattr(view, "group_uninstall_btn")
    assert hasattr(view, "clear_cache_btn")
    assert "&&" in view.clear_cache_btn.text()
    assert hasattr(view, "uninstall_btn")

    # Attempting to uninstall the last installed speech model prompts full-app uninstall
    prompted = []
    monkeypatch.setattr(
        view,
        "_prompt_basic_model_uninstall",
        lambda has_optional_items, model_label="": prompted.append((has_optional_items, model_label)) or "cancel",
    )
    monkeypatch.setattr(view.model_manager, "installed_models", lambda: {"small"})
    view._on_uninstall_single_model("small")
    assert len(prompted) == 1 and prompted[0][0] is False

    # Dynamic last-model guard: if only 'medium' is installed, removing 'medium' also prompts full-app uninstall
    monkeypatch.setattr(view.model_manager, "installed_models", lambda: {"medium"})
    view._on_uninstall_single_model("medium")
    assert len(prompted) == 2 and prompted[1][0] is False

    # Live download ETA estimation & cancel validation blocker
    ticks = [100.0]
    view._dl_eta = EtaEstimator(clock_fn=lambda: ticks[0])
    view.apply_download_update(
        ModelDownloadUpdate(
            model_name="medium",
            downloaded_mb=0.0,
            total_mb=1_500.0,
            fraction=None,
            message="Connecting...",
        )
    )
    assert view.dl_progress.maximum() == 0
    assert "Waiting for data stream" in view.dl_eta_lbl.text()

    ticks[0] = 110.0
    view.apply_download_update(
        ModelDownloadUpdate(
            model_name="medium",
            downloaded_mb=300.0,
            total_mb=1_500.0,
            fraction=0.2,
            message="Downloading medium...",
        )
    )
    assert view.dl_progress.maximum() == 100
    assert view.dl_progress.value() == 20
    assert "MB/s" in view.dl_eta_lbl.text()
    assert "Est. remaining:" in view.dl_eta_lbl.text()
    assert "Est. finish:" in view.dl_eta_lbl.text()

    class _DummyDlWorker:
        model_name = "medium"
        _cancel_requested = False

        def isRunning(self) -> bool:  # noqa: N802
            return True

        def request_cancel(self) -> None:
            self._cancel_requested = True

    dummy_worker = _DummyDlWorker()
    view._dl_worker = dummy_worker  # type: ignore[assignment]
    view.dl_cancel_btn.setVisible(True)
    view.dl_cancel_btn.setEnabled(True)

    # Answering No blocks accidental cancellation
    monkeypatch.setattr(QMessageBox, "question", lambda *a, **kw: QMessageBox.StandardButton.No)
    view._cancel_model_download()
    assert dummy_worker._cancel_requested is False
    assert view.dl_cancel_btn.isEnabled() is True

    # Answering Yes confirms cancellation cleanly
    monkeypatch.setattr(QMessageBox, "question", lambda *a, **kw: QMessageBox.StandardButton.Yes)
    view._cancel_model_download()
    assert dummy_worker._cancel_requested is True
    assert view.dl_cancel_btn.text() == "Cancelling..."
    assert view.dl_cancel_btn.isEnabled() is False
    view._dl_worker = None

    app_dir = tmp_path / "SubtitleGenerator"
    (app_dir / "models").mkdir(parents=True)
    (app_dir / "models" / "dummy.bin").write_bytes(b"x" * 100)
    (tmp_path / "src" / "subtitle_generator").mkdir(parents=True)
    (tmp_path / "src" / "subtitle_generator" / "app.py").write_bytes(b"z" * 50)
    plan = inspect_uninstall_targets(app_data_dir=app_dir, project_root=tmp_path, is_frozen=False)
    assert plan.app_runtime_bytes > 0
    dlg = UninstallConfirmDialog(plan)
    assert len(dlg.selected_targets()) >= 1
    dlg.close()
    view.close()


def test_initial_model_setup_dialog_recommends_and_locks(tmp_path: Path, monkeypatch) -> None:
    from subtitle_generator.services.hardware import HardwareProfile
    from subtitle_generator.services.model_manager import ModelManager
    from subtitle_generator.services.system_probe import SystemInfo
    from subtitle_generator.ui.dialogs import InitialModelSetupDialog

    _ensure_qapp()
    mgr = ModelManager(cache_dir=tmp_path / "whisper")
    cpu_prof = HardwareProfile("cpu", "int8", 4, 0, "small")
    sys_info = SystemInfo(
        total_ram_mb=16_384,
        free_ram_mb=8_192,
        free_disk_mb=50_000,
        gpu_name="Intel Iris Xe",
    )
    dlg = InitialModelSetupDialog(
        model_manager=mgr,
        system_info=sys_info,
        hardware_profile=cpu_prof,
    )
    assert dlg.selected_model() == "small"
    assert dlg._radio_buttons["large-v3"].isEnabled() is False
    assert "Intel Iris Xe" in dlg.graphics_lbl.text()

    ticks = [10.0]
    dlg._dl_eta = EtaEstimator(clock_fn=lambda: ticks[0])
    dlg.apply_download_update(
        ModelDownloadUpdate("small", 0.0, 480.0, None, "Connecting...")
    )
    assert dlg.dl_progress.maximum() == 0
    ticks[0] = 20.0
    dlg.apply_download_update(
        ModelDownloadUpdate("small", 240.0, 480.0, 0.5, "Downloading small...")
    )
    assert dlg.dl_progress.maximum() == 100
    assert dlg.dl_progress.value() == 50
    assert "MB/s" in dlg.dl_eta_lbl.text()
    dlg.close()
