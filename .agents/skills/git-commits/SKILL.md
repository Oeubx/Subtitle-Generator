---
name: git-commits
description: Draft, review, or execute backlog-linked Conventional Commits using the repository's assigned abbreviation ([<ABBR>-M#-F#]), enforcing explicit user confirmation, UTF-8 without BOM, and secret safety. Use when drafting commit messages, staging changes, or committing work.
---

# `git-commits`

Draft, review, or execute backlog-linked Conventional Commits using the repository's configured abbreviation (`<ABBR>`).

---

## Phase 0: Stateful Pre-Flight Configuration

Before inspecting diffs or drafting commits, resolve configuration in two tiers:
1. **Workspace Override (Highest Priority):** `<project-root>/.agents/git-delivery.config.json`
2. **Installed Skill Fallback:** `<git-delivery-root>/config/git-delivery.default.json`

### First-Run / Reset Check (`last_updated == "DEFAULT"`)
If `last_updated` is `"DEFAULT"` (or the user explicitly asks to edit/reset config):
1. Derive a suggested 3–4 character uppercase consonant-compressed abbreviation from the repository folder name (strip `_Backend`, `_Frontend`, `-api`, `-web`, `-service` before compressing; e.g., `TRACE_Backend` -> `TRC`).
2. **PAUSE** and prompt the user to confirm:
   - **Repository Abbreviation** (`<SUGGESTED_ABBR>` or custom 2–5 letter code)
   - **Unified PR Prefix** (`None` by default)
   - **Commit Subject Tense** (`imperative` default, or `past-tense`)
   - **Branching Model** (`[1] gitflow-3tier` default, or `[2] simple-main`)
3. Save confirmed preferences to `<project-root>/.agents/git-delivery.config.json` with `last_updated` stamped as `YYYY-MM-DD HH:mm:ss ±HH:mm`.

### Subsequent Runs (`last_updated != "DEFAULT"`)
Do not block. Print a compact 1-line status banner and proceed:
> `git-delivery active | Abbr: <ABBR> | Tense: <tense> | Flow: <flow> | Last updated: <timestamp>`

---

## Commit Drafting & Execution Workflow

1. **Read Project Context:**
   - Read `AGENTS.md` (if present).
   - Read or search `docs/backlogs/COMMIT_REFERENCE.md` (using `backlog_reference_path` from config, falling back to `docs/backlogs/*Commit_Reference.md` if needed).
2. **Inspect Working Changes:**
   - Run `git status --short` and `git diff --stat` (and `git diff --cached --stat` if changes are staged).
3. **Map Changes to Backlog Code:**
   - Match the actual diff behavior to the corresponding `<ABBR>-M#-F#` feature code.
   - Use `<ABBR>-M0-F0` **only** for workspace governance, repo setup, or infra/skills maintenance — never default feature work to `F0`.
   - If multiple backlog codes apply, put the primary `<ABBR>-M#-F#` in the subject line and list secondary codes in a body bullet.
4. **Draft the Commit Message:**
   ```text
   <type>(<scope>): <concise summary> [<ABBR>-M#-F#]

   - <Change bullet 1 (use relative paths like ./src/... only)>
   - <Change bullet 2>
   ```
   - **Valid Types:** `feat`, `fix`, `docs`, `refactor`, `test`, `chore`, `ci`, `perf`, `style`, `revert`.
   - **Subject Tense:** Match `commit_tense` from config (`imperative`: `add`, `fix`; or `past-tense`: `added`, `fixed`).
   - **PR Repair Commits:** Use `fix(<scope>)` for lint, typecheck, or test-failure repairs on a PR branch; use `ci(<scope>)` only when CI workflow files change.

---

## Hard Safety Gates

1. **Explicit User Confirmation Required:**
   - **NEVER** execute `git commit` or `git push` automatically unless the user explicitly requested execution in chat.
   - Always present the drafted commit message and list of files to be staged, then wait for confirmation.
2. **UTF-8 Without BOM:**
   - When writing a commit message to a temporary file for `git commit -F`, write strictly as UTF-8 without BOM (in PowerShell: `[System.IO.File]::WriteAllText($path, $msg, [System.Text.UTF8Encoding]::new($false))`).
3. **Secret Shield:**
   - Never stage `.env*`, tokens, credentials, private keys, or unrelated user changes.
