# pipeline_contracts_implementation_prompt.md

## Task

Implement `pipeline_contract_lock` (roadmap task 1): typed cross-stage contracts (`StageInputs / StageOutputs / StageRecord / RunState / Budget / MemoryEvent / FECGateResult / DRCResult / ArtifactBundle / StructuredError / ClaimBoundary`). **No behaviour change** — every stage returns both legacy + typed objects alongside each other.

Read first:
- [runs/deep_stage_technical_audit/artifacts/pipeline_contracts_plan.md](../artifacts/pipeline_contracts_plan.md) (canonical dataclass definitions)
- [docs/PIPELINE_CONTRACTS_PLAN.md](../../../docs/PIPELINE_CONTRACTS_PLAN.md)
- [docs/RTL_TO_GDSII_PIPELINE.md](../../../docs/RTL_TO_GDSII_PIPELINE.md) §"Stage contracts (typed)"
- [docs/ORCHESTRATOR_DESIGN.md](../../../docs/ORCHESTRATOR_DESIGN.md) §"RunState"
- [docs/TESTING_RULES.md](../../../docs/TESTING_RULES.md)

## Allowed files

- `shared/types.py` (NEW)  — or split into `shared/contracts/{stage_io,run_state,memory,bundle,errors}.py`.
- `orchestrator/pipeline_orchestrator.py` (signature additions only — return both `PipelineResult` and `RunState`).
- `agents/stage1_healing/stage1_orchestrator.py` (signature additions only — return both `Stage1Result` and `HealingOutput`).
- `agents/stage2_verification/stage2_orchestrator.py` (same shape).
- `agents/stage3_optimization/stage3_orchestrator.py` (same shape).
- `agents/timing/timing_agent.py` (same shape — return both `TimingResult` and `TimingOutput`).
- `agents/stage4_physical/stage4_orchestrator.py` (same shape).
- `tests/unit/test_pipeline_contracts.py` (NEW).
- `runs/pipeline_contract_lock/` (the run bundle).

## Forbidden files

Everything not listed above. No edits to `shared/formal_equivalence.py`, `shared/validation.py`, `shared/constraints.py`, `foundation/*`, `kg/*`, `core/*`, `dashboard.py`, `cli.py`, `report_generator.py`, `benchmarks/*`.

## Behaviour constraints

- **No behaviour change.** Every stage's output numbers, FEC verdicts, and side-effects are identical to today.
- The typed objects MUST mirror the legacy objects exactly (one-to-one field mapping where possible; surfaced fields preserved).
- Where the typed object adds a field that the legacy object doesn't have (e.g. `HealingOutput.fec_against_original`), the new field must be `Optional` with a sensible default (`None`).

## Required tests

1. **Unit.** Every dataclass round-trips JSON: `T.from_json(t.to_json()) == t` modulo timestamp-like fields (whitelist explicitly).
2. **Unit.** Every dataclass has explicit field defaults that survive an empty-input case.
3. **Unit.** `MemoryEvent`, `FECGateResult`, `DRCResult`, `LVSResult` round-trip on a hand-built fixture.
4. **Integration.** A smoke pipeline run (FSM4 or smallest FSM) produces both `PipelineResult` and `RunState`. **Structural diff = 0** between the two (every legacy field is reachable from the typed object).
5. **Reproducibility.** Same input → byte-identical `db.json` + `results.json` (modulo whitelisted timestamps).

## Required artifacts (per [docs/TASK_LIFECYCLE.md](../../../docs/TASK_LIFECYCLE.md))

- `runs/pipeline_contract_lock/RESULTS.md` (template from TESTING_RULES.md).
- `runs/pipeline_contract_lock/results/results.json` (8 metrics with `n/a` for non-verdict tasks + justification).
- `runs/pipeline_contract_lock/artifacts/typecheck.log` (mypy / pyright output).
- `runs/pipeline_contract_lock/artifacts/contracts.md` (the schema docs, generated or hand-written).
- `runs/pipeline_contract_lock/artifacts/changed_files.txt`.
- `runs/pipeline_contract_lock/artifacts/allowed_files.txt` (the list above).
- `runs/pipeline_contract_lock/claim_boundaries.md` (what works / what doesn't / what is unknown).
- `runs/pipeline_contract_lock/reproducer.sh` (one-line: re-run the smoke test).
- `runs/pipeline_contract_lock/prompts/next_prompt.md` (likely `s1_fec_gate_against_original`).

## Done criteria

- All five tests pass.
- `make forbidden-file-check TASK=pipeline_contract_lock` passes.
- `make validate-task TASK=pipeline_contract_lock` passes.
- `RESULTS.md` verdict: `product-ready (for a planning/types-only task)` — explicitly declared per [TESTING_RULES.md](../../../docs/TESTING_RULES.md) §6.

## Verdict gate

- This task does **not** produce a FEC verdict; the 8 FEC metrics are reported as `n/a` with the justification "types only, no behaviour change".
- The task **does** produce reproducibility evidence; that field must be `byte_identical`.

## Final bundle

`make package-task TASK=pipeline_contract_lock` produces `pipeline_contract_lock_bundle.zip`. Print path, size, SHA256.
