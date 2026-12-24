---
name: implement
description: >-
  Post-plan implementation workflow. Use when the user runs /implement or asks to implement an
  approved plan by branching off development into feature/, fix/ or docs/, writing all changes
  without staging or committing, running compiler/test/CI checks, auto-fixing regressions, and
  reporting either a change summary or error fix recommendations.
---

# implement

Turns an **approved plan** into **unstaged, uncommitted** working-tree changes on a fresh branch cut from `development`, verifies them, and reports.

## Non-Negotiable Guardrails

- Requires an approved `/plan` artifact or an explicit task spec. If neither exists, stop and ask the user to run `/plan` first.
- **Zero-Stage / Zero-Commit Lock.** NEVER run: `git add`, `git stage`, `git update-index`, `git commit`, `git rm`, `git mv`, `git push`, `git merge`, `git rebase`, `git cherry-pick`, `git reset --hard`, `git clean`, `git checkout -- .`.
- NEVER run `lint-staged` or husky hooks (they run `git add`). Call the underlying checkers directly.
- Deletions and renames are done on disk with filesystem tools only (they appear as ` D` / `??`).
- Never change architecture locked in the plan just to make a check pass; escalate it as an `E#` error.
- Allowed git: `status`, `branch`, `rev-parse`, `diff`, `fetch`, `checkout <base>`, `pull --ff-only`, `checkout -b`/`switch -c`, and `stash push -u`/`stash pop` only when the dirty-tree policy allows it.

## Phase 0 — Plan & Config Gate

1. Confirm the plan/spec exists (see guardrails).
2. Resolve config, first match wins: `<project-root>/.agents/implement.config.json`, then `config.json` next to this file.
3. If `last_updated` is `"DEFAULT"`: pause once and ask the user to confirm (a) integration base branch, (b) dirty-tree policy (`ask` / `stash-and-pop` / `abort`), (c) CI mirroring ON/OFF. Use the prompt in [report-templates.md](./references/report-templates.md). Save answers to `<project-root>/.agents/implement.config.json` with `last_updated` set to the local time `YYYY-MM-DD HH:mm:ss ±HH:mm`. Never edit the shipped `config.json`.
4. Otherwise print one banner line and continue: `implement active | Base: <branch> (pull: ON/OFF) | Dirty policy: <p> | CI mirror: ON/OFF | Last updated: <ts>`.
5. Config commands: `"implement config"` re-asks and restamps; `"set implement <setting> to <value>"` updates one value; `"reset implement config"` restores `"DEFAULT"`.

## Phase 1 — Plan Extraction & Branch Classification

1. Read the approved plan. Build an ordered checklist: types/schemas/config first, core logic second, wiring/tests third, deletions/renames last.
2. Collect the commands from the plan's Verification Plan.
3. Choose the branch prefix:
   - `feature/<slug>`: new functionality.
   - `fix/<slug>`: bug fixes, regressions, broken builds/tests.
   - `docs/<slug>`: documentation-only changes.
   - `feat`, `refactor`, `chore` only if the user or plan explicitly asks.
4. Slug: 2–5 lowercase hyphenated words, max 40 characters. Honor an explicit `branch:<name>` argument.

## Phase 2 — Sync `development` & Create Branch

Full command sequences and edge cases: [git-branching-protocol.md](./references/git-branching-protocol.md).

1. Run `git rev-parse --is-inside-work-tree`, `git branch --show-current`, `git status --porcelain`.
2. If `git diff --cached --name-only` is non-empty: **stop** and alert the user.
3. If already on a matching `feature|fix|docs/*` branch for this plan, stay on it (idempotent re-entry).
4. Apply the dirty-tree policy if the tree is dirty.
5. Resolve the base: first existing of `base_branch_priority` (local, then `origin`). If none exists, **stop and ask** whether to create `development` from `main` or branch off `main`. Never silently branch off `main`.
6. Check out the base; if `sync_remote_before_branch` and an upstream exists (and `--no-pull` is absent): `git fetch origin <base>` then `git pull --ff-only origin <base>`. If it cannot fast-forward, stop and report.
7. `git checkout -b <prefix>/<slug>`. If the name exists, append `-v2` or ask.

## Phase 3 — Unstaged Implementation

- Apply every checklist item in order using file tools only.
- Do not run formatters or tools that stage files. Keep edits within the plan's scope.
- Keep a running list of files created, modified, and deleted for the report.

## Phase 4 — Verify & Bounded Auto-Fix

Discovery of commands per stack and CI parsing: [ci-and-stack-verifiers.md](./references/ci-and-stack-verifiers.md).

Run in order, skipping layers that do not apply:

1. Compiler / typecheck.
2. Linter / static analysis (check mode only).
3. Tests, including the plan's Verification Plan commands.
4. If `mirror_github_actions_ci` is true: safe local equivalents of `.github/workflows/*.yml` `run:` steps (skip deploy, publish, secret-dependent, and push steps).

On any failure, classify it using [autofix-and-error-taxonomy.md](./references/autofix-and-error-taxonomy.md):

- **AF# (introduced regression, fixable within the plan):** fix on disk, log it, re-run the failing check and later layers. At most `max_autofix_cycles` (default 3).
- **E# (plan conflict, pre-existing failure, environment blocker, or retries exhausted):** stop changing code for that issue and record the command, `file:line`, root cause, and 1–2 concrete recommended fixes.

Final audit before reporting:

```bash
git status --short --branch
git diff --cached --name-only
```

Confirm the branch is correct, **zero files are staged**, and remove stray temporary artifacts you created.

## Phase 5 — Report

Use the exact templates in [report-templates.md](./references/report-templates.md).

- **Outcome A (no remaining errors):** branch, git state (N modified, M new, 0 staged, 0 committed), changes table, verification table, and an `AF#` table only if fixes were applied. End by telling the user to review and commit.
- **Outcome B (E# remain):** what was completed, the `E#` table with recommendations, and follow-up commands.

Follow-up commands:

- `"apply E1 Option A"` / `"apply E1, E2"`: apply unstaged, then re-run all verification.
- `"re-verify"`: re-run all checks.
- `"revert unstaged"`: discard unstaged edits on this branch after asking for confirmation.
