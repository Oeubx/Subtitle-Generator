"""Whisper speech model catalog separating Basic (default, accessible) from Enhanced (optional, gated)."""

from __future__ import annotations

from dataclasses import dataclass


@dataclass(frozen=True)
class ModelSpec:
    """Metadata and hardware requirements for an offline faster-whisper CTranslate2 model."""

    name: str
    label: str
    tier: str  # "basic" | "enhanced"
    download_mb: int
    min_ram_mb: int
    min_vram_mb: int
    gpu_only: bool = False
    supports_translate: bool = True
    compute_type_cuda: str = "float16"
    source_repo: str = ""


MODEL_CATALOG: dict[str, ModelSpec] = {
    "tiny": ModelSpec(
        name="tiny",
        label="Tiny (Fastest — CPU Basic)",
        tier="basic",
        download_mb=75,
        min_ram_mb=1_024,
        min_vram_mb=1_024,
        gpu_only=False,
        supports_translate=True,
        compute_type_cuda="float16",
        source_repo="Systran/faster-whisper-tiny",
    ),
    "base": ModelSpec(
        name="base",
        label="Base (Fast — GPU Basic)",
        tier="basic",
        download_mb=145,
        min_ram_mb=1_024,
        min_vram_mb=1_024,
        gpu_only=False,
        supports_translate=True,
        compute_type_cuda="float16",
        source_repo="Systran/faster-whisper-base",
    ),
    "small": ModelSpec(
        name="small",
        label="Small (Balanced Default — All Devices)",
        tier="basic",
        download_mb=480,
        min_ram_mb=2_048,
        min_vram_mb=1_536,
        gpu_only=False,
        supports_translate=True,
        compute_type_cuda="float16",
        source_repo="Systran/faster-whisper-small",
    ),
    "medium": ModelSpec(
        name="medium",
        label="Medium (Enhanced — Optional Download)",
        tier="enhanced",
        download_mb=1_500,
        min_ram_mb=4_608,
        min_vram_mb=3_072,
        gpu_only=False,
        supports_translate=True,
        compute_type_cuda="float16",
        source_repo="Systran/faster-whisper-medium",
    ),
    "large-v3-turbo": ModelSpec(
        name="large-v3-turbo",
        label="Large-v3-Turbo (Enhanced — Optional Download)",
        tier="enhanced",
        download_mb=1_620,
        min_ram_mb=4_608,
        min_vram_mb=3_072,
        gpu_only=False,
        supports_translate=False,
        compute_type_cuda="float16",
        source_repo="mobiuslabsgmbh/faster-whisper-large-v3-turbo",
    ),
    "large-v3": ModelSpec(
        name="large-v3",
        label="Large-v3 (Maximum Accuracy — Optional GPU-Only Download)",
        tier="enhanced",
        download_mb=3_100,
        min_ram_mb=6_144,
        min_vram_mb=4_608,
        gpu_only=True,
        supports_translate=True,
        compute_type_cuda="int8_float16",
        source_repo="Systran/faster-whisper-large-v3",
    ),
}


def get_model_spec(model_name: str) -> ModelSpec:
    """Return ModelSpec for model_name, defaulting safely to 'small' if unknown."""
    key = (model_name or "small").strip().lower()
    return MODEL_CATALOG.get(key, MODEL_CATALOG["small"])


def list_model_specs() -> list[ModelSpec]:
    """Return all cataloged models ordered from lightest Basic to heaviest Enhanced."""
    return list(MODEL_CATALOG.values())
