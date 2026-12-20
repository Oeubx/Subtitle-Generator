# Module 4: Strictly Offline Multi-Language Translation

> **Module Code:** `SUBGEN-M4`  
> **Scope:** 100% offline multi-language subtitle translation using `argostranslate` (`CTranslate2`), single-file vs multi-file-language export, and offline `.argosmodel` pack management.

---

## Module Overview

Module 4 enables the 3rd tier of the language workflow (**Translate to Other Languages**) completely offline:
1. **Offline Argos Translation Pipeline (`SUBGEN-M4-F1`)**:
   - Translates cue texts via `argostranslate` (supporting automatic pivot translation through English when needed) while strictly preserving timestamps, cue indices, line breaks, and `.ass` style metadata.
   - Supports **One File *(Default)*** or **Multiple File-Languages** (`<video-name>-english.srt`, `<video-name>-<other-language>.srt` / `.ass`).
2. **Offline Language Pack Management (`SUBGEN-M4-F2`)**:
   - Lists installed local packs with zero network calls.
   - Supports optional one-time download when online **and** direct local import of `.argosmodel` files from disk/USB for air-gapped machines.

---

## Features & Backlog Items

| Commit Code | Feature | Primary Files |
| :--- | :--- | :--- |
| `SUBGEN-M4-F0` | Translation Maintenance | `./src/subtitle_generator/services/translator.py` |
| `SUBGEN-M4-F1` | Offline Argos Translation Pipeline | `./src/subtitle_generator/services/translator.py` |
| `SUBGEN-M4-F2` | Offline Language Pack Management | `./src/subtitle_generator/services/translator.py`, `./src/subtitle_generator/ui/dialogs.py` |
