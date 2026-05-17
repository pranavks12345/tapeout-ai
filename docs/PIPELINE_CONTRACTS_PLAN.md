# PIPELINE_CONTRACTS_PLAN.md

The cross-stage typed contract plan. Canonical version in [runs/deep_stage_technical_audit/artifacts/pipeline_contracts_plan.md](../runs/deep_stage_technical_audit/artifacts/pipeline_contracts_plan.md); this doc summarises and links.

**Scope.** Define typed `StageInputs / StageOutputs / StageRecord / RunState / Budget / MemoryEvent / ToolRunResult / ArtifactBundle / StructuredError / ClaimBoundary`. **No behaviour change** in the first task — types only.

**Why first.** Every other P0 fix (FEC gate, Stage 3 splice, Stage 4 truth policy, orchestrator resume, canonical bundle, memory Tier 0) reads or writes one of these types. Locking the contracts is the single highest-leverage move because it compounds.

---

## What's specified

See the canonical pipeline_contracts_plan.md for full dataclass definitions:

1. `FoundationOutput`
2. `HealingInput / HealingOutput`
3. `VerificationInput / VerificationOutput`
4. `OptimizationInput / OptimizationOutput`
5. `TimingInput / TimingOutput`
6. `PhysicalInput / PhysicalOutput`
7. `MemoryEvent` (Tier 0 JSONL line)
8. `AgentDecision`
9. `ToolRunResult`
10. `ArtifactBundle`
11. `PipelineRunState`
12. `FailureRecord` + `StructuredError`
13. `ClaimBoundary`

---

## First implementation task

**`pipeline_contract_lock`** (roadmap task 1).

Allowed files:
- `shared/types.py` (NEW; or split into `shared/contracts/{stage_io,run_state,memory,bundle,errors}.py`)
- `orchestrator/pipeline_orchestrator.py` (return both `PipelineResult` and `RunState` from `.run()`)
- `agents/stage1_healing/stage1_orchestrator.py` (return both `Stage1Result` and `HealingOutput`)
- `agents/stage2_verification/stage2_orchestrator.py` (same shape)
- `agents/stage3_optimization/stage3_orchestrator.py` (same shape)
- `agents/timing/timing_agent.py` (same shape)
- `agents/stage4_physical/stage4_orchestrator.py` (same shape)
- `tests/unit/test_pipeline_contracts.py` (NEW)
- `runs/pipeline_contract_lock/`

Forbidden: anything else. The point is to add the new shape **alongside** the old one and assert structural diff = 0.

Done criterion:
- Every dataclass round-trips JSON byte-identical (modulo timestamps).
- Every stage produces both legacy + typed object.
- `make forbidden-file-check` passes.
- `make validate-task` passes.
- `RESULTS.md` declares: types only, no behaviour change.

---

## What this plan is NOT

- Not a "rewrite the orchestrator" plan. (That's task 6 (`orchestrator_runstate_persist`) and task 18 (`orchestrator_budget_plumbing`), which depend on this one.)
- Not a behaviour change. If a stage's output number changes, the implementation is wrong.
- Not a "new agent" plan. No new agents land in this task.

Once locked, every subsequent task in the roadmap reads or writes these types cleanly.
