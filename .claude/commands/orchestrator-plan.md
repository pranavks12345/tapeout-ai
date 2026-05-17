---
description: Spec orchestrator behavior for a scenario (retry, rollback, resume, budget, failure class). Planning-only.
---

# /orchestrator-plan <scenario>

## What this does
Specs a single orchestrator behavior (e.g. "resume after Stage 3 crash", "Stage 4 healing on routing congestion", "per-stage token budget overage").

## Read first
- `docs/ORCHESTRATOR_DESIGN.md`
- `orchestrator/pipeline_orchestrator.py` (current behavior).
- `orchestrator/interactive_controller.py` (checkpoint UX).

## Output required
- `runs/<task>/artifacts/orchestrator_<scenario>.md`:
  - Trigger (when this kicks in).
  - State at trigger (which `StageRecord`s exist, what their statuses are).
  - Action (the orchestrator's transition).
  - Persistence (what writes to `state.json`).
  - Recovery test (kill at trigger; resume; expected behavior).
  - Failure modes.
- `runs/<task>/RESULTS.md` with claim boundaries.
- `runs/<task>/prompts/next_prompt.md` = implementation prompt.

## Forbidden
- Implementing.
- Weakening the FEC gate to make a scenario resolve.
- Skipping the recovery test design.
