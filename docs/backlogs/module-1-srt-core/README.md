# Module 1: Subtitle Core Model (`.srt` & `.ass`), Styling, Fonts & VLC

> **Module Code:** `SUBGEN-M1`  
> **Scope:** Pure Python subtitle domain models, `.srt` (Basic Movie) and `.ass` (Video Editing) parsers/serializers, `<video-name>-<language>` filename conventions, custom `.ttf`/`.otf` font management, and VLC Media Player helpers.

---

## Module Overview

Module 1 provides the zero-UI subtitle foundation shared by all services and tests:
1. **Basic Movie Subtitles — `.srt` (`SUBGEN-M1-F1`)**:
   - `SubtitleCue` and `SubtitleDocument` in `./src/subtitle_generator/core/srt_model.py`.
   - Tolerant parser handling UTF-8, UTF-8-BOM, CP1252, `.` vs `,` decimal separators, and multi-line text.
   - Strict VLC-compatible `.srt` serializer, timestamp math, bulk shifting, and output path builder (`<video-name>-english.srt`, `<video-name>-<language>.srt`).
2. **Video Editing Subtitles — `.ass` (`SUBGEN-M1-F2`)**:
   - `SubtitleStyle` dataclass (font family, font path, font size, bold, italic, underline, primary/outline/back colors, outline thickness, shadow depth, 9-point alignment, margins, letter spacing) and optional per-cue `style_override`.
   - Full `.ass` (`[Script Info]`, `[V4+ Styles]`, `[Events]`, `&HAABBGGRR` color conversion) parser/serializer plus optional companion plain `.srt` export.
3. **Custom Font Manager (`SUBGEN-M1-F3`)**:
   - `./src/subtitle_generator/core/font_manager.py` imports user-uploaded `.ttf`/`.otf` files into the local app fonts library, registers them via Qt `QFontDatabase`, and optionally copies them next to exported `.ass` files.
4. **VLC Helper (`SUBGEN-M1-F4`)**:
   - `./src/subtitle_generator/services/vlc_helper.py` discovers VLC cross-platform and launches video + subtitle with `--sub-file` (supporting both `.srt` and `.ass`).

---

## Features & Backlog Items

| Commit Code | Feature | Primary Files |
| :--- | :--- | :--- |
| `SUBGEN-M1-F0` | Subtitle Core Maintenance | `./src/subtitle_generator/core/` |
| `SUBGEN-M1-F1` | Basic Movie Subtitle (`.srt`) Engine | `./src/subtitle_generator/core/srt_model.py` |
| `SUBGEN-M1-F2` | Video Editing Subtitle (`.ass`) Engine | `./src/subtitle_generator/core/srt_model.py` |
| `SUBGEN-M1-F3` | Custom Font Manager | `./src/subtitle_generator/core/font_manager.py` |
| `SUBGEN-M1-F4` | VLC Media Player Integration | `./src/subtitle_generator/services/vlc_helper.py` |
