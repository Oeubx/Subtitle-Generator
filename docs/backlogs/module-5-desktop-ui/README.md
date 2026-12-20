# Module 5: Desktop UI — Home, View All, Add, Edit/Style, About & Theme

> **Module Code:** `SUBGEN-M5`  
> **Scope:** Minimalist plain white-and-black PySide6 desktop interface (Light & Dark modes) with complementary semantic accents strictly on necessary buttons, tailored for both basic movie watchers and video editors.

---

## Module Overview

Module 5 delivers the full user experience across 5 views and supporting dialogs:
1. **Plain White/Black Theme + Semantic Button Accents (`SUBGEN-M5-F0`)**:
   - Crisp Light (`#FFFFFF` / `#F5F5F5` / `#111111`) and Dark (`#111111` / `#1A1A1A` / `#F2F2F2`) QSS themes in `./src/subtitle_generator/ui/theme.py`.
   - Complementary semantic accents applied only to necessary buttons: Primary (`Create Subtitles`, `Save`), Success (`Open in VLC`, `All good ✓`), Warning (`issues found`), Destructive (`Delete`, `Remove`).
2. **Top Navigation Shell & First-Run Folder Setup (`SUBGEN-M5-F1`)**:
   - Default bar: `HOME | ADD | EDIT | ABOUT | [Folders] [?] [☀/☾]`.
   - On View All: `← BACK TO HOME | ADD | EDIT | ABOUT | [Folders] [?] [☀/☾]`.
   - First-run prompt for **Video Source Folder** and **Subtitle Output Folder** (plus `Save next to video (auto-loads in VLC)` toggle).
3. **Home & View All Screens (`SUBGEN-M5-F2`)**:
   - `HomeView` displays up to the **latest 3** subtitle files (`Movie` or `Editor` badge) + `MORE / VIEW ALL`.
   - `ViewAllView` displays the full searchable/filterable history with `← BACK TO HOME`.
4. **Add View — Two-Card Intent Selector (`SUBGEN-M5-F3`)**:
   - Top cards: **Movie Subtitles *(For VLC & Watching)*** vs **Video Editing *(For Creators & Editors)***.
   - 3-step flow: Pick Video (quick list from Video Folder / Browse / Import / Drop) -> Pick Language (`English (Default)` / `Original Video Language` / `Other Languages`) & Save Mode (`One File` vs `Multiple File-Languages`) -> Quality (`Fast` / `Balanced` / `Best Accuracy`) + Create -> Completion card (`Open in VLC` | `Edit Subtitles`).
5. **Edit View — Bond Paper + Right Zoom-In Inspector (`SUBGEN-M5-F4`)**:
   - Left pane: Scrollable **Bond Paper** document view with thick monochrome selection accent bar.
   - Right pane (`Cue` tab): Zoomed-in view of the clicked cue with exact timestamps + `Earlier (-0.1s)` / `Later (+0.1s)` nudges, text box, collapsible mini video preview, `Save`, `Retranscript`, `Check & Fix`, `Translate`, `Add/Split/Merge/Delete`, `Undo/Redo`, and `Open in VLC`.
6. **Video Editing Style Inspector (`SUBGEN-M5-F5`)**:
   - Right pane (`Style` tab): System font picker + **Upload Custom Font (`.ttf`/`.otf`)**, font size, bold/italic/underline, colors, outline, shadow, 9-point alignment grid, margins, **`16:9` vs `9:16`** live preview toggle, presets, and Global vs Per-Cue Override.
7. **Offline Pack Manager & Shortcuts (`SUBGEN-M5-F6`)**:
   - Offline Whisper model & Argos `.argosmodel` manager dialog + discreet `?` keyboard shortcuts cheat sheet.
8. **About View (`SUBGEN-M5-F7`)**:
   - Placeholder screen displaying app info, version, repository link, and creator socials/links from `./src/subtitle_generator/core/about_info.py`.

---

## Features & Backlog Items

| Commit Code | Feature | Primary Files |
| :--- | :--- | :--- |
| `SUBGEN-M5-F0` | Monochrome Theme & Button Accents | `./src/subtitle_generator/ui/theme.py` |
| `SUBGEN-M5-F1` | Navigation Shell & First-Run Folders | `./src/subtitle_generator/ui/main_window.py`, `./src/subtitle_generator/ui/dialogs.py` |
| `SUBGEN-M5-F2` | Home & View All Screens | `./src/subtitle_generator/ui/home_view.py`, `./src/subtitle_generator/ui/view_all_view.py` |
| `SUBGEN-M5-F3` | Add View (Movie vs Video Editing) | `./src/subtitle_generator/ui/add_view.py` |
| `SUBGEN-M5-F4` | Edit View (Bond Paper + Zoom-In Cue) | `./src/subtitle_generator/ui/edit_view.py` |
| `SUBGEN-M5-F5` | Video Editing Style Inspector | `./src/subtitle_generator/ui/edit_view.py` |
| `SUBGEN-M5-F6` | Pack Manager & Shortcuts Modal | `./src/subtitle_generator/ui/dialogs.py` |
| `SUBGEN-M5-F7` | About View (Placeholder) | `./src/subtitle_generator/ui/about_view.py`, `./src/subtitle_generator/core/about_info.py` |
