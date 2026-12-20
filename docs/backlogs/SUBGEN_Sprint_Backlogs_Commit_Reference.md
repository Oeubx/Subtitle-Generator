# SUBGEN Sprint Backlogs — Commit Reference & Feature Catalog

This document is the canonical commit and backlog reference for **Subtitle Generator (`SUBGEN`)**.

---

## 1. Commit Code Grammar

All commits touching this repository must adhere to Conventional Commits grammar and include the specialized system backlog code:

```text
<type>(<scope>): <concise description in past-tense> [SUBGEN-M#-F#]
```

### Examples:
- `docs(backlog): initialized project documentation, backlogs, and git-commit governance [SUBGEN-M0-F0]`
- `feat(srt-core): added SRT and ASS parser, serializer, and language filename builder [SUBGEN-M1-F1]`
- `feat(ui-edit): built Bond Paper view and right-side Zoom-In cue inspector [SUBGEN-M5-F4]`
- `fix(consistency): preserved ASS style metadata during auto-fix renumbering [SUBGEN-M3-F2]`

### Valid Commit Types:
- `feat`: A new feature or user-facing capability.
- `fix`: A bug fix or patch for unexpected behavior.
- `docs`: Documentation-only updates.
- `refactor`: Code changes that neither fix a bug nor add a feature.
- `test`: Adding or modifying automated unit/integration tests.
- `chore`: Routine maintenance, updating dependencies, or `.gitignore` tweaks.
- `ci`: Changes to CI/CD workflows, build pipelines, or packaging scripts.
- `perf`: Performance optimizations (e.g., audio decoding or UI rendering).
- `style`: Code style/formatting adjustments without logic changes.
- `revert`: Reverting a previous commit.

---

## 2. Module Legend

| Module Code | Module / Area | Primary Scope | Directory Link |
| :--- | :--- | :--- | :--- |
| **M0** | Governance, Setup, Settings, Hardware & Packaging | Repo governance, skills, Python 3.12 env, persistent settings, CPU/CUDA auto-detect, PyInstaller `.exe` | [`module-0-infrastructure/`](./module-0-infrastructure/) |
| **M1** | Subtitle Core Model (`.srt` & `.ass`), Styling, Fonts & VLC | Cue/document models, `.srt` & `.ass` I/O, `<video-name>-<lang>` naming, custom `.ttf`/`.otf` fonts, VLC helper | [`module-1-srt-core/`](./module-1-srt-core/) |
| **M2** | Offline AI Audio Transcription & Retranscription | `faster-whisper` + `PyAV` offline transcription, English default, original video language, segment retranscript | [`module-2-transcription/`](./module-2-transcription/) |
| **M3** | Subtitle Consistency Checker & Auto-Fix Engine | Full-file validation (overlaps, gaps, order, numbering, duration, line wrap, CPS) and undoable auto-fix | [`module-3-consistency/`](./module-3-consistency/) |
| **M4** | Strictly Offline Multi-Language Translation | `argostranslate` (`CTranslate2`) offline translation, single/multi-file-language export, `.argosmodel` pack manager | [`module-4-translation/`](./module-4-translation/) |
| **M5** | Desktop UI (Home, View All, Add, Edit/Style, About & Theme) | Plain white/black Light/Dark UI + semantic button accents, Beginner vs Editor UX, Bond Paper + Zoom-In Editor, About | [`module-5-desktop-ui/`](./module-5-desktop-ui/) |

---

## 3. Feature Code Index

### MODULE 0: Governance, Setup, Settings, Hardware & Packaging (`SUBGEN-M0-F#`)
- [`./module-0-infrastructure/README.md`](./module-0-infrastructure/README.md)

| Commit Code | Feature Name | Description | Specification Link |
| :--- | :--- | :--- | :--- |
| `SUBGEN-M0-F0` | Workspace Governance & Backlogs | `./AGENTS.md`, `git-commits` skill, sprint backlog catalog, `./README.md`, `./.gitignore` | [`README.md`](./module-0-infrastructure/README.md) |
| `SUBGEN-M0-F1` | Skills & Dev Environment | Workspace `implement` & `responsive-ui` skills, `development` branch, `./pyproject.toml`, Python 3.12 `.venv` | [`README.md`](./module-0-infrastructure/README.md) |
| `SUBGEN-M0-F2` | Persistent App Settings & History | Video Source Folder, Subtitle Output Folder, `save_next_to_video`, Light/Dark theme, recent files history | [`README.md`](./module-0-infrastructure/README.md) |
| `SUBGEN-M0-F3` | Hardware Detection & Compatibility | Safe CUDA vs CPU (`int8`) auto-detection and graceful fallback for broad PC/laptop support | [`README.md`](./module-0-infrastructure/README.md) |
| `SUBGEN-M0-F4` | Standalone Desktop Packaging | PyInstaller spec (`./packaging/subtitle_generator.spec`) bundling PySide6, `faster-whisper`, `av`, and `argostranslate` | [`README.md`](./module-0-infrastructure/README.md) |

---

### MODULE 1: Subtitle Core Model (`.srt` & `.ass`), Styling, Fonts & VLC (`SUBGEN-M1-F#`)
- [`./module-1-srt-core/README.md`](./module-1-srt-core/README.md)

| Commit Code | Feature Name | Description | Specification Link |
| :--- | :--- | :--- | :--- |
| `SUBGEN-M1-F0` | Subtitle Core Maintenance | General maintenance across subtitle models, parsers, and export helpers | [`README.md`](./module-1-srt-core/README.md) |
| `SUBGEN-M1-F1` | Basic Movie Subtitle (`.srt`) Engine | Tolerant `.srt` parser (UTF-8/BOM/CP1252), strict serializer, timestamp math, shifting, `<video-name>-<lang>.srt` naming | [`README.md`](./module-1-srt-core/README.md) |
| `SUBGEN-M1-F2` | Video Editing Subtitle (`.ass`) Engine | `SubtitleStyle`, per-cue overrides, `.ass` `[V4+ Styles]` / `[Events]` serialization, ASS color conversion, optional `.srt` companion | [`README.md`](./module-1-srt-core/README.md) |
| `SUBGEN-M1-F3` | Custom Font Manager | Upload/import `.ttf` / `.otf` fonts into local library, live Qt `QFontDatabase` registration, optional font copy on export | [`README.md`](./module-1-srt-core/README.md) |
| `SUBGEN-M1-F4` | VLC Media Player Integration | Cross-platform VLC path discovery, auto-load path resolution, and 1-click Open in VLC (`--sub-file`) | [`README.md`](./module-1-srt-core/README.md) |

---

### MODULE 2: Offline AI Audio Transcription & Retranscription (`SUBGEN-M2-F#`)
- [`./module-2-transcription/README.md`](./module-2-transcription/README.md)

| Commit Code | Feature Name | Description | Specification Link |
| :--- | :--- | :--- | :--- |
| `SUBGEN-M2-F0` | Transcription Maintenance | General maintenance across audio decoding and Whisper transcription services | [`README.md`](./module-2-transcription/README.md) |
| `SUBGEN-M2-F1` | MKV/MP4 Offline Transcription | `faster-whisper` + bundled `PyAV` (`av`) decoding, VAD filtering, English default & Original Video Language modes | [`README.md`](./module-2-transcription/README.md) |
| `SUBGEN-M2-F2` | Quality Presets & Progress Streaming | Plain-English presets (`Fast` / `Balanced` / `Best Accuracy`), incremental progress callbacks, and safe cancellation | [`README.md`](./module-2-transcription/README.md) |
| `SUBGEN-M2-F3` | Targeted Segment Retranscription | Fast cue-level audio slicing via `PyAV` and Whisper re-run for the Edit Inspector `Retranscript` action | [`README.md`](./module-2-transcription/README.md) |

---

### MODULE 3: Subtitle Consistency Checker & Auto-Fix Engine (`SUBGEN-M3-F#`)
- [`./module-3-consistency/README.md`](./module-3-consistency/README.md)

| Commit Code | Feature Name | Description | Specification Link |
| :--- | :--- | :--- | :--- |
| `SUBGEN-M3-F0` | Consistency Engine Maintenance | General maintenance across validation rules and report models | [`README.md`](./module-3-consistency/README.md) |
| `SUBGEN-M3-F1` | Full-File Consistency Validator | Checks empty cues, invalid timings, out-of-order cues, overlaps, minimum gaps, duration bounds, line wrapping, CPS, numbering | [`README.md`](./module-3-consistency/README.md) |
| `SUBGEN-M3-F2` | Idempotent Auto-Fixer | Single-click repair of all structural/timing/wrap issues across `.srt` and `.ass` while preserving style metadata | [`README.md`](./module-3-consistency/README.md) |

---

### MODULE 4: Strictly Offline Multi-Language Translation (`SUBGEN-M4-F#`)
- [`./module-4-translation/README.md`](./module-4-translation/README.md)

| Commit Code | Feature Name | Description | Specification Link |
| :--- | :--- | :--- | :--- |
| `SUBGEN-M4-F0` | Translation Maintenance | General maintenance across offline translation services and language metadata | [`README.md`](./module-4-translation/README.md) |
| `SUBGEN-M4-F1` | Offline Argos Translation Pipeline | `argostranslate` (`CTranslate2`) cue-preserving translation, single-file & multi-file-language export (`<video>-<lang>.srt/.ass`) | [`README.md`](./module-4-translation/README.md) |
| `SUBGEN-M4-F2` | Offline Language Pack Management | Local pack listing, one-time download when online, and air-gapped `.argosmodel` file import from local disk/USB | [`README.md`](./module-4-translation/README.md) |

---

### MODULE 5: Desktop UI — Home, View All, Add, Edit/Style, About & Theme (`SUBGEN-M5-F#`)
- [`./module-5-desktop-ui/README.md`](./module-5-desktop-ui/README.md)

| Commit Code | Feature Name | Description | Specification Link |
| :--- | :--- | :--- | :--- |
| `SUBGEN-M5-F0` | Monochrome Theme & Button Accents | Plain white/black Light & Dark QSS themes with complementary semantic accents strictly on necessary buttons | [`README.md`](./module-5-desktop-ui/README.md) |
| `SUBGEN-M5-F1` | Navigation Shell & First-Run Folders | Top bar (`HOME` / `← BACK TO HOME` \| `ADD` \| `EDIT` \| `ABOUT` \| `Folders` \| `?` \| `Theme`) and guided folder setup | [`README.md`](./module-5-desktop-ui/README.md) |
| `SUBGEN-M5-F2` | Home & View All Screens | Home latest 3 subtitle files + `MORE`, and View All searchable/filterable full history with `← BACK TO HOME` | [`README.md`](./module-5-desktop-ui/README.md) |
| `SUBGEN-M5-F3` | Add View (Movie vs Video Editing) | Two-card intent selector, 3-step beginner flow, video folder quick picker, 3-tier language, single/multi-file save, Done card | [`README.md`](./module-5-desktop-ui/README.md) |
| `SUBGEN-M5-F4` | Edit View (Bond Paper + Zoom-In Cue) | Left Bond Paper document + right Zoom-In inspector (`Earlier/Later` nudges, `Save`, `Retranscript`, `Check & Fix`, Undo/Redo, optional video preview) | [`README.md`](./module-5-desktop-ui/README.md) |
| `SUBGEN-M5-F5` | Video Editing Style Inspector | System & uploaded `.ttf`/`.otf` fonts, size, colors, outline/shadow, 9-point alignment, `16:9` vs `9:16` preview, presets & per-cue overrides | [`README.md`](./module-5-desktop-ui/README.md) |
| `SUBGEN-M5-F6` | Pack Manager & Shortcuts Modal | Offline Whisper/Argos manager dialog and discreet `?` keyboard shortcuts cheat sheet | [`README.md`](./module-5-desktop-ui/README.md) |
| `SUBGEN-M5-F7` | About View (Placeholder) | App info, version, placeholder repository link, and creator socials/links backed by `./src/subtitle_generator/core/about_info.py` | [`README.md`](./module-5-desktop-ui/README.md) |
