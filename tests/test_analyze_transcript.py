"""Unit tests for the reference-free transcript analyzer tool (Slice E)."""

from __future__ import annotations

from pathlib import Path
import sys

import numpy as np

_ROOT = Path(__file__).resolve().parents[1]
if str(_ROOT) not in sys.path:
    sys.path.insert(0, str(_ROOT))

from subtitle_generator.core.srt_model import SubtitleCue, SubtitleDocument
from tools.analyze_transcript import compare_subtitles, compute_transcript_stats


def test_compute_transcript_stats_and_compare_subtitles() -> None:
    sr = 16_000
    t = np.linspace(0, 1.0, sr, dtype=np.float32)
    voice = (0.08 * np.sin(2.0 * np.pi * 600.0 * t)).astype(np.float32)
    silence = np.zeros(sr, dtype=np.float32)
    # 10s audio: voice at 0..2s and 5..9s (uncovered 4s voice gap!)
    audio = np.concatenate([voice, voice, silence, silence, silence, voice, voice, voice, voice, silence])

    doc_a = SubtitleDocument(cues=[SubtitleCue(1, 0, 2_000, "Hello there.")])
    doc_b = SubtitleDocument(
        cues=[
            SubtitleCue(1, 0, 2_000, "Hello there!"),
            SubtitleCue(2, 5_000, 9_000, "Recovered line."),
        ]
    )

    stats = compute_transcript_stats(doc_a, audio=audio, sample_rate=sr)
    assert stats.cue_count == 1
    assert stats.voice_coverage_pct is not None and stats.voice_coverage_pct < 50.0
    assert len(stats.uncovered_voice_gaps) == 1
    assert stats.uncovered_voice_gaps[0] == (5_000, 9_000)

    cmp_res = compare_subtitles(doc_a, doc_b)
    assert cmp_res.count_a == 1 and cmp_res.count_b == 2
    assert len(cmp_res.only_in_b) == 1
    assert cmp_res.only_in_b[0].text == "Recovered line."
    assert len(cmp_res.text_diffs) == 1
