# Subtitle Generator — 100% Offline Desktop App

Thank you for downloading **Subtitle Generator**!

**Subtitle Generator** is a **100% offline** Windows PC/laptop desktop application for generating, editing, checking, styling, and translating subtitles from `.mkv` and `.mp4` videos—built for both **movie watchers (VLC Media Player)** and **video editors**.

- **Official GitHub Repository:** https://github.com/Oeubx/Subtitle-Generator
- **Google Drive Releases Folder:** https://drive.google.com/drive/folders/1IjXtWbh9Lasq6KVZgmEaTcIu-ILqFmPG?usp=sharing

---

## Key Features

- **100% Offline After Model Setup**: No cloud APIs, no subscriptions, and no video uploads—everything runs locally on your PC/laptop.
- **Movie Subtitles (`.srt` for VLC)**: Simple 3-step workflow with automatic `<video-name>-<language>.srt` naming that auto-loads in VLC Media Player.
- **Video Editing Subtitles (`.ass`)**: Styled subtitles with custom `.ttf`/`.otf` font uploads, sizing, colors, outlines, shadows, 9-point placement, `16:9` / `9:16` preview, and full manual cue & timestamp editing.
- **Built-In Consistency Checker & Auto-Fix**: Detects and fixes overlapping timestamps, invalid durations, line wrapping, and numbering in one click.
- **Broad PC & Laptop Compatibility**: Runs on standard CPUs (`int8`) and automatically accelerates on NVIDIA CUDA GPUs (`float16`) when available, with bundled FFmpeg (`PyAV`)—no separate FFmpeg installation required.

---

## Quick Start

1. Download and extract the latest **Subtitle Generator** build from this Google Drive folder.
2. Launch `SubtitleGenerator.exe`.
3. **First-Run Model Setup**: The app will inspect your device's free storage, graphics, and RAM, recommend the safest initial speech model (`Tiny`, `Base`, `Small`, or `Medium`), and download it once for permanent offline use.
4. Pick your **Video Folder** and **Subtitle Output Folder**, go to **ADD**, select your `.mkv` or `.mp4` file, and click **Create Subtitles**.

---

## Testing Status & Known Limitations

- **Movie Subtitle Parsing (`.srt`)**: Tested, though some transcription and timing inaccuracies still exist.
- **Video Editing (`.ass`)**: Currently untested and may behave unexpectedly or produce inaccurate results.

---

## Safe & Isolated Uninstall

You can manage downloaded AI models, clear cache, or completely uninstall **Subtitle Generator** anytime from **ABOUT → Installation & Uninstallation**. Uninstalling only removes Subtitle Generator's own app data and downloaded models—your movies, generated `.srt`/`.ass` subtitles, VLC Media Player, and any pre-existing software on your PC are never touched.

---

## Creator

**Prince Amorsolo C. Remo / Oeubx** — PUPQC BSIT Student  
- **GitHub:** https://github.com/Oeubx  
- **LinkedIn:** https://www.linkedin.com/in/pacremo/  
- **X / Twitter:** https://x.com/oeubx_nswer  
- **Email:** princeamorsolocremo@gmail.com
