# AGENTS.md — Subtitle Generator

Repository governance and engineering rules for AI coding agents working in `Subtitle-Generator`.

---

## 1. Project Overview

**Subtitle Generator** is a **100% offline**, broadly compatible PC/laptop desktop application built with **Python (3.12)**, **PySide6 (Qt 6)**, **`faster-whisper`**, and **`argostranslate`** (`CTranslate2` runtime).

It serves two primary audiences cleanly:
- **Basic Movie Watchers**: Zero-jargon 3-step workflow to generate VLC-ready `.srt` subtitles from `.mkv` or `.mp4` files.
- **Video Editors**: Styled `.ass` (Advanced SubStation Alpha) subtitle generation with custom `.ttf`/`.otf` font uploads, sizing, colors, outlines, shadows, 9-point placement, `16:9` vs `9:16` preview, and full manual cue/timestamp editing.

---

## 2. Core Engineering Principles

1. **Strictly Offline**:
   - Transcription (`faster-whisper`) and multi-language translation (`argostranslate`) MUST run 100% offline once local models/language packs are present.
   - Never introduce mandatory cloud APIs or external internet dependencies for core workflows.
2. **Broad PC/Laptop Compatibility**:
   - Target Python `>=3.10,<3.13` (recommended `3.12`) for reliable binary wheels.
   - CPU-first (`int8`) with automatic NVIDIA CUDA (`float16`) acceleration and safe fallback when no GPU/CUDA runtime is present.
   - Rely on bundled FFmpeg via `PyAV` (`av`) — never require a separate system `ffmpeg.exe` install.
   - Graceful fallback in the in-app video preview if an `.mkv` codec is not natively installed on the host OS.
3. **Plain White & Black UI + Complementary Button Accents**:
   - Base surfaces and chrome stay plain white and black in both **Light** and **Dark** modes.
   - Reserve complementary semantic accent colors strictly for necessary action/status buttons (Primary/Save, Success/VLC, Warning, Destructive).
4. **Relative Paths Only**:
   - Always use relative paths (`./src/...`, `./docs/...`, `./tests/...`) in documentation, backlog specs, and commit messages. Never write machine-specific absolute paths into repository files.

---

## 3. Git Workflow & Commit Governance

- **Branches**:
  - `main`: stable baseline / releases.
  - `development`: integration branch.
  - `feature/<slug>`, `fix/<slug>`, `docs/<slug>`: working branches cut from `development`.
- **Commit Grammar**:
  All commits MUST follow Conventional Commits with the canonical backlog code from `./docs/backlogs/SG_Sprint_Backlogs_Commit_Reference.md`:

  ```text
  <type>(<scope>): <concise description in past-tense> [SG-M#-F#]
  ```

- **Commit Safety**:
  - Follow the `git-delivery` workflow (`./.agents/skills/backlog-specs/`, `./.agents/skills/git-commits/`, `./.agents/skills/github-pr/`) configured in `./.agents/git-delivery.config.json`.
  - Never run `git commit` or `git push` without explicit user confirmation.
  - Write commit message files strictly as **UTF-8 without BOM**.

---

## 4. Workspace Skills

- `./.agents/skills/backlog-specs/` (`git-delivery`) — Keeps `./docs/backlogs/SG_Sprint_Backlogs_Commit_Reference.md` and module/feature specs synchronized.
- `./.agents/skills/git-commits/` (`git-delivery`) — Backlog-linked commit drafting and gated execution (`[SG-M#-F#]`).
- `./.agents/skills/github-pr/` (`git-delivery`) — Evidence-based PR drafting and release promotions (`development -> staging -> main`).
- `./.agents/skills/implement/` — Disciplined post-`/plan` implementation workflow.
- `./.agents/skills/responsive-ui/` — Responsive layout and spacing audits.
