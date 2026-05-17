# Next prompt — after stage2_typed_contract_migration

Use this exact text as the next Claude CLI session's starting prompt.

---

# stage3_typed_contract_migration

This task is the natural follow-up to `stage2_typed_contract_migration`.
Stage 1 + Stage 2 now publish typed `StageResult` entries into
`PipelineRunResult.stages`. Stage 3 is the next stage that needs to
publish so `product_ready` can roll up Stage 3's optimization verdict
alongside Stage 1 and Stage 2.

Read first:

- CLAUDE.md
- docs/TESTING_RULES.md
- docs/TASK_LIFECYCLE.md
- docs/TEST_REALISM_STANDARD.md
- docs/PIPELINE_CONTRACTS.md
- docs/PROMPT_PATTERNS.md §2 "Implementation task"
- shared/types.py (StageResult / Verdict / PipelineRunResult — locked)
- agents/stage3_optimization/stage3_orchestrator.py (READ — modify in this task)
- orchestrator/pipeline_orchestrator.py (READ — orchestrator-side binding modifications belong here)
- runs/stage2_typed_contract_migration/RESULTS.md
- runs/stage2_typed_contract_migration/artifacts/claim_boundaries.md
- runs/orchestrator_reheal_loop_typed_binding/RESULTS.md (re-heal pattern still applies — Stage 3 runs inside the outer loop)

## Goal

Add a typed `StageResult` surface to `Stage3Result` (additive, default
None — legacy callers untouched). Populate it from
`Stage3Orchestrator.run()` based on sound optimization evidence:

- `compile_ok=True` is necessary but NOT sufficient for PASS.
- Stage 3 already runs an FEC hard gate on every transform — the typed
  verdict MUST reflect that FEC outcome:
    - FEC EQUIVALENT + compile_ok + non-empty optimized_code → PASS,
      Verdict.EQUIVALENT (with FEC evidence artifact).
    - FEC NOT_EQUIVALENT → FAIL, Verdict.NOT_EQUIVALENT
      (with CounterexampleRef).
    - FEC UNDETERMINED → UNDETERMINED.
    - exception → ERROR.
- compile_ok=False → ERROR.

Wire the orchestrator to append Stage 3's typed result into
`result.stages_typed` and aggregate into `pipeline_run_result`.

`product_ready` should reflect the worst typed status across Stage 1
AND Stage 2 AND Stage 3 once all three publish.

## Allowed files

- agents/stage3_optimization/stage3_orchestrator.py
- orchestrator/pipeline_orchestrator.py
- tests/unit/test_stage3_typed_contract.py (NEW)
- tests/integration/test_stage3_typed_contract.py (NEW)
- runs/stage3_typed_contract_migration/**

## Forbidden files

- shared/formal_equivalence.py (FEC engine — frozen)
- shared/types.py (locked contract layer)
- agents/stage1_healing/*, agents/stage2_verification/* (frozen — prior task surfaces)
- agents/timing/*, agents/stage4_physical/*
- foundation/*, kg/*, core/*, dashboard.py, cli.py

## Required tests (REALISM GATE — see docs/TEST_REALISM_STANDARD.md)

- `toy_unit` — at least 4 cases on Stage 3's typed surface (PASS, FAIL,
  UNDETERMINED, ERROR).
- `negative` — at least 2 cases where Stage 3 SHOULD surface FAIL or
  UNDETERMINED (FEC NEQ on optimized code; compile_ok=False).
- `mutation` — at least 1 case where the optimized RTL is
  behaviour-changing (Stage 3 MUST surface FAIL/NOT_EQUIVALENT, never
  PASS/EQUIVALENT — the FEC engine is the gate here).
- `regression` — pin the current "Stage 3 reports `compile_ok=True`
  without FEC against the healed input" miscount as a regression test.
- `artifact_inspection` — open `Stage3Result.optimized_code`, FEC
  artifacts, and the evidence list and assert their content matches
  the typed verdict.
- `real_inspired` — at least 1 cohort case on `tiny_counter` /
  `andgate`.
- `real_subset` — at least 1 integration case on a real upstream
  module (picorv32 small register or similar) end-to-end.

Required required tests (named):

1. **Unit.** Stage 3 publishes a typed `StageResult` with non-empty
   `evidence` whose status matches the FEC outcome.
2. **Unit.** A behaviour-changing optimization (FEC NEQ) MUST surface
   FAIL + Verdict.NOT_EQUIVALENT + CounterexampleRef.
3. **Unit (negative).** compile_ok=False → typed ERROR; orchestrator
   does NOT advance to Timing.
4. **Unit (mutation).** A mutation that the FEC engine catches MUST
   not surface PASS.
5. **Integration.** `tiny_counter` round-trip publishes Stage 3 typed
   result alongside Stage 1 and Stage 2;
   `pipeline_run_result.stages` has length ≥ 3.

## Required metrics (in
runs/stage3_typed_contract_migration/results/results.json)

- `stage3_typed_publish_rate` (target 1.0)
- `stage3_pass_rate` / `stage3_fail_rate` / `stage3_undetermined_rate`
- `false_equivalent_rate` (MUST be 0.0)
- `mean_runtime_s` / `p95_runtime_s` / `reproducibility`

## Required artifacts

- runs/stage3_typed_contract_migration/RESULTS.md
- runs/stage3_typed_contract_migration/results/results.json
- runs/stage3_typed_contract_migration/artifacts/claim_boundaries.md
- runs/stage3_typed_contract_migration/artifacts/changed_files.txt
- runs/stage3_typed_contract_migration/artifacts/allowed_files.txt
- runs/stage3_typed_contract_migration/artifacts/test_realism_summary.json
- runs/stage3_typed_contract_migration/artifacts/test_realism_summary.md
- runs/stage3_typed_contract_migration/logs/pytest_unit.log
- runs/stage3_typed_contract_migration/logs/pytest_integration.log
- runs/stage3_typed_contract_migration/logs/cohort.log
- runs/stage3_typed_contract_migration/logs/validation.log
- runs/stage3_typed_contract_migration/scripts/run_cohort.py
- runs/stage3_typed_contract_migration/prompts/next_prompt.md
- python scripts/validate_task_artifacts.py runs/stage3_typed_contract_migration (PASS)
- python scripts/validate_test_realism.py runs/stage3_typed_contract_migration (PASS)

## Done criteria

- `Stage3Result.stage_result: Optional[StageResult]` field exists,
  defaults to None, populated by `Stage3Orchestrator.run()`.
- Orchestrator appends Stage 3's typed result to
  `result.stages_typed` after Stage 3 runs.
- `PipelineRunResult.stages` carries entries for Stage 1, Stage 2,
  AND Stage 3 after a clean run.
- `product_ready` reflects the worst typed status across all three
  stages.
- All five required tests above pass; full unit + integration suites
  remain green (261+/0 unit baseline, 10+/0 integration baseline).
- `false_equivalent_rate = 0.0` on the cohort.
- The realism gate validator returns PASS.

## Final summary must answer

create stage3_typed_contract_migration_bundle.zip

1. files changed (paths, one per line)
2. commands run (copy-pasteable, in order)
3. tests run (what passed / what failed)
4. cohort metrics
5. blockers
6. bundle path (absolute) + SHA256
7. validation status (validate_task_artifacts.py + validate_test_realism.py)
8. readiness verdict (scoped to Stage 3 typed contract migration)
9. exact next prompt
