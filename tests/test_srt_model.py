"""Unit tests for .srt/.ass subtitle models, naming, shifting, and custom FontManager."""

from __future__ import annotations

from pathlib import Path

import pytest

from subtitle_generator.core.font_manager import FontManager
from subtitle_generator.core.srt_model import (
    SubtitleCue,
    SubtitleDocument,
    SubtitleStyle,
    ass_color_to_hex,
    build_output_subtitle_path,
    hex_to_ass_color,
    load_ass,
    load_srt,
    load_subtitle,
    ms_to_srt_timestamp,
    parse_srt_text,
    parse_timestamp,
    save_ass,
    save_srt,
    save_subtitle,
)


def test_timestamp_parsing_and_formatting() -> None:
    assert ms_to_srt_timestamp(0) == "00:00:00,000"
    assert ms_to_srt_timestamp(3_723_456) == "01:02:03,456"
    assert parse_timestamp("01:02:03,456") == 3_723_456
    # Lenient dot separator and 2-digit fractional milliseconds
    assert parse_timestamp("0:01:02.50") == 62_500
    with pytest.raises(ValueError):
        parse_timestamp("not-a-timestamp")


def test_srt_round_trip_and_encoding_fallback(tmp_path: Path) -> None:
    raw_srt = (
        "\ufeff1\r\n"
        "00:00:01,000 --> 00:00:03,500\r\n"
        "Hello world!\r\n"
        "Second line.\r\n\r\n"
        "2\r\n"
        "00:00:04.000 --> 00:00:06.250\r\n"
        "Café subtitles.\r\n"
    )
    src = tmp_path / "sample.srt"
    src.write_bytes(raw_srt.encode("utf-8"))

    doc = load_srt(src)
    assert doc.mode == "movie"
    assert len(doc.cues) == 2
    assert doc.cues[0].text == "Hello world!\nSecond line."
    assert doc.cues[1].start_ms == 4_000
    assert doc.cues[1].end_ms == 6_250

    out = tmp_path / "out.srt"
    save_srt(doc, out)
    reloaded = load_srt(out)
    assert len(reloaded.cues) == 2
    assert reloaded.cues[0].text == "Hello world!\nSecond line."
    assert reloaded.cues[1].text == "Café subtitles."

    # CP1252 fallback
    cp_file = tmp_path / "latin.srt"
    cp_file.write_bytes(
        "1\n00:00:00,500 --> 00:00:02,000\nEspa\xf1ol\n".encode("cp1252")
    )
    cp_doc = load_srt(cp_file)
    assert cp_doc.cues[0].text == "Español"


def test_ass_color_conversion_and_round_trip(tmp_path: Path) -> None:
    assert hex_to_ass_color("#FFFFFF") == "&H00FFFFFF"
    assert hex_to_ass_color("#FFE600") == "&H0000E6FF"
    assert ass_color_to_hex("&H0000E6FF") == "#FFE600"

    base_style = SubtitleStyle(
        font_family="Montserrat",
        font_size=56,
        bold=True,
        italic=True,
        primary_color="#FFE600",
        outline_color="#111111",
        outline_width=3.0,
        shadow_depth=2.0,
        alignment=5,
        margin_v=72,
    )
    override_style = SubtitleStyle(
        font_family="Impact",
        font_size=72,
        bold=True,
        primary_color="#FF3366",
        alignment=8,
    )
    doc = SubtitleDocument(
        cues=[
            SubtitleCue(1, 1_000, 3_200, "Line one\nLine two"),
            SubtitleCue(2, 4_000, 6_500, "Title Pop!", style_override=override_style),
        ],
        mode="editor",
        style=base_style,
    )

    ass_path = tmp_path / "edit-english.ass"
    written = save_subtitle(doc, ass_path, also_export_srt=True)
    assert len(written) == 2
    assert ass_path.exists()
    assert ass_path.with_suffix(".srt").exists()

    reloaded = load_subtitle(ass_path)
    assert reloaded.mode == "editor"
    assert reloaded.style.font_family == "Montserrat"
    assert reloaded.style.font_size == 56
    assert reloaded.style.bold is True
    assert reloaded.style.italic is True
    assert reloaded.style.primary_color == "#FFE600"
    assert reloaded.style.alignment == 5
    assert reloaded.cues[0].text == "Line one\nLine two"
    assert reloaded.cues[1].style_override is not None
    assert reloaded.cues[1].style_override.font_family == "Impact"
    assert reloaded.cues[1].style_override.font_size == 72


def test_output_filename_builder_and_shift(tmp_path: Path) -> None:
    video = tmp_path / "My Movie (2026).mkv"
    p1 = build_output_subtitle_path(tmp_path, video, "English", "movie")
    assert p1 == tmp_path / "My Movie (2026)-english-1.srt"
    # Auto-increments to -2 when -1 already exists so re-runs never overwrite
    p1.write_text("existing", encoding="utf-8")
    p2 = build_output_subtitle_path(tmp_path, video, "English", "movie")
    assert p2 == tmp_path / "My Movie (2026)-english-2.srt"

    assert build_output_subtitle_path(tmp_path, video, "Japanese", "movie") == (
        tmp_path / "My Movie (2026)-japanese-1.srt"
    )
    assert build_output_subtitle_path(tmp_path, video, "Tagalog", "editor") == (
        tmp_path / "My Movie (2026)-tagalog-1.ass"
    )

    doc = parse_srt_text(
        "1\n00:00:01,000 --> 00:00:02,000\nFirst\n\n"
        "2\n00:00:03,000 --> 00:00:04,000\nSecond\n"
    )
    doc.shift_all(-1_500)
    assert doc.cues[0].start_ms == 0
    assert doc.cues[1].start_ms == 1_500

    doc.shift_indices([1], 500)
    assert doc.cues[0].start_ms == 0
    assert doc.cues[1].start_ms == 2_000


def test_font_manager_import_and_copy(tmp_path: Path) -> None:
    fake_font = tmp_path / "CustomSans.ttf"
    fake_font.write_bytes(b"fake-ttf-bytes")
    lib_dir = tmp_path / "font_lib"

    fm = FontManager(fonts_dir=lib_dir)
    imported = fm.import_font(fake_font)
    assert imported.path.exists()
    assert imported.path.parent == lib_dir
    assert len(fm.load_all_local_fonts()) == 1

    out_ass = tmp_path / "exports" / "clip-english.ass"
    out_ass.parent.mkdir(parents=True, exist_ok=True)
    copied = fm.copy_font_alongside(imported.path, out_ass)
    assert copied is not None
    assert copied == out_ass.parent / "fonts" / "CustomSans.ttf"
    assert copied.exists()

    bad_file = tmp_path / "not_a_font.txt"
    bad_file.write_text("nope", encoding="utf-8")
    with pytest.raises(ValueError):
        fm.import_font(bad_file)
