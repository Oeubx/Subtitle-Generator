"""Unit tests for offline TranscriptionService, OfflineTranslationService, and QThread workers."""

from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path
from typing import Any

import numpy as np
import pytest

from subtitle_generator.core.srt_model import SubtitleCue, SubtitleDocument, SubtitleStyle
from subtitle_generator.services.transcriber import (
    TranscriptionCancelledError,
    TranscriptionOptions,
    TranscriptionService,
    align_audio_chunk_to_pts,
    build_cues_from_segment,
    downmix_dialogue_channels,
)
from subtitle_generator.services.translator import (
    OfflineTranslationService,
    TranslationCancelledError,
)
from subtitle_generator.ui.workers import TranscriptionWorker, TranslationWorker


@dataclass
class _FakeSegment:
    start: float
    end: float
    text: str


@dataclass
class _FakeInfo:
    language: str = "ja"
    duration: float = 10.0


class _FakeWhisperModel:
    def __init__(self, *args: Any, **kwargs: Any) -> None:
        self.init_kwargs = kwargs
        self.last_call: dict[str, Any] = {}

    def transcribe(self, audio: Any, **kwargs: Any):
        self.last_call = {"audio": audio, **kwargs}
        segments = [
            _FakeSegment(0.5, 2.5, " First line "),
            _FakeSegment(3.0, 5.2, " Second line "),
        ]
        return iter(segments), _FakeInfo(language="ja", duration=10.0)


def test_transcriber_english_default_and_original_mode(tmp_path: Path) -> None:
    video = tmp_path / "anime-ep01.mkv"
    video.write_bytes(b"dummy-mkv")
    created_models: list[_FakeWhisperModel] = []

    def factory(*args: Any, **kwargs: Any) -> _FakeWhisperModel:
        m = _FakeWhisperModel(*args, **kwargs)
        created_models.append(m)
        return m

    svc = TranscriptionService(model_factory=factory, cache_dir=tmp_path / "cache")

    # 1. Default English mode -> task='translate', language='English'
    res_en = svc.transcribe_file(video, TranscriptionOptions(language_mode="english"))
    assert res_en.document.language == "English"
    assert len(res_en.document.cues) == 2
    assert created_models[-1].last_call["task"] == "translate"

    # 2. Original Video Language mode -> task='transcribe', detected 'Japanese'
    res_orig = svc.transcribe_file(video, TranscriptionOptions(language_mode="original"))
    assert res_orig.document.language == "Japanese"
    assert res_orig.detected_language_code == "ja"
    assert created_models[-1].last_call["task"] == "transcribe"


def test_transcriber_segment_retranscribe_and_cancel(tmp_path: Path) -> None:
    video = tmp_path / "clip.mp4"
    video.write_bytes(b"dummy-mp4")
    svc = TranscriptionService(model_factory=_FakeWhisperModel, cache_dir=tmp_path / "cache")

    text = svc.retranscribe_segment(
        video,
        1_000,
        3_000,
        audio_extractor=lambda p, s, e: np.zeros(16_000, dtype=np.float32),
    )
    assert text == "First line Second line"

    with pytest.raises(TranscriptionCancelledError):
        svc.transcribe_file(video, cancel_check=lambda: True)


def test_transcriber_cuda_runtime_error_falls_back_to_cpu(tmp_path: Path) -> None:
    video = tmp_path / "movie.mp4"
    video.write_bytes(b"dummy")
    attempts: list[str] = []

    def flaky_factory(*args: Any, **kwargs: Any) -> _FakeWhisperModel:
        attempts.append(kwargs["device"])
        if kwargs["device"] == "cuda":
            raise RuntimeError("cublas64_12.dll missing")
        return _FakeWhisperModel(*args, **kwargs)

    svc = TranscriptionService(model_factory=flaky_factory, cache_dir=tmp_path / "cache")
    res = svc.transcribe_file(video, TranscriptionOptions(preferred_device="auto"))
    assert len(res.document.cues) == 2
    assert "cpu" in attempts


def test_transcriber_mid_inference_cublas_error_falls_back_to_cpu(tmp_path: Path, monkeypatch) -> None:
    from subtitle_generator.services.hardware import HardwareProfile

    video = tmp_path / "movie.mkv"
    video.write_bytes(b"dummy")
    devices_used: list[str] = []

    class _LazyCublasModel(_FakeWhisperModel):
        def __init__(self, *args: Any, **kwargs: Any) -> None:
            super().__init__(*args, **kwargs)
            self.device = kwargs["device"]
            devices_used.append(self.device)

        def transcribe(self, audio: Any, **kwargs: Any):
            if self.device == "cuda":
                raise RuntimeError("Library cublas64_12.dll is not found or cannot be loaded")
            return super().transcribe(audio, **kwargs)

    monkeypatch.setattr(
        "subtitle_generator.services.transcriber.detect_hardware",
        lambda preferred_device="auto", cpu_usage="medium": HardwareProfile(
            "cuda", "float16", 4, 1, "small"
        ),
    )

    svc = TranscriptionService(model_factory=_LazyCublasModel, cache_dir=tmp_path / "cache")
    res = svc.transcribe_file(video, TranscriptionOptions(preferred_device="auto"))
    assert devices_used == ["cuda", "cpu"]
    assert res.hardware.device == "cpu"
    assert len(res.document.cues) == 2


def test_offline_translator_preserves_timings_and_exports_single_and_multi(tmp_path: Path) -> None:
    video = tmp_path / "demo-movie.mkv"
    video.write_bytes(b"dummy")
    style = SubtitleStyle(font_family="Poppins", font_size=50, bold=True)
    override = SubtitleStyle(font_family="Impact", font_size=64)
    doc = SubtitleDocument(
        cues=[
            SubtitleCue(1, 1_000, 3_000, "Hello\nWorld", style_override=override),
            SubtitleCue(2, 4_000, 6_000, "Goodbye"),
        ],
        mode="editor",
        style=style,
        language="English",
        video_path=video,
    )

    translator = OfflineTranslationService(
        translate_fn=lambda text, src, dst: f"[{dst}] {text}"
    )

    translated = translator.translate_document(
        doc, "en", "es", target_language_name="Spanish"
    )
    assert translated.language == "Spanish"
    assert translated.mode == "editor"
    assert translated.style.font_family == "Poppins"
    assert translated.cues[0].start_ms == 1_000
    assert translated.cues[0].end_ms == 3_000
    assert translated.cues[0].text == "[es] Hello\n[es] World"
    assert translated.cues[0].style_override is not None
    assert translated.cues[0].style_override.font_family == "Impact"

    # Single file mode (default) -> 1 file
    single_out = translator.export_documents(
        doc,
        output_dir=tmp_path,
        video_path=video,
        source_code="en",
        target_languages=[],
        save_mode="single",
    )
    assert len(single_out) == 1
    assert single_out[0][1].name == "demo-movie-english-1.ass"
    assert single_out[0][1].exists()

    # Multiple file-languages mode -> auto-increments english to -2 and creates spanish-1 / tagalog-1
    multi_out = translator.export_documents(
        doc,
        output_dir=tmp_path,
        video_path=video,
        source_code="en",
        target_languages=[("es", "Spanish"), ("tl", "Tagalog")],
        save_mode="multiple",
    )
    assert [path.name for _, path in multi_out] == [
        "demo-movie-english-2.ass",
        "demo-movie-spanish-1.ass",
        "demo-movie-tagalog-1.ass",
    ]
    assert all(path.exists() for _, path in multi_out)

    # Cancel & bad pack validation
    with pytest.raises(TranslationCancelledError):
        translator.translate_document(doc, "en", "es", cancel_check=lambda: True)

    bad_pack = tmp_path / "wrong.zip"
    bad_pack.write_bytes(b"zip")
    with pytest.raises(ValueError):
        translator.install_package_from_file(bad_pack)


def test_qthread_workers_emit_signals(qtbot, tmp_path: Path) -> None:
    video = tmp_path / "clip.mp4"
    video.write_bytes(b"dummy")
    transcriber = TranscriptionService(
        model_factory=_FakeWhisperModel, cache_dir=tmp_path / "cache"
    )
    translator = OfflineTranslationService(
        translate_fn=lambda text, src, dst: f"({dst}) {text}"
    )

    worker = TranscriptionWorker(
        video_path=video,
        output_dir=tmp_path,
        options=TranscriptionOptions(language_mode="english", subtitle_mode="movie"),
        target_languages=[("es", "Spanish")],
        save_mode="multiple",
        transcriber=transcriber,
        translator=translator,
    )
    with qtbot.waitSignal(worker.finished_ok, timeout=5_000) as blocker:
        worker.start()
    worker.wait()

    exported = blocker.args[0]
    assert len(exported) == 2
    assert "clip-english-1.srt" in [p.name for _, p in exported]
    assert "clip-spanish-1.srt" in [p.name for _, p in exported]

    t_worker = TranslationWorker(
        document=exported[0][0],
        from_code="en",
        to_code="tl",
        target_language_name="Tagalog",
        translator=translator,
    )
    with qtbot.waitSignal(t_worker.finished_ok, timeout=5_000) as t_blocker:
        t_worker.start()
    t_worker.wait()
    assert t_blocker.args[0].language == "Tagalog"
    assert t_blocker.args[0].cues[0].text.startswith("(tl) ")


def test_normalize_dialogue_audio_boosts_quiet_speech_despite_loud_peak() -> None:
    from subtitle_generator.services.transcriber import normalize_dialogue_audio

    # Simulate a movie with quiet 400Hz speech (0.02 amp) + a single loud 0.95 explosion spike
    t = np.linspace(0, 1.0, 16_000, dtype=np.float32)
    speech = 0.02 * np.sin(2.0 * np.pi * 400.0 * t).astype(np.float32)
    speech[500] = 0.95

    before_rms = float(np.sqrt(np.mean(speech * speech)))
    boosted = normalize_dialogue_audio(speech, sample_rate=16_000, boost_dialogue=True)
    after_rms = float(np.sqrt(np.mean(boosted * boosted)))

    assert after_rms > before_rms * 3.0
    assert float(np.max(np.abs(boosted))) <= 1.0


@dataclass
class _FakeWord:
    start: float
    end: float
    word: str
    probability: float = 0.92


@dataclass
class _FakeWordSegment:
    start: float
    end: float
    text: str
    words: list[_FakeWord] | None = None
    no_speech_prob: float = 0.05
    avg_logprob: float = -0.25


def test_word_timestamp_cue_splitting_prevents_lingering_across_silent_gaps() -> None:
    # Simulates a movie scene where "Watch out!" at 60.0s..61.1s is followed by 40s of action silence
    # before "Get in the car!" at 102.0s..103.4s inside a merged segment.
    merged_seg = _FakeWordSegment(
        start=60.0,
        end=103.4,
        text=" Watch out! Get in the car!",
        words=[
            _FakeWord(60.00, 60.55, " Watch"),
            _FakeWord(60.58, 61.10, " out!"),
            _FakeWord(102.00, 102.35, " Get"),
            _FakeWord(102.38, 102.60, " in"),
            _FakeWord(102.62, 102.85, " the"),
            _FakeWord(102.88, 103.40, " car!"),
        ],
    )
    cues = build_cues_from_segment(merged_seg, starting_index=1)
    assert len(cues) == 2
    assert cues[0].text == "Watch out!"
    # First cue ends around ~61.3s — never persisting across the 40-second gap to 102s!
    assert cues[0].end_ms < 63_000
    assert cues[1].text == "Get in the car!"
    assert cues[1].start_ms >= 101_900

    # Watermark / low-confidence credit hallucinations are filtered out cleanly
    amara_seg = _FakeWordSegment(1.0, 4.0, "Subtitles by the Amara.org community")
    assert build_cues_from_segment(amara_seg) == []

    low_conf_thanks = _FakeWordSegment(
        10.0,
        14.0,
        "Thank you for watching.",
        words=[_FakeWord(10.0, 11.0, " Thank", probability=0.12)],
        no_speech_prob=0.85,
    )
    assert build_cues_from_segment(low_conf_thanks) == []


def test_smart_english_asr_vs_foreign_translation_routing(tmp_path: Path) -> None:
    video = tmp_path / "english-movie.mkv"
    video.write_bytes(b"dummy")
    calls: list[dict[str, Any]] = []
    init_threads: list[int] = []
    detected_lang = "en"

    class _DetectCapableModel(_FakeWhisperModel):
        def __init__(self, *args: Any, **kwargs: Any) -> None:
            super().__init__(*args, **kwargs)
            init_threads.append(int(kwargs.get("cpu_threads", 0)))

        def detect_language(self, **kwargs: Any):
            return detected_lang, 0.93, [(detected_lang, 0.93)]

        def transcribe(self, audio: Any, **kwargs: Any):
            calls.append(kwargs)
            return iter([_FakeSegment(1.0, 2.6, "Hold the door!")]), _FakeInfo(
                language=detected_lang, duration=10.0
            )

    svc = TranscriptionService(
        model_factory=_DetectCapableModel,
        cache_dir=tmp_path / "cache",
        audio_decoder=lambda p, cancel_check=None: np.ones(16_000 * 4, dtype=np.float32) * 0.2,
    )

    # 1. English movie in "english" mode -> native English ASR (task='transcribe', language='en')
    res_en = svc.transcribe_file(
        video,
        TranscriptionOptions(language_mode="english", cpu_usage="low", preferred_device="cpu"),
    )
    assert calls[-1]["task"] == "transcribe"
    assert calls[-1]["language"] == "en"
    assert calls[-1]["word_timestamps"] is True
    assert calls[-1]["condition_on_previous_text"] is False
    assert res_en.document.cues[0].text == "Hold the door!"

    # 2. Foreign (Japanese) movie in "english" mode -> speech translation (task='translate', language='ja')
    detected_lang = "ja"
    svc.transcribe_file(
        video,
        TranscriptionOptions(language_mode="english", cpu_usage="high", preferred_device="cpu"),
    )
    assert calls[-1]["task"] == "translate"
    assert calls[-1]["language"] == "ja"
    # Switching cpu_usage from 'low' to 'high' reloaded the model with a different thread count
    assert len(init_threads) == 2


def test_pts_alignment_51_surround_center_boost_and_worker_live_cues(qtbot, tmp_path: Path) -> None:
    # 5.1 surround: quiet speech in FC (0.30) + huge explosion rumble in LFE (1.00)
    surround = np.zeros((6, 160), dtype=np.float32)
    surround[2, :] = 0.30  # FC dialogue
    surround[3, :] = 1.00  # LFE sub-bass rumble (must be dropped)
    mono = downmix_dialogue_channels(surround, ["FL", "FR", "FC", "LFE", "BL", "BR"])
    assert mono.shape == (160,)
    assert np.allclose(mono, 0.21, atol=1e-4)

    # Positive PTS offset (+1.0s silent studio logo) pads 16,000 zero samples
    tone = np.ones(8_000, dtype=np.float32) * 0.5
    padded_chunks, written = align_audio_chunk_to_pts(
        tone, frame_start_sec=1.0, written_samples=0, sample_rate=16_000
    )
    assert written == 24_000
    merged = np.concatenate(padded_chunks)
    assert np.all(merged[:16_000] == 0.0)
    assert np.all(merged[16_000:] == 0.5)

    # Negative pre-roll encoder delay (-0.1s = 1,600 samples) trims leading pre-roll
    trimmed_chunks, written_trim = align_audio_chunk_to_pts(
        tone, frame_start_sec=-0.1, written_samples=0, sample_rate=16_000
    )
    assert written_trim == 6_400
    assert np.concatenate(trimmed_chunks).shape[0] == 6_400

    # TranscriptionWorker emits live cue_received signals in real time
    video = tmp_path / "live.mp4"
    video.write_bytes(b"dummy")
    streamed_cues: list[SubtitleCue] = []
    worker = TranscriptionWorker(
        video_path=video,
        output_dir=tmp_path,
        options=TranscriptionOptions(language_mode="english"),
        transcriber=TranscriptionService(model_factory=_FakeWhisperModel, cache_dir=tmp_path / "c"),
        translator=OfflineTranslationService(),
    )
    worker.cue_received.connect(streamed_cues.append)
    with qtbot.waitSignal(worker.finished_ok, timeout=5_000):
        worker.start()
    worker.wait()
    assert len(streamed_cues) == 2
    assert streamed_cues[0].text == "First line"


def test_chunked_long_movie_covers_2h40m_windows_and_deduplicates_overlap(
    tmp_path: Path, monkeypatch
) -> None:
    """Verify multi-chunk transcription spans 17 chunks (= 2h 40m at 10-min windows) without cutoff or overlap dupes."""
    import subtitle_generator.services.transcriber as tr

    # Use 2s chunks with 0.5s overlap over 25s -> 17 chunks (same chunk count as a 2h 40m movie at 10m chunks)
    monkeypatch.setattr(tr, "CHUNK_DURATION_SEC", 2.0)
    monkeypatch.setattr(tr, "CHUNK_OVERLAP_SEC", 0.5)

    video = tmp_path / "epic_2h40m.mkv"
    video.write_bytes(b"dummy")
    audio_25s = (0.05 * np.sin(2.0 * np.pi * 400.0 * np.linspace(0, 25.0, 25 * 16_000, dtype=np.float32))).astype(
        np.float32
    )

    chunk_calls = [0]

    class _ChunkedModel:
        def __init__(self, *args: Any, **kwargs: Any) -> None:
            pass

        def detect_language(self, **kwargs: Any):
            return ("en", 0.99, None)

        def transcribe(self, audio: Any, **kwargs: Any):
            idx = chunk_calls[0]
            chunk_calls[0] += 1
            # Emit one overlap-boundary cue (0.05..0.20s, should be dropped on chunk > 0) and one main cue (0.9..1.4s)
            segs = [
                _FakeSegment(0.05, 0.20, f"Overlap echo {idx}"),
                _FakeSegment(0.90, 1.40, f"Act line {idx}"),
            ]
            return iter(segs), _FakeInfo(language="en", duration=len(audio) / 16_000.0)

    svc = TranscriptionService(
        model_factory=_ChunkedModel,
        cache_dir=tmp_path / "cache",
        audio_decoder=lambda path, cancel_check=None: audio_25s,
    )
    res = svc.transcribe_file(
        video,
        TranscriptionOptions(language_mode="english", word_timestamps=False),
    )

    assert chunk_calls[0] >= 16
    texts = [c.text for c in res.document.cues]
    # First chunk keeps its start cue; subsequent chunks drop overlap echoes (< 0.25s) and keep every main cue
    assert "Act line 0" in texts
    assert f"Act line {chunk_calls[0] - 1}" in texts
    assert "Overlap echo 5" not in texts
    # Strictly monotonic timestamps through the very end of the movie
    assert res.document.cues[-1].start_ms > 23_000
    for i in range(len(res.document.cues) - 1):
        assert res.document.cues[i].end_ms <= res.document.cues[i + 1].start_ms


def test_chunked_transcription_retries_without_vad_when_audible_chunk_returns_empty(
    tmp_path: Path, monkeypatch
) -> None:
    import subtitle_generator.services.transcriber as tr

    monkeypatch.setattr(tr, "CHUNK_DURATION_SEC", 2.0)
    monkeypatch.setattr(tr, "CHUNK_OVERLAP_SEC", 0.5)

    video = tmp_path / "noisy_hdts.mkv"
    video.write_bytes(b"dummy")
    audio_4s = (0.10 * np.sin(2.0 * np.pi * 440.0 * np.linspace(0, 4.0, 4 * 16_000, dtype=np.float32))).astype(
        np.float32
    )
    vad_flags_seen: list[bool] = []

    class _CollapsedVadModel:
        def __init__(self, *args: Any, **kwargs: Any) -> None:
            pass

        def detect_language(self, **kwargs: Any):
            return ("en", 0.99, None)

        def transcribe(self, audio: Any, **kwargs: Any):
            use_vad = bool(kwargs.get("vad_filter", True))
            vad_flags_seen.append(use_vad)
            if use_vad:
                # Simulate Silero VAD dropping all speech on a noisy HDTS chunk
                return iter([]), _FakeInfo(language="en", duration=len(audio) / 16_000.0)
            return iter([_FakeSegment(0.6, 1.4, "Recovered quiet line")]), _FakeInfo(
                language="en", duration=len(audio) / 16_000.0
            )

    svc = TranscriptionService(
        model_factory=_CollapsedVadModel,
        cache_dir=tmp_path / "cache",
        audio_decoder=lambda path, cancel_check=None: audio_4s,
    )
    res = svc.transcribe_file(
        video,
        TranscriptionOptions(language_mode="english", vad_filter=True, word_timestamps=False),
    )

    assert True in vad_flags_seen and False in vad_flags_seen
    assert any("Recovered quiet line" in c.text for c in res.document.cues)


def test_local_agc_lifts_quiet_scene_after_loud_explosion_without_amplifying_silence() -> None:
    from subtitle_generator.services.transcriber import normalize_dialogue_audio

    sr = 16_000
    t_seg = np.linspace(0, 3.0, 3 * sr, dtype=np.float32)
    loud_explosion = (0.85 * np.sin(2.0 * np.pi * 300.0 * t_seg)).astype(np.float32)
    pure_silence = np.full(3 * sr, 0.0001, dtype=np.float32)
    quiet_dialogue = (0.015 * np.sin(2.0 * np.pi * 450.0 * t_seg)).astype(np.float32)

    combined = np.concatenate([loud_explosion, pure_silence, quiet_dialogue])
    out = normalize_dialogue_audio(combined, sample_rate=sr, boost_dialogue=True)

    # Middle of quiet dialogue window (7s..8.5s) is lifted significantly despite the earlier loud explosion
    quiet_before_rms = float(np.sqrt(np.mean(quiet_dialogue[sr : 2 * sr] ** 2)))
    quiet_after_rms = float(np.sqrt(np.mean(out[7 * sr : 8 * sr] ** 2)))
    silence_after_rms = float(np.sqrt(np.mean(out[4 * sr : 5 * sr] ** 2)))

    assert quiet_after_rms > quiet_before_rms * 4.0
    assert silence_after_rms < 0.01
    assert float(np.max(np.abs(out))) <= 1.0
