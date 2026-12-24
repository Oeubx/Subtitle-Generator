"""Unit tests for glossary/hotwords, case-preserving replacements, model validation blocker, and ModelManager."""

from __future__ import annotations

from pathlib import Path

import pytest

from subtitle_generator.core.glossary import (
    ReplacementRule,
    apply_replacements,
    build_hotwords,
    build_initial_prompt,
    extract_title_hints,
    parse_glossary_input,
)
from subtitle_generator.core.model_catalog import get_model_spec
from subtitle_generator.services.hardware import HardwareProfile, resolve_model_for_task
from subtitle_generator.services.model_manager import ModelManager
from subtitle_generator.services.model_validation import validate_model_for_device
from subtitle_generator.services.system_probe import SystemInfo


def test_title_hints_and_case_preserving_replacements() -> None:
    hints = extract_title_hints("Avengers.Endgame.2019.1080p.HDTS.x264.JeTTY.mkv")
    assert hints == ["Avengers", "Endgame"]

    user_terms = parse_glossary_input("Thanos, Wakanda; avengers")
    hotwords = build_hotwords(user_terms, hints)
    assert "Thanos" in hotwords and "Wakanda" in hotwords and "Endgame" in hotwords
    assert build_initial_prompt(user_terms, hints).startswith("Names and terms:")

    rules = [ReplacementRule(find="adventures", replace="Avengers", whole_word=True)]
    out, count = apply_replacements("We are adventures! ADVENTURES assemble.", rules)
    assert count == 2
    assert out == "We are Avengers! AVENGERS assemble."


def test_model_validation_blocker_and_translate_fallback() -> None:
    cpu_prof = HardwareProfile("cpu", "int8", 4, 0, "small")
    gpu_prof = HardwareProfile("cuda", "float16", 4, 1, "small")

    # Basic small is always allowed
    small_v = validate_model_for_device(get_model_spec("small"), SystemInfo(free_ram_mb=2_500), cpu_prof)
    assert small_v.status == "ok"

    # large-v3 is hard-locked on CPU-only devices
    lv3_cpu = validate_model_for_device(get_model_spec("large-v3"), SystemInfo(free_ram_mb=16_000), cpu_prof)
    assert lv3_cpu.is_blocked is True

    # medium / turbo blocked when free RAM < requirement + 2.5h audio buffer
    turbo_low_ram = validate_model_for_device(
        get_model_spec("large-v3-turbo"),
        SystemInfo(free_ram_mb=3_500),
        cpu_prof,
        audio_seconds=9_000,
    )
    assert turbo_low_ram.is_blocked is True

    # turbo on CPU with ample RAM -> warn + enforce_cpu_cap=True
    turbo_cpu_ok = validate_model_for_device(
        get_model_spec("large-v3-turbo"),
        SystemInfo(free_ram_mb=12_000),
        cpu_prof,
        audio_seconds=3_600,
    )
    assert turbo_cpu_ok.status == "warn"
    assert turbo_cpu_ok.enforce_cpu_cap is True

    # Download blocked on low disk space
    low_disk = validate_model_for_device(
        get_model_spec("large-v3-turbo"),
        SystemInfo(free_disk_mb=1_000, vram_free_mb=5_000, free_ram_mb=8_000),
        gpu_prof,
        for_download=True,
    )
    assert low_disk.is_blocked is True

    # Translate task never picks large-v3-turbo
    assert resolve_model_for_task("large-v3-turbo", "translate", gpu_prof, installed_models=set()) == "small"
    assert resolve_model_for_task("large-v3-turbo", "translate", gpu_prof, installed_models={"medium"}) == "medium"


def test_model_manager_install_delete_and_blocked_download(tmp_path: Path) -> None:
    def fake_dl(name: str, cache_dir: str) -> str:
        d = Path(cache_dir) / f"models--Systran--faster-whisper-{name}"
        d.mkdir(parents=True, exist_ok=True)
        (d / "model.bin").write_bytes(b"weights")
        return str(d)

    mgr = ModelManager(cache_dir=tmp_path / "whisper", downloader_fn=fake_dl)
    assert mgr.is_installed("medium") is False

    # Partial/interrupted download folder without model.bin is NOT marked installed
    partial_dir = tmp_path / "whisper" / "models--Systran--faster-whisper-medium" / "blobs"
    partial_dir.mkdir(parents=True, exist_ok=True)
    (partial_dir / "chunk.incomplete").write_bytes(b"partial")
    assert mgr.is_installed("medium") is False

    # Blocked on low disk
    with pytest.raises(ValueError):
        mgr.download_model(
            "medium",
            system=SystemInfo(free_disk_mb=200, free_ram_mb=8_000),
            profile=HardwareProfile("cpu", "int8", 4, 0, "small"),
        )

    out = mgr.download_model(
        "medium",
        system=SystemInfo(free_disk_mb=20_000, free_ram_mb=12_000),
        profile=HardwareProfile("cpu", "int8", 4, 0, "small"),
    )
    assert out.exists()
    assert mgr.is_installed("medium") is True
    assert mgr.delete_model("medium") is True
    assert mgr.is_installed("medium") is False


def test_recommend_initial_model_by_storage_and_graphics() -> None:
    from subtitle_generator.services.model_validation import recommend_initial_model

    cpu_prof = HardwareProfile("cpu", "int8", 4, 0, "small")
    gpu_prof = HardwareProfile("cuda", "float16", 4, 1, "small")

    # 1. Tight storage -> compact base/tiny
    tight_rec = recommend_initial_model(
        SystemInfo(total_ram_mb=8_192, free_ram_mb=4_096, free_disk_mb=950, gpu_name="Intel UHD"),
        cpu_prof,
    )
    assert tight_rec.recommended_model == "base"
    assert tight_rec.verdicts["medium"].is_blocked is True

    # 2. Standard CPU / Integrated Graphics with ample disk -> small
    cpu_rec = recommend_initial_model(
        SystemInfo(total_ram_mb=16_384, free_ram_mb=8_192, free_disk_mb=80_000, gpu_name="Intel Iris Xe"),
        cpu_prof,
    )
    assert cpu_rec.recommended_model == "small"
    assert "Intel Iris Xe" in cpu_rec.graphics_summary
    assert cpu_rec.verdicts["large-v3"].is_blocked is True

    # 3. Entry CUDA GPU (< 4 GB free VRAM) -> small
    entry_gpu_rec = recommend_initial_model(
        SystemInfo(
            total_ram_mb=16_384,
            free_ram_mb=8_192,
            free_disk_mb=50_000,
            gpu_name="NVIDIA GTX 1650",
            vram_total_mb=4_096,
            vram_free_mb=2_800,
        ),
        gpu_prof,
    )
    assert entry_gpu_rec.recommended_model == "small"

    # 4. Capable NVIDIA CUDA GPU (>= 4 GB free VRAM & >= 6 GB disk) -> medium (large-v3 unlocked optional)
    rtx_rec = recommend_initial_model(
        SystemInfo(
            total_ram_mb=16_384,
            free_ram_mb=9_000,
            free_disk_mb=40_000,
            gpu_name="NVIDIA RTX 3060",
            vram_total_mb=6_144,
            vram_free_mb=5_500,
        ),
        gpu_prof,
    )
    assert rtx_rec.recommended_model == "medium"
    assert rtx_rec.quality_key == "best"
    assert rtx_rec.verdicts["large-v3"].is_blocked is False
