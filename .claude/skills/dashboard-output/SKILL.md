---
name: dashboard-output
description: Per-run artifact bundle shape; what users actually need to see. Dashboard contract (read-only over the bundle).
---

# Skill: dashboard-output

## When to use
- A task adds, removes, or changes any artifact written by the pipeline.
- A task writes / modifies `RESULTS.md` or `results.json`.
- A task plans dashboard views.
- A task validates a bundle against the canonical shape.

## What to read first
- `docs/DASHBOARD_AND_OUTPUT_PLAN.md` (canonical bundle + dashboard contract + `results.json` schema).
- `scripts/{validate_task_artifacts,package_task_artifacts,task_status}.py`.
- An existing bundle (e.g. `runs/b9_followup_2_strict_timeout/`).

## What to produce
- `runs/<task>/RESULTS.md` (template in TESTING_RULES.md / TASK_LIFECYCLE.md).
- `runs/<task>/results/results.json` matching the schema in DASHBOARD_AND_OUTPUT_PLAN.md.
- `runs/<task>/artifacts/<stage>/manifest.json` per stage that ran.
- `runs/<task>/claim_boundaries.md`.
- `runs/<task>/reproducer.sh` that regenerates `results.json` byte-identically.
- `runs/<task>/artifacts/changed_files.txt` + `allowed_files.txt`.

## What not to do
- Do not write to `output/`, `outputs/`, or `test_output/` — these are pre-pivot dirs being replaced.
- Do not output a number that isn't traceable to a checked-in run log.
- Do not write `report.html` whose numbers diverge from `results.json` — the renderer reads `results.json` only.
- Do not infer `drc_clean=True` / `lvs_clean=True` under tool unavailability — surface `null` with reason.

## Evidence expected
- `make validate-task TASK=<task>` exits 0.
- `make task-status TASK=<task>` shows a coherent summary.
- `bash reproducer.sh` regenerates `results.json` byte-identically (modulo timestamps).
- Bundle is self-describing: every `manifest.json` lists files + SHA256s.
