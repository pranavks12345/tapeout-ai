---
description: Step-by-step build plan for one stage. Produces sub-tasks each with allowed files + evidence + done criteria.
---

# /stage-build-plan <stage>

## What this does
Same as `/pipeline-plan <stage>` but scoped to a single stage: the goal is a sequence of small, atomic `runs/<task>/` tasks that move the stage from "today" to "designed-for".

## Read first
- `docs/RTL_TO_GDSII_PIPELINE.md` §"Stage <N>".
- `docs/AGENT_SYSTEM_DESIGN.md` (stage's agents).
- Stage code under `agents/<stage>/` (or `foundation/`).
- Existing run bundles under `runs/<task>/` for the same stage.

## Output required
- `runs/<task>/artifacts/stage_<n>_build_plan.md`:
  - Today: state of the stage (working / partial / missing).
  - Sub-task list (each: name, goal, allowed files, evidence, done criteria, next prompt).
  - Per-sub-task expected wall-clock + token cost.
- `runs/<task>/RESULTS.md` with claim boundaries.

## Forbidden
- Implementing.
- Bundling multiple stages into a single task.
- Skipping any sub-task's evidence requirement.
