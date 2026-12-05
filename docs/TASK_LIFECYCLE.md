# TASK_LIFECYCLE.md — the standard lifecycle of a serious task

Every non-trivial Claude CLI task in this repo follows the same shape.
The point is not bureaucracy — it is so that future sessions, future
contributors, and the founder reviewing a stale branch can all answer
the same three questions in under a minute:

1. What did this task try to do?
2. What evidence is behind the result?
3. What is the next prompt?

This document is binding. It is referenced from [CLAUDE.md](../CLAUDE.md),
[docs/TESTING_RULES.md](TESTING_RULES.md), and every command in
[.claude/commands/](../.claude/commands/).

---

## Lifecycle (18 steps)

A task is one branch, one worktree, one Claude session, one bundle.

| # | Step | Tool / script |
|---|---|---|
| 1 | create a worktree | `scripts/bootstrap_worktree.sh <branch> <dir>` |
| 2 | start a fresh Claude CLI session in that worktree | (manual) |
| 3 | read required docs | CLAUDE.md, TESTING_RULES.md, this doc, PARALLEL_WORKFLOW.md, the closest match in PROMPT_PATTERNS.md |
| 4 | create the task skeleton | `python scripts/create_task_skeleton.py <task_name>` |
| 5 | declare allowed/forbidden files in `RESULTS.md` | (manual, drives `check_forbidden_files.py`) |
| 6 | run baseline tests | `python3 -m pytest tests/unit -q` and any task-relevant benchmarks |
| 7 | implement / audit / benchmark | (the actual work) |
| 8 | run unit tests | `python3 -m pytest tests/unit -q` |
| 9 | run integration tests | `python3 -m pytest tests/integration -q` (or task subset) |
| 10 | run task eval | the task's own runner under `runs/<task>/scripts/` if relevant |
| 11 | write `RESULTS.md` | use template in TESTING_RULES.md §4 + skeleton from step 4 |
| 12 | write `results/results.json` | required metrics from eval-harness skill |
| 13 | write `artifacts/claim_boundaries.md` | per docs/CLAIM_BOUNDARY_STANDARD.md |
| 14 | extract changed files | `python scripts/extract_changed_files.py --base main --output runs/<task>/artifacts/changed_files.txt` |
| 15 | validate artifacts | `python scripts/validate_task_artifacts.py runs/<task>` — must PASS |
| 16 | package bundle | `python scripts/package_task_artifacts.py runs/<task>` |
| 17 | generate next prompt | `runs/<task>/prompts/next_prompt.md` filled in |
| 18 | hand off the bundle | upload zip; cite the absolute path and SHA256 |

A task that skips any step must explicitly document why in `RESULTS.md`
under "Blockers" or "Failures".

---

## Done criteria

A task is **not complete** unless **all** of the following are true:

- [ ] required tests ran, or they were explicitly impossible (with reason in `RESULTS.md`)
- [ ] `runs/<task>/results/results.json` exists and parses as JSON
- [ ] `runs/<task>/RESULTS.md` contains a `product-readiness verdict` line
- [ ] `runs/<task>/artifacts/claim_boundaries.md` exists (or a like-named file under `artifacts/`)
- [ ] `runs/<task>/prompts/next_prompt.md` exists
- [ ] `python scripts/validate_task_artifacts.py runs/<task>` returns PASS
- [ ] either `bundles/<task>_bundle.zip` exists, or `RESULTS.md` documents the packaging failure

Default verdict on `RESULTS.md` is **not product-ready** unless every
TESTING_RULES.md §2 item is independently satisfied.

---

## Required directory layout

```
runs/<task_name>/
├── RESULTS.md
├── results/
│   └── results.json
├── artifacts/
│   ├── claim_boundaries.md
│   ├── changed_files.txt        (optional but recommended)
│   ├── allowed_files.txt        (optional; required if running check_forbidden_files.py)
│   ├── doc_index.txt            (optional; lists extra docs to bundle)
│   └── ...task-specific artifacts...
├── logs/
│   └── ...task-specific logs...
└── prompts/
    └── next_prompt.md
```

`scripts/create_task_skeleton.py <task>` generates this layout with
templated stubs in place.

---

## Anti-patterns this lifecycle is designed to prevent

- "Task is done because `pytest` exited 0." Not done until step 15.
- "I'll write `RESULTS.md` later." `RESULTS.md` is step 11, before
  packaging, not after.
- "Numbers from a one-off run." If they are not in `results.json`,
  they are not measured.
- "Bundle is in my Downloads folder." If it is not at the repo root with
  the canonical name `<task>_bundle.zip`, future sessions cannot find it.
- "I'll generate the next prompt when I know what's next." If you do not
  know the next prompt, the task is not finished — finish thinking first.

---

## When this lifecycle does *not* apply

A task that is genuinely trivial (one-line typo, doc rewording, single
README link) may skip the lifecycle entirely. In that case `RESULTS.md`
is replaced by a single-paragraph note in the commit message and the PR
body. The bar is: "would re-reading this PR in three months confuse
anyone?" If yes, run the full lifecycle anyway.

---

## See also

- [docs/TESTING_RULES.md](TESTING_RULES.md) — the eight-item required-evidence
  spec that drives the readiness verdict.
- [docs/PROMPT_PATTERNS.md](PROMPT_PATTERNS.md) — templates per task type.
- [docs/PARALLEL_WORKFLOW.md](PARALLEL_WORKFLOW.md) — when multiple tasks
  may run side-by-side.
- [docs/CLAIM_BOUNDARY_STANDARD.md](CLAIM_BOUNDARY_STANDARD.md) — what we
  are and are not allowed to claim from a task's evidence.
- [docs/CLAUDE_WORKFLOW_AUTOMATION.md](CLAUDE_WORKFLOW_AUTOMATION.md) —
  how the scripts fit together.
