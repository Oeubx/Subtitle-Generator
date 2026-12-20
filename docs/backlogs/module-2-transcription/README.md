# Module 2: Offline AI Audio Transcription & Retranscription

> **Module Code:** `SUBGEN-M2`  
> **Scope:** 100% offline speech-to-text from `.mkv` and `.mp4` files using `faster-whisper` and bundled `PyAV` (`av`), including English-default mode, original video language mode, plain-English quality presets, and fast cue-level retranscription.

---

## Module Overview

Module 2 converts local video audio into timestamped `SubtitleDocument` objects without requiring internet access or a separate FFmpeg binary:
1. **MKV/MP4 Offline Transcription (`SUBGEN-M2-F1`)**:
   - Uses `faster-whisper` (`WhisperModel`) with VAD filtering (`vad_filter=True`) and local model cache.
   - **Default Mode (English)**: Direct English transcription or offline speech-to-English (`task="translate"`).
   - **Original Video Language Mode**: Transcribes in the video's spoken language (auto-detected or explicitly selected, e.g., Japanese).
2. **Quality Presets & Progress (`SUBGEN-M2-F2`)**:
   - Maps beginner-friendly presets (`Fast` -> `tiny`/`base`, `Balanced` -> `small`, `Best Accuracy` -> `medium`/`large-v3-turbo` based on `HardwareProfile`) with incremental progress streaming and cancellation.
3. **Segment Retranscription (`SUBGEN-M2-F3`)**:
   - `retranscribe_segment(video_path, start_ms, end_ms, ...)` extracts only the clicked cue's audio window via `PyAV` so the Edit View's `Retranscript` button is fast and targeted.

---

## Features & Backlog Items

| Commit Code | Feature | Primary Files |
| :--- | :--- | :--- |
| `SUBGEN-M2-F0` | Transcription Maintenance | `./src/subtitle_generator/services/transcriber.py` |
| `SUBGEN-M2-F1` | MKV/MP4 Offline Transcription | `./src/subtitle_generator/services/transcriber.py` |
| `SUBGEN-M2-F2` | Quality Presets & Progress Streaming | `./src/subtitle_generator/services/transcriber.py`, `./src/subtitle_generator/ui/workers.py` |
| `SUBGEN-M2-F3` | Targeted Segment Retranscription | `./src/subtitle_generator/services/transcriber.py` |
