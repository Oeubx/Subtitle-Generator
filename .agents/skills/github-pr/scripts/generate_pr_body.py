#!/usr/bin/env python3
"""Generate UTF-8 (no BOM) PR archive and body-only markdown files.

Usage:
    python generate_pr_body.py <config.json> <output_dir>

Expected JSON schema:
{
  "title": "feat(scope): summary [ABBR-M1-F1]",
  "overview": "2-3 sentence summary grounded in the diff.",
  "notable_changes": ["Evidence-backed bullet 1", "Evidence-backed bullet 2"],
  "related_backlogs": ["`ABBR-M1-F1` — Feature label"],
  "tests_run": ["pytest tests/"],
  "notes_for_reviewers": "Optional reviewer note or null/empty",
  "base_ref": "origin/development",
  "head_ref": "HEAD",
  "commits": ["abc1234 optional fallback commit line"]
}
"""

from __future__ import annotations

import datetime
import json
import subprocess
import sys
from pathlib import Path


def collect_commits(config: dict) -> list[str]:
    """Collect commit lines via git log when base_ref/head_ref are provided."""
    base_ref = config.get("base_ref")
    head_ref = config.get("head_ref")
    if base_ref and head_ref:
        cmd = ["git", "log", "--reverse", "--oneline", f"{base_ref}..{head_ref}"]
        result = subprocess.run(
            cmd,
            capture_output=True,
            text=True,
            encoding="utf-8",
            check=False,
        )
        if result.returncode == 0 and result.stdout.strip():
            return [line.strip() for line in result.stdout.splitlines() if line.strip()]

    fallback = config.get("commits") or []
    return [str(item).strip() for item in fallback if str(item).strip()]


def format_commit_bullet(line: str) -> str:
    """Format a `short-sha subject` line as `- `short-sha` subject`."""
    parts = line.split(" ", 1)
    if len(parts) == 2:
        return f"- `{parts[0]}` {parts[1]}"
    return f"- `{line}`"


def render_body(config: dict, commits: list[str]) -> str:
    """Render the locked PR body contract (without leading # title)."""
    overview = str(config.get("overview", "")).strip()
    notable_changes = [str(x).strip() for x in config.get("notable_changes") or [] if str(x).strip()]
    related_backlogs = [str(x).strip() for x in config.get("related_backlogs") or [] if str(x).strip()]
    tests_run = [str(x).strip() for x in config.get("tests_run") or [] if str(x).strip()]
    notes = str(config.get("notes_for_reviewers") or "").strip()

    if not related_backlogs:
        related_backlogs = ["None identified"]
    if not tests_run:
        tests_run = ["No automated tests were run for this release PR."]

    sections: list[str] = [
        "## Overview",
        "",
        overview,
        "",
        "## Notable Changes",
        "",
        *[f"- {item}" for item in notable_changes],
        "",
        "## Related Backlogs",
        "",
        *[f"- {item}" for item in related_backlogs],
        "",
        "## Commits",
        "",
        *([format_commit_bullet(c) for c in commits] if commits else ["- None"]),
        "",
        "## Tests Run",
        "",
        *[f"- {item}" for item in tests_run],
    ]

    if notes:
        sections.extend(["", "## Notes For Reviewers", "", notes])

    return "\n".join(sections) + "\n"


def main(argv: list[str]) -> int:
    if len(argv) != 3:
        print("Usage: python generate_pr_body.py <config.json> <output_dir>", file=sys.stderr)
        return 2

    config_path = Path(argv[1])
    output_dir = Path(argv[2])

    with config_path.open("r", encoding="utf-8") as f:
        config = json.load(f)

    title = str(config.get("title", "")).strip()
    if not title:
        print("Error: 'title' is required in config JSON.", file=sys.stderr)
        return 1

    commits = collect_commits(config)
    body = render_body(config, commits)
    archive = f"# {title}\n\n{body}"

    output_dir.mkdir(parents=True, exist_ok=True)
    stamp = datetime.datetime.now().strftime("%Y_%m_%d_%H%M%S")
    archive_path = output_dir / f"{stamp}.md"
    body_path = output_dir / f"{stamp}-body.md"

    # Strictly UTF-8 without BOM
    archive_path.write_text(archive, encoding="utf-8", newline="\n")
    body_path.write_text(body, encoding="utf-8", newline="\n")

    print(f"ARCHIVE={archive_path}")
    print(f"BODY={body_path}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main(sys.argv))
