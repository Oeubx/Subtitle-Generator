"""Background QThread workers so offline transcription, translation, and pack installs never freeze the UI."""

from __future__ import annotations

from pathlib import Path
from typing import Any

from PySide6.QtCore import QThread, Signal

from subtitle_generator.core.progress import ProgressUpdate
from subtitle_generator.core.srt_model import SubtitleDocument
from subtitle_generator.services.model_manager import (
    ModelDownloadCancelledError,
    ModelManager,
)
from subtitle_generator.services.transcriber import (
    TranscriptionCancelledError,
    TranscriptionOptions,
    TranscriptionService,
)
from subtitle_generator.services.translator import (
    OfflineTranslationService,
    TranslationCancelledError,
)


class TranscriptionWorker(QThread):
    """Runs offline faster-whisper transcription (+ optional multi-language export) off the main thread."""

    progress = Signal(float, str)
    progress_update = Signal(object)  # ProgressUpdate
    cue_received = Signal(object)  # SubtitleCue
    finished_ok = Signal(object)  # list[tuple[SubtitleDocument, Path]]
    failed = Signal(str)
    cancelled = Signal()

    def __init__(
        self,
        *,
        video_path: Path,
        output_dir: Path,
        options: TranscriptionOptions,
        target_languages: list[tuple[str, str]] | None = None,
        save_mode: str = "single",
        also_export_srt: bool = False,
        transcriber: TranscriptionService | None = None,
        translator: OfflineTranslationService | None = None,
        parent: Any = None,
    ) -> None:
        super().__init__(parent)
        self.video_path = video_path
        self.output_dir = output_dir
        self.options = options
        self.target_languages = target_languages or []
        self.save_mode = save_mode
        self.also_export_srt = also_export_srt
        self.transcriber = transcriber or TranscriptionService()
        self.translator = translator or OfflineTranslationService()
        self._cancel_requested = False

    def request_cancel(self) -> None:
        self._cancel_requested = True

    def run(self) -> None:
        try:
            has_targets = bool(self.target_languages)
            transcribe_weight = 0.85 if has_targets else 0.98

            def on_transcribe_update(upd: ProgressUpdate) -> None:
                if upd.fraction is None:
                    self.progress_update.emit(upd)
                    self.progress.emit(0.02, upd.message)
                else:
                    scaled = min(0.99, upd.fraction * transcribe_weight)
                    self.progress_update.emit(
                        ProgressUpdate(
                            stage=upd.stage,
                            fraction=scaled,
                            message=upd.message,
                            processed=upd.processed,
                            total=upd.total,
                            cues_count=upd.cues_count,
                        )
                    )
                    self.progress.emit(scaled, upd.message)

            res = self.transcriber.transcribe_file(
                self.video_path,
                self.options,
                update_cb=on_transcribe_update,
                cue_cb=self.cue_received.emit,
                cancel_check=lambda: self._cancel_requested,
            )

            source_code = (
                "en" if self.options.language_mode == "english" else res.detected_language_code
            )

            def on_translate_progress(frac: float, msg: str) -> None:
                scaled = min(0.99, transcribe_weight + frac * (1.0 - transcribe_weight))
                self.progress_update.emit(
                    ProgressUpdate(
                        stage="translating",
                        fraction=scaled,
                        message=msg,
                        processed=frac * len(res.document.cues),
                        total=float(len(res.document.cues)),
                        cues_count=len(res.document.cues),
                    )
                )
                self.progress.emit(scaled, msg)

            exported = self.translator.export_documents(
                res.document,
                output_dir=self.output_dir,
                video_path=self.video_path,
                source_code=source_code,
                target_languages=self.target_languages,
                save_mode=self.save_mode,
                also_export_srt=self.also_export_srt,
                progress_cb=on_translate_progress,
                cancel_check=lambda: self._cancel_requested,
            )

            done_msg = f"Saved {len(exported)} subtitle file(s)."
            self.progress_update.emit(
                ProgressUpdate(
                    stage="done",
                    fraction=1.0,
                    message=done_msg,
                    cues_count=len(res.document.cues),
                )
            )
            self.progress.emit(1.0, done_msg)
            self.finished_ok.emit(exported)
        except (TranscriptionCancelledError, TranslationCancelledError):
            self.cancelled.emit()
        except Exception as exc:
            self.failed.emit(str(exc))


class SegmentRetranscribeWorker(QThread):
    """Fast background worker for re-transcribing a single clicked cue in the Edit Inspector."""

    finished_ok = Signal(str)
    failed = Signal(str)

    def __init__(
        self,
        *,
        video_path: Path,
        start_ms: int,
        end_ms: int,
        options: TranscriptionOptions | None = None,
        transcriber: TranscriptionService | None = None,
        parent: Any = None,
    ) -> None:
        super().__init__(parent)
        self.video_path = video_path
        self.start_ms = start_ms
        self.end_ms = end_ms
        self.options = options or TranscriptionOptions()
        self.transcriber = transcriber or TranscriptionService()

    def run(self) -> None:
        try:
            text = self.transcriber.retranscribe_segment(
                self.video_path,
                self.start_ms,
                self.end_ms,
                self.options,
            )
            self.finished_ok.emit(text)
        except Exception as exc:
            self.failed.emit(str(exc))


class TranslationWorker(QThread):
    """Translates an existing SubtitleDocument strictly offline via Argos Translate."""

    progress = Signal(float, str)
    finished_ok = Signal(object)  # SubtitleDocument
    failed = Signal(str)
    cancelled = Signal()

    def __init__(
        self,
        *,
        document: SubtitleDocument,
        from_code: str,
        to_code: str,
        target_language_name: str,
        translator: OfflineTranslationService | None = None,
        parent: Any = None,
    ) -> None:
        super().__init__(parent)
        self.document = document
        self.from_code = from_code
        self.to_code = to_code
        self.target_language_name = target_language_name
        self.translator = translator or OfflineTranslationService()
        self._cancel_requested = False

    def request_cancel(self) -> None:
        self._cancel_requested = True

    def run(self) -> None:
        try:
            translated = self.translator.translate_document(
                self.document,
                self.from_code,
                self.to_code,
                target_language_name=self.target_language_name,
                progress_cb=lambda frac, msg: self.progress.emit(frac, msg),
                cancel_check=lambda: self._cancel_requested,
            )
            self.finished_ok.emit(translated)
        except TranslationCancelledError:
            self.cancelled.emit()
        except Exception as exc:
            self.failed.emit(str(exc))


class PackInstallWorker(QThread):
    """Installs an offline .argosmodel pack from local disk or one-time online download."""

    finished_ok = Signal(str)
    failed = Signal(str)

    def __init__(
        self,
        *,
        local_file: Path | None = None,
        from_code: str | None = None,
        to_code: str | None = None,
        translator: OfflineTranslationService | None = None,
        parent: Any = None,
    ) -> None:
        super().__init__(parent)
        self.local_file = local_file
        self.from_code = from_code
        self.to_code = to_code
        self.translator = translator or OfflineTranslationService()

    def run(self) -> None:
        try:
            if self.local_file is not None:
                self.translator.install_package_from_file(self.local_file)
                self.finished_ok.emit(f"Installed offline pack: {self.local_file.name}")
            elif self.from_code and self.to_code:
                self.translator.download_and_install_package(self.from_code, self.to_code)
                self.finished_ok.emit(
                    f"Installed offline pack: {self.from_code} -> {self.to_code}"
                )
            else:
                self.failed.emit("No language pack specified.")
        except Exception as exc:
            self.failed.emit(str(exc))


class ModelDownloadWorker(QThread):
    """Downloads an offline Whisper speech model with structured ETA progress and cancellation."""

    progress = Signal(float, str)
    progress_update = Signal(object)  # ModelDownloadUpdate
    finished_ok = Signal(str)
    failed = Signal(str)
    cancelled = Signal()

    def __init__(
        self,
        *,
        model_name: str,
        model_manager: ModelManager | None = None,
        manager: ModelManager | None = None,
        parent: Any = None,
    ) -> None:
        super().__init__(parent)
        self.model_name = model_name
        self.model_manager = model_manager or manager or ModelManager()
        self._cancel_requested = False

    def request_cancel(self) -> None:
        self._cancel_requested = True

    def run(self) -> None:
        try:
            self.model_manager.download_model(
                self.model_name,
                progress_cb=lambda frac, msg: self.progress.emit(frac, msg),
                update_cb=self.progress_update.emit,
                cancel_check=lambda: self._cancel_requested,
            )
            self.finished_ok.emit(self.model_name)
        except ModelDownloadCancelledError:
            self.cancelled.emit()
        except Exception as exc:
            self.failed.emit(str(exc))
