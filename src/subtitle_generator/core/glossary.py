"""Movie title hint extraction, Whisper hotwords/prompt builder, and case-preserving text replacements."""

from __future__ import annotations

from dataclasses import asdict, dataclass
from pathlib import Path
import re
from typing import Any, Sequence

_RELEASE_JUNK_TOKENS: frozenset[str] = frozenset(
    {
        "1080p",
        "720p",
        "480p",
        "2160p",
        "4k",
        "8k",
        "uhd",
        "fhd",
        "hd",
        "hdts",
        "ts",
        "telesync",
        "hdcam",
        "cam",
        "camrip",
        "webrip",
        "webdl",
        "web",
        "bluray",
        "brrip",
        "bdrip",
        "dvdrip",
        "hdtv",
        "remux",
        "x264",
        "x265",
        "h264",
        "h265",
        "hevc",
        "avc",
        "av1",
        "xvid",
        "10bit",
        "8bit",
        "hdr",
        "hdr10",
        "dv",
        "dolby",
        "atmos",
        "aac",
        "ac3",
        "eac3",
        "dts",
        "truehd",
        "flac",
        "mp3",
        "ddp5",
        "dd5",
        "5ch",
        "6ch",
        "proper",
        "repack",
        "extended",
        "unrated",
        "directors",
        "cut",
        "remastered",
        "imax",
        "dual",
        "multi",
        "subs",
        "subbed",
        "dubbed",
        "eng",
        "english",
        "jpn",
        "japanese",
        "kor",
        "spa",
        "jetty",
        "yify",
        "yts",
        "rarbg",
        "psa",
        "tigole",
        "qxr",
        "amzn",
        "nf",
        "dsnp",
        "hmax",
        "atvp",
    }
)

_COMMON_STOP_WORDS: frozenset[str] = frozenset(
    {
        "the",
        "and",
        "for",
        "with",
        "from",
        "into",
        "part",
        "episode",
        "season",
        "movie",
        "film",
        "video",
        "clip",
        "sample",
    }
)

_YEAR_RE = re.compile(r"^(?:19\d{2}|20\d{2})$")
_EPISODE_RE = re.compile(r"^(?:s\d{1,2}e\d{1,3}|ep?\d{1,4}|\d+x\d+)$", re.IGNORECASE)
_TOKEN_SPLIT_RE = re.compile(r"[\s._\-\[\]()]+")


@dataclass
class ReplacementRule:
    """User-defined or remembered word/phrase correction rule."""

    find: str
    replace: str
    whole_word: bool = True
    match_case: bool = False

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)

    @classmethod
    def from_dict(cls, data: dict[str, Any]) -> ReplacementRule:
        return cls(
            find=str(data.get("find", "")).strip(),
            replace=str(data.get("replace", "")).strip(),
            whole_word=bool(data.get("whole_word", True)),
            match_case=bool(data.get("match_case", False)),
        )


def extract_title_hints(
    video_path: Path | str | None,
    container_title: str | None = None,
    *,
    max_hints: int = 8,
) -> list[str]:
    """Extract clean title/character candidate words from a release-style video filename."""
    sources: list[str] = []
    if container_title and container_title.strip():
        sources.append(container_title.strip())
    if video_path:
        sources.append(Path(video_path).stem)

    seen_lower: set[str] = set()
    hints: list[str] = []

    for raw_src in sources:
        for tok in _TOKEN_SPLIT_RE.split(raw_src):
            cleaned = tok.strip(" '\",:;!?#@")
            if len(cleaned) < 3:
                continue
            low = cleaned.lower()
            if (
                cleaned.isdigit()
                or _YEAR_RE.match(cleaned)
                or _EPISODE_RE.match(cleaned)
                or low in _RELEASE_JUNK_TOKENS
            ):
                # Once we hit a year or technical tag (e.g. 2019, 1080p, HDTS), trailing tokens are release metadata
                if _YEAR_RE.match(cleaned) or low in {"1080p", "720p", "2160p", "4k", "hdts", "webrip", "bluray"}:
                    break
                continue
            if low in _COMMON_STOP_WORDS or not any(ch.isalpha() for ch in cleaned):
                continue
            if low not in seen_lower:
                seen_lower.add(low)
                # Preserve intentional casing, or title-case lowercase filename tokens
                formatted = cleaned if any(ch.isupper() for ch in cleaned) else cleaned.capitalize()
                hints.append(formatted)
                if len(hints) >= max_hints:
                    return hints

    return hints


def parse_glossary_input(raw: str) -> list[str]:
    """Parse comma- or newline-separated glossary terms into a deduplicated list."""
    if not raw or not raw.strip():
        return []
    seen: set[str] = set()
    terms: list[str] = []
    for piece in re.split(r"[,\n;]+", raw):
        term = piece.strip()
        if not term:
            continue
        key = term.lower()
        if key not in seen:
            seen.add(key)
            terms.append(term)
    return terms


def merge_glossary_terms(
    user_terms: Sequence[str] = (),
    title_hints: Sequence[str] = (),
    *,
    max_terms: int = 40,
) -> list[str]:
    """Merge user-provided glossary terms ahead of auto-extracted title hints."""
    seen: set[str] = set()
    merged: list[str] = []
    for term in (*user_terms, *title_hints):
        clean = str(term).strip()
        if not clean:
            continue
        low = clean.lower()
        if low not in seen:
            seen.add(low)
            merged.append(clean)
            if len(merged) >= max_terms:
                break
    return merged


def build_hotwords(
    user_terms: Sequence[str] = (),
    title_hints: Sequence[str] = (),
    *,
    max_terms: int = 40,
) -> str:
    """Format glossary terms into faster-whisper's `hotwords` string."""
    merged = merge_glossary_terms(user_terms, title_hints, max_terms=max_terms)
    return ", ".join(merged)


def build_initial_prompt(
    user_terms: Sequence[str] = (),
    title_hints: Sequence[str] = (),
    *,
    max_terms: int = 25,
) -> str:
    """Build a short natural glossary prompt to bias Whisper toward proper nouns."""
    merged = merge_glossary_terms(user_terms, title_hints, max_terms=max_terms)
    if not merged:
        return ""
    return f"Names and terms: {', '.join(merged)}."


def _match_casing_pattern(matched: str, replacement: str) -> str:
    """Preserve ALL-CAPS or Title-Case when replacement is lowercase, or keep explicit uppercase."""
    if not matched or not replacement:
        return replacement
    # If replacement explicitly carries capital letters (e.g. 'Avengers' or 'S.H.I.E.L.D.'), respect it
    if any(ch.isupper() for ch in replacement):
        if matched.isupper() and len(matched) > 1:
            return replacement.upper()
        return replacement
    if matched.isupper() and len(matched) > 1:
        return replacement.upper()
    if matched[0].isupper():
        return replacement[0].upper() + replacement[1:]
    return replacement


def apply_replacements(text: str, rules: Sequence[ReplacementRule]) -> tuple[str, int]:
    """Apply ReplacementRules to text, returning (new_text, total_replacements_made)."""
    if not text or not rules:
        return text, 0

    current = text
    total_count = 0
    for rule in rules:
        needle = rule.find.strip()
        if not needle:
            continue
        escaped = re.escape(needle)
        if rule.whole_word:
            left_b = r"\b" if needle[0].isalnum() or needle[0] == "_" else ""
            right_b = r"\b" if needle[-1].isalnum() or needle[-1] == "_" else ""
            pattern_str = f"{left_b}{escaped}{right_b}"
        else:
            pattern_str = escaped

        flags = 0 if rule.match_case else re.IGNORECASE
        regex = re.compile(pattern_str, flags)

        def _repl(m: re.Match[str], target_rep: str = rule.replace, strict_case: bool = rule.match_case) -> str:
            if strict_case:
                return target_rep
            return _match_casing_pattern(m.group(0), target_rep)

        current, count = regex.subn(_repl, current)
        total_count += count

    return current, total_count
