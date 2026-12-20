"""Hardware detection and safe CPU-first / CUDA-accelerated runtime selection."""

from __future__ import annotations

import os
from dataclasses import dataclass
from typing import Callable


@dataclass(frozen=True)
class HardwareProfile:
    """Resolved compute device profile for faster-whisper / CTranslate2."""

    device: str  # "cuda" | "cpu"
    compute_type: str  # "float16" | "int8"
    cpu_threads: int
    cuda_device_count: int
    recommended_model: str

    @property
    def display_label(self) -> str:
        if self.device == "cuda":
            return f"NVIDIA GPU (CUDA, {self.compute_type})"
        return f"CPU ({self.compute_type}, {self.cpu_threads} threads)"


QUALITY_PRESET_MODELS: dict[str, dict[str, str]] = {
    "cuda": {
        "fast": "base",
        "balanced": "small",
        "best": "medium",
    },
    "cpu": {
        "fast": "tiny",
        "balanced": "small",
        "best": "medium",
    },
}


def resolve_model_for_quality(quality: str, profile: HardwareProfile) -> str:
    """Map plain-English quality preset ('fast' | 'balanced' | 'best') to a Whisper model."""
    bucket = "cuda" if profile.device == "cuda" else "cpu"
    return QUALITY_PRESET_MODELS[bucket].get(quality.lower(), profile.recommended_model)


def _default_cuda_probe() -> int:
    try:
        import ctranslate2

        return int(ctranslate2.get_cuda_device_count())
    except Exception:
        return 0


def detect_hardware(
    preferred_device: str = "auto",
    cuda_probe: Callable[[], int] | None = None,
) -> HardwareProfile:
    """Safely detect available CUDA GPU or fall back to CPU int8.

    Never raises on CPU-only PCs/laptops or machines without NVIDIA drivers.
    """
    probe = cuda_probe or _default_cuda_probe
    try:
        cuda_count = max(0, int(probe()))
    except Exception:
        cuda_count = 0

    cpu_count = os.cpu_count() or 4
    cpu_threads = max(2, min(8, cpu_count))

    pref = preferred_device.lower().strip()
    use_cuda = (pref == "cuda" and cuda_count > 0) or (pref == "auto" and cuda_count > 0)

    if use_cuda:
        return HardwareProfile(
            device="cuda",
            compute_type="float16",
            cpu_threads=cpu_threads,
            cuda_device_count=cuda_count,
            recommended_model="small",
        )

    return HardwareProfile(
        device="cpu",
        compute_type="int8",
        cpu_threads=cpu_threads,
        cuda_device_count=cuda_count,
        recommended_model="small",
    )
