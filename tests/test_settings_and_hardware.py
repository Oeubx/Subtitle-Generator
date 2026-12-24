"""Unit tests for persistent settings, About metadata, and hardware detection."""

from __future__ import annotations

from pathlib import Path

from subtitle_generator.core import about_info
from subtitle_generator.core.settings import AppSettings, SettingsStore
from subtitle_generator.services.hardware import (
    detect_hardware,
    resolve_cpu_threads,
    resolve_model_for_quality,
)


def test_settings_persistence_and_latest_3_recents(tmp_path: Path) -> None:
    store = SettingsStore(config_path=tmp_path / "settings.json")
    settings = store.load()
    assert settings.theme == "light"
    assert settings.save_next_to_video is True
    assert settings.default_subtitle_mode == "movie"
    assert settings.default_save_mode == "single"

    settings.video_source_dir = str(tmp_path / "movies")
    settings.srt_output_dir = str(tmp_path / "subs")
    settings.theme = "dark"
    settings.first_run_completed = True

    for i in range(1, 6):
        settings.add_recent(
            tmp_path / f"ep0{i}-english.srt",
            mode="editor" if i % 2 == 0 else "movie",
            language="English",
            cue_count=i * 10,
        )

    # Re-adding ep01 moves it to the very top without duplicating
    settings.add_recent(tmp_path / "ep01-english.srt", mode="movie", cue_count=99)
    assert len(settings.recent_subtitles) == 5
    latest_3 = settings.get_latest_recents(3)
    assert [e.filename for e in latest_3] == [
        "ep01-english.srt",
        "ep05-english.srt",
        "ep04-english.srt",
    ]
    assert latest_3[0].cue_count == 99

    store.save(settings)
    reloaded = store.load()
    assert reloaded.theme == "dark"
    assert reloaded.video_source_dir == str(tmp_path / "movies")
    assert len(reloaded.recent_subtitles) == 5
    assert reloaded.remove_recent(tmp_path / "ep05-english.srt") is True
    assert len(reloaded.recent_subtitles) == 4


def test_hardware_detection_cuda_and_cpu_fallback() -> None:
    gpu_profile = detect_hardware(preferred_device="auto", cuda_probe=lambda: 1)
    assert gpu_profile.device == "cuda"
    assert gpu_profile.compute_type == "float16"
    assert resolve_model_for_quality("fast", gpu_profile) == "base"
    assert resolve_model_for_quality("balanced", gpu_profile) == "small"
    assert resolve_model_for_quality("best", gpu_profile) == "medium"

    cpu_profile = detect_hardware(preferred_device="auto", cuda_probe=lambda: 0)
    assert cpu_profile.device == "cpu"
    assert cpu_profile.compute_type == "int8"
    assert resolve_model_for_quality("fast", cpu_profile) == "tiny"

    # Even if user asks for cuda on a CPU-only laptop, it safely falls back to CPU
    safe_fallback = detect_hardware(preferred_device="cuda", cuda_probe=lambda: 0)
    assert safe_fallback.device == "cpu"

    # Probe raising an exception never crashes detection
    def broken_probe() -> int:
        raise RuntimeError("CUDA driver missing")

    error_fallback = detect_hardware(preferred_device="auto", cuda_probe=broken_probe)
    assert error_fallback.device == "cpu"

    # GPU detected, but cublas64_12.dll runtime missing -> falls back cleanly to CPU
    missing_dll = detect_hardware(
        preferred_device="auto",
        cuda_probe=lambda: 1,
        runtime_probe=lambda: False,
    )
    assert missing_dll.device == "cpu"
    assert missing_dll.compute_type == "int8"


def test_about_info_placeholders_present() -> None:
    assert about_info.APP_NAME == "Subtitle Generator"
    assert about_info.REPOSITORY_URL.startswith("https://")
    assert len(about_info.CREATOR_SOCIALS) >= 3


def test_cpu_usage_thread_scaling_and_settings_persistence(tmp_path: Path) -> None:
    assert resolve_cpu_threads("low", cpu_count=8) == 2
    assert resolve_cpu_threads("medium", cpu_count=8) == 4
    assert resolve_cpu_threads("high", cpu_count=8) == 8

    # High-core-count laptop/desktop clamping
    assert resolve_cpu_threads("low", cpu_count=16) == 3
    assert resolve_cpu_threads("medium", cpu_count=16) == 6
    assert resolve_cpu_threads("high", cpu_count=16) == 8

    low_prof = detect_hardware(preferred_device="cpu", cpu_usage="low", cuda_probe=lambda: 0)
    high_prof = detect_hardware(preferred_device="cpu", cpu_usage="high", cuda_probe=lambda: 0)
    assert low_prof.cpu_threads <= high_prof.cpu_threads

    store = SettingsStore(config_path=tmp_path / "cpu_settings.json")
    cfg = AppSettings(default_cpu_usage="low", live_transcript_enabled=False)
    store.save(cfg)
    loaded = store.load()
    assert loaded.default_cpu_usage == "low"
    assert loaded.live_transcript_enabled is False

    fallback = AppSettings.from_dict({"default_cpu_usage": "extreme-invalid"})
    assert fallback.default_cpu_usage == "medium"
