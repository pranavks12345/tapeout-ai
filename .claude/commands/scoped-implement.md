---
description: Implement a single scoped change under runs/<task>/. Tight blast radius. Must produce evidence.
---

# /scoped-implement <task-name>

## What this does
Implements one task spec'd by a prior plan (`/pipeline-plan`, `/stage-build-plan`, `/agent-plan`, `/orchestrator-plan`, `/memory-plan`).

## Read first
- The plan doc under `runs/<plan-task>/artifacts/`.
- `CLAUDE.md` §4 (hard rules).
- `docs/TASK_LIFECYCLE.md` (18-step lifecycle).
- `docs/TESTING_RULES.md` (8 metrics + evidence requirements).

## Method (the 18-step lifecycle)
1. `make new-task TASK=<task-name>`.
2. Read the plan; declare `allowed_files.txt`.
3. `make forbidden-file-check TASK=<task-name>` (should fail until you've changed something — that's fine).
4. Baseline tests.
5. Implement the smallest possible change.
6. Tests pass.
7. `runs/<task>/RESULTS.md` + `results/results.json` + `claim_boundaries.md` + `changed_files.txt`.
8. `make validate-task TASK=<task-name>` → PASS.
9. `make forbidden-file-check TASK=<task-name>` → PASS.
10. `make package-task TASK=<task-name>`.

## Output required
The 18-step lifecycle done.

## Forbidden
- Touching files outside `allowed_files.txt`.
- Skipping tests.
- Shipping without `claim_boundaries.md`.
- Declaring "product-ready" without all 8 metrics.
