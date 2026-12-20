"""100% offline MKV/MP4 audio transcription and segment retranscription via faster-whisper + PyAV."""

from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path
from typing import Any, Callable

import numpy as np

from subtitle_generator.core.progress import ProgressUpdate
from subtitle_generator.core.settings import get_app_data_dir
from subtitle_generator.core.srt_model import SubtitleCue, SubtitleDocument, SubtitleStyle
from subtitle_generator.services.hardware import (
    HardwareProfile,
    detect_hardware,
    resolve_model_for_quality,
)

LANGUAGE_NAMES: dict[str, str] = {
    "en": "English",
    "ja": "Japanese",
    "ko": "Korean",
    "tl": "Tagalog",
    "es": "Spanish",
    "fr": "French",
    "de": "German",
    "zh": "Chinese",
    "pt": "Portuguese",
    "it": "Italian",
    "ru": "Russian",
    "hi": "Hindi",
    "ar": "Arabic",
    "vi": "Vietnamese",
    "th": "Thai",
    "id": "Indonesian",
}


class TranscriptionCancelledError(Exception):
    """Raised when the user cancels an active transcription job."""


@dataclass
class TranscriptionOptions:
    """Configuration for offline video transcription."""

    language_mode: str = "english"  # "english" (default) | "original"
    source_language: str | None = None  # None = auto-detect, or ISO code like "ja"
    quality: str = "balanced"  # "fast" | "balanced" | "best"
    model_name: str | None = None  # optional explicit override (e.g. "small")
    preferred_device: str = "auto"  # "auto" | "cpu" | "cuda"
    vad_filter: bool = True
    local_files_only: bool = False
    subtitle_mode: str = "movie"  # "movie" | "editor"
    style: SubtitleStyle | None = None


@dataclass
class TranscriptionResult:
    """Result returned by TranscriptionService.transcribe_file."""

    document: SubtitleDocument
    detected_language_code: str
    detected_language_name: str
    model_used: str
    hardware: HardwareProfile


def get_whisper_cache_dir() -> Path:
    """Return local folder where faster-whisper CTranslate2 models are stored."""
    cache_dir = get_app_data_dir() / "models" / "whisper"
    cache_dir.mkdir(parents=True, exist_ok=True)
    return cache_dir


def list_cached_whisper_models(cache_dir: Path | None = None) -> list[str]:
    """List Whisper model directories already present locally for offline use."""
    root = cache_dir or get_whisper_cache_dir()
    if not root.exists():
        return []
    return [entry.name for entry in sorted(root.iterdir()) if entry.is_dir()]


def is_model_cached(model_name: str, cache_dir: Path | None = None) -> bool:
    """Return True if a faster-whisper model appears already downloaded in cache_dir."""
    root = cache_dir or get_whisper_cache_dir()
    if not root.exists():
        return False
    needle = model_name.strip().lower()
    for entry in root.iterdir():
        if entry.is_dir() and needle in entry.name.lower():
            return True
    return False


def language_code_to_name(code: str | None) -> str:
    if not code:
        return "English"
    clean = code.strip().lower()
    return LANGUAGE_NAMES.get(clean, clean.capitalize())


def decode_audio_file(
    video_path: Path | str,
    *,
    sample_rate: int = 16_000,
    cancel_check: Callable[[], bool] | None = None,
) -> np.ndarray:
    """Decode full .mkv/.mp4 audio to 16kHz mono float32 via bundled PyAV.

    Uses plain av.open() without the deprecated 'metadata_errors' argument so it
    works seamlessly across PyAV 11 through PyAV 19+.
    """
    import av

    chunks: list[np.ndarray] = []
    with av.open(str(video_path)) as container:
        audio_streams = [s for s in container.streams if s.type == "audio"]
        if not audio_streams:
            raise ValueError(f"No audio track found in {video_path}")
        stream = audio_streams[0]
        resampler = av.AudioResampler(format="fltp", layout="mono", rate=sample_rate)

        for frame_idx, frame in enumerate(container.decode(stream)):
            if frame_idx % 200 == 0 and cancel_check and cancel_check():
                raise TranscriptionCancelledError("Transcription cancelled by user.")
            for resampled in resampler.resample(frame):
                arr = resampled.to_ndarray()
                if arr.ndim == 2:
                    arr = arr[0]
                chunks.append(arr.astype(np.float32, copy=False))

    if not chunks:
        return np.zeros(sample_rate, dtype=np.float32)
    return np.concatenate(chunks)


def extract_audio_segment(
    video_path: Path | str,
    start_ms: int,
    end_ms: int,
    *,
    padding_ms: int = 250,
    sample_rate: int = 16_000,
) -> np.ndarray:
    """Decode only the requested [start_ms, end_ms] audio window via bundled PyAV (16kHz mono float32)."""
    import av

    clip_start_sec = max(0.0, (start_ms - padding_ms) / 1000.0)
    clip_end_sec = max(clip_start_sec + 0.25, (end_ms + padding_ms) / 1000.0)

    chunks: list[np.ndarray] = []
    with av.open(str(video_path)) as container:
        audio_streams = [s for s in container.streams if s.type == "audio"]
        if not audio_streams:
            raise ValueError(f"No audio track found in {video_path}")
        stream = audio_streams[0]
        resampler = av.AudioResampler(format="fltp", layout="mono", rate=sample_rate)

        if clip_start_sec > 0 and stream.time_base is not None:
            seek_ts = int(clip_start_sec / float(stream.time_base))
            try:
                container.seek(seek_ts, stream=stream, backward=True, any_frame=False)
            except Exception:
                pass

        for frame in container.decode(stream):
            frame_time = float(frame.time) if frame.time is not None else 0.0
            if frame_time + (frame.samples / float(frame.sample_rate or sample_rate)) < clip_start_sec:
                continue
            if frame_time > clip_end_sec:
                break
            for resampled in resampler.resample(frame):
                arr = resampled.to_ndarray()
                if arr.ndim == 2:
                    arr = arr[0]
                chunks.append(arr.astype(np.float32, copy=False))

    if not chunks:
        return np.zeros(int(sample_rate * 0.5), dtype=np.float32)
    return np.concatenate(chunks)


class TranscriptionService:
    """Offline faster-whisper transcription engine with caching and safe CPU/CUDA fallback."""

    def __init__(
        self,
        model_factory: Callable[..., Any] | None = None,
        cache_dir: Path | None = None,
        audio_decoder: Callable[..., np.ndarray] | None = None,
    ) -> None:
        self._model_factory = model_factory
        self._cache_dir = cache_dir or get_whisper_cache_dir()
        self._audio_decoder = audio_decoder
        self._loaded_key: tuple[str, str, str] | None = None
        self._loaded_model: Any | None = None
        self._active_profile: HardwareProfile | None = None

    def _get_model(
        self,
        model_name: str,
        profile: HardwareProfile,
        *,
        local_files_only: bool = False,
    ) -> tuple[Any, HardwareProfile]:
        key = (model_name, profile.device, profile.compute_type)
        if self._loaded_key == key and self._loaded_model is not None and self._active_profile is not None:
            return self._loaded_model, self._active_profile

        factory = self._model_factory
        if factory is None:
            from faster_whisper import WhisperModel

            factory = WhisperModel

        self._cache_dir.mkdir(parents=True, exist_ok=True)
        used_profile = profile
        try:
            model = factory(
                model_name,
                device=profile.device,
                compute_type=profile.compute_type,
                cpu_threads=profile.cpu_threads,
                download_root=str(self._cache_dir),
                local_files_only=local_files_only,
            )
        except Exception:
            # Safe automatic fallback to CPU int8 if CUDA runtime fails on target PC
            if profile.device == "cuda":
                used_profile = HardwareProfile(
                    device="cpu",
                    compute_type="int8",
                    cpu_threads=profile.cpu_threads,
                    cuda_device_count=0,
                    recommended_model=profile.recommended_model,
                )
                model = factory(
                    model_name,
                    device=used_profile.device,
                    compute_type=used_profile.compute_type,
                    cpu_threads=used_profile.cpu_threads,
                    download_root=str(self._cache_dir),
                    local_files_only=local_files_only,
                )
                key = (model_name, used_profile.device, used_profile.compute_type)
            else:
                raise

        self._loaded_key = key
        self._loaded_model = model
        self._active_profile = used_profile
        return model, used_profile

    def transcribe_file(
        self,
        video_path: Path | str,
        options: TranscriptionOptions | None = None,
        *,
        progress_cb: Callable[[float, str], None] | None = None,
        update_cb: Callable[[ProgressUpdate], None] | None = None,
        cue_cb: Callable[[SubtitleCue], None] | None = None,
        cancel_check: Callable[[], bool] | None = None,
    ) -> TranscriptionResult:
        """Transcribe an .mkv/.mp4 file completely offline into a SubtitleDocument."""
        opts = options or TranscriptionOptions()
        vpath = Path(video_path)
        if not vpath.exists():
            raise FileNotFoundError(f"Video file not found: {vpath}")

        profile = detect_hardware(preferred_device=opts.preferred_device)
        model_name = opts.model_name or resolve_model_for_quality(opts.quality, profile)

        cached = is_model_cached(model_name, self._cache_dir)
        load_stage = "loading" if cached else "downloading"
        load_msg = (
            f"Loading cached offline model ({model_name}) on {profile.display_label}..."
            if cached
            else f"Downloading offline model ({model_name}, one-time setup)..."
        )
        if update_cb:
            update_cb(ProgressUpdate(stage=load_stage, fraction=None, message=load_msg))
        if progress_cb:
            progress_cb(0.02, load_msg)

        model, used_profile = self._get_model(
            model_name, profile, local_files_only=opts.local_files_only
        )

        if cancel_check and cancel_check():
            raise TranscriptionCancelledError("Transcription cancelled by user.")

        decode_msg = f"Decoding audio track ({vpath.name})..."
        if update_cb:
            update_cb(ProgressUpdate(stage="decoding", fraction=None, message=decode_msg))
        if progress_cb:
            progress_cb(0.08, decode_msg)

        # Decode audio ourselves via PyAV (avoids faster-whisper's removed 'metadata_errors' kwarg on PyAV 19+)
        if self._audio_decoder is not None:
            audio_input: Any = self._audio_decoder(vpath, cancel_check=cancel_check)
        elif self._model_factory is not None:
            # Mocked unit-test model: pass path directly if no custom decoder provided
            audio_input = str(vpath)
        else:
            audio_input = decode_audio_file(vpath, cancel_check=cancel_check)

        audio_duration = (
            len(audio_input) / 16_000.0 if isinstance(audio_input, np.ndarray) else 0.0
        )

        # English mode uses Whisper's offline speech-to-English task='translate'
        task = "translate" if opts.language_mode == "english" else "transcribe"
        lang_arg = opts.source_language or None

        if update_cb:
            update_cb(
                ProgressUpdate(
                    stage="transcribing",
                    fraction=0.0 if audio_duration > 0 else None,
                    message=f"Transcribing on {used_profile.display_label}...",
                    processed=0.0,
                    total=audio_duration,
                    cues_count=0,
                )
            )

        def _run_inference(active_model: Any, active_profile: HardwareProfile) -> tuple[list[SubtitleCue], float, str]:
            segments, info = active_model.transcribe(
                audio_input,
                task=task,
                language=lang_arg,
                vad_filter=opts.vad_filter,
            )
            total_dur = float(getattr(info, "duration", 0.0) or audio_duration or 0.0)
            det_code = str(getattr(info, "language", "") or lang_arg or "en").lower()
            out_cues: list[SubtitleCue] = []
            for seg in segments:
                if cancel_check and cancel_check():
                    raise TranscriptionCancelledError("Transcription cancelled by user.")
                text = str(getattr(seg, "text", "")).strip()
                if not text:
                    continue
                start_ms = max(0, int(round(float(seg.start) * 1000)))
                end_ms = max(start_ms + 100, int(round(float(seg.end) * 1000)))
                cue = SubtitleCue(index=len(out_cues) + 1, start_ms=start_ms, end_ms=end_ms, text=text)
                out_cues.append(cue)
                if cue_cb:
                    cue_cb(cue)
                if total_dur > 0:
                    seg_end = min(total_dur, float(seg.end))
                    frac = min(0.99, seg_end / total_dur)
                    msg = f"Transcribing on {active_profile.display_label}..."
                    if update_cb:
                        update_cb(
                            ProgressUpdate(
                                stage="transcribing",
                                fraction=frac,
                                message=msg,
                                processed=seg_end,
                                total=total_dur,
                                cues_count=len(out_cues),
                            )
                        )
                    if progress_cb:
                        progress_cb(min(0.98, 0.10 + 0.88 * frac), f"Transcribing... ({len(out_cues)} cues)")
            return out_cues, total_dur, det_code

        try:
            cues, total_duration, detected_code = _run_inference(model, used_profile)
        except RuntimeError as exc:
            err_lower = str(exc).lower()
            is_cuda_err = any(tok in err_lower for tok in ("cublas", "cudnn", "cuda", "curand"))
            if used_profile.device == "cuda" and is_cuda_err:
                cpu_profile = HardwareProfile(
                    device="cpu",
                    compute_type="int8",
                    cpu_threads=used_profile.cpu_threads,
                    cuda_device_count=0,
                    recommended_model=used_profile.recommended_model,
                )
                fallback_msg = "GPU CUDA runtime unavailable — switching cleanly to CPU (int8)..."
                if update_cb:
                    update_cb(ProgressUpdate(stage="loading", fraction=None, message=fallback_msg))
                if progress_cb:
                    progress_cb(0.08, fallback_msg)
                model, used_profile = self._get_model(
                    model_name, cpu_profile, local_files_only=opts.local_files_only
                )
                cues, total_duration, detected_code = _run_inference(model, used_profile)
            else:
                raise

        out_lang_code = "en" if opts.language_mode == "english" else detected_code
        out_lang_name = language_code_to_name(out_lang_code)

        doc = SubtitleDocument(
            cues=cues,
            mode=opts.subtitle_mode,
            style=opts.style or SubtitleStyle(),
            language=out_lang_name,
            video_path=vpath,
        )

        if update_cb:
            update_cb(
                ProgressUpdate(
                    stage="done",
                    fraction=1.0,
                    message=f"Finished ({len(cues)} cues).",
                    processed=total_duration,
                    total=total_duration,
                    cues_count=len(cues),
                )
            )
        if progress_cb:
            progress_cb(1.0, f"Finished ({len(cues)} cues).")

        return TranscriptionResult(
            document=doc,
            detected_language_code=detected_code,
            detected_language_name=language_code_to_name(detected_code),
            model_used=model_name,
            hardware=used_profile,
        )

    def retranscribe_segment(
        self,
        video_path: Path | str,
        start_ms: int,
        end_ms: int,
        options: TranscriptionOptions | None = None,
        *,
        audio_extractor: Callable[[Path | str, int, int], np.ndarray] | None = None,
    ) -> str:
        """Quickly re-transcribe a single cue's timestamp window using PyAV + faster-whisper."""
        opts = options or TranscriptionOptions()
        vpath = Path(video_path)
        if not vpath.exists():
            raise FileNotFoundError(f"Video file not found: {vpath}")

        profile = detect_hardware(preferred_device=opts.preferred_device)
        model_name = opts.model_name or resolve_model_for_quality(opts.quality, profile)
        model, _ = self._get_model(model_name, profile, local_files_only=opts.local_files_only)

        extractor = audio_extractor or extract_audio_segment
        audio_array = extractor(vpath, start_ms, end_ms)

        task = "translate" if opts.language_mode == "english" else "transcribe"
        segments, _ = model.transcribe(
            audio_array,
            task=task,
            language=opts.source_language or None,
            vad_filter=False,
        )
        pieces = [str(getattr(seg, "text", "")).strip() for seg in segments]
        return " ".join(p for p in pieces if p).strip()
