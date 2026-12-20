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
        lambda preferred_device="auto": HardwareProfile("cuda", "float16", 4, 1, "small"),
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
    assert single_out[0][1].name == "demo-movie-english.ass"
    assert single_out[0][1].exists()

    # Multiple file-languages mode -> base + each target language
    multi_out = translator.export_documents(
        doc,
        output_dir=tmp_path,
        video_path=video,
        source_code="en",
        target_languages=[("es", "Spanish"), ("tl", "Tagalog")],
        save_mode="multiple",
    )
    assert [path.name for _, path in multi_out] == [
        "demo-movie-english.ass",
        "demo-movie-spanish.ass",
        "demo-movie-tagalog.ass",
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
    assert exported[0][1].name == "clip-english.srt"
    assert exported[1][1].name == "clip-spanish.srt"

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
