---
name: backlog-specs
description: Scaffold, index, and maintain docs/backlogs/ with a canonical COMMIT_REFERENCE.md where every [<ABBR>-M#-F#] code links directly to its module README.md and feature specification .md file. Use when initializing backlogs, adding modules or features, or auditing backlog documentation links.
---

# `backlog-specs`

Maintain a structured `docs/backlogs/` catalog so every backlog code (`<ABBR>-M#-F#`) is backed by and linked directly to its module `README.md` and feature specification `.md` document.

---

## Phase 0: Stateful Pre-Flight Configuration

Before mutating `docs/backlogs/`, resolve configuration in two tiers:
1. **Workspace Override (Highest Priority):** `<project-root>/.agents/git-delivery.config.json`
2. **Installed Skill Fallback:** `<git-delivery-root>/config/git-delivery.default.json`

### First-Run / Reset Check (`last_updated == "DEFAULT"`)
If `last_updated` is `"DEFAULT"` (or the user explicitly asks to edit/reset config):
1. Derive a suggested 3–4 character uppercase consonant-compressed abbreviation from the repository folder name:
   - Strip common suffixes (`_Backend`, `_Frontend`, `-api`, `-web`, `-service`) before compressing unless needed to disambiguate.
   - Keep the first letter and compress internal vowels (e.g., `TRACE_Backend` -> `TRC`, `API_GATEWAY` -> `GTW`).
2. **PAUSE** and prompt the user to confirm:
   - **Repository Abbreviation** (`<SUGGESTED_ABBR>` or custom 2–5 letter code)
   - **Unified PR Prefix** (`None` by default)
   - **Commit Subject Tense** (`imperative` default, or `past-tense`)
   - **Branching Model** (`[1] gitflow-3tier` default, or `[2] simple-main`)
3. Save confirmed preferences to `<project-root>/.agents/git-delivery.config.json` and stamp `last_updated` with the exact local date/time in `YYYY-MM-DD HH:mm:ss ±HH:mm` format.

### Subsequent Runs (`last_updated != "DEFAULT"`)
Do not block. Print a compact 1-line status banner and proceed:
> `git-delivery active | Abbr: <ABBR> | Tense: <tense> | Flow: <flow> | Last updated: <timestamp>`

---

## Supported Actions

### 1. Bootstrap (`init backlogs`)
1. Create `docs/backlogs/COMMIT_REFERENCE.md` from `templates/commit-reference.md`, substituting `{{PROJECT_NAME}}` and `{{ABBR}}`.
2. Create `docs/backlogs/module-0-infrastructure/README.md` from `templates/module-readme.md` for `M0` (Architecture, Setup & Governance).
3. Verify all relative links resolve.

### 2. Add Module (`add module M# <name>`)
1. Compute `<slug>` (lowercase kebab-case) and create `docs/backlogs/module-<n>-<slug>/README.md` from `templates/module-readme.md`.
2. Add a row to the **Module Legend** in `docs/backlogs/COMMIT_REFERENCE.md` linking to `[module-<n>-<slug>/](module-<n>-<slug>/)`.
3. Add a new module subsection under **Feature Code Index** in `docs/backlogs/COMMIT_REFERENCE.md` with the `M#-F0` maintenance row linking to `[README.md](module-<n>-<slug>/README.md)`.

### 3. Add Feature (`add feature <ABBR>-M#-F# <name>`)
1. Create `docs/backlogs/module-<n>-<slug>/<feature_slug>.md` from `templates/feature-spec.md`.
2. Add a row to `docs/backlogs/module-<n>-<slug>/README.md` pointing to `[<feature_slug>.md](<feature_slug>.md)`.
3. Add a row to `docs/backlogs/COMMIT_REFERENCE.md` pointing directly to `[<feature_slug>.md](module-<n>-<slug>/<feature_slug>.md)`.

### 4. Audit Links (`audit backlogs`)
1. Parse every `Specification Link` and `Directory Link` in `docs/backlogs/COMMIT_REFERENCE.md`.
2. Parse every `Documentation File` link in every `docs/backlogs/module-*/README.md`.
3. Verify every target `.md` file or directory exists on disk, and report any broken links, missing rows, or orphan codes.
