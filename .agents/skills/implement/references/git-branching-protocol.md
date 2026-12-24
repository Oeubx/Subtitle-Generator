# Git Branching Protocol

Loaded in Phase 2. All commands are read-only or branch-creating; none touch the index.

## 1. Inspect State

```bash
git rev-parse --is-inside-work-tree
git branch --show-current
git status --porcelain
git diff --cached --name-only
```

A non-empty `git diff --cached --name-only` means the user has pre-staged work. Stop and ask; never mix or unstage it.

## 2. Resolve the Base Branch

For each name in `base_branch_priority` (`development`, `develop`, `dev`), in order:

```bash
git show-ref --verify --quiet refs/heads/<name>
git show-ref --verify --quiet refs/remotes/origin/<name>
```

The first name found locally or on `origin` wins. On PowerShell 5.1 do not chain with `&&`; run each command and check `$LASTEXITCODE`.

### Missing integration branch

If no candidate exists, stop and ask:

> No `development` branch was found (only `main`). Should I create `development` from `main` first and cut `<prefix>/<slug>` from it, or branch directly off `main`?

Do not choose for the user. If they choose creation: `git checkout -b development main`.

## 3. Sync

```bash
git checkout <base>
git fetch origin <base>
git pull --ff-only origin <base>
```

- Skip fetch/pull when `sync_remote_before_branch` is false, there is no `origin`, the base has no remote counterpart, or the user passed `--no-pull`.
- If `--ff-only` fails because local `<base>` diverged, stop and report. Never merge or rebase automatically.

## 4. Dirty Working Tree

| Policy | Behavior |
| :--- | :--- |
| `ask` | Describe the dirty files and ask: stash, abort, or continue on the current branch. |
| `stash-and-pop` | `git stash push -u`, switch and create the branch, then `git stash pop`. On pop conflicts, stop and report. |
| `abort` | Refuse to run until the tree is clean. |

## 5. Create the Working Branch

```bash
git checkout -b <prefix>/<slug>
```

- Prefixes: `feature`, `fix`, `docs` (plus `feat`, `refactor`, `chore` only on explicit request).
- If `<prefix>/<slug>` already exists, append `-v2` or ask before reusing it.

## 6. Idempotent Re-Entry

If the current branch is already a `feature|fix|docs/*` branch matching this plan (for example after a clarification), stay on it. Do not switch back to the base, which would strand existing unstaged work.

## 7. Deletes and Renames Without Staging

`git rm` and `git mv` stage changes, so never use them.

- **Delete:** remove the file with filesystem tools. Result: ` D <file>`.
- **Rename/move:** write the new path, then delete the old path. Result: ` D <old>` and `?? <new>`.
