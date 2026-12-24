# Auto-Fix & Error Taxonomy

Loaded in Phase 4 whenever a check fails. Classify every failure before acting.

## 1. Bucket 1 — Introduced Regression (`AF1..AFN`)

A failure **caused by the new changes** that can be fixed **within the approved plan**.

Examples: syntax or type errors, missing imports, unused variables, lint violations, prop mismatches, or tests broken by the new code.

Procedure:

1. Confirm the cause is in files changed by this run (`git diff` boundary check).
2. Apply the smallest fix on disk (unstaged).
3. Log it as `AF#`: check that caught it, file:line, issue, fix applied.
4. Re-run the failing check and every later layer.
5. Stop after `max_autofix_cycles` (default 3). If it still fails, reclassify as `E#` (Exhausted Retry Budget).

## 2. Bucket 2 — Escalated Error (`E1..EN`)

Do not guess. Stop editing for that issue and report it with 1–2 concrete recommendations.

| Category | Criteria | Typical recommendation |
| :--- | :--- | :--- |
| Plan Conflict | The fix needs a change to an API, schema, or architectural choice locked in the plan. | Option A: update the test or expectation to match the plan. Option B: adjust the design with a flag or versioning. |
| Pre-Existing | The failure is in untouched code and also fails on the base branch. | Leave it out of this branch, or cut a separate `fix/<slug>` from `development`. |
| Environment Blocker | Missing secret or `.env`, no database or Docker daemon, missing binary, or network-gated dependency. | Provide the dependency or value, then reply `"re-verify"`. |
| Exhausted Retries | Still failing after the auto-fix budget. | Show the last attempt and the most likely root cause. |

To confirm a failure is pre-existing, compare the failing file with the diff (`git diff --name-only`). If the file is untouched, it is not an `AF#`.

## 3. Each `E#` Must Include

- Exact command run
- `file:line` (or the failing test name)
- Root cause in one or two sentences
- 1–2 recommended fixes, with a code or command snippet where useful, and the preferred one marked **(Recommended)**

## 4. Handling Follow-Ups

- `"apply E1 Option A"` / `"apply E1, E2"`: apply the chosen fix unstaged, then re-run all verification layers and re-check that nothing is staged.
- `"re-verify"`: re-run all checks without changing code.
- `"revert unstaged"`: ask for confirmation, then discard this branch's unstaged edits. Never run this without confirmation.

## 5. Principles

- Never weaken or delete a test, or change a locked contract, only to turn a check green.
- Never mark something `AF#` if the fix widens the plan's scope.
- Keep unrelated cleanup out of the branch.
