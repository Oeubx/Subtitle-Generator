# Report Templates

Loaded in Phase 0 (first-run prompt, banner) and Phase 5 (reports). Replace `<placeholders>`.

## 1. First-Run Configuration Prompt (`last_updated == "DEFAULT"`)

````markdown
### `implement` — First-Run Project Configuration

Before branching and implementing your approved plan, please confirm your preferences for this repository (currently `DEFAULT`):

1. **Integration Base Branch** *(detected in repo: `<detected-branch>`)*:
   - `[1]` Auto-resolve `development` -> `develop` -> `dev` and sync via `git pull --ff-only` *(default)*
   - `[2]` Custom base branch name (for example `staging`)
   - `[3]` Local HEAD only (do not pull from `origin` before branching)
2. **Dirty Working-Tree Policy**:
   - `[A]` `ask` *(default)*
   - `[B]` `stash-and-pop`
   - `[C]` `abort`
3. **Local CI Mirroring**: `ON` *(default)* parses `.github/workflows/*.yml` and runs matching safe checks locally.

Reply with your choice (for example `"keep defaults"`, `"1, B, ON"`, or `"local only"`).
````

## 2. Active Config Banner (config already stamped)

```text
implement active | Base: development (pull: ON) | Dirty policy: ask | CI mirror: ON | Last updated: 2026-12-15 16:50:00 +08:00
```

## 3. Outcome A — Clean Verification

````markdown
### `/implement` Complete — Clean Verification

- **Branch:** `<prefix>/<slug>` *(branched off synced `<base>`)*
- **Git State:** `<N>` files modified, `<M>` new files untracked — **0 staged, 0 committed**

#### 1. Changes Summary
| Component / Area | File | Action | Summary of Changes |
|---|---|---|---|
| <area> | `<path>` | `[NEW]` / `[MODIFY]` / `[DELETE]` | <one-line summary> |

#### 2. Verification & CI Checks
| Layer | Check / Command | Source | Result |
|---|---|---|---|
| Compiler | `<command>` | `<manifest or workflow>` | PASS |
| Linter | `<command>` | `<source>` | PASS |
| Tests | `<command>` | `/plan` Verification Plan | PASS (<x>/<y>) |
| CI Mirror | `<command>` | `<workflow file>` | PASS / SKIPPED (<reason>) |

#### 3. Auto-Fixes Applied During Verification
| ID | Check That Caught It | File | Issue Encountered | Fix Applied |
|---|---|---|---|---|
| `AF1` | `<command>` | `<file:line>` | <issue> | <fix> |

> **Next Step:** Review your unstaged changes via `git diff` or your IDE, then stage and commit when satisfied.
````

Omit section 3 when no auto-fixes were needed.

## 4. Outcome B — Paused With Errors

````markdown
### `/implement` Paused — Verification Errors & Fix Recommendations

- **Branch:** `<prefix>/<slug>` *(branched off synced `<base>`)*
- **Git State:** `<N>` files modified — **0 staged, 0 committed**

#### 1. Implemented Changes & Auto-Fixes Completed
- <what was implemented>
- **Auto-Fixed (`AF1`):** <what and where>

#### 2. Unresolved Errors & Recommended Fixes
| ID | Category | Failing Check | Location | Error & Root Cause | Recommended Fix |
|---|---|---|---|---|---|
| `E1` | Plan Conflict / Pre-Existing / Environment / Exhausted Retries | `<command>` | `<file:line>` | <cause> | **Option A (Recommended):** <fix><br/>**Option B:** <alternative> |

#### Follow-Up Commands
- `"apply E1 Option A"` / `"apply E1, E2"`: apply the selected fix(es) unstaged and re-run all checks.
- `"re-verify"`: re-run compiler, test, and CI checks after a manual change.
- `"revert unstaged"`: discard unstaged edits on this branch *(asks confirmation first)*.
````
