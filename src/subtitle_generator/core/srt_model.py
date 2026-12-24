"""Pure-Python subtitle domain models and parsers/serializers for .srt and .ass."""

from __future__ import annotations

import copy
import re
from dataclasses import asdict, dataclass, field
from pathlib import Path
from typing import Any, Iterable

SRT_TS_RE = re.compile(
    r"^\s*(\d{1,3}):(\d{1,2}):(\d{1,2})\s*[,.]\s*(\d{1,3})\s*$"
)
ASS_TS_RE = re.compile(
    r"^\s*(\d{1,3}):(\d{1,2}):(\d{1,2})\.(\d{1,2})\s*$"
)
HEX_COLOR_RE = re.compile(r"^#?([0-9A-Fa-f]{6}|[0-9A-Fa-f]{8})$")
ASS_TAG_RE = re.compile(r"\{[^}]*\}")


@dataclass
class SubtitleStyle:
    """Typography and placement configuration for Video Editing (.ass) subtitles."""

    name: str = "Default"
    font_family: str = "Arial"
    font_path: str = ""
    font_size: int = 48
    bold: bool = False
    italic: bool = False
    underline: bool = False
    primary_color: str = "#FFFFFF"
    outline_color: str = "#000000"
    back_color: str = "#80000000"  # #AARRGGBB (80 = ~50% opacity)
    outline_width: float = 2.5
    shadow_depth: float = 1.5
    alignment: int = 2  # ASS numpad alignment 1..9 (2 = bottom-center)
    margin_l: int = 40
    margin_r: int = 40
    margin_v: int = 48
    spacing: float = 0.0
    border_style: int = 1  # 1 = outline + shadow, 3 = opaque box

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)

    @classmethod
    def from_dict(cls, data: dict[str, Any]) -> SubtitleStyle:
        return cls(
            name=str(data.get("name", "Default")),
            font_family=str(data.get("font_family", "Arial")),
            font_path=str(data.get("font_path", "")),
            font_size=int(data.get("font_size", 48)),
            bold=bool(data.get("bold", False)),
            italic=bool(data.get("italic", False)),
            underline=bool(data.get("underline", False)),
            primary_color=str(data.get("primary_color", "#FFFFFF")),
            outline_color=str(data.get("outline_color", "#000000")),
            back_color=str(data.get("back_color", "#80000000")),
            outline_width=float(data.get("outline_width", 2.5)),
            shadow_depth=float(data.get("shadow_depth", 1.5)),
            alignment=max(1, min(9, int(data.get("alignment", 2)))),
            margin_l=int(data.get("margin_l", 40)),
            margin_r=int(data.get("margin_r", 40)),
            margin_v=int(data.get("margin_v", 48)),
            spacing=float(data.get("spacing", 0.0)),
            border_style=int(data.get("border_style", 1)),
        )


STYLE_PRESETS: dict[str, SubtitleStyle] = {
    "Clean Sans": SubtitleStyle(
        name="Clean Sans",
        font_family="Segoe UI",
        font_size=46,
        bold=False,
        primary_color="#FFFFFF",
        outline_color="#000000",
        outline_width=2.0,
        shadow_depth=1.0,
        alignment=2,
        margin_v=48,
    ),
    "Cinema Bold": SubtitleStyle(
        name="Cinema Bold",
        font_family="Arial",
        font_size=52,
        bold=True,
        primary_color="#FFF7D6",
        outline_color="#000000",
        outline_width=3.0,
        shadow_depth=2.0,
        alignment=2,
        margin_v=56,
    ),
    "Short-Form Pop": SubtitleStyle(
        name="Short-Form Pop",
        font_family="Impact",
        font_size=64,
        bold=True,
        primary_color="#FFE600",
        outline_color="#000000",
        outline_width=4.0,
        shadow_depth=2.0,
        alignment=5,
        margin_v=80,
    ),
    "Lower-Third": SubtitleStyle(
        name="Lower-Third",
        font_family="Segoe UI",
        font_size=40,
        bold=True,
        primary_color="#FFFFFF",
        outline_color="#111111",
        back_color="#B0000000",
        outline_width=1.5,
        shadow_depth=0.0,
        alignment=1,
        margin_l=64,
        margin_v=60,
        border_style=3,
    ),
}


@dataclass
class SubtitleCue:
    """Single timed subtitle entry."""

    index: int
    start_ms: int
    end_ms: int
    text: str
    style_override: SubtitleStyle | None = None
    confidence: float | None = None  # In-app recognition confidence (0.0..1.0), never written to disk

    @property
    def duration_ms(self) -> int:
        return self.end_ms - self.start_ms

    @property
    def plain_text(self) -> str:
        return ASS_TAG_RE.sub("", self.text)

    @property
    def cps(self) -> float:
        """Reading speed in characters per second (excluding newlines)."""
        if self.duration_ms <= 0:
            return 0.0
        char_count = len(self.plain_text.replace("\n", "").strip())
        return char_count / (self.duration_ms / 1000.0)


@dataclass
class SubtitleDocument:
    """In-memory subtitle file supporting both Basic Movie (.srt) and Video Editing (.ass)."""

    cues: list[SubtitleCue] = field(default_factory=list)
    mode: str = "movie"  # "movie" (.srt) | "editor" (.ass)
    style: SubtitleStyle = field(default_factory=SubtitleStyle)
    source_path: Path | None = None
    language: str = "English"
    video_path: Path | None = None

    def clone(self) -> SubtitleDocument:
        return copy.deepcopy(self)

    def shift_all(self, delta_ms: int) -> None:
        """Shift all cue timestamps by delta_ms, clamping at 0ms."""
        for cue in self.cues:
            cue.start_ms = max(0, cue.start_ms + delta_ms)
            cue.end_ms = max(cue.start_ms + 1, cue.end_ms + delta_ms)

    def shift_indices(self, indices: Iterable[int], delta_ms: int) -> None:
        """Shift specific 0-based cue indices by delta_ms, clamping at 0ms."""
        idx_set = set(indices)
        for i, cue in enumerate(self.cues):
            if i in idx_set:
                cue.start_ms = max(0, cue.start_ms + delta_ms)
                cue.end_ms = max(cue.start_ms + 1, cue.end_ms + delta_ms)

    def renumber(self) -> None:
        for i, cue in enumerate(self.cues, start=1):
            cue.index = i


def ms_to_srt_timestamp(ms: int) -> str:
    """Format milliseconds into strict SRT timestamp HH:MM:SS,mmm."""
    clamped = max(0, int(ms))
    hours = clamped // 3_600_000
    rem = clamped % 3_600_000
    minutes = rem // 60_000
    rem %= 60_000
    seconds = rem // 1_000
    millis = rem % 1_000
    return f"{hours:02d}:{minutes:02d}:{seconds:02d},{millis:03d}"


def parse_timestamp(raw: str) -> int:
    """Leniently parse an SRT timestamp (supports ',' or '.', 1-3 digit ms)."""
    match = SRT_TS_RE.match(raw)
    if not match:
        raise ValueError(f"Invalid SRT timestamp: {raw!r}")
    hours, minutes, seconds, frac = match.groups()
    ms = int(frac.ljust(3, "0")[:3])
    return (
        int(hours) * 3_600_000
        + int(minutes) * 60_000
        + int(seconds) * 1_000
        + ms
    )


def ms_to_ass_timestamp(ms: int) -> str:
    """Format milliseconds into ASS timestamp H:MM:SS.cc (centiseconds)."""
    clamped = max(0, int(ms))
    hours = clamped // 3_600_000
    rem = clamped % 3_600_000
    minutes = rem // 60_000
    rem %= 60_000
    seconds = rem // 1_000
    centis = (rem % 1_000) // 10
    return f"{hours}:{minutes:02d}:{seconds:02d}.{centis:02d}"


def parse_ass_timestamp(raw: str) -> int:
    """Parse an ASS timestamp H:MM:SS.cc into milliseconds."""
    match = ASS_TS_RE.match(raw)
    if not match:
        raise ValueError(f"Invalid ASS timestamp: {raw!r}")
    hours, minutes, seconds, centis = match.groups()
    return (
        int(hours) * 3_600_000
        + int(minutes) * 60_000
        + int(seconds) * 1_000
        + int(centis.ljust(2, "0")[:2]) * 10
    )


def hex_to_ass_color(hex_color: str) -> str:
    """Convert #RRGGBB or #AARRGGBB (where AA is opacity) to ASS &HAABBGGRR (where AA is transparency)."""
    match = HEX_COLOR_RE.match(hex_color.strip())
    if not match:
        return "&H00FFFFFF"
    digits = match.group(1).upper()
    if len(digits) == 6:
        alpha_ass = "00"
        rr, gg, bb = digits[0:2], digits[2:4], digits[4:6]
    else:
        opacity = int(digits[0:2], 16)
        alpha_ass = f"{255 - opacity:02X}"
        rr, gg, bb = digits[2:4], digits[4:6], digits[6:8]
    return f"&H{alpha_ass}{bb}{gg}{rr}"


def ass_color_to_hex(ass_color: str) -> str:
    """Convert ASS &HAABBGGRR back to #RRGGBB or #AARRGGBB."""
    cleaned = ass_color.strip().upper().replace("&H", "").replace("&", "")
    cleaned = cleaned.zfill(8)[-8:]
    aa_trans = int(cleaned[0:2], 16)
    bb, gg, rr = cleaned[2:4], cleaned[4:6], cleaned[6:8]
    opacity = 255 - aa_trans
    if opacity == 255:
        return f"#{rr}{gg}{bb}"
    return f"#{opacity:02X}{rr}{gg}{bb}"


def slugify_language(language_name: str) -> str:
    """Convert a language label into a clean filename suffix (e.g., 'English' -> 'english')."""
    slug = re.sub(r"[^a-z0-9]+", "-", language_name.strip().lower()).strip("-")
    return slug or "subtitles"


def build_output_subtitle_path(
    output_dir: Path | str,
    video_path: Path | str,
    language_name: str = "English",
    mode: str = "movie",
    *,
    count: int | None = None,
) -> Path:
    """Build non-overwriting VLC-friendly filename: <video-name>-<language>-<count>.srt (or .ass).

    When count is None, automatically selects the next available integer starting at 1
    (e.g. movie-english-1.srt, movie-english-2.srt) so re-runs never overwrite earlier files.
    """
    out_root = Path(output_dir)
    video = Path(video_path)
    ext = ".ass" if mode == "editor" else ".srt"
    lang_slug = slugify_language(language_name)

    if count is not None:
        return out_root / f"{video.stem}-{lang_slug}-{max(1, int(count))}{ext}"

    n = 1
    while True:
        candidate = out_root / f"{video.stem}-{lang_slug}-{n}{ext}"
        try:
            if not candidate.exists():
                return candidate
        except OSError:
            return candidate
        n += 1


def _read_text_with_fallback(path: Path) -> str:
    raw = path.read_bytes()
    for enc in ("utf-8-sig", "utf-8", "cp1252", "latin-1"):
        try:
            return raw.decode(enc)
        except UnicodeDecodeError:
            continue
    return raw.decode("utf-8", errors="replace")


def parse_srt_text(content: str, source_path: Path | None = None) -> SubtitleDocument:
    """Parse raw SRT text into a SubtitleDocument."""
    normalized = content.replace("\r\n", "\n").replace("\r", "\n").lstrip("\ufeff")
    blocks = re.split(r"\n{2,}", normalized.strip())
    cues: list[SubtitleCue] = []

    for fallback_idx, block in enumerate(blocks, start=1):
        lines = [line for line in block.split("\n") if line is not None]
        if not lines:
            continue

        # Locate the line containing '-->'
        arrow_line_idx = -1
        for i, line in enumerate(lines):
            if "-->" in line:
                arrow_line_idx = i
                break
        if arrow_line_idx == -1:
            continue

        index = fallback_idx
        if arrow_line_idx > 0:
            idx_candidate = lines[arrow_line_idx - 1].strip()
            if idx_candidate.isdigit():
                index = int(idx_candidate)

        ts_parts = lines[arrow_line_idx].split("-->")
        if len(ts_parts) < 2:
            continue
        start_raw = ts_parts[0].strip()
        # Strip optional positioning tokens after end timestamp
        end_raw = ts_parts[1].strip().split()[0] if ts_parts[1].strip() else ""
        try:
            start_ms = parse_timestamp(start_raw)
            end_ms = parse_timestamp(end_raw)
        except ValueError:
            continue

        text = "\n".join(lines[arrow_line_idx + 1 :]).strip()
        cues.append(SubtitleCue(index=index, start_ms=start_ms, end_ms=end_ms, text=text))

    return SubtitleDocument(cues=cues, mode="movie", source_path=source_path)


def serialize_srt(doc: SubtitleDocument) -> str:
    """Serialize SubtitleDocument to strict VLC-compatible SRT text."""
    parts: list[str] = []
    for i, cue in enumerate(doc.cues, start=1):
        idx = cue.index if cue.index > 0 else i
        start_str = ms_to_srt_timestamp(cue.start_ms)
        end_str = ms_to_srt_timestamp(cue.end_ms)
        clean_text = cue.plain_text.replace("\r\n", "\n").strip()
        parts.append(f"{idx}\n{start_str} --> {end_str}\n{clean_text}")
    return "\n\n".join(parts) + ("\n" if parts else "")


def load_srt(path: Path | str) -> SubtitleDocument:
    p = Path(path)
    return parse_srt_text(_read_text_with_fallback(p), source_path=p)


def save_srt(doc: SubtitleDocument, path: Path | str, *, utf8_bom: bool = False) -> Path:
    p = Path(path)
    p.parent.mkdir(parents=True, exist_ok=True)
    encoding = "utf-8-sig" if utf8_bom else "utf-8"
    p.write_text(serialize_srt(doc), encoding=encoding)
    doc.source_path = p
    return p


def _style_to_ass_line(style: SubtitleStyle, style_name: str | None = None) -> str:
    name = style_name or style.name or "Default"
    bold_val = -1 if style.bold else 0
    italic_val = -1 if style.italic else 0
    underline_val = -1 if style.underline else 0
    primary = hex_to_ass_color(style.primary_color)
    secondary = primary
    outline = hex_to_ass_color(style.outline_color)
    back = hex_to_ass_color(style.back_color)
    return (
        f"Style: {name},{style.font_family},{style.font_size},"
        f"{primary},{secondary},{outline},{back},"
        f"{bold_val},{italic_val},{underline_val},0,"
        f"100,100,{style.spacing:.1f},0,{style.border_style},"
        f"{style.outline_width:.1f},{style.shadow_depth:.1f},"
        f"{style.alignment},{style.margin_l},{style.margin_r},{style.margin_v},1"
    )


def serialize_ass(
    doc: SubtitleDocument,
    *,
    play_res_x: int = 1920,
    play_res_y: int = 1080,
) -> str:
    """Serialize SubtitleDocument to Advanced SubStation Alpha (.ass) format."""
    header = [
        "[Script Info]",
        "; Script generated by Subtitle Generator",
        "ScriptType: v4.00+",
        f"PlayResX: {play_res_x}",
        f"PlayResY: {play_res_y}",
        "WrapStyle: 0",
        "ScaledBorderAndShadow: yes",
        "",
        "[V4+ Styles]",
        (
            "Format: Name, Fontname, Fontsize, PrimaryColour, SecondaryColour, "
            "OutlineColour, BackColour, Bold, Italic, Underline, StrikeOut, "
            "ScaleX, ScaleY, Spacing, Angle, BorderStyle, Outline, Shadow, "
            "Alignment, MarginL, MarginR, MarginV, Encoding"
        ),
        _style_to_ass_line(doc.style, "Default"),
    ]

    override_names: dict[int, str] = {}
    for idx, cue in enumerate(doc.cues):
        if cue.style_override is not None:
            sname = f"CueOverride_{idx + 1}"
            override_names[idx] = sname
            header.append(_style_to_ass_line(cue.style_override, sname))

    events = [
        "",
        "[Events]",
        "Format: Layer, Start, End, Style, Name, MarginL, MarginR, MarginV, Effect, Text",
    ]
    for idx, cue in enumerate(doc.cues):
        start_str = ms_to_ass_timestamp(cue.start_ms)
        end_str = ms_to_ass_timestamp(cue.end_ms)
        sname = override_names.get(idx, "Default")
        ass_text = cue.text.replace("\r\n", "\n").replace("\n", "\\N")
        events.append(f"Dialogue: 0,{start_str},{end_str},{sname},,0,0,0,,{ass_text}")

    return "\n".join(header + events) + "\n"


def parse_ass_text(content: str, source_path: Path | None = None) -> SubtitleDocument:
    """Parse an ASS file into a SubtitleDocument preserving Default style and overrides."""
    normalized = content.replace("\r\n", "\n").replace("\r", "\n").lstrip("\ufeff")
    styles: dict[str, SubtitleStyle] = {}
    cues: list[SubtitleCue] = []
    section = ""

    for raw_line in normalized.split("\n"):
        line = raw_line.strip()
        if not line or line.startswith(";"):
            continue
        if line.startswith("[") and line.endswith("]"):
            section = line.lower()
            continue

        if section == "[v4+ styles]" and line.startswith("Style:"):
            fields = [f.strip() for f in line[len("Style:") :].split(",")]
            if len(fields) >= 22:
                try:
                    st = SubtitleStyle(
                        name=fields[0],
                        font_family=fields[1],
                        font_size=int(float(fields[2])),
                        primary_color=ass_color_to_hex(fields[3]),
                        outline_color=ass_color_to_hex(fields[5]),
                        back_color=ass_color_to_hex(fields[6]),
                        bold=int(fields[7]) != 0,
                        italic=int(fields[8]) != 0,
                        underline=int(fields[9]) != 0,
                        spacing=float(fields[13]),
                        border_style=int(fields[15]),
                        outline_width=float(fields[16]),
                        shadow_depth=float(fields[17]),
                        alignment=max(1, min(9, int(fields[18]))),
                        margin_l=int(fields[19]),
                        margin_r=int(fields[20]),
                        margin_v=int(fields[21]),
                    )
                    styles[st.name] = st
                except (ValueError, IndexError):
                    continue

        elif section == "[events]" and line.startswith("Dialogue:"):
            # Format: Layer, Start, End, Style, Name, MarginL, MarginR, MarginV, Effect, Text
            fields = line[len("Dialogue:") :].split(",", 9)
            if len(fields) < 10:
                continue
            try:
                start_ms = parse_ass_timestamp(fields[1].strip())
                end_ms = parse_ass_timestamp(fields[2].strip())
            except ValueError:
                continue
            style_name = fields[3].strip()
            text = fields[9].replace("\\N", "\n").replace("\\n", "\n").strip()
            override = styles.get(style_name) if style_name != "Default" else None
            cues.append(
                SubtitleCue(
                    index=len(cues) + 1,
                    start_ms=start_ms,
                    end_ms=end_ms,
                    text=text,
                    style_override=copy.deepcopy(override) if override else None,
                )
            )

    default_style = styles.get("Default") or next(iter(styles.values()), SubtitleStyle())
    return SubtitleDocument(
        cues=cues,
        mode="editor",
        style=default_style,
        source_path=source_path,
    )


def load_ass(path: Path | str) -> SubtitleDocument:
    p = Path(path)
    return parse_ass_text(_read_text_with_fallback(p), source_path=p)


def save_ass(
    doc: SubtitleDocument,
    path: Path | str,
    *,
    play_res_x: int = 1920,
    play_res_y: int = 1080,
) -> Path:
    p = Path(path)
    p.parent.mkdir(parents=True, exist_ok=True)
    p.write_text(
        serialize_ass(doc, play_res_x=play_res_x, play_res_y=play_res_y),
        encoding="utf-8",
    )
    doc.source_path = p
    return p


def load_subtitle(path: Path | str) -> SubtitleDocument:
    """Load either .srt or .ass automatically based on file extension."""
    p = Path(path)
    if p.suffix.lower() == ".ass":
        return load_ass(p)
    return load_srt(p)


def save_subtitle(
    doc: SubtitleDocument,
    path: Path | str,
    *,
    also_export_srt: bool = False,
) -> list[Path]:
    """Save a SubtitleDocument according to extension/mode, optionally exporting a companion .srt."""
    p = Path(path)
    written: list[Path] = []
    if p.suffix.lower() == ".ass" or (p.suffix == "" and doc.mode == "editor"):
        target = p if p.suffix.lower() == ".ass" else p.with_suffix(".ass")
        written.append(save_ass(doc, target))
        if also_export_srt:
            srt_target = target.with_suffix(".srt")
            srt_target.write_text(serialize_srt(doc), encoding="utf-8")
            written.append(srt_target)
    else:
        target = p if p.suffix.lower() == ".srt" else p.with_suffix(".srt")
        written.append(save_srt(doc, target))
    return written
