# Next prompt — after timing_typed_contract_migration

Use this exact text as the next Claude CLI session's starting prompt.

---

# stage4_typed_contract_migration

This task is the natural follow-up to `timing_typed_contract_migration`.
Stage 1 + Stage 2 + Stage 3 + Timing now publish typed `StageResult`
entries into `PipelineRunResult.stages`. Stage 4 (Physical Design) is
the last stage that needs to publish so `product_ready` can roll up
end-to-end across all five gates.

Read first:

- CLAUDE.md
- docs/TESTING_RULES.md
- docs/TASK_LIFECYCLE.md
- docs/TEST_REALISM_STANDARD.md
- docs/PIPELINE_CONTRACTS.md
- docs/PROMPT_PATTERNS.md §2 "Implementation task"
- shared/types.py (StageResult / Verdict / PipelineRunResult — locked)
- agents/stage4_physical/stage4_orchestrator.py (READ — modify in this task)
- orchestrator/pipeline_orchestrator.py (READ — `_run_stage4` binding
  modifications belong here)
- runs/timing_typed_contract_migration/RESULTS.md
- runs/timing_typed_contract_migration/artifacts/claim_boundaries.md
- runs/stage3_typed_contract_migration/RESULTS.md (Stage 3 pattern, one stage back)

## Goal

Add a typed `StageResult` surface to `Stage4Result` (additive, default
None — legacy callers untouched). Populate it from
`Stage4Orchestrator.run()` based on sound physical-design evidence:

- DRC clean + LVS clean + routing closed + GDS produced → PASS,
  Verdict.UNDETERMINED (Stage 4 is not formal — bias INCONCLUSIVE on
  PASS for the same reason as Timing).
- DRC violations OR LVS mismatch OR routing failure → FAIL,
  Verdict.UNDETERMINED.
- OpenROAD / Docker unavailable → ERROR.
- On macOS where DRC/LVS are SKIPPED (Linux-only paths), the typed
  surface MUST NOT silently surface PASS — surface UNDETERMINED with
  ClaimStrength.INCONCLUSIVE and a clear `next_recommended_action`
  pointing the user at a Linux host.
- Stage 4 exception → ERROR.

Wire the orchestrator's `_run_stage4` to append Stage 4's typed
result into `result.stages_typed` and aggregate into
`pipeline_run_result`.

`product_ready` should reflect the worst typed status across Stage 1,
Stage 2, Stage 3, Timing, AND Stage 4 once all five publish. Stage 4
PASS MUST NEVER claim Verdict.EQUIVALENT (physical layout is not
formal equivalence) — same rule as Timing.

## Allowed files

- agents/stage4_physical/stage4_orchestrator.py
- orchestrator/pipeline_orchestrator.py
- tests/unit/test_stage4_typed_contract.py (NEW)
- tests/integration/test_stage4_typed_contract.py (NEW)
- runs/stage4_typed_contract_migration/**

## Forbidden files

- shared/formal_equivalence.py (FEC engine — frozen)
- shared/types.py (locked contract layer)
- agents/stage1_healing/*, agents/stage2_verification/*,
  agents/stage3_optimization/*, agents/timing/* (frozen — prior task surfaces)
- foundation/*, kg/*, core/*, dashboard.py, cli.py

## Required tests (REALISM GATE — see docs/TEST_REALISM_STANDARD.md)

- `toy_unit` — at least 4 cases on Stage 4's typed surface
  (PASS / FAIL / ERROR / UNDETERMINED-when-DRC-skipped-on-macOS).
- `negative` — at least 2 cases (DRC violations; Docker missing).
- `regression` — pin the macOS "drc_clean inferred, not verified"
  case (CLAUDE.md §2 Reality Check, stage4_physical row) as a
  regression test that MUST surface UNDETERMINED, never PASS.
- `artifact_inspection` — open the GDS path + DRC report + LVS report
  on PASS; assert evidence content matches the typed verdict.
- `real_inspired` — at least 1 cohort case on a tiny FSM design.
- `real_subset` — at least 1 integration case on a real upstream
  module (small picorv32 / ibex submodule) end-to-end.

Required required tests (named):

1. **Unit.** Stage 4 publishes typed StageResult with non-empty
   evidence whose status matches the physical-design outcome.
2. **Unit (negative).** DRC violations → typed FAIL.
3. **Unit (negative).** OpenROAD / Docker unavailable → typed ERROR.
4. **Unit (regression).** macOS skip-DRC path MUST surface
   UNDETERMINED, never PASS.
5. **Integration.** `tiny_counter` round-trip publishes Stage 4 typed
   result alongside S1, S2, S3, Timing; `pipeline_run_result.stages`
   has length ≥ 5. End-to-end `product_ready=True` when all five
   stages PASS.
   
REAL RTL CORPUS GATE

Do not rely only on hand-written toy fixtures.

If a local real RTL corpus exists, run the task on a sampled batch of at least 10 files.

For each file, classify:
- file path
- origin
- language
- top module detection
- synthesizable_candidate
- requires_includes
- has_testbench_constructs
- can_parse
- can_compile
- can_synthesize
- can_run_stage
- final_status
- failure_reason

Do not count unsupported/non-synthesizable files as product success.

If fewer than N files reach the relevant stage, say so explicitly and set product_ready=false for broad claims.

Synthetic tests may isolate behavior, but real corpus tests determine readiness.
## Required metrics (in runs/stage4_typed_contract_migration/results/results.json)

- `stage4_typed_publish_rate` (target 1.0)
- `stage4_pass_rate` / `stage4_fail_rate` / `stage4_error_rate` /
  `stage4_undetermined_rate`
- `false_pass_rate` (MUST be 0.0)
- `false_equivalent_rate` (MUST be 0.0)
- `mean_runtime_s` / `p95_runtime_s` / `reproducibility`

## Required artifacts

- runs/stage4_typed_contract_migration/RESULTS.md
- runs/stage4_typed_contract_migration/results/results.json
- runs/stage4_typed_contract_migration/artifacts/claim_boundaries.md
- runs/stage4_typed_contract_migration/artifacts/changed_files.txt
- runs/stage4_typed_contract_migration/artifacts/allowed_files.txt
- runs/stage4_typed_contract_migration/artifacts/test_realism_summary.json
- runs/stage4_typed_contract_migration/artifacts/test_realism_summary.md
- runs/stage4_typed_contract_migration/logs/pytest_unit.log
- runs/stage4_typed_contract_migration/logs/pytest_integration.log
- runs/stage4_typed_contract_migration/logs/cohort.log
- runs/stage4_typed_contract_migration/logs/validation.log
- runs/stage4_typed_contract_migration/scripts/run_cohort.py
- runs/stage4_typed_contract_migration/prompts/next_prompt.md
- python scripts/validate_task_artifacts.py runs/stage4_typed_contract_migration (PASS)
- python scripts/validate_test_realism.py runs/stage4_typed_contract_migration (PASS)

## Done criteria

- `Stage4Result.stage_result: Optional[StageResult]` field exists,
  defaults to None, populated by `Stage4Orchestrator.run()`.
- Orchestrator's `_run_stage4` appends Stage 4's typed result into
  `result.stages_typed` after Stage 4 runs.
- `PipelineRunResult.stages` carries entries for Stage 1, Stage 2,
  Stage 3, Timing, AND Stage 4 after a clean run (length ≥ 5).
- `product_ready` reflects the worst typed status across all five
  published stages.
- All five required tests above pass; full unit + integration suites
  remain green (302+/0 unit baseline, 107+/0 integration baseline).
- `false_pass_rate = 0.0` and `false_equivalent_rate = 0.0` on the cohort.
- The realism gate validator returns PASS.

## Final summary must answer

create stage4_typed_contract_migration_bundle.zip

1. files changed (paths, one per line)
2. commands run (copy-pasteable, in order)
3. tests run (what passed / what failed)
4. cohort metrics
5. blockers
6. bundle path (absolute) + SHA256
7. validation status (validate_task_artifacts.py + validate_test_realism.py)
8. readiness verdict (scoped to Stage 4 typed contract migration)
9. exact next prompt
