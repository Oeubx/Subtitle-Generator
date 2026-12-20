# Module 0: Governance, Setup, Settings, Hardware & Packaging

> **Module Code:** `SUBGEN-M0`  
> **Scope:** Repository governance, workspace skills, Python 3.12 environment, persistent application settings, CPU/CUDA auto-detection, and standalone PyInstaller desktop packaging.

---

## Module Overview

Module 0 owns the project foundation and cross-device reliability guarantees:
1. **Repository Governance (`SUBGEN-M0-F0`)**: `./AGENTS.md`, `./.agents/skills/git-commits/SKILL.md`, `./docs/backlogs/`, `./README.md`, and `./.gitignore`.
2. **Skills & Dev Environment (`SUBGEN-M0-F1`)**: Workspace `implement` and `responsive-ui` skills, `development` integration branch, `./pyproject.toml` targeting Python `>=3.10,<3.13` (recommended `3.12`), and `./.venv`.
3. **Persistent Settings (`SUBGEN-M0-F2`)**: JSON configuration (`./src/subtitle_generator/core/settings.py`) storing `video_source_dir`, `srt_output_dir`, `save_next_to_video`, `theme` (`light` | `dark`), `default_subtitle_mode` (`movie` | `editor`), `default_save_mode` (`single` | `multiple`), custom fonts, style presets, and recent subtitle history.
4. **Hardware Auto-Detection (`SUBGEN-M0-F3`)**: `./src/subtitle_generator/services/hardware.py` safely probing `ctranslate2.get_cuda_device_count()` with CPU `int8` fallback so standard laptops without NVIDIA GPUs work out of the box.
5. **Standalone Packaging (`SUBGEN-M0-F4`)**: `./packaging/subtitle_generator.spec` producing a self-contained desktop bundle requiring zero Python, FFmpeg, or CUDA installation on target machines.

---

## Features & Backlog Items

| Commit Code | Feature | Primary Files |
| :--- | :--- | :--- |
| `SUBGEN-M0-F0` | Workspace Governance & Backlogs | `./AGENTS.md`, `./.agents/skills/git-commits/SKILL.md`, `./docs/backlogs/` |
| `SUBGEN-M0-F1` | Skills & Dev Environment | `./.agents/skills/implement/`, `./.agents/skills/responsive-ui/`, `./pyproject.toml` |
| `SUBGEN-M0-F2` | Persistent App Settings & History | `./src/subtitle_generator/core/settings.py`, `./src/subtitle_generator/core/about_info.py` |
| `SUBGEN-M0-F3` | Hardware Detection & Compatibility | `./src/subtitle_generator/services/hardware.py` |
| `SUBGEN-M0-F4` | Standalone Desktop Packaging | `./packaging/subtitle_generator.spec` |
