---
description: Decide the single best next task from current state. Reads the roadmap + recent runs.
---

# /next-step

## What this does
Returns the single highest-leverage task to run next, with its exact prompt.

## Read first
- `docs/ORIGINAL_PIPELINE_EXECUTION_ROADMAP.md`
- `runs/original_rtl_to_gdsii_operating_system/prompts/next_prompt.md`
- The 3 most recent `runs/<task>/RESULTS.md`s (status + blockers).
- `CLAUDE.md` §3 (priority order).

## Method
1. Read the roadmap's `immediate next task`.
2. Cross-check the recent runs' blockers — has anyone landed a precondition?
3. If a precondition is missing, pivot to that.
4. Emit:
   - the task name
   - the `allowed_files.txt`
   - the evidence required
   - the prompt verbatim

## Output required
Either:
- A pointer to an existing `runs/<task>/prompts/next_prompt.md`, OR
- A new `runs/next_step_<date>/artifacts/next_task.md` if no existing prompt fits.

## Forbidden
- Recommending two tasks.
- Recommending a task whose allowed-files overlap with another active task (use a worktree per [PARALLEL_WORKFLOW.md](../../docs/PARALLEL_WORKFLOW.md)).
- Recommending a task that requires a tool the pre-flight will reject.
