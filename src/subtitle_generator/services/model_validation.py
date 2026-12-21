"""Device-safety validation blocker for Enhanced Whisper speech models."""

from __future__ import annotations

from dataclasses import dataclass, field

from subtitle_generator.core.model_catalog import ModelSpec
from subtitle_generator.services.hardware import HardwareProfile
from subtitle_generator.services.system_probe import SystemInfo


@dataclass(frozen=True)
class ModelValidation:
    """Validation verdict for downloading or running a Whisper model on the host device."""

    status: str  # "ok" | "warn" | "blocked"
    reasons: list[str] = field(default_factory=list)
    fallback_model: str = "small"
    enforce_cpu_cap: bool = False
    required_ram_mb: int = 0
    required_vram_mb: int = 0
    required_disk_mb: int = 0

    @property
    def is_blocked(self) -> bool:
        return self.status == "blocked"

    @property
    def summary(self) -> str:
        return " ".join(self.reasons).strip()


def estimate_audio_buffer_mb(audio_seconds: float) -> int:
    """Estimate RAM needed to hold decoded 16 kHz mono float32 audio + chunk workspace."""
    if audio_seconds <= 0:
        return 0
    # 16,000 samples/sec * 4 bytes = 64,000 bytes/sec (~230 MB/hr) + 80 MB chunk workspace
    raw_mb = int((audio_seconds * 64_000) / (1024 * 1024))
    return raw_mb + 80


def validate_model_for_device(
    spec: ModelSpec,
    system: SystemInfo,
    profile: HardwareProfile,
    *,
    audio_seconds: float = 0.0,
    for_download: bool = False,
) -> ModelValidation:
    """Validate whether a model can be safely downloaded or executed without overloading the device."""
    audio_buf_mb = estimate_audio_buffer_mb(audio_seconds)
    req_disk_mb = int(spec.download_mb * 1.3) + 500
    req_ram_mb = spec.min_ram_mb + audio_buf_mb
    req_vram_mb = spec.min_vram_mb

    # Disk space check when downloading
    if for_download and system.free_disk_mb is not None and system.free_disk_mb < req_disk_mb:
        return ModelValidation(
            status="blocked",
            reasons=[
                f"Insufficient disk space: needs {req_disk_mb / 1024:.1f} GB free, "
                f"detected {system.free_disk_mb / 1024:.1f} GB."
            ],
            fallback_model="small",
            required_ram_mb=req_ram_mb,
            required_vram_mb=req_vram_mb,
            required_disk_mb=req_disk_mb,
        )

    # Basic tier models (tiny, base, small) are accessible across standard PCs/laptops
    if spec.tier == "basic":
        return ModelValidation(
            status="ok",
            reasons=[],
            fallback_model="small",
            required_ram_mb=req_ram_mb,
            required_vram_mb=req_vram_mb,
            required_disk_mb=req_disk_mb,
        )

    # Enhanced tier checks
    reasons: list[str] = []
    warnings: list[str] = []

    if spec.gpu_only and profile.device != "cuda":
        reasons.append(
            f"{spec.name} requires a CUDA-capable NVIDIA GPU and is locked on CPU-only devices "
            "to prevent sustained thermal overload."
        )

    if profile.device == "cuda":
        if system.vram_free_mb is not None and system.vram_free_mb < req_vram_mb:
            reasons.append(
                f"Needs >= {req_vram_mb / 1024:.1f} GB free GPU VRAM "
                f"(detected {system.vram_free_mb / 1024:.1f} GB)."
            )
        gpu_host_ram_mb = max(2_048, 1_200 + audio_buf_mb)
        if system.free_ram_mb is not None and system.free_ram_mb < gpu_host_ram_mb:
            reasons.append(
                f"Needs >= {gpu_host_ram_mb / 1024:.1f} GB free system RAM "
                f"(detected {system.free_ram_mb / 1024:.1f} GB)."
            )
        if not reasons and (system.vram_free_mb is None or system.free_ram_mb is None):
            warnings.append(
                "Could not verify free GPU VRAM or RAM automatically; confirm your device meets "
                f"{req_vram_mb / 1024:.1f} GB VRAM before proceeding."
            )
    else:
        # CPU-only path for non-gpu_only Enhanced models (medium, large-v3-turbo)
        if system.free_ram_mb is not None and system.free_ram_mb < req_ram_mb:
            reasons.append(
                f"Needs >= {req_ram_mb / 1024:.1f} GB free RAM "
                f"(detected {system.free_ram_mb / 1024:.1f} GB). Close other apps or use Balanced (small)."
            )
        elif not spec.gpu_only:
            if system.free_ram_mb is None:
                warnings.append(
                    f"Free RAM could not be verified automatically (requires >= {req_ram_mb / 1024:.1f} GB)."
                )
            warnings.append(
                f"Running {spec.name} on CPU is much slower than Balanced (small). "
                "CPU usage will be capped to <= 50% cores to keep your laptop cool."
            )

    if reasons:
        return ModelValidation(
            status="blocked",
            reasons=reasons,
            fallback_model="small",
            enforce_cpu_cap=False,
            required_ram_mb=req_ram_mb,
            required_vram_mb=req_vram_mb,
            required_disk_mb=req_disk_mb,
        )

    if warnings:
        return ModelValidation(
            status="warn",
            reasons=warnings,
            fallback_model="small",
            enforce_cpu_cap=(profile.device != "cuda"),
            required_ram_mb=req_ram_mb,
            required_vram_mb=req_vram_mb,
            required_disk_mb=req_disk_mb,
        )

    return ModelValidation(
        status="ok",
        reasons=[],
        fallback_model="small",
        enforce_cpu_cap=False,
        required_ram_mb=req_ram_mb,
        required_vram_mb=req_vram_mb,
        required_disk_mb=req_disk_mb,
    )
