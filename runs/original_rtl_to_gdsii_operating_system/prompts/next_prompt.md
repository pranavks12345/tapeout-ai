# next_prompt.md — pipeline_contract_lock

This is the **immediate next task** after the RTL-AUTOPILOT reset.

## Prompt to paste into the next Claude Code session

> You are continuing the RTL-AUTOPILOT reset. Read [CLAUDE.md](../../../CLAUDE.md), [docs/CLAUDE_ORIGINAL_PIPELINE_OS.md](../../../docs/CLAUDE_ORIGINAL_PIPELINE_OS.md), [docs/RTL_TO_GDSII_PIPELINE.md](../../../docs/RTL_TO_GDSII_PIPELINE.md), [docs/ORCHESTRATOR_DESIGN.md](../../../docs/ORCHESTRATOR_DESIGN.md), and [docs/ORIGINAL_PIPELINE_EXECUTION_ROADMAP.md](../../../docs/ORIGINAL_PIPELINE_EXECUTION_ROADMAP.md) first.
>
> Your task is **`pipeline_contract_lock`**. Goal: introduce typed `StageInputs`, `StageOutputs`, `StageRecord`, `RunState`, `Budget`, `MemoryLayer` dataclasses as a **read-only contract** the pipeline can return *alongside* today's `PipelineResult` + per-stage `Stage<N>Result`. **No behavior changes.** Types only.
>
> Allowed files:
> - `shared/types.py` (NEW) or `shared/contracts/` (NEW package)
> - `orchestrator/pipeline_orchestrator.py` (import + populate the typed objects; preserve `PipelineResult`)
> - `agents/stage<N>_*/stage<N>_orchestrator.py` (return typed `StageOutputs` *alongside* `Stage<N>Result`)
> - `tests/unit/test_pipeline_contracts.py` (NEW)
> - `runs/pipeline_contract_lock/**`
>
> Forbidden:
> - Any behavioral change.
> - Touching `shared/formal_equivalence.py`.
> - Touching `dashboard.py`, `cli.py`, `kg/`, `core/`, `foundation/` (read-only OK; write-edit forbidden).
> - Removing or renaming any existing public symbol.
>
> Lifecycle: follow [docs/TASK_LIFECYCLE.md](../../../docs/TASK_LIFECYCLE.md) (18 steps). Run baseline tests; implement types; round-trip tests; lifecycle artifacts; package.
>
> Evidence required:
> - Unit: every dataclass round-trips JSON (save/load).
> - Integration: running the pipeline on a small FSM (e.g. FSM4) produces both `PipelineResult` and `RunState`; their fields agree (structural diff = 0).
> - Reproducibility: re-run; both byte-identical (modulo timestamps).
>
> Done criterion: `make validate-task TASK=pipeline_contract_lock` PASS; `make forbidden-file-check TASK=pipeline_contract_lock` PASS; bundle ready; `prompts/next_prompt.md` points at `stage1_build_prompt.md` (Stage 1 FEC gate against original).

## Why this task first

- Unblocks every downstream task (typed inputs/outputs + RunState + Budget all assumed by week 1–week 14 tasks).
- Zero behavioral change → safe to land first.
- Tests are tractable in one session.
- Forces the team to agree on contracts *before* refactoring.

## Reference

- [docs/RTL_TO_GDSII_PIPELINE.md §"Stage contracts (typed)"](../../../docs/RTL_TO_GDSII_PIPELINE.md)
- [docs/ORCHESTRATOR_DESIGN.md §"RunState"](../../../docs/ORCHESTRATOR_DESIGN.md)
- [docs/ORIGINAL_PIPELINE_EXECUTION_ROADMAP.md §"Immediate next task"](../../../docs/ORIGINAL_PIPELINE_EXECUTION_ROADMAP.md)
