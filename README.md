# Subtitle Generator

A **100% offline**, cross-device PC/laptop desktop application for generating, editing, checking, styling, and translating subtitles for **VLC Media Player** and **video editing workflows**.

---

## Key Features

- **MKV & MP4 Input (No External FFmpeg Required)**: Decodes audio locally via bundled `PyAV` (`av`) and transcribes offline with `faster-whisper`.
- **Two Subtitle Modes**:
  - **Movie Subtitles *(Default — `.srt`)***: Zero-jargon 3-step workflow (`Pick Movie` -> `Pick Language` -> `Create Subtitles`) with plain-English speed/quality presets (`Fast`, `Balanced`, `Best Accuracy`) and optional `Save next to video` for automatic VLC loading.
  - **Video Editing Subtitles *(Styled `.ass`)***: Choose system fonts or upload custom `.ttf`/`.otf` fonts, customize font size, bold/italic/underline, colors, outline, shadow, 9-point alignment, margins, `16:9` vs `9:16` preview, presets, and optional companion `.srt` + font export — while preserving full manual cue editing.
- **3-Tier Offline Language Workflow**:
  1. **English *(Default)*** — Offline transcription or direct speech-to-English via `faster-whisper`.
  2. **Original Video Language** — Transcribe in the video's spoken language (e.g., Japanese, Korean, Tagalog).
  3. **Translate to Other Languages *(Strictly Offline)*** — Powered by `argostranslate` (`CTranslate2`) with local `.argosmodel` pack support.
  - Supports **One File *(Default)*** or **Multiple File-Languages** (`<video-name>-english.srt`, `<video-name>-<other-language>.srt` / `.ass`).
- **Bond Paper + Right Zoom-In Editor**:
  - Click any cue on the left Bond Paper view to zoom in on the right inspector.
  - Edit text and timestamps with `Earlier (-0.1s)` / `Later (+0.1s)` nudges, **Save**, **Retranscript** (selected cue or full video), **Check & Fix Issues** (re-reads the entire file for timing/overlap/numbering/line-length inconsistencies), and Undo/Redo (`Ctrl+Z` / `Ctrl+Y`).
- **Minimalist White & Black UI**:
  - Light and Dark mode toggle with complementary semantic accent colors reserved for necessary action/status buttons.
  - Top navigation: `HOME | ADD | EDIT | ABOUT` (switching to `← BACK TO HOME | ADD | EDIT | ABOUT` on the View All screen).
- **Broad Hardware Compatibility**:
  - CPU-first (`int8`) for standard Intel/AMD laptops, with automatic NVIDIA CUDA GPU acceleration (`float16`) when available.

---

## Quickstart (Development)

Requires **Python 3.12** (`>=3.10,<3.13`):

```powershell
py -3.12 -m venv .venv
.\.venv\Scripts\python.exe -m pip install -e ".[dev]"
.\.venv\Scripts\python.exe -m subtitle_generator
```

### Running Tests

```powershell
.\.venv\Scripts\pytest.exe -v
```

### Offline Language Packs (Argos Translate)

- All translation runs **100% offline** once `.argosmodel` packs are installed.
- Open **ADD -> Translate to Other Languages -> Manage Offline Packs...** and click **Import `.argosmodel` from File (Offline)** for air-gapped PCs.

### Building a Standalone Windows Desktop App (`.exe`)

```powershell
.\.venv\Scripts\pyinstaller.exe --noconfirm ./packaging/subtitle_generator.spec
```

Outputs a self-contained bundle at `./dist/SubtitleGenerator/SubtitleGenerator.exe` (no Python, FFmpeg, or CUDA install required on the target PC/laptop).

---

## Documentation & Backlogs

- Governance & Agent Rules: [`./AGENTS.md`](./AGENTS.md)
- Canonical Sprint Backlogs & Commit Reference: [`./docs/backlogs/SG_Sprint_Backlogs_Commit_Reference.md`](./docs/backlogs/SG_Sprint_Backlogs_Commit_Reference.md)
- Git Delivery Skills (`git-delivery`): [`./.agents/skills/backlog-specs/SKILL.md`](./.agents/skills/backlog-specs/SKILL.md), [`./.agents/skills/git-commits/SKILL.md`](./.agents/skills/git-commits/SKILL.md), [`./.agents/skills/github-pr/SKILL.md`](./.agents/skills/github-pr/SKILL.md)

---

## Roadmap Phases

1. **Phase 1 — Initial Commit**: Project documentation, sprint backlogs, and commit governance.
2. **Phase 2 — Preparation**: Workspace skills (`implement`, `responsive-ui`), `development` branch, `pyproject.toml`, PyInstaller spec, and Python 3.12 virtual environment.
3. **Phase 3 — Implementation & Verification**: Core `.srt`/`.ass` model, consistency engine, offline transcription & translation services, PySide6 UI, automated tests, and manual VLC verification.
4. **Phase 4 — Fixes, Updates & Packaging**: Edge-case hardening, UI polish, doc sync, and standalone `.exe` build verification.
