---
description: Re-plan a stage or the whole pipeline from current state. Produces a stage contract + sequenced sub-tasks.
---

# /pipeline-plan [stage]

## What this does
Produces a detailed plan for either (a) one stage of the pipeline or (b) the whole pipeline. Output is a sequenced list of `runs/<task>/`-ready prompts, each with:

- task name
- goal
- allowed files
- evidence required
- expected artifacts
- "done" criteria
- the next prompt name

## Read first
- `docs/RTL_TO_GDSII_PIPELINE.md`
- `docs/ORCHESTRATOR_DESIGN.md`
- `docs/AGENT_SYSTEM_DESIGN.md`
- `docs/ORIGINAL_PIPELINE_EXECUTION_ROADMAP.md`
- Stage code under `agents/<stage>/` (or `foundation/` for Stage 0).

## Blast radius (allowed)
- `runs/<task>/**`

## Output required
- `runs/<task>/artifacts/pipeline_plan_<stage>.md` with the sequenced sub-task list.
- `runs/<task>/RESULTS.md` with claim boundaries (what your plan covers, what it does NOT).
- `runs/<task>/prompts/next_prompt.md` pointing at the first sub-task.

## Forbidden
- Implementing the plan.
- Editing implementation code.
- Skipping the "what does NOT work" section.
