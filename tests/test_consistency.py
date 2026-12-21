"""Unit tests for the full-file subtitle consistency validator and idempotent auto-fixer."""

from __future__ import annotations

from subtitle_generator.core.consistency import (
    ConsistencyConfig,
    auto_fix_document,
    check_consistency,
    wrap_subtitle_text,
)
from subtitle_generator.core.srt_model import SubtitleCue, SubtitleDocument, SubtitleStyle


def test_check_detects_all_major_issues() -> None:
    doc = SubtitleDocument(
        cues=[
            SubtitleCue(5, 5_000, 6_000, "Out of order later cue"),
            SubtitleCue(2, 1_000, 3_500, "Overlaps with next cue"),
            SubtitleCue(3, 3_000, 3_200, "Too short and overlaps"),
            SubtitleCue(4, 3_210, 3_210, "Zero duration invalid"),
            SubtitleCue(6, 7_000, 8_000, "   "),  # empty
            SubtitleCue(
                7,
                9_000,
                19_000,
                "This is a very long subtitle line that definitely exceeds forty-two characters in length.",
            ),
        ],
        mode="movie",
    )

    report = check_consistency(doc)
    rule_ids = {issue.rule_id for issue in report.issues}
    assert "SEQUENCE_INDEX" in rule_ids
    assert "OUT_OF_ORDER" in rule_ids
    assert "OVERLAP" in rule_ids
    assert "EMPTY_CUE" in rule_ids
    assert "INVALID_TIMING" in rule_ids
    assert "DURATION_BOUNDS" in rule_ids
    assert "LINE_WRAP" in rule_ids
    assert report.error_count > 0


def test_auto_fix_resolves_fixable_issues_and_preserves_ass_style() -> None:
    custom_style = SubtitleStyle(font_family="Poppins", font_size=54, bold=True)
    override = SubtitleStyle(font_family="Impact", font_size=68, primary_color="#FFE600")
    doc = SubtitleDocument(
        cues=[
            SubtitleCue(9, 4_000, 5_500, "Second chronologically", style_override=override),
            SubtitleCue(2, 1_000, 4_500, "First chronologically but overlaps"),
            SubtitleCue(3, 6_000, 6_000, "Invalid zero duration"),
            SubtitleCue(4, 8_000, 9_000, "   "),
            SubtitleCue(
                5,
                10_000,
                19_500,
                "This sentence is intentionally long enough to require clean balanced line wrapping.",
            ),
        ],
        mode="editor",
        style=custom_style,
    )

    fixed = auto_fix_document(doc)
    # Empty cue removed, remaining 4 cues renumbered 1..4
    assert len(fixed.cues) == 4
    assert [c.index for c in fixed.cues] == [1, 2, 3, 4]
    # Sorted chronologically and non-overlapping with >= 40ms gap
    for i in range(len(fixed.cues) - 1):
        assert fixed.cues[i].end_ms + 40 <= fixed.cues[i + 1].start_ms
    # ASS style & per-cue override preserved
    assert fixed.mode == "editor"
    assert fixed.style.font_family == "Poppins"
    assert fixed.cues[1].style_override is not None
    assert fixed.cues[1].style_override.font_family == "Impact"

    post_report = check_consistency(fixed)
    assert post_report.error_count == 0
    assert post_report.fixable_count == 0

    # Idempotence: running auto-fix a second time produces identical timings & texts
    fixed_twice = auto_fix_document(fixed)
    assert [(c.index, c.start_ms, c.end_ms, c.text) for c in fixed_twice.cues] == [
        (c.index, c.start_ms, c.end_ms, c.text) for c in fixed.cues
    ]


def test_wrap_subtitle_text_balances_two_lines() -> None:
    wrapped = wrap_subtitle_text(
        "Welcome to Subtitle Generator for VLC and video editors.",
        max_line_chars=42,
        max_lines=2,
    )
    lines = wrapped.split("\n")
    assert len(lines) == 2
    assert all(len(line) <= 42 for line in lines)


def test_min_gap_rule_and_fix() -> None:
    cfg = ConsistencyConfig(min_gap_ms=40)
    doc = SubtitleDocument(
        cues=[
            SubtitleCue(1, 1_000, 2_990, "Hello there."),
            SubtitleCue(2, 3_000, 5_000, "General Kenobi."),
        ]
    )
    before = check_consistency(doc, cfg)
    assert any(i.rule_id == "MIN_GAP" for i in before.issues)

    fixed = auto_fix_document(doc, cfg)
    assert fixed.cues[1].start_ms - fixed.cues[0].end_ms >= 40
    after = check_consistency(fixed, cfg)
    assert after.is_clean


def test_short_lingering_cue_clamped_and_idempotent() -> None:
    doc = SubtitleDocument(
        cues=[
            # 4-char interjection persisting for 6.5s across a silent movie gap
            SubtitleCue(1, 10_000, 16_500, "Run!"),
            SubtitleCue(2, 25_000, 27_000, "Get to the chopper!"),
        ]
    )
    report = check_consistency(doc)
    assert any(i.rule_id == "DURATION_BOUNDS" and i.cue_position == 0 for i in report.issues)

    fixed = auto_fix_document(doc)
    assert fixed.cues[0].duration_ms == 2_200
    assert fixed.cues[0].end_ms == 12_200
    assert check_consistency(fixed).is_clean
    assert auto_fix_document(fixed).cues[0].end_ms == fixed.cues[0].end_ms
