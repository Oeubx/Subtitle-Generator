"""Hardware detection and safe CPU-first / CUDA-accelerated runtime selection."""

from __future__ import annotations

import ctypes
import os
import sys
from dataclasses import dataclass
from pathlib import Path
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
        "ultra": "large-v3-turbo",
    },
    "cpu": {
        "fast": "tiny",
        "balanced": "small",
        "best": "medium",
        "ultra": "large-v3-turbo",
    },
}

CPU_USAGE_PRESETS: tuple[str, ...] = ("low", "medium", "high")


def resolve_cpu_threads(cpu_usage: str = "medium", cpu_count: int | None = None) -> int:
    """Map 'low' | 'medium' | 'high' CPU usage preset to a safe CTranslate2 thread count."""
    cores = max(1, int(cpu_count or os.cpu_count() or 4))
    mode = (cpu_usage or "medium").strip().lower()
    if mode == "low":
        return max(1, min(3, int(round(cores * 0.25))))
    if mode == "high":
        return max(2, min(8, cores))
    return max(2, min(6, int(round(cores * 0.50))))


def resolve_model_for_quality(quality: str, profile: HardwareProfile) -> str:
    """Map plain-English quality preset ('fast' | 'balanced' | 'best') to a Whisper model."""
    bucket = "cuda" if profile.device == "cuda" else "cpu"
    return QUALITY_PRESET_MODELS[bucket].get(quality.lower(), profile.recommended_model)


def _register_nvidia_wheel_dlls() -> None:
    """If nvidia-cublas-cu12 / nvidia-cudnn-cu12 wheels are installed, register their DLL folders on Windows."""
    if sys.platform != "win32" or not hasattr(os, "add_dll_directory"):
        return
    for site_root in sys.path:
        nvidia_root = Path(site_root) / "nvidia"
        if not nvidia_root.is_dir():
            continue
        for sub in ("cublas", "cudnn", "cuda_runtime"):
            bin_dir = nvidia_root / sub / "bin"
            if bin_dir.is_dir():
                try:
                    os.add_dll_directory(str(bin_dir))
                except OSError:
                    pass


def _default_cuda_probe() -> int:
    try:
        import ctranslate2

        return int(ctranslate2.get_cuda_device_count())
    except Exception:
        return 0


def _default_cuda_runtime_probe() -> bool:
    """Verify CUDA 12 cuBLAS runtime is actually loadable before attempting GPU inference."""
    if sys.platform != "win32":
        return True
    _register_nvidia_wheel_dlls()
    try:
        ctypes.WinDLL("cublas64_12.dll")
        return True
    except OSError:
        return False


def detect_hardware(
    preferred_device: str = "auto",
    cpu_usage: str = "medium",
    cuda_probe: Callable[[], int] | None = None,
    runtime_probe: Callable[[], bool] | None = None,
) -> HardwareProfile:
    """Safely detect available CUDA GPU + runtime DLLs, or fall back cleanly to CPU int8.

    Never raises on CPU-only PCs/laptops or machines without NVIDIA CUDA 12 Toolkit installed.
    """
    probe = cuda_probe or _default_cuda_probe
    try:
        cuda_count = max(0, int(probe()))
    except Exception:
        cuda_count = 0

    cpu_threads = resolve_cpu_threads(cpu_usage)

    pref = preferred_device.lower().strip()
    wants_cuda = (pref == "cuda" and cuda_count > 0) or (pref == "auto" and cuda_count > 0)

    if wants_cuda:
        rt_probe = runtime_probe or (
            (lambda: True) if cuda_probe is not None else _default_cuda_runtime_probe
        )
        try:
            runtime_ok = bool(rt_probe())
        except Exception:
            runtime_ok = False

        if runtime_ok:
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
