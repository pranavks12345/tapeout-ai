# Next prompt — after orchestrator_reheal_loop_typed_binding

Use this exact text as the next Claude CLI session's starting prompt.

---

# stage2_typed_contract_migration

This task is the natural follow-up to `orchestrator_reheal_loop_typed_binding`.
Stage 1 is now fully on the typed FEC-gate contract (initial entry +
every outer-loop re-heal). Stage 2 is the next stage that needs to
publish a typed `StageResult` so `PipelineRunResult.stages` reflects
verification work, and so `product_ready` can roll up Stage 2's
verdict instead of being conservatively False whenever Stage 2 ran.

Read first:

- CLAUDE.md
- docs/TESTING_RULES.md
- docs/TASK_LIFECYCLE.md
- docs/TEST_REALISM_STANDARD.md
- docs/PIPELINE_CONTRACTS.md
- docs/PROMPT_PATTERNS.md §2 "Implementation task"
- shared/types.py (StageResult / Verdict / PipelineRunResult — locked)
- agents/stage2_verification/stage2_orchestrator.py (READ — modify in
  this task)
- orchestrator/pipeline_orchestrator.py (READ — orchestrator-side
  binding modifications belong here)
- runs/orchestrator_reheal_loop_typed_binding/RESULTS.md
- runs/orchestrator_reheal_loop_typed_binding/artifacts/claim_boundaries.md
- runs/orchestrator_s1_typed_binding/RESULTS.md (the pattern to mirror)

## Goal

Add a typed `StageResult` surface to `Stage2Result` (additive, default
None — legacy callers untouched). Populate it from
`Stage2Orchestrator.run()` based on whatever sound verification
evidence Stage 2 actually has today (compile-clean is NOT enough —
follow Rule R8 in TEST_REALISM_STANDARD.md). Wire the orchestrator to
append Stage 2's typed result into `result.stages_typed` and aggregate
into `pipeline_run_result`.

`product_ready` should reflect the worst typed status across Stage 1
AND Stage 2 once both publish.

## Allowed files

- agents/stage2_verification/stage2_orchestrator.py
- orchestrator/pipeline_orchestrator.py
- tests/unit/test_stage2_typed_contract.py (NEW)
- tests/integration/test_stage2_typed_contract.py (NEW)
- runs/stage2_typed_contract_migration/**

## Forbidden files

- shared/formal_equivalence.py (FEC engine — frozen)
- shared/types.py (locked contract layer)
- agents/stage1_healing/* (frozen — prior task's surface)
- agents/stage3_optimization/*, agents/timing/*, agents/stage4_physical/*
- foundation/*, kg/*, core/*, dashboard.py, cli.py

## Required tests (REALISM GATE — see docs/TEST_REALISM_STANDARD.md)

- `toy_unit` — at least 4 cases on Stage 2's typed surface (PASS path,
  FAIL path, UNDETERMINED, ERROR).
- `negative` — at least 2 cases where Stage 2 SHOULD surface FAIL or
  UNDETERMINED (e.g. coverage below threshold; testbench compile
  failure).
- `mutation` — at least 1 case where the verified RTL has a
  behaviour-changing mutation that Stage 2 must detect (or surface
  UNDETERMINED if its evidence is too weak — never PASS).
- `regression` — pin the current "Stage 2 always reports `success=True`
  with coverage_data.overall=0" miscount as a regression test.
- `artifact_inspection` — open `Stage2Result.testbench_code`,
  `coverage_data`, evidence list and assert their content matches the
  typed verdict.
- `real_inspired` — at least 1 cohort case on `tiny_counter` /
  `andgate` (same fixtures as prior tasks).
- `real_subset` — at least 1 integration case on a real upstream
  module (picorv32 small register or similar) end-to-end.

Required required tests (named):

1. **Unit.** Stage 2 publishes a typed `StageResult` with non-empty
   `evidence` whose status matches the verification outcome.
2. **Unit.** `compile_ok=True` but `coverage_data.overall=0.0` MUST
   surface `UNDETERMINED` (the current "success on no coverage" hole).
3. **Unit (negative).** Testbench compile failure → typed `ERROR`
   StageResult; orchestrator does NOT advance to Stage 3.
4. **Unit (mutation).** A behaviour-changing RTL → Stage 2's verified
   coverage / assertion check MUST not surface PASS without evidence.
5. **Integration.** `tiny_counter` round-trip publishes Stage 2 typed
   result alongside Stage 1's; `pipeline_run_result.stages` has length
   ≥ 2.

## Required metrics (in
runs/stage2_typed_contract_migration/results/results.json)

- `stage2_typed_publish_rate` — fraction of Stage 2 invocations that
  publish a typed StageResult (target 1.0)
- `stage2_pass_rate` / `stage2_fail_rate` /
  `stage2_undetermined_rate`
- `false_pass_rate` MUST be 0.0 (a `compile_ok=True + 0% coverage`
  case must NOT surface PASS)
- `mean_runtime_s` / `p95_runtime_s` / `reproducibility`

## Required artifacts

- runs/stage2_typed_contract_migration/RESULTS.md
- runs/stage2_typed_contract_migration/results/results.json
- runs/stage2_typed_contract_migration/artifacts/claim_boundaries.md
- runs/stage2_typed_contract_migration/artifacts/changed_files.txt
- runs/stage2_typed_contract_migration/artifacts/allowed_files.txt
- runs/stage2_typed_contract_migration/artifacts/test_realism_summary.json
- runs/stage2_typed_contract_migration/artifacts/test_realism_summary.md
- runs/stage2_typed_contract_migration/logs/pytest_unit.log
- runs/stage2_typed_contract_migration/logs/pytest_integration.log
- runs/stage2_typed_contract_migration/logs/cohort.log
- runs/stage2_typed_contract_migration/logs/validation.log
- runs/stage2_typed_contract_migration/scripts/run_cohort.py
- runs/stage2_typed_contract_migration/prompts/next_prompt.md
- python scripts/validate_task_artifacts.py runs/stage2_typed_contract_migration (PASS)
- python scripts/validate_test_realism.py runs/stage2_typed_contract_migration (PASS)

## Done criteria

- `Stage2Result.stage_result: Optional[StageResult]` field exists,
  defaults to None, populated by `Stage2Orchestrator.run()`.
- Orchestrator appends Stage 2's typed result to
  `result.stages_typed` after Stage 2 runs.
- `PipelineRunResult.stages` carries entries for BOTH Stage 1 and
  Stage 2 after a clean run.
- `product_ready` reflects the worst typed status across Stage 1 AND
  Stage 2.
- All five required tests above pass; full unit + integration suites
  remain green (249+/0 unit baseline, 7+/0 integration baseline).
- `false_pass_rate = 0.0` on the cohort.
- The realism gate validator returns PASS.

## Final summary must answer

create stage2_typed_contract_migration_bundle.zip

1. files changed (paths, one per line)
2. commands run (copy-pasteable, in order)
3. tests run (what passed / what failed)
4. cohort metrics
5. blockers
6. bundle path (absolute) + SHA256
7. validation status (validate_task_artifacts.py + validate_test_realism.py)
8. readiness verdict (scoped to Stage 2 typed contract migration)
9. exact next prompt
