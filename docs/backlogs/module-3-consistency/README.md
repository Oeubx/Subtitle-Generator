# Module 3: Subtitle Consistency Checker & Auto-Fix Engine

> **Module Code:** `SUBGEN-M3`  
> **Scope:** Full-file subtitle validation ("Re-read whole file") and one-click idempotent auto-fixing for timing, ordering, numbering, readability, and formatting consistency across both `.srt` and `.ass` documents.

---

## Module Overview

Module 3 powers the **Check & Fix Issues** workflow in `./src/subtitle_generator/core/consistency.py`:

| Rule ID | Check | Auto-Fix Behavior |
| :--- | :--- | :--- |
| `EMPTY_CUE` | Blank or whitespace-only text | Removes empty cue |
| `INVALID_TIMING` | `start_ms < 0` or `end_ms <= start_ms` | Clamps `start_ms >= 0`; assigns default duration |
| `OUT_OF_ORDER` | Cue starts earlier than previous cue | Sorts cues chronologically by `(start_ms, end_ms)` |
| `OVERLAP` | `cue[i].end_ms > cue[i+1].start_ms` | Trims `cue[i].end_ms` to `cue[i+1].start_ms - min_gap_ms` |
| `MIN_GAP` | Gap between adjacent cues `< 40ms` | Leaves a clean 40ms gap for VLC rendering |
| `DURATION_BOUNDS` | Duration `< 500ms` or `> 7000ms` | Clamps to readable bounds without causing overlaps |
| `LINE_WRAP` | Line exceeds `42` chars or `> 2` lines | Smart balanced word-wrapping |
| `READING_SPEED` | Exceeds `20` chars/sec (CPS) | Flags warning and extends end time into free gap when possible |
| `SEQUENCE_INDEX` | Indices not strictly `1..N` | Renumbers sequentially `1..N` |

Auto-fix preserves `SubtitleStyle` and per-cue overrides in Video Editing (`.ass`) documents and executes as a single undoable command (`Ctrl+Z`).

---

## Features & Backlog Items

| Commit Code | Feature | Primary Files |
| :--- | :--- | :--- |
| `SUBGEN-M3-F0` | Consistency Engine Maintenance | `./src/subtitle_generator/core/consistency.py` |
| `SUBGEN-M3-F1` | Full-File Consistency Validator | `./src/subtitle_generator/core/consistency.py` |
| `SUBGEN-M3-F2` | Idempotent Auto-Fixer | `./src/subtitle_generator/core/consistency.py` |
