---
name: flow-orchestration
description: Stage scheduling, retry policy, checkpoint UX, healing-loop discipline for the RTL-AUTOPILOT orchestrator.
---

# Skill: flow-orchestration

## When to use
- A task changes the cross-stage flow in `orchestrator/pipeline_orchestrator.py`.
- A task adds a stage, removes a stage, or changes retry / budget / rollback semantics.
- A task adds resume-after-failure or `RunState` persistence.
- A task changes the per-stage checkpoint UX.

## What to read first
- `orchestrator/pipeline_orchestrator.py` (today's flow).
- `orchestrator/interactive_controller.py` (checkpoint UX).
- `docs/ORCHESTRATOR_DESIGN.md` (designed-for shape — `RunState`, `Budget`, `StageRecord`, failure classes).
- `docs/RTL_TO_GDSII_PIPELINE.md` §"Stage contracts (typed)".
- Each `Stage<N>Result` dataclass in `agents/stage<N>_*/stage<N>_orchestrator.py`.

## What to produce
- Updated orchestrator code respecting:
  - Typed `StageInputs` / `StageOutputs` / `StageRecord`.
  - Atomic per-stage artifact writes under `runs/<task>/artifacts/<stage>/`.
  - `state.json` write at every stage boundary.
  - Bounded retry per agent (compile / FEC / timing / DRC / LVS as evidence).
  - `Budget` plumbing (wall-clock + tokens).
  - Structured `StructuredError` instead of `result.errors: list[str]`.
- Tests for resume: kill at each stage boundary; ensure `resume` re-enters correctly.

## What not to do
- Do not introduce LangGraph / Temporal / Airflow without an explicit decision recorded in `TOOLCHAIN_PLAN.md`.
- Do not skip the FEC gate to make the outer healing loop terminate.
- Do not silently increase the outer-loop budget — surface "exhausted" honestly.
- Do not refactor stage internals as a side effect — keep this task's blast radius tight.

## Evidence expected
- All 8 pipeline-testing metrics for any FEC-touching change.
- Resume test: kill at each stage; resume produces byte-identical `results.json`.
- Failure-classification table populated.
- Budget overage hard-stops the stage and writes `TIMEOUT` to `StageRecord.status`.
