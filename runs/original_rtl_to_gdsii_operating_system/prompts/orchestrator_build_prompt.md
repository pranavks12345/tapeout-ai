# orchestrator_build_prompt.md — `orchestrator_runstate_persist`

Runs after `pipeline_contract_lock`.

## Prompt to paste into the next Claude Code session

> You are continuing the RTL-AUTOPILOT reset. Read [docs/ORCHESTRATOR_DESIGN.md](../../../docs/ORCHESTRATOR_DESIGN.md), [.claude/skills/flow-orchestration/SKILL.md](../../../.claude/skills/flow-orchestration/SKILL.md), [orchestrator/pipeline_orchestrator.py](../../../orchestrator/pipeline_orchestrator.py) first.
>
> Task: **`orchestrator_runstate_persist`**. Goal: write `state.json` atomically at every stage boundary; introduce `cli.py resume <runs/<task>>` that re-enters at the first `PENDING` stage.
>
> Allowed files:
> - `orchestrator/run_state.py` (NEW) — serialization of `RunState`
> - `orchestrator/pipeline_orchestrator.py` — write `state.json` after every stage transition (atomic temp+rename)
> - `cli.py` — `resume` subcommand
> - `tests/integration/test_resume.py` (NEW)
> - `runs/orchestrator_runstate_persist/**`
>
> Forbidden:
> - Touching stage internals (`agents/stage<N>_*/`).
> - Changing pipeline order or retry counts.
> - LangGraph / Temporal / external orchestrator adoption.
>
> Method:
> 1. After each stage returns, build `StageRecord` from `StageOutputs` (from `pipeline_contract_lock`).
> 2. Atomically write `runs/<task>/state.json` (temp + os.rename).
> 3. On `resume`, load `state.json`, validate `commit_sha`, find first `PENDING`, call `run(from_stage=<that>)`.
> 4. Idempotency: `StageRecord.inputs_digest` must be stable; resume skips OK stages whose digest matches.
>
> Evidence:
> - Test: run full pipeline; kill at each stage boundary; resume; final `results.json` byte-identical to a single-run.
> - 8 metrics not directly applicable (no verdict change), but include `reproducibility=byte_identical` and runtime overhead.
>
> Done criterion: full pipeline runs FSM cohort; kill+resume produces byte-identical `results.json`; `make validate-task` PASS.

## Why this task

- Today: any crash mid-pipeline costs everything. 30-min Stage 4 + crash = back to Stage 0.
- Unlocks budget plumbing (next: `orchestrator_budget_plumbing`).
- No behavior change for the happy path.
