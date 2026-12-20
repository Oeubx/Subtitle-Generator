---
name: git-commits
description: Drafts or executes backlog-linked Subtitle-Generator commit messages using the canonical SUBGEN backlog reference.
---

# Subtitle Generator Git Commit Skill

Use this skill when asked to draft, generate, review, or execute a commit for `Subtitle-Generator`.

## Required References

1. Read `./AGENTS.md` in this repository.
2. Read or search `./docs/backlogs/SUBGEN_Sprint_Backlogs_Commit_Reference.md`.

The backlog reference is the source of truth for the backlog code. Use the `SUBGEN-` prefix for commits (e.g., `SUBGEN-M0-F0` or `SUBGEN-M5-F4`).

## Workflow

1. Inspect changed files with `git status --short` and `git diff --stat`.
2. Map the implemented changes to the corresponding sprint feature code.
3. Draft one message using:

   ```text
   <type>(<scope>): <concise description in past-tense> [SUBGEN-M#-F#]

   - <Past-tense change bullet>
   - <Past-tense change bullet>
   ```

   Valid types: `feat`, `fix`, `docs`, `refactor`, `test`, `chore`, `ci`, `perf`, `style`, `revert`.
4. Keep all file paths relative (`./src/...`, `./docs/...`). Do not use absolute paths.
5. Provide a short, human-readable summary of the commit.

## Output And Commit Execution

- You MUST NOT execute `git commit`, `git push`, or open a pull request automatically unless the user has explicitly requested it in the chat.
- Always present the draft message/command and wait for confirmation.
- **UTF-8 Without BOM**: Always write commit files strictly as UTF-8 without BOM to prevent BOM corruption.
- Never commit private secrets, `.env.local`, local media files, downloaded AI model weights, or unrelated user changes.
