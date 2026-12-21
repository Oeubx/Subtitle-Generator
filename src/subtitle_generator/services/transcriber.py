"""100% offline MKV/MP4 audio transcription and segment retranscription via faster-whisper + PyAV."""

from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path
import re
from typing import Any, Callable, Sequence

import numpy as np

from subtitle_generator.core.consistency import auto_fix_document, wrap_subtitle_text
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


MOVIE_VAD_PARAMETERS: dict[str, Any] = {
    "threshold": 0.22,
    "neg_threshold": 0.10,
    "min_speech_duration_ms": 80,
    "max_speech_duration_s": 15.0,
    "min_silence_duration_ms": 500,
    "speech_pad_ms": 400,
}

# Long-movie chunking guarantees flat RAM and prevents Silero VAD / Whisper drift past 1h 30m (supports 2.5h, 3h, 4h+)
CHUNK_DURATION_SEC: float = 600.0  # 10-minute windows
CHUNK_OVERLAP_SEC: float = 5.0  # 5-second overlap for seamless boundary deduplication
AUDIBLE_CHUNK_RMS_THRESHOLD: float = 0.008

_ISO2_TO_ISO3_LANG: dict[str, set[str]] = {
    "en": {"en", "eng", "english"},
    "ja": {"ja", "jpn", "japanese"},
    "ko": {"ko", "kor", "korean"},
    "tl": {"tl", "tgl", "fil", "tagalog", "filipino"},
    "es": {"es", "spa", "spanish"},
    "fr": {"fr", "fra", "fre", "french"},
    "de": {"de", "deu", "ger", "german"},
    "zh": {"zh", "zho", "chi", "chinese"},
    "pt": {"pt", "por", "portuguese"},
    "it": {"it", "ita", "italian"},
    "ru": {"ru", "rus", "russian"},
    "hi": {"hi", "hin", "hindi"},
    "ar": {"ar", "ara", "arabic"},
    "vi": {"vi", "vie", "vietnamese"},
    "th": {"th", "tha", "thai"},
    "id": {"id", "ind", "indonesian"},
}

_ALWAYS_HALLUCINATION_SUBSTRINGS: tuple[str, ...] = (
    "amara.org",
    "subtitles by the amara",
)

_LOW_CONFIDENCE_HALLUCINATION_PHRASES: tuple[str, ...] = (
    "thank you for watching",
    "thanks for watching",
    "subtitles by",
    "captioned by",
    "translated by",
    "please subscribe",
    "subscribe to my channel",
)


class TranscriptionCancelledError(Exception):
    """Raised when the user cancels an active transcription job."""


@dataclass
class TranscriptionOptions:
    """Configuration for offline video transcription."""

    language_mode: str = "english"  # "english" (default) | "original"
    source_language: str | None = None  # None = auto-detect, or ISO code like "ja"
    quality: str = "balanced"  # "fast" | "balanced" | "best"
    cpu_usage: str = "medium"  # "low" | "medium" | "high"
    model_name: str | None = None  # optional explicit override (e.g. "small")
    preferred_device: str = "auto"  # "auto" | "cpu" | "cuda"
    vad_filter: bool = True
    boost_dialogue: bool = True
    word_timestamps: bool = True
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


def _select_preferred_audio_stream(
    audio_streams: Sequence[Any],
    source_language: str | None = None,
) -> Any:
    """Pick the primary non-commentary dialogue stream from an MKV/MP4 container."""
    if len(audio_streams) == 1:
        return audio_streams[0]

    wanted_tags: set[str] = set()
    if source_language:
        key = source_language.strip().lower()
        wanted_tags = _ISO2_TO_ISO3_LANG.get(key, {key})

    best_stream = audio_streams[0]
    best_score = -10_000
    for idx, stream in enumerate(audio_streams):
        score = -idx  # slight tie-break toward earlier stream index
        disp = getattr(stream, "disposition", None)
        disp_str = str(disp or "").lower()
        if "comment" in disp_str or "visual_impaired" in disp_str or "descriptions" in disp_str:
            score -= 100
        if "default" in disp_str:
            score += 25
        if "original" in disp_str:
            score += 10

        meta = getattr(stream, "metadata", None) or {}
        title = str(meta.get("title", "") or "").lower()
        if "commentary" in title or "audio description" in title:
            score -= 100
        lang_tag = str(meta.get("language", "") or "").strip().lower()
        if wanted_tags and lang_tag in wanted_tags:
            score += 50

        if score > best_score:
            best_score = score
            best_stream = stream
    return best_stream


def downmix_dialogue_channels(
    arr: np.ndarray,
    channel_names: Sequence[str] | None = None,
) -> np.ndarray:
    """Downmix planar multi-channel audio to 1D float32 mono while boosting Center (FC) dialogue.

    On 5.1/7.1 cinema tracks, naive equal averaging divides Center-channel voices by 4-6x and mixes in
    LFE sub-bass rumble, causing VAD to miss quiet movie lines. Focusing on FC preserves dialogue clarity.
    """
    if arr.ndim == 1:
        return arr.astype(np.float32, copy=False)
    if arr.shape[0] == 1:
        return arr[0].astype(np.float32, copy=False)

    names = [str(n).upper() for n in (channel_names or ())]
    if len(names) == arr.shape[0] and "FC" in names and arr.shape[0] >= 3:
        mixed = np.zeros(arr.shape[1], dtype=np.float32)
        for ch_idx, ch_name in enumerate(names):
            if ch_name in ("LFE", "LFE2"):
                continue  # drop sub-bass rumble/explosions
            if ch_name == "FC":
                weight = 0.70
            elif ch_name in ("FL", "FR"):
                weight = 0.22
            else:
                weight = 0.10
            mixed += arr[ch_idx].astype(np.float32, copy=False) * weight
        return mixed

    return np.mean(arr, axis=0, dtype=np.float32)


def _highpass_rumble_filter(audio: np.ndarray, sample_rate: int = 16_000, cutoff_hz: float = 80.0) -> np.ndarray:
    """Fast pure-NumPy ~80 Hz rumble filter (vectorized block-mean subtraction) to cut theater/bass hum."""
    if audio.size < 256:
        return audio
    # Moving-average window ~1/(2*cutoff_hz) removes sub-80Hz rumble without extra SciPy deps
    win = max(16, int(sample_rate / (2.0 * cutoff_hz)))
    if audio.size <= win * 2:
        return audio
    cumsum = np.empty(audio.size + 1, dtype=np.float64)
    cumsum[0] = 0.0
    np.cumsum(audio, dtype=np.float64, out=cumsum[1:])
    half = win // 2
    idx = np.arange(audio.size)
    lo = np.maximum(0, idx - half)
    hi = np.minimum(audio.size, idx + (win - half))
    low_freq = (cumsum[hi] - cumsum[lo]) / (hi - lo)
    return (audio - low_freq).astype(np.float32, copy=False)


def _chunk_has_audible_speech_energy(audio: np.ndarray, sample_rate: int = 16_000) -> bool:
    """Return True if a chunk contains non-silent energy (90th-percentile 1s RMS above threshold)."""
    if audio.size < sample_rate:
        return bool(audio.size > 0 and float(np.sqrt(np.mean(audio * audio))) > AUDIBLE_CHUNK_RMS_THRESHOLD)
    n_blocks = audio.size // sample_rate
    blocks = audio[: n_blocks * sample_rate].reshape(n_blocks, sample_rate)
    block_rms = np.sqrt(np.mean(blocks * blocks, axis=1))
    return float(np.percentile(block_rms, 90)) > AUDIBLE_CHUNK_RMS_THRESHOLD


def normalize_dialogue_audio(
    audio: np.ndarray,
    *,
    sample_rate: int = 16_000,
    boost_dialogue: bool = True,
) -> np.ndarray:
    """Condition movie/HDTS audio with 80 Hz rumble filter + local 3-second sliding-window AGC.

    - Removes DC offset and sub-80Hz theater/AC rumble.
    - Computes a smooth local RMS envelope (3s window, 0.5s hop) so quiet whispered conversations
      receive up to 8x local gain even when an explosion earlier/later in the movie hits 0 dBFS,
      while pure silence (< 0.0025 RMS) stays unamplified.
    """
    if audio.size == 0:
        return audio
    centered = audio.astype(np.float32, copy=False)
    mean_val = float(np.mean(centered))
    if abs(mean_val) > 1e-4:
        centered = centered - np.float32(mean_val)

    peak = float(np.max(np.abs(centered)))
    if peak < 1e-5:
        return centered

    if not boost_dialogue:
        return np.clip(centered, -1.0, 1.0)

    filtered = _highpass_rumble_filter(centered, sample_rate=sample_rate, cutoff_hz=80.0)
    target_rms = 0.14
    silence_floor = 0.0025
    max_gain = 8.0

    # Local 3-second sliding-window RMS envelope sampled every 0.5s
    hop = max(256, sample_rate // 2)
    if filtered.size >= hop * 4:
        n_hops = (filtered.size + hop - 1) // hop
        padded_len = n_hops * hop
        if padded_len > filtered.size:
            pad = np.zeros(padded_len - filtered.size, dtype=np.float32)
            sq = np.concatenate((filtered * filtered, pad)).reshape(n_hops, hop)
        else:
            sq = (filtered * filtered).reshape(n_hops, hop)
        hop_mean_sq = np.mean(sq, axis=1)

        # Smooth over 6 hops (~3 seconds) for natural dialogue riding
        kernel_len = min(6, n_hops)
        kernel = np.ones(kernel_len, dtype=np.float32) / float(kernel_len)
        local_rms = np.sqrt(np.maximum(0.0, np.convolve(hop_mean_sq, kernel, mode="same")))

        gains = np.ones_like(local_rms, dtype=np.float32)
        active = local_rms >= silence_floor
        gains[active] = np.clip(target_rms / local_rms[active], 0.85, max_gain)

        centers = (np.arange(n_hops, dtype=np.float32) + 0.5) * float(hop)
        sample_idx = np.arange(filtered.size, dtype=np.float32)
        gain_curve = np.interp(sample_idx, centers, gains).astype(np.float32, copy=False)
        boosted = np.tanh(filtered * gain_curve).astype(np.float32, copy=False)
        return np.clip(boosted, -1.0, 1.0)

    rms = float(np.sqrt(np.mean(filtered * filtered)))
    if rms < silence_floor:
        return np.clip(filtered, -1.0, 1.0)
    drive = min(max_gain, target_rms / rms) if rms < target_rms else 1.0
    boosted = np.tanh(filtered * np.float32(drive)).astype(np.float32, copy=False)
    return np.clip(boosted, -1.0, 1.0)


def align_audio_chunk_to_pts(
    chunk: np.ndarray,
    *,
    frame_start_sec: float | None,
    written_samples: int,
    sample_rate: int = 16_000,
) -> tuple[list[np.ndarray], int]:
    """Align a decoded mono audio chunk against the container's playback PTS timeline.

    - Pads initial or mid-stream PTS silence gaps (> 30ms) with zeros so subtitles don't appear early.
    - Trims negative pre-roll encoder delay or overlapping packets (< -30ms) so subtitles don't lag late.
    """
    out: list[np.ndarray] = []
    cur = chunk
    if frame_start_sec is not None:
        expected_sec = written_samples / float(sample_rate)
        drift_sec = frame_start_sec - expected_sec
        threshold_sec = 0.025 if written_samples == 0 else 0.040
        if threshold_sec < drift_sec <= 600.0:
            pad_samples = int(round(drift_sec * sample_rate))
            if pad_samples > 0:
                out.append(np.zeros(pad_samples, dtype=np.float32))
                written_samples += pad_samples
        elif -600.0 <= drift_sec < -threshold_sec:
            trim_samples = int(round(-drift_sec * sample_rate))
            if trim_samples >= cur.shape[0]:
                return out, written_samples
            if trim_samples > 0:
                cur = cur[trim_samples:]

    if cur.shape[0] > 0:
        out.append(cur)
        written_samples += int(cur.shape[0])
    return out, written_samples


def decode_audio_file(
    video_path: Path | str,
    *,
    sample_rate: int = 16_000,
    source_language: str | None = None,
    boost_dialogue: bool = True,
    cancel_check: Callable[[], bool] | None = None,
) -> np.ndarray:
    """Decode full .mkv/.mp4 audio to PTS-aligned, dialogue-enhanced 16kHz mono float32 via PyAV.

    Uses plain av.open() without the deprecated 'metadata_errors' argument so it
    works seamlessly across PyAV 11 through PyAV 19+.
    """
    import av

    chunks: list[np.ndarray] = []
    written_samples = 0
    pending_trim_samples = 0

    with av.open(str(video_path)) as container:
        audio_streams = [s for s in container.streams if s.type == "audio"]
        if not audio_streams:
            raise ValueError(f"No audio track found in {video_path}")
        stream = _select_preferred_audio_stream(audio_streams, source_language=source_language)

        container_start_sec = (
            float(container.start_time) / 1_000_000.0
            if getattr(container, "start_time", None) is not None
            else 0.0
        )
        time_base = float(stream.time_base) if getattr(stream, "time_base", None) is not None else None

        stream_channels = [
            str(c.name).upper()
            for c in getattr(getattr(stream, "layout", None), "channels", ())
        ]
        use_surround_dialogue_mix = "FC" in stream_channels and len(stream_channels) >= 3
        resampler = (
            av.AudioResampler(format="fltp", rate=sample_rate)
            if use_surround_dialogue_mix
            else av.AudioResampler(format="fltp", layout="mono", rate=sample_rate)
        )

        def _append_mono(mono_arr: np.ndarray, pts_sec: float | None) -> None:
            nonlocal written_samples, pending_trim_samples
            if pending_trim_samples > 0:
                if pending_trim_samples >= mono_arr.shape[0]:
                    pending_trim_samples -= int(mono_arr.shape[0])
                    return
                mono_arr = mono_arr[pending_trim_samples:]
                pending_trim_samples = 0
                pts_sec = None

            if pts_sec is not None:
                expected_sec = written_samples / float(sample_rate)
                drift_sec = pts_sec - expected_sec
                threshold_sec = 0.025 if written_samples == 0 else 0.040
                if -600.0 <= drift_sec < -threshold_sec:
                    trim = int(round(-drift_sec * sample_rate))
                    if trim >= mono_arr.shape[0]:
                        pending_trim_samples = trim - int(mono_arr.shape[0])
                        return
                    mono_arr = mono_arr[trim:]
                    pts_sec = None

            aligned, written_samples = align_audio_chunk_to_pts(
                mono_arr,
                frame_start_sec=pts_sec,
                written_samples=written_samples,
                sample_rate=sample_rate,
            )
            chunks.extend(aligned)

        frame_idx = 0
        for packet in container.demux(stream):
            if packet.dts is None and packet.pts is None:
                continue
            try:
                decoded_frames = packet.decode()
            except Exception:
                # Skip corrupt MKV/HDTS packets gracefully instead of truncating the rest of the movie
                continue

            for frame in decoded_frames:
                if frame_idx % 200 == 0 and cancel_check and cancel_check():
                    raise TranscriptionCancelledError("Transcription cancelled by user.")
                frame_idx += 1

                frame_pts_sec: float | None = None
                if time_base is not None and getattr(frame, "pts", None) is not None:
                    frame_pts_sec = float(frame.pts) * time_base - container_start_sec

                for res_idx, resampled in enumerate(resampler.resample(frame)):
                    arr = resampled.to_ndarray()
                    ch_names = [
                        str(c.name).upper()
                        for c in getattr(getattr(resampled, "layout", None), "channels", ())
                    ]
                    mono = downmix_dialogue_channels(arr, ch_names)
                    _append_mono(mono, frame_pts_sec if res_idx == 0 else None)

        # Flush any final buffered samples held inside the resampler FIR filter
        for flushed in resampler.resample(None):
            arr = flushed.to_ndarray()
            ch_names = [
                str(c.name).upper()
                for c in getattr(getattr(flushed, "layout", None), "channels", ())
            ]
            mono = downmix_dialogue_channels(arr, ch_names)
            _append_mono(mono, None)

    if not chunks:
        return np.zeros(sample_rate, dtype=np.float32)
    # Return raw PTS-aligned float32 mono; per-chunk normalization runs inside transcribe_file()
    # to keep peak memory flat even on 2.5h - 4h+ movies.
    raw_audio = np.concatenate(chunks)
    if boost_dialogue and raw_audio.size <= int(CHUNK_DURATION_SEC * sample_rate):
        return normalize_dialogue_audio(raw_audio, sample_rate=sample_rate, boost_dialogue=True)
    return raw_audio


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


_SPEECH_CHAR_RE = re.compile(r"[A-Za-z0-9\u00C0-\u024F\u0400-\u04FF\u0600-\u06FF\u0900-\u097F\u0E00-\u0E7F\u3040-\u30FF\u3400-\u9FFF\uAC00-\uD7AF]")
_SENTENCE_END_CHARS = (".", "?", "!", "。", "？", "！", "…")


def _max_natural_cue_duration_ms(text: str) -> int:
    """Dynamic reading-speed duration cap (2.2s .. 6.0s) so short movie cues never linger across silence."""
    chars = len(text.replace("\n", "").strip())
    return min(6_000, max(2_200, 1_100 + chars * 85))


def _is_likely_hallucination(seg: Any, text: str) -> bool:
    """Detect common Whisper music/credits watermark hallucinations without dropping real speech."""
    cleaned = text.strip()
    if not cleaned:
        return True
    if not _SPEECH_CHAR_RE.search(cleaned):
        return True

    norm = re.sub(r"\s+", " ", cleaned.lower()).strip(" .!?,;:-♪♫\"'()[]")
    if any(tok in norm for tok in _ALWAYS_HALLUCINATION_SUBSTRINGS):
        return True

    no_speech_prob = float(getattr(seg, "no_speech_prob", 0.0) or 0.0)
    avg_logprob = float(getattr(seg, "avg_logprob", 0.0) or 0.0)
    words = getattr(seg, "words", None) or []
    mean_word_prob = (
        sum(float(getattr(w, "probability", 1.0)) for w in words) / len(words)
        if words
        else 1.0
    )

    low_confidence = no_speech_prob > 0.65 or avg_logprob < -1.05 or mean_word_prob < 0.30
    if low_confidence and any(phrase in norm for phrase in _LOW_CONFIDENCE_HALLUCINATION_PHRASES):
        return True
    return False


def _join_word_tokens(words: Sequence[Any]) -> str:
    """Join Whisper word tokens cleanly whether tokens carry leading spaces or are bare words."""
    if not words:
        return ""
    raw_tokens = [str(getattr(w, "word", "")) for w in words]
    if any(tok[:1].isspace() for tok in raw_tokens[1:]):
        joined = "".join(raw_tokens)
    else:
        pieces: list[str] = []
        for idx, tok in enumerate(raw_tokens):
            if not tok:
                continue
            if idx > 0 and not tok.startswith((" ", "'", "’", ".", ",", "!", "?", ":", ";", ")", "]")):
                pieces.append(" ")
            pieces.append(tok)
        joined = "".join(pieces)
    return re.sub(r"[ \t]+", " ", joined).strip()


def build_cues_from_segment(
    seg: Any,
    *,
    starting_index: int = 1,
    prev_end_ms: int = 0,
    pause_split_sec: float = 0.65,
    sentence_pause_sec: float = 0.28,
    max_cue_chars: int = 84,
    min_gap_ms: int = 50,
) -> list[SubtitleCue]:
    """Convert a Whisper Segment (with optional word_timestamps) into tight, non-lingering SubtitleCues."""
    raw_text = str(getattr(seg, "text", "")).strip()
    if _is_likely_hallucination(seg, raw_text):
        return []

    words = [
        w
        for w in (getattr(seg, "words", None) or [])
        if str(getattr(w, "word", "")).strip()
    ]

    if not words:
        wrapped = wrap_subtitle_text(raw_text, max_line_chars=42, max_lines=2)
        if not wrapped:
            return []
        min_start = (prev_end_ms + min_gap_ms) if prev_end_ms > 0 else 0
        start_ms = max(min_start, int(round(float(seg.start) * 1000)))
        raw_end_ms = max(start_ms + 500, int(round(float(seg.end) * 1000)))
        end_ms = min(raw_end_ms, start_ms + _max_natural_cue_duration_ms(wrapped))
        return [
            SubtitleCue(
                index=starting_index,
                start_ms=start_ms,
                end_ms=max(start_ms + 500, end_ms),
                text=wrapped,
            )
        ]

    # Partition words into natural movie subtitle phrases
    groups: list[list[Any]] = []
    current: list[Any] = []
    for word in words:
        if not current:
            current.append(word)
            continue

        prev_word = current[-1]
        gap_sec = float(word.start) - float(prev_word.end)
        current_text = _join_word_tokens(current)
        candidate_text = _join_word_tokens([*current, word])

        split_on_pause = gap_sec >= pause_split_sec
        ended_sentence = current_text.endswith(_SENTENCE_END_CHARS)
        split_on_sentence = ended_sentence and (gap_sec >= sentence_pause_sec or len(current_text) >= 36)
        split_on_length = len(candidate_text) > max_cue_chars and len(current_text) >= 12

        if split_on_pause or split_on_sentence or split_on_length:
            groups.append(current)
            current = [word]
        else:
            current.append(word)

    if current:
        groups.append(current)

    cues: list[SubtitleCue] = []
    running_prev_end = prev_end_ms
    for grp_idx, grp in enumerate(groups):
        grp_text = _join_word_tokens(grp)
        if not grp_text or not _SPEECH_CHAR_RE.search(grp_text):
            continue
        wrapped = wrap_subtitle_text(grp_text, max_line_chars=42, max_lines=2)
        if not wrapped:
            continue

        min_start = (running_prev_end + min_gap_ms) if running_prev_end > 0 else 0
        # Slight 30ms acoustic lead-in before first word onset
        word_start_ms = max(0, int(round(float(grp[0].start) * 1000)) - 30)
        start_ms = max(min_start, word_start_ms)

        # Comfortable 180ms reading linger after final word offset, capped by character length
        word_end_ms = int(round(float(grp[-1].end) * 1000)) + 180
        max_dur_ms = _max_natural_cue_duration_ms(wrapped)
        end_ms = min(max(start_ms + 700, word_end_ms), start_ms + max_dur_ms)

        # Never overlap the next word group in the same segment
        if grp_idx + 1 < len(groups):
            next_group_start_ms = int(round(float(groups[grp_idx + 1][0].start) * 1000)) - 30
            if next_group_start_ms - min_gap_ms > start_ms + 250:
                end_ms = min(end_ms, next_group_start_ms - min_gap_ms)

        end_ms = max(start_ms + 250, end_ms)
        cue = SubtitleCue(
            index=starting_index + len(cues),
            start_ms=start_ms,
            end_ms=end_ms,
            text=wrapped,
        )
        cues.append(cue)
        running_prev_end = end_ms

    return cues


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
        self._loaded_key: tuple[str, str, str, int] | None = None
        self._loaded_model: Any | None = None
        self._active_profile: HardwareProfile | None = None

    def _get_model(
        self,
        model_name: str,
        profile: HardwareProfile,
        *,
        local_files_only: bool = False,
    ) -> tuple[Any, HardwareProfile]:
        key = (model_name, profile.device, profile.compute_type, profile.cpu_threads)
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
                key = (
                    model_name,
                    used_profile.device,
                    used_profile.compute_type,
                    used_profile.cpu_threads,
                )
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

        profile = detect_hardware(
            preferred_device=opts.preferred_device,
            cpu_usage=opts.cpu_usage,
        )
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
            audio_input = decode_audio_file(
                vpath,
                source_language=opts.source_language,
                boost_dialogue=opts.boost_dialogue,
                cancel_check=cancel_check,
            )

        audio_duration = (
            len(audio_input) / 16_000.0 if isinstance(audio_input, np.ndarray) else 0.0
        )

        # English mode uses speech-to-English translation for foreign audio, or native English ASR when spoken audio is English
        default_task = "translate" if opts.language_mode == "english" else "transcribe"
        default_lang_arg = opts.source_language or None
        if opts.language_mode == "english" and default_lang_arg == "en":
            default_task = "transcribe"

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

        def _resolve_task_and_language(active_model: Any) -> tuple[str, str | None]:
            task_choice = default_task
            lang_choice = default_lang_arg
            if (
                lang_choice is None
                and isinstance(audio_input, np.ndarray)
                and audio_input.size > 0
                and hasattr(active_model, "detect_language")
            ):
                try:
                    # Sample up to first 6 minutes of speech (skips opening studio fanfare music)
                    probe_audio = audio_input[: 16_000 * 360]
                    det_lang, det_prob, _ = active_model.detect_language(
                        audio=probe_audio,
                        vad_filter=opts.vad_filter,
                        vad_parameters=MOVIE_VAD_PARAMETERS if opts.vad_filter else None,
                        language_detection_segments=4,
                        language_detection_threshold=0.60,
                    )
                    if det_lang and float(det_prob or 0.0) >= 0.45:
                        lang_choice = str(det_lang).strip().lower()
                        if opts.language_mode == "english" and lang_choice == "en":
                            # Native English ASR avoids lossy cross-lingual paraphrasing on English movies
                            task_choice = "transcribe"
                except Exception:
                    pass
            return task_choice, lang_choice

        def _offset_segment(seg: Any, offset_sec: float) -> Any:
            if offset_sec <= 0.0:
                return seg

            class _OffsetWord:
                __slots__ = ("start", "end", "word", "probability")

                def __init__(self, w: Any) -> None:
                    self.start = float(w.start) + offset_sec
                    self.end = float(w.end) + offset_sec
                    self.word = getattr(w, "word", "")
                    self.probability = getattr(w, "probability", 1.0)

            class _OffsetSegment:
                __slots__ = ("start", "end", "text", "words", "no_speech_prob", "avg_logprob")

                def __init__(self, s: Any) -> None:
                    self.start = float(s.start) + offset_sec
                    self.end = float(s.end) + offset_sec
                    self.text = getattr(s, "text", "")
                    raw_words = getattr(s, "words", None)
                    self.words = [_OffsetWord(w) for w in raw_words] if raw_words else None
                    self.no_speech_prob = getattr(s, "no_speech_prob", 0.0)
                    self.avg_logprob = getattr(s, "avg_logprob", 0.0)

            return _OffsetSegment(seg)

        def _transcribe_window(
            active_model: Any,
            window_audio: Any,
            *,
            task_to_run: str,
            lang_to_run: str | None,
            beam_size: int,
            use_vad: bool,
        ):
            return active_model.transcribe(
                window_audio,
                task=task_to_run,
                language=lang_to_run,
                beam_size=beam_size,
                temperature=(0.0, 0.2, 0.4, 0.6, 0.8),
                compression_ratio_threshold=2.6,
                vad_filter=use_vad,
                vad_parameters=MOVIE_VAD_PARAMETERS if use_vad else None,
                word_timestamps=opts.word_timestamps,
                condition_on_previous_text=False,
                no_speech_threshold=0.85,
                log_prob_threshold=-1.5,
                repetition_penalty=1.05,
                hallucination_silence_threshold=None,
                language_detection_segments=4,
            )

        def _run_inference(active_model: Any, active_profile: HardwareProfile) -> tuple[list[SubtitleCue], float, str]:
            task_to_run, lang_to_run = _resolve_task_and_language(active_model)
            beam_size = 2 if opts.quality == "fast" else 5

            is_array = isinstance(audio_input, np.ndarray)
            sr = 16_000
            chunk_samples = int(CHUNK_DURATION_SEC * sr)
            overlap_samples = int(CHUNK_OVERLAP_SEC * sr)
            step_samples = max(sr, chunk_samples - overlap_samples)

            # Build (chunk_start_sec, window_audio) slices — 10-minute chunks for long movies (2.5h, 3h, 4h+)
            windows: list[tuple[float, Any]] = []
            if is_array and audio_input.size > chunk_samples:
                pos = 0
                while pos < audio_input.size:
                    end_pos = min(audio_input.size, pos + chunk_samples)
                    windows.append((pos / float(sr), audio_input[pos:end_pos]))
                    if end_pos >= audio_input.size:
                        break
                    pos += step_samples
            else:
                windows.append((0.0, audio_input))

            total_dur = audio_duration
            det_code = lang_to_run or "en"
            out_cues: list[SubtitleCue] = []
            num_windows = len(windows)

            for win_idx, (chunk_start_sec, raw_win) in enumerate(windows):
                if cancel_check and cancel_check():
                    raise TranscriptionCancelledError("Transcription cancelled by user.")

                if isinstance(raw_win, np.ndarray) and num_windows > 1:
                    win_audio: Any = normalize_dialogue_audio(
                        raw_win, sample_rate=sr, boost_dialogue=opts.boost_dialogue
                    )
                else:
                    win_audio = raw_win

                overlap_cutoff_ms = (
                    int(round((chunk_start_sec + CHUNK_OVERLAP_SEC * 0.5) * 1000))
                    if win_idx > 0
                    else 0
                )

                def _consume_window(use_vad_flag: bool) -> int:
                    nonlocal total_dur, det_code
                    segments, info = _transcribe_window(
                        active_model,
                        win_audio,
                        task_to_run=task_to_run,
                        lang_to_run=lang_to_run,
                        beam_size=beam_size,
                        use_vad=use_vad_flag,
                    )
                    if total_dur <= 0:
                        total_dur = float(getattr(info, "duration", 0.0) or 0.0)
                    info_lang = str(getattr(info, "language", "") or "").strip().lower()
                    if info_lang and win_idx == 0 and not lang_to_run:
                        det_code = info_lang

                    added_in_window = 0
                    for seg in segments:
                        if cancel_check and cancel_check():
                            raise TranscriptionCancelledError("Transcription cancelled by user.")
                        shifted = _offset_segment(seg, chunk_start_sec)
                        # Deduplicate overlap boundary echoes using raw acoustic midpoint before min-duration padding
                        raw_mid_ms = int(round(((float(shifted.start) + float(shifted.end)) * 0.5) * 1000))
                        if win_idx > 0 and raw_mid_ms < overlap_cutoff_ms:
                            continue
                        prev_end = out_cues[-1].end_ms if out_cues else 0
                        seg_cues = build_cues_from_segment(
                            shifted,
                            starting_index=len(out_cues) + 1,
                            prev_end_ms=prev_end,
                        )
                        if not seg_cues:
                            continue
                        for cue in seg_cues:
                            cue.index = len(out_cues) + 1
                            out_cues.append(cue)
                            added_in_window += 1
                            if cue_cb:
                                cue_cb(cue)
                        if total_dur > 0:
                            seg_end = min(
                                total_dur,
                                max(float(shifted.end), out_cues[-1].end_ms / 1000.0 if out_cues else 0.0),
                            )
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
                                progress_cb(
                                    min(0.98, 0.10 + 0.88 * frac),
                                    f"Transcribing... ({len(out_cues)} cues)",
                                )
                    return added_in_window

                added = _consume_window(opts.vad_filter)

                # Zero-Drop Chunk Safety Net: if VAD collapsed on an audible chunk, retry that chunk with vad_filter=False
                if (
                    added == 0
                    and opts.vad_filter
                    and isinstance(win_audio, np.ndarray)
                    and _chunk_has_audible_speech_energy(win_audio, sample_rate=sr)
                ):
                    _consume_window(False)

                # Keep progress moving even across quiet/instrumental chunks
                if total_dur > 0 and isinstance(raw_win, np.ndarray):
                    chunk_end_sec = min(total_dur, chunk_start_sec + raw_win.size / float(sr))
                    frac = min(0.99, chunk_end_sec / total_dur)
                    if update_cb:
                        update_cb(
                            ProgressUpdate(
                                stage="transcribing",
                                fraction=frac,
                                message=f"Transcribing on {active_profile.display_label}...",
                                processed=chunk_end_sec,
                                total=total_dur,
                                cues_count=len(out_cues),
                            )
                        )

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

        raw_doc = SubtitleDocument(
            cues=cues,
            mode=opts.subtitle_mode,
            style=opts.style or SubtitleStyle(),
            language=out_lang_name,
            video_path=vpath,
        )
        doc = auto_fix_document(raw_doc)

        if update_cb:
            update_cb(
                ProgressUpdate(
                    stage="done",
                    fraction=1.0,
                    message=f"Finished ({len(doc.cues)} cues).",
                    processed=total_duration,
                    total=total_duration,
                    cues_count=len(doc.cues),
                )
            )
        if progress_cb:
            progress_cb(1.0, f"Finished ({len(doc.cues)} cues).")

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

        profile = detect_hardware(
            preferred_device=opts.preferred_device,
            cpu_usage=opts.cpu_usage,
        )
        model_name = opts.model_name or resolve_model_for_quality(opts.quality, profile)
        model, _ = self._get_model(model_name, profile, local_files_only=opts.local_files_only)

        extractor = audio_extractor or extract_audio_segment
        audio_array = normalize_dialogue_audio(extractor(vpath, start_ms, end_ms))

        task = "translate" if (opts.language_mode == "english" and opts.source_language != "en") else "transcribe"
        if opts.language_mode == "english" and opts.source_language is None and hasattr(model, "detect_language"):
            try:
                det_lang, det_prob, _ = model.detect_language(
                    audio=audio_array,
                    vad_filter=False,
                    language_detection_segments=1,
                )
                if det_lang == "en" and float(det_prob or 0.0) >= 0.50:
                    task = "transcribe"
            except Exception:
                pass
        segments, _ = model.transcribe(
            audio_array,
            task=task,
            language=opts.source_language or None,
            vad_filter=False,
            condition_on_previous_text=False,
        )
        pieces = [str(getattr(seg, "text", "")).strip() for seg in segments]
        return " ".join(p for p in pieces if p).strip()
