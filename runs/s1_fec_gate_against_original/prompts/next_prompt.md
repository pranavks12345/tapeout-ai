# orchestrator_s1_typed_binding

We are wiring the Stage 1 FEC gate that this task landed
(`apply_fec_gate_against_original` in
`agents/stage1_healing/stage1_orchestrator.py`) into
`orchestrator/pipeline_orchestrator.py`. The helper closes the
false-PASS hole at the type level; the orchestrator binding is what
makes the gate fire on every pipeline run.

Per [migration_plan.md row 6](../../pipeline_contract_lock/artifacts/migration_plan.md)
this is the next-highest-leverage Stage-1-adjacent work. (Row 6 is named
`orchestrator_budget_resume`; this task is the smaller orchestrator-side
slice that lands FIRST — the Stage 1 binding — to be followed by Budget
and ResumeState wiring.)

Read first:

- CLAUDE.md
- docs/TESTING_RULES.md
- docs/TASK_LIFECYCLE.md
- docs/PIPELINE_CONTRACTS.md
- docs/PROMPT_PATTERNS.md §2 "Implementation task"
- shared/types.py (StageResult / Verdict / PipelineRunResult — locked)
- runs/s1_fec_gate_against_original/RESULTS.md
- runs/s1_fec_gate_against_original/artifacts/claim_boundaries.md
- agents/stage1_healing/stage1_orchestrator.py
  (specifically: `apply_fec_gate_against_original` and the
  `Stage1Result.stage_result` field added by the previous task)
- orchestrator/pipeline_orchestrator.py (READ — modify in this task)

## Goal

After Stage 1 runs in the orchestrator, call
`apply_fec_gate_against_original(stage1_result, ...)` BEFORE handing
control to Stage 2. If the gate's typed `StageResult.status` is anything
other than `StageStatus.PASS`, the orchestrator MUST NOT advance to
Stage 2 — surface the typed verdict to the caller and stop.

## Allowed files

- orchestrator/pipeline_orchestrator.py
- tests/unit/test_orchestrator_s1_binding.py (NEW)
- tests/integration/test_orchestrator_s1_binding.py (NEW)
- runs/orchestrator_s1_typed_binding/**

## Forbidden files

- shared/formal_equivalence.py
- shared/types.py
- agents/stage1_healing/stage1_orchestrator.py
  (the helper landed in the previous task and must not change here)
- agents/stage2_verification/*, agents/stage3_optimization/*,
  agents/timing/*, agents/stage4_physical/*
- foundation/*, kg/*, core/*, dashboard.py, cli.py

## Required tests

1. **Unit.** Orchestrator with a stubbed Stage 1 result whose
   `stage_result.status == StageStatus.PASS` advances to Stage 2.
2. **Unit.** Orchestrator with a stubbed Stage 1 result whose
   `stage_result.status == StageStatus.FAIL` (NEQ) DOES NOT advance to
   Stage 2; the orchestrator-level verdict is `Verdict.NOT_EQUIVALENT`.
3. **Unit.** Orchestrator with `stage_result.status == StageStatus.UNDETERMINED`
   surfaces `final_verdict=UNDETERMINED + product_ready=False`. Never
   advance with `UNDETERMINED`.
4. **Negative.** Orchestrator with `timed_out=True` MUST set
   `PipelineRunResult.product_ready=False` and stop. Never PASS.
5. **Integration.** End-to-end on the smallest FSM fixture used by
   `tests/integration/test_s1_fec_gate.py` — orchestrator returns a
   `PipelineRunResult` whose `stages[0].verdict == EQUIVALENT` and
   `stages[0].evidence` includes an `EvidenceKind.FEC` artifact.

## Required metrics (in runs/orchestrator_s1_typed_binding/results/results.json)

- `gate_fire_rate`: fraction of orchestrator runs that invoked the gate
  (MUST be 1.0 on the cohort)
- `gate_short_circuit_rate`: fraction of orchestrator runs that stopped
  at the gate without advancing to Stage 2 (per cohort label)
- `false_equivalent_rate`: per the inherited contract — MUST be 0.0
- `mean_runtime_s` / `p95_runtime_s` / `reproducibility`

## Required artifacts

- runs/orchestrator_s1_typed_binding/RESULTS.md (with product-readiness verdict)
- runs/orchestrator_s1_typed_binding/results/results.json
- runs/orchestrator_s1_typed_binding/artifacts/claim_boundaries.md
- runs/orchestrator_s1_typed_binding/artifacts/changed_files.txt
- runs/orchestrator_s1_typed_binding/artifacts/allowed_files.txt
- runs/orchestrator_s1_typed_binding/logs/pytest_unit.log
- runs/orchestrator_s1_typed_binding/logs/pytest_integration.log
- runs/orchestrator_s1_typed_binding/logs/validation.log
- runs/orchestrator_s1_typed_binding/prompts/next_prompt.md
- python scripts/validate_task_artifacts.py runs/orchestrator_s1_typed_binding (PASS)
- python scripts/package_task_artifacts.py runs/orchestrator_s1_typed_binding

## Done criteria

- Orchestrator calls `apply_fec_gate_against_original` after every Stage 1
  invocation and gates Stage 2 entry on `stage_result.status == PASS`.
- All five tests above pass.
- `false_equivalent_rate = 0.0` inherited from the cohort.
- Full unit + integration suites still pass (228+ unit, 3+ integration).
- `RESULTS.md` carries a `product-readiness verdict` line.
- The legacy `Stage1Result.success` field is NOT used as a gate
  anywhere new — only `stage_result.status` is consulted.

## Final summary must answer
create orchestrator_s1_typed_binding_bundle.zip
1. files changed (paths, one per line)
2. commands run (copy-pasteable, in order)
3. tests run (what passed / what failed)
4. blockers
5. bundle path (absolute) + SHA256
6. validation status (PASS / FAIL from validate_task_artifacts.py)
7. readiness verdict (product-ready / not product-ready)
8. exact next prompt
