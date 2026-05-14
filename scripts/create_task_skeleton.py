#!/usr/bin/env python3
"""Create a standard task skeleton under runs/<task_name>/.

Usage:
    python scripts/create_task_skeleton.py <task_name> [--force]

Layout produced:

    runs/<task_name>/
    |-- RESULTS.md
    |-- results/
    |   `-- results.json
    |-- artifacts/
    |   `-- claim_boundaries.md
    |-- logs/
    `-- prompts/
        `-- next_prompt.md

If runs/<task_name>/ already exists, refuse unless --force is passed.
"""
from __future__ import annotations

import argparse
import json
import sys
from datetime import datetime, timezone
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parents[1]

RESULTS_TEMPLATE = """# RESULTS.md — {task_name}

**Task.** <one-sentence statement of what this task set out to do>
**Author.** <model / session>
**Date.** {today}
**Commit.** <git sha at start of task>

## Objective

<what this task is trying to achieve, and why now>

## Context files

- CLAUDE.md
- docs/TESTING_RULES.md
- docs/TASK_LIFECYCLE.md
- <other docs read>

## Allowed files

```
<paths or glob patterns this task is allowed to touch>
```

## Forbidden files

```
<paths or glob patterns this task must NOT touch>
```

## Commands run

```bash
# exact, copy-pasteable, in order
```

## Tests run

| Case | Type | Input | Expected | Actual | Pass? |
|---|---|---|---|---|---|
| ... | unit | ... | ... | ... | ✓ / ✗ |
| ... | integration | ... | ... | ... | ✓ / ✗ |
| ... | real RTL | ... | ... | ... | ✓ / ✗ |
| ... | negative | ... | ... | ... | ✓ / ✗ |

## Metrics

| Metric | Value |
|---|---|
| false_equivalent_rate | n/a |
| false_not_equivalent_rate | n/a |
| undetermined_rate | n/a |
| timeout_rate | n/a |
| cex_extraction_success_rate | n/a |
| mean_runtime_s | n/a |
| p95_runtime_s | n/a |
| reproducibility | n/a |

## Claim boundaries

See [artifacts/claim_boundaries.md](artifacts/claim_boundaries.md).

- **What works.** <bullets>
- **What does not work.** <bullets>
- **What is unknown.** <bullets>

## Blockers

<anything that stopped progress or needs a user decision>

## Remaining risks

<known-unknowns — what could go wrong in production that this run did not exercise>

## Next recommended task

See [prompts/next_prompt.md](prompts/next_prompt.md).

## Product-readiness verdict

**not product-ready**

<explain why; this is the default until every TESTING_RULES.md §2 box is checked>
"""

CLAIM_BOUNDARIES_TEMPLATE = """# Claim boundaries — {task_name}

Anchored in docs/CLAIM_BOUNDARY_STANDARD.md and docs/TESTING_RULES.md.

## What this task *claims*

- <one bullet per claim, each traceable to a results.json path or a doc>

## What this task does **not** claim

- <bullets — the limits of the work>

## What is unknown

- <bullets — explicit known-unknowns>

## Evidence trail

| Claim | Evidence path |
|---|---|
| ... | runs/{task_name}/results/results.json |

## Allowed external claims after this task

- <bullets — the exact phrasing we can put in a doc / README / PR body>

## Forbidden external claims after this task

- <bullets — phrasings still not licensed by this task's evidence>
"""

NEXT_PROMPT_TEMPLATE = """# Next prompt — after {task_name}

Use this exact text as the next Claude CLI session's starting prompt.

---

<task_name_for_next_task>

IMPORTANT:
- Read CLAUDE.md, docs/TESTING_RULES.md, docs/TASK_LIFECYCLE.md first.
- Follow docs/PROMPT_PATTERNS.md for the closest matching pattern.

Context files:
- runs/{task_name}/RESULTS.md
- runs/{task_name}/results/results.json
- runs/{task_name}/artifacts/claim_boundaries.md

Allowed files:
- <list>

Forbidden files:
- <list>

Required commands (baseline):
- python scripts/create_task_skeleton.py <new_task_name>
- <pytest / benchmark commands>

Required artifacts:
- runs/<new_task_name>/RESULTS.md (with product-readiness verdict)
- runs/<new_task_name>/results/results.json (with required metrics)
- runs/<new_task_name>/artifacts/claim_boundaries.md
- runs/<new_task_name>/prompts/next_prompt.md
- runs/<new_task_name>/artifacts/changed_files.txt
- python scripts/validate_task_artifacts.py runs/<new_task_name> (PASS)
- python scripts/package_task_artifacts.py runs/<new_task_name>

Final summary must answer:
1. files changed
2. commands run
3. tests run
4. blockers
5. exact next prompt
"""

RESULTS_JSON_TEMPLATE = {
    "task_name": "",
    "created_at": "",
    "git_sha": None,
    "engine_version": None,
    "config": {},
    "metrics": {
        "false_equivalent_rate": None,
        "false_not_equivalent_rate": None,
        "undetermined_rate": None,
        "cex_extraction_success_rate": None,
        "timeout_rate": None,
        "mean_runtime_s": None,
        "p95_runtime_s": None,
        "repair_success_rate": None,
    },
    "cases": [],
    "readiness_verdict": "not product-ready",
    "claim_boundaries_path": "artifacts/claim_boundaries.md",
    "next_prompt_path": "prompts/next_prompt.md",
}


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("task_name", help="kebab- or snake_case task identifier")
    parser.add_argument(
        "--force",
        action="store_true",
        help="overwrite an existing run dir (refuses by default)",
    )
    parser.add_argument(
        "--runs-dir",
        default=str(REPO_ROOT / "runs"),
        help="base runs directory (default: <repo>/runs)",
    )
    args = parser.parse_args()

    task_name = args.task_name.strip()
    if not task_name or "/" in task_name or task_name.startswith("."):
        print(f"ERROR: invalid task name: {task_name!r}", file=sys.stderr)
        return 2

    run_dir = Path(args.runs_dir) / task_name
    if run_dir.exists() and not args.force:
        print(
            f"ERROR: run directory already exists: {run_dir}\n"
            f"       re-run with --force to overwrite (will keep existing files; "
            f"only fills in missing skeleton pieces).",
            file=sys.stderr,
        )
        return 2

    today = datetime.now(timezone.utc).strftime("%Y-%m-%d")

    (run_dir / "results").mkdir(parents=True, exist_ok=True)
    (run_dir / "artifacts").mkdir(parents=True, exist_ok=True)
    (run_dir / "logs").mkdir(parents=True, exist_ok=True)
    (run_dir / "prompts").mkdir(parents=True, exist_ok=True)

    files_written: list[Path] = []

    results_md = run_dir / "RESULTS.md"
    if not results_md.exists() or args.force:
        results_md.write_text(
            RESULTS_TEMPLATE.format(task_name=task_name, today=today)
        )
        files_written.append(results_md)

    results_json = run_dir / "results" / "results.json"
    if not results_json.exists() or args.force:
        payload = dict(RESULTS_JSON_TEMPLATE)
        payload["task_name"] = task_name
        payload["created_at"] = datetime.now(timezone.utc).isoformat()
        results_json.write_text(json.dumps(payload, indent=2) + "\n")
        files_written.append(results_json)

    claim_md = run_dir / "artifacts" / "claim_boundaries.md"
    if not claim_md.exists() or args.force:
        claim_md.write_text(CLAIM_BOUNDARIES_TEMPLATE.format(task_name=task_name))
        files_written.append(claim_md)

    next_prompt = run_dir / "prompts" / "next_prompt.md"
    if not next_prompt.exists() or args.force:
        next_prompt.write_text(NEXT_PROMPT_TEMPLATE.format(task_name=task_name))
        files_written.append(next_prompt)

    logs_keep = run_dir / "logs" / ".keep"
    if not logs_keep.exists():
        logs_keep.write_text("")
        files_written.append(logs_keep)

    print(f"created task skeleton at: {run_dir}")
    for f in files_written:
        print(f"  + {f.relative_to(REPO_ROOT)}")
    if not files_written:
        print("  (no files written — skeleton already in place; pass --force to overwrite)")
    print()
    print("next steps:")
    print(f"  1. fill in runs/{task_name}/RESULTS.md")
    print(f"  2. run your task; write logs to runs/{task_name}/logs/")
    print(f"  3. update runs/{task_name}/results/results.json")
    print(f"  4. python scripts/validate_task_artifacts.py runs/{task_name}")
    print(f"  5. python scripts/package_task_artifacts.py runs/{task_name}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
