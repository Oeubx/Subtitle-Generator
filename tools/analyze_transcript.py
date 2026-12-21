"""Reference-free subtitle quality & coverage analyzer (works without an official SRT).

Usage:
    python ./tools/analyze_transcript.py --srt path/to/out.srt [--video path/to/movie.mkv]
    python ./tools/analyze_transcript.py --compare run_a.srt run_b.srt
"""

from __future__ import annotations

import argparse
from dataclasses import dataclass
from pathlib import Path
import sys
from typing import Sequence

import numpy as np

# Allow running directly as `python ./tools/analyze_transcript.py`
_SRC = Path(__file__).resolve().parents[1] / "src"
if str(_SRC) not in sys.path:
    sys.path.insert(0, str(_SRC))

from subtitle_generator.core.consistency import check_consistency
from subtitle_generator.core.srt_model import SubtitleCue, SubtitleDocument, load_subtitle, ms_to_srt_timestamp
from subtitle_generator.services.transcriber import _voice_band_rms_per_sec, decode_audio_file


@dataclass(frozen=True)
class TranscriptStats:
    cue_count: int
    total_duration_sec: float
    avg_cps: float
    over_two_lines: int
    overlap_count: int
    voice_coverage_pct: float | None
    uncovered_voice_gaps: list[tuple[int, int]]


def compute_transcript_stats(
    doc: SubtitleDocument,
    *,
    audio: np.ndarray | None = None,
    sample_rate: int = 16_000,
) -> TranscriptStats:
    """Compute cue health metrics and optional 300-3400 Hz voice-band coverage."""
    cues = doc.cues
    report = check_consistency(doc)
    overlaps = sum(1 for i in report.issues if i.rule_id == "OVERLAP")
    over_two = sum(1 for c in cues if len(c.plain_text.splitlines()) > 2)
    avg_cps = (sum(c.cps for c in cues) / len(cues)) if cues else 0.0
    total_dur = (cues[-1].end_ms / 1000.0) if cues else 0.0

    voice_pct: float | None = None
    uncovered_gaps: list[tuple[int, int]] = []

    if audio is not None and audio.size >= sample_rate:
        band_rms = _voice_band_rms_per_sec(audio, sample_rate=sample_rate)
        if band_rms.size > 0:
            covered = np.zeros(band_rms.size, dtype=bool)
            for c in cues:
                s = max(0, min(band_rms.size, c.start_ms // 1000))
                e = max(s, min(band_rms.size, (c.end_ms + 999) // 1000))
                covered[s:e] = True

            med_speech = float(np.median(band_rms[covered])) if np.any(covered) else 0.02
            thresh = max(0.012, med_speech * 0.35)
            speech_secs = band_rms >= thresh
            speech_total = int(np.sum(speech_secs))
            if speech_total > 0:
                voice_pct = 100.0 * float(np.sum(speech_secs & covered)) / float(speech_total)

            # Find uncovered voice stretches >= 3s
            run_start: int | None = None
            for sec_idx in range(band_rms.size):
                is_uncovered_voice = bool(speech_secs[sec_idx] and not covered[sec_idx])
                if is_uncovered_voice and run_start is None:
                    run_start = sec_idx
                elif not is_uncovered_voice and run_start is not None:
                    if sec_idx - run_start >= 3:
                        uncovered_gaps.append((run_start * 1000, sec_idx * 1000))
                    run_start = None
            if run_start is not None and band_rms.size - run_start >= 3:
                uncovered_gaps.append((run_start * 1000, band_rms.size * 1000))

    return TranscriptStats(
        cue_count=len(cues),
        total_duration_sec=total_dur,
        avg_cps=avg_cps,
        over_two_lines=over_two,
        overlap_count=overlaps,
        voice_coverage_pct=voice_pct,
        uncovered_voice_gaps=uncovered_gaps,
    )


@dataclass(frozen=True)
class ComparisonResult:
    count_a: int
    count_b: int
    only_in_a: list[SubtitleCue]
    only_in_b: list[SubtitleCue]
    text_diffs: list[tuple[SubtitleCue, SubtitleCue]]


def _overlap_ms(a: SubtitleCue, b: SubtitleCue) -> int:
    return max(0, min(a.end_ms, b.end_ms) - max(a.start_ms, b.start_ms))


def compare_subtitles(doc_a: SubtitleDocument, doc_b: SubtitleDocument) -> ComparisonResult:
    """Compare two subtitle runs (e.g. old vs new) by time-overlapping cues."""
    only_a: list[SubtitleCue] = []
    matched_b: set[int] = set()
    diffs: list[tuple[SubtitleCue, SubtitleCue]] = []

    for ca in doc_a.cues:
        best_idx = -1
        best_ov = 0
        for idx_b, cb in enumerate(doc_b.cues):
            ov = _overlap_ms(ca, cb)
            if ov > best_ov:
                best_ov = ov
                best_idx = idx_b
        if best_idx == -1:
            only_a.append(ca)
        else:
            matched_b.add(best_idx)
            cb = doc_b.cues[best_idx]
            if ca.plain_text.strip().lower() != cb.plain_text.strip().lower():
                diffs.append((ca, cb))

    only_b = [cb for idx, cb in enumerate(doc_b.cues) if idx not in matched_b]
    return ComparisonResult(
        count_a=len(doc_a.cues),
        count_b=len(doc_b.cues),
        only_in_a=only_a,
        only_in_b=only_b,
        text_diffs=diffs,
    )


def main(argv: Sequence[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Reference-free subtitle quality & comparison tool.")
    parser.add_argument("--srt", type=Path, help="Path to a generated .srt or .ass file")
    parser.add_argument("--video", type=Path, help="Optional paired .mkv/.mp4 for voice-band coverage")
    parser.add_argument("--compare", nargs=2, type=Path, metavar=("OLD_SRT", "NEW_SRT"), help="Compare two subtitle files")
    args = parser.parse_args(argv)

    if args.compare:
        doc_a = load_subtitle(args.compare[0])
        doc_b = load_subtitle(args.compare[1])
        res = compare_subtitles(doc_a, doc_b)
        print(f"Cues A: {res.count_a}  |  Cues B: {res.count_b}")
        print(f"Only in A: {len(res.only_in_a)}  |  Only in B (recovered): {len(res.only_in_b)}")
        print(f"Text differences on overlapping cues: {len(res.text_diffs)}")
        for cb in res.only_in_b[:15]:
            print(f"  + [{ms_to_srt_timestamp(cb.start_ms)}] {cb.plain_text.replace(chr(10), ' / ')}")
        return 0

    if not args.srt:
        parser.print_help()
        return 1

    doc = load_subtitle(args.srt)
    audio = decode_audio_file(args.video, boost_dialogue=False) if args.video else None
    stats = compute_transcript_stats(doc, audio=audio)
    print(f"Cues: {stats.cue_count}  |  Avg CPS: {stats.avg_cps:.1f}  |  Overlaps: {stats.overlap_count}  |  >2 lines: {stats.over_two_lines}")
    if stats.voice_coverage_pct is not None:
        print(f"Voice-band coverage (proxy): {stats.voice_coverage_pct:.1f}%")
        print(f"Uncovered voice stretches >= 3s: {len(stats.uncovered_voice_gaps)}")
        for s_ms, e_ms in stats.uncovered_voice_gaps[:15]:
            print(f"  - {ms_to_srt_timestamp(s_ms)} --> {ms_to_srt_timestamp(e_ms)}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
