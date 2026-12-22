"""Tests for safe isolated uninstaller and AboutView cleanup UI."""

from __future__ import annotations

import os
from pathlib import Path

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from PySide6.QtWidgets import QApplication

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

    # Attempting to uninstall basic initial model ('small') prompts full-app uninstall
    prompted = []
    monkeypatch.setattr(view, "_prompt_basic_model_uninstall", lambda has_optional_items: prompted.append(has_optional_items) or "cancel")
    view._on_uninstall_single_model("small")
    assert prompted == [False]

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
