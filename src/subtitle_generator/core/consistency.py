"""Full-file subtitle consistency validator and idempotent auto-fixer."""

from __future__ import annotations

import textwrap
from dataclasses import dataclass, field

from subtitle_generator.core.srt_model import SubtitleCue, SubtitleDocument


@dataclass
class ConsistencyConfig:
    """Configurable thresholds for subtitle validation and auto-fix."""

    min_gap_ms: int = 40
    min_duration_ms: int = 500
    max_duration_ms: int = 7_000
    default_duration_ms: int = 2_000
    max_line_chars: int = 42
    max_lines: int = 2
    max_cps: float = 20.0


@dataclass(frozen=True)
class ConsistencyIssue:
    """Single detected issue in a SubtitleDocument."""

    rule_id: str
    severity: str  # "error" | "warning"
    cue_position: int  # 0-based index into doc.cues
    cue_number: int  # displayed cue index
    message: str
    auto_fixable: bool = True


@dataclass
class ConsistencyReport:
    """Aggregated validation results."""

    issues: list[ConsistencyIssue] = field(default_factory=list)

    @property
    def error_count(self) -> int:
        return sum(1 for item in self.issues if item.severity == "error")

    @property
    def warning_count(self) -> int:
        return sum(1 for item in self.issues if item.severity == "warning")

    @property
    def fixable_count(self) -> int:
        return sum(1 for item in self.issues if item.auto_fixable)

    @property
    def is_clean(self) -> bool:
        return len(self.issues) == 0


def max_linger_duration_ms(text: str, config: ConsistencyConfig | None = None) -> int:
    """Compute maximum natural display duration for a cue based on its visible character count.

    Prevents short 1-2 word movie subtitles (e.g. 'Run!') from lingering on screen for 6-7 seconds
    across silent gaps while still allowing up to config.max_duration_ms for full two-line sentences.
    """
    cfg = config or ConsistencyConfig()
    char_count = len(text.replace("\r\n", "\n").replace("\n", "").strip())
    floor_ms = max(2_200, cfg.default_duration_ms)
    dynamic_ms = 1_400 + char_count * 100
    return min(cfg.max_duration_ms, max(floor_ms, dynamic_ms))


def wrap_subtitle_text(text: str, max_line_chars: int = 42, max_lines: int = 2) -> str:
    """Cleanly balance and word-wrap subtitle text into readable lines."""
    collapsed = " ".join(part.strip() for part in text.replace("\r\n", "\n").split("\n") if part.strip())
    if not collapsed:
        return ""
    if len(collapsed) <= max_line_chars:
        return collapsed

    # Try balanced split into 2 lines when it fits within max_line_chars
    if max_lines == 2 and len(collapsed) <= max_line_chars * 2:
        words = collapsed.split()
        best_split: tuple[int, str, str] | None = None
        for i in range(1, len(words)):
            left = " ".join(words[:i])
            right = " ".join(words[i:])
            if len(left) <= max_line_chars and len(right) <= max_line_chars:
                diff = abs(len(left) - len(right))
                if best_split is None or diff < best_split[0]:
                    best_split = (diff, left, right)
        if best_split is not None:
            return f"{best_split[1]}\n{best_split[2]}"

    wrapped = textwrap.wrap(
        collapsed,
        width=max_line_chars,
        break_long_words=False,
        break_on_hyphens=False,
    )
    if not wrapped:
        return collapsed
    return "\n".join(wrapped)


def check_consistency(
    doc: SubtitleDocument,
    config: ConsistencyConfig | None = None,
) -> ConsistencyReport:
    """Re-read the entire SubtitleDocument and report all timing, format, and readability issues."""
    cfg = config or ConsistencyConfig()
    issues: list[ConsistencyIssue] = []

    for i, cue in enumerate(doc.cues):
        expected_num = i + 1
        if cue.index != expected_num:
            issues.append(
                ConsistencyIssue(
                    rule_id="SEQUENCE_INDEX",
                    severity="error",
                    cue_position=i,
                    cue_number=cue.index,
                    message=f"Cue index is {cue.index}, expected {expected_num}.",
                    auto_fixable=True,
                )
            )

        if not cue.plain_text.strip():
            issues.append(
                ConsistencyIssue(
                    rule_id="EMPTY_CUE",
                    severity="error",
                    cue_position=i,
                    cue_number=cue.index,
                    message="Cue text is empty.",
                    auto_fixable=True,
                )
            )

        if cue.start_ms < 0 or cue.end_ms <= cue.start_ms:
            issues.append(
                ConsistencyIssue(
                    rule_id="INVALID_TIMING",
                    severity="error",
                    cue_position=i,
                    cue_number=cue.index,
                    message=f"Invalid timing ({cue.start_ms}ms -> {cue.end_ms}ms).",
                    auto_fixable=True,
                )
            )
        else:
            dur = cue.duration_ms
            max_cue_dur = max_linger_duration_ms(cue.plain_text, cfg)
            if dur < cfg.min_duration_ms:
                issues.append(
                    ConsistencyIssue(
                        rule_id="DURATION_BOUNDS",
                        severity="warning",
                        cue_position=i,
                        cue_number=cue.index,
                        message=f"Duration {dur}ms is shorter than {cfg.min_duration_ms}ms.",
                        auto_fixable=True,
                    )
                )
            elif dur > max_cue_dur:
                issues.append(
                    ConsistencyIssue(
                        rule_id="DURATION_BOUNDS",
                        severity="warning",
                        cue_position=i,
                        cue_number=cue.index,
                        message=f"Duration {dur}ms exceeds {max_cue_dur}ms for this line length.",
                        auto_fixable=True,
                    )
                )

            if cue.plain_text.strip() and cue.cps > cfg.max_cps:
                issues.append(
                    ConsistencyIssue(
                        rule_id="READING_SPEED",
                        severity="warning",
                        cue_position=i,
                        cue_number=cue.index,
                        message=f"Reading speed {cue.cps:.1f} CPS exceeds {cfg.max_cps:.1f} CPS.",
                        auto_fixable=False,
                    )
                )

        if i > 0:
            prev = doc.cues[i - 1]
            if cue.start_ms < prev.start_ms:
                issues.append(
                    ConsistencyIssue(
                        rule_id="OUT_OF_ORDER",
                        severity="error",
                        cue_position=i,
                        cue_number=cue.index,
                        message="Cue starts earlier than the previous cue.",
                        auto_fixable=True,
                    )
                )
            elif prev.end_ms > cue.start_ms:
                issues.append(
                    ConsistencyIssue(
                        rule_id="OVERLAP",
                        severity="error",
                        cue_position=i - 1,
                        cue_number=prev.index,
                        message=f"Overlaps with next cue by {prev.end_ms - cue.start_ms}ms.",
                        auto_fixable=True,
                    )
                )
            elif (cue.start_ms - prev.end_ms) < cfg.min_gap_ms:
                issues.append(
                    ConsistencyIssue(
                        rule_id="MIN_GAP",
                        severity="warning",
                        cue_position=i - 1,
                        cue_number=prev.index,
                        message=(
                            f"Gap before next cue is {cue.start_ms - prev.end_ms}ms "
                            f"(recommended >= {cfg.min_gap_ms}ms)."
                        ),
                        auto_fixable=True,
                    )
                )

        lines = [ln for ln in cue.plain_text.split("\n")]
        if any(len(ln) > cfg.max_line_chars for ln in lines) or len(lines) > cfg.max_lines:
            issues.append(
                ConsistencyIssue(
                    rule_id="LINE_WRAP",
                    severity="warning",
                    cue_position=i,
                    cue_number=cue.index,
                    message=(
                        f"Line exceeds {cfg.max_line_chars} chars or {cfg.max_lines} lines."
                    ),
                    auto_fixable=True,
                )
            )

    return ConsistencyReport(issues=issues)


def auto_fix_document(
    doc: SubtitleDocument,
    config: ConsistencyConfig | None = None,
) -> SubtitleDocument:
    """Return a cleaned, idempotent copy of doc with all fixable issues resolved.

    Preserves doc.mode, doc.style, doc.language, doc.video_path, and per-cue style_override.
    """
    cfg = config or ConsistencyConfig()
    fixed = doc.clone()

    # 1. Remove empty cues and normalize line wrapping
    cleaned_cues: list[SubtitleCue] = []
    for cue in fixed.cues:
        if not cue.plain_text.strip():
            continue
        cue.start_ms = max(0, int(cue.start_ms))
        cue.end_ms = int(cue.end_ms)
        if cue.end_ms <= cue.start_ms:
            cue.end_ms = cue.start_ms + cfg.default_duration_ms
        # Only re-wrap when needed to avoid disturbing intentional short line breaks
        lines = cue.plain_text.split("\n")
        if any(len(ln) > cfg.max_line_chars for ln in lines) or len(lines) > cfg.max_lines:
            cue.text = wrap_subtitle_text(
                cue.text,
                max_line_chars=cfg.max_line_chars,
                max_lines=cfg.max_lines,
            )
        else:
            cue.text = cue.text.strip()
        cleaned_cues.append(cue)

    # 2. Sort chronologically by (start_ms, end_ms)
    cleaned_cues.sort(key=lambda c: (c.start_ms, c.end_ms))

    # 3. Enforce duration bounds and extend high-CPS cues into available gap when safe
    for i, cue in enumerate(cleaned_cues):
        next_start = cleaned_cues[i + 1].start_ms if i + 1 < len(cleaned_cues) else None
        max_allowed_end = (next_start - cfg.min_gap_ms) if next_start is not None else None
        max_cue_dur = max_linger_duration_ms(cue.plain_text, cfg)

        # Clamp maximum duration (dynamic per text length so short phrases never linger across silence)
        if cue.duration_ms > max_cue_dur:
            cue.end_ms = cue.start_ms + max_cue_dur

        # Expand minimum duration when room exists
        if cue.duration_ms < cfg.min_duration_ms:
            target_end = cue.start_ms + cfg.min_duration_ms
            if max_allowed_end is not None:
                cue.end_ms = max(cue.start_ms + 1, min(target_end, max_allowed_end))
            else:
                cue.end_ms = target_end

        # Gently extend end time into free gap to relieve high CPS
        if cue.cps > cfg.max_cps and cfg.max_cps > 0:
            chars = len(cue.plain_text.replace("\n", "").strip())
            ideal_dur = min(max_cue_dur, int((chars / cfg.max_cps) * 1000) + 50)
            target_end = cue.start_ms + ideal_dur
            if max_allowed_end is not None:
                cue.end_ms = max(cue.end_ms, min(target_end, max_allowed_end))
            else:
                cue.end_ms = max(cue.end_ms, target_end)

    # 4. Resolve overlaps and enforce min_gap_ms without needlessly delaying subsequent cue starts
    merged_cues: list[SubtitleCue] = []
    for cue in cleaned_cues:
        if not merged_cues:
            merged_cues.append(cue)
            continue

        curr = merged_cues[-1]
        max_curr_end = cue.start_ms - cfg.min_gap_ms
        if curr.end_ms <= max_curr_end:
            merged_cues.append(cue)
            continue

        # Trim earlier cue first so `cue.start_ms` stays aligned with actual speech onset
        if max_curr_end >= curr.start_ms + cfg.min_duration_ms:
            curr.end_ms = max_curr_end
            merged_cues.append(cue)
            continue

        # Simultaneous / near-simultaneous short lines: merge into two lines instead of delaying `cue`
        combined_raw = f"{curr.plain_text.strip()} {cue.plain_text.strip()}".strip()
        same_style = curr.style_override == cue.style_override
        if same_style and len(combined_raw) <= cfg.max_line_chars * cfg.max_lines:
            curr.text = wrap_subtitle_text(
                f"{curr.text.strip()}\n{cue.text.strip()}",
                max_line_chars=cfg.max_line_chars,
                max_lines=cfg.max_lines,
            )
            curr.end_ms = min(
                curr.start_ms + max_linger_duration_ms(curr.plain_text, cfg),
                max(curr.end_ms, cue.end_ms, curr.start_ms + cfg.min_duration_ms),
            )
            if curr.confidence is not None and cue.confidence is not None:
                curr.confidence = min(curr.confidence, cue.confidence)
            continue

        # Fallback when styles differ or combined text is too long to merge
        if max_curr_end >= curr.start_ms + 250:
            curr.end_ms = max_curr_end
        else:
            curr.end_ms = curr.start_ms + cfg.min_duration_ms
            cue.start_ms = curr.end_ms + cfg.min_gap_ms
            if cue.end_ms <= cue.start_ms:
                cue.end_ms = cue.start_ms + cfg.min_duration_ms
        merged_cues.append(cue)

    cleaned_cues = merged_cues

    # 5. Renumber sequentially 1..N
    for idx, cue in enumerate(cleaned_cues, start=1):
        cue.index = idx

    fixed.cues = cleaned_cues
    return fixed
