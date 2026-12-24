"""Device-safety validation blocker for Enhanced Whisper speech models."""

from __future__ import annotations

from dataclasses import dataclass, field

from subtitle_generator.core.model_catalog import ModelSpec, get_model_spec, list_model_specs
from subtitle_generator.services.hardware import HardwareProfile, model_to_quality_preset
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
        if (
            spec.name == "small"
            and profile.device != "cuda"
            and system.free_ram_mb is not None
            and system.free_ram_mb < 1_800
        ):
            return ModelValidation(
                status="warn",
                reasons=[
                    f"Low free RAM detected ({system.free_ram_mb / 1024:.1f} GB); "
                    "Whisper Base or Tiny will run more smoothly."
                ],
                fallback_model="base",
                required_ram_mb=req_ram_mb,
                required_vram_mb=req_vram_mb,
                required_disk_mb=req_disk_mb,
            )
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


@dataclass(frozen=True)
class InitialModelRecommendation:
    """Device-tailored initial Whisper model recommendation based on storage, graphics, and RAM."""

    recommended_model: str
    quality_key: str
    reason: str
    graphics_summary: str
    storage_summary: str
    ram_summary: str
    verdicts: dict[str, ModelValidation] = field(default_factory=dict)


def _format_gb(mb: int | None) -> str:
    if mb is None:
        return "Unknown"
    return f"{mb / 1024.0:.1f} GB"


def recommend_initial_model(
    system: SystemInfo,
    profile: HardwareProfile,
) -> InitialModelRecommendation:
    """Select the safest, best-fitting initial Whisper model from host storage, graphics, and RAM."""
    verdicts: dict[str, ModelValidation] = {
        spec.name: validate_model_for_device(spec, system, profile, for_download=True)
        for spec in list_model_specs()
    }

    # Build human-readable hardware summaries
    if profile.device == "cuda":
        gpu_label = system.gpu_name or "NVIDIA CUDA GPU"
        if system.vram_total_mb is not None and system.vram_free_mb is not None:
            vram_part = f"{_format_gb(system.vram_total_mb)} VRAM ({_format_gb(system.vram_free_mb)} free)"
        elif system.vram_free_mb is not None:
            vram_part = f"{_format_gb(system.vram_free_mb)} free VRAM"
        else:
            vram_part = "VRAM unverified"
        graphics_summary = f"{gpu_label} ({vram_part} • CUDA {profile.compute_type} Ready)"
    else:
        adapter = system.gpu_name or "Integrated / Standard Graphics"
        graphics_summary = f"{adapter} (CPU {profile.compute_type} mode, {profile.cpu_threads} threads)"

    storage_summary = (
        f"{_format_gb(system.free_disk_mb)} free"
        if system.free_disk_mb is not None
        else "Free disk space unverified"
    )
    if system.total_ram_mb is not None and system.free_ram_mb is not None:
        ram_summary = f"{_format_gb(system.free_ram_mb)} free / {_format_gb(system.total_ram_mb)} total"
    elif system.free_ram_mb is not None:
        ram_summary = f"{_format_gb(system.free_ram_mb)} free"
    else:
        ram_summary = "RAM unverified"

    free_disk = system.free_disk_mb
    free_ram = system.free_ram_mb

    # 1. Tight storage (< 1.5 GB free) or low free RAM on CPU (< 2.0 GB)
    tight_disk = free_disk is not None and free_disk < 1_500
    low_cpu_ram = profile.device != "cuda" and free_ram is not None and free_ram < 2_000
    if tight_disk or low_cpu_ram:
        if (
            not verdicts["base"].is_blocked
            and (free_disk is None or free_disk >= 800)
            and (profile.device == "cuda" or free_ram is None or free_ram >= 1_400)
        ):
            rec = "base"
            reason = (
                "Compact (~145 MB) model recommended for tight free storage/RAM "
                "so transcription stays fast and responsive."
            )
        else:
            rec = "tiny"
            if verdicts["tiny"].is_blocked:
                reason = (
                    "Very low free disk space detected — free at least ~600 MB before "
                    "installing Whisper Tiny (~75 MB)."
                )
            else:
                reason = (
                    "Ultra-compact (~75 MB) model recommended for limited free storage/RAM."
                )
        return InitialModelRecommendation(
            recommended_model=rec,
            quality_key=model_to_quality_preset(rec),
            reason=reason,
            graphics_summary=graphics_summary,
            storage_summary=storage_summary,
            ram_summary=ram_summary,
            verdicts=verdicts,
        )

    # 2. Capable NVIDIA CUDA GPU (>= 4 GB verified free VRAM, >= 6 GB free disk, >= 3.5 GB free RAM)
    capable_gpu = (
        profile.device == "cuda"
        and system.vram_free_mb is not None
        and system.vram_free_mb >= 4_096
        and (free_disk is None or free_disk >= 6_144)
        and (free_ram is None or free_ram >= 3_584)
        and verdicts["medium"].status == "ok"
    )
    if capable_gpu:
        return InitialModelRecommendation(
            recommended_model="medium",
            quality_key=model_to_quality_preset("medium"),
            reason=(
                "Dedicated NVIDIA CUDA GPU (4 GB+ free VRAM) and ample storage detected — "
                "Whisper Medium (~1.5 GB) delivers sharper accuracy at fast GPU speeds."
            ),
            graphics_summary=graphics_summary,
            storage_summary=storage_summary,
            ram_summary=ram_summary,
            verdicts=verdicts,
        )

    # 3. Standard CPU / Integrated Graphics, entry-level CUDA GPU, or moderate disk space
    if profile.device == "cuda":
        reason = (
            "CUDA GPU detected with moderate VRAM or storage — Whisper Small (~480 MB) "
            "runs fast on GPU with a compact footprint."
        )
    else:
        reason = (
            "CPU / Integrated Graphics detected — Whisper Small (~480 MB) offers the best "
            "balance of accuracy, speed, and cool laptop operation."
        )

    return InitialModelRecommendation(
        recommended_model="small",
        quality_key=model_to_quality_preset("small"),
        reason=reason,
        graphics_summary=graphics_summary,
        storage_summary=storage_summary,
        ram_summary=ram_summary,
        verdicts=verdicts,
    )
