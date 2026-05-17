# Next prompt — after stage3_typed_contract_migration

Use this exact text as the next Claude CLI session's starting prompt.

---

# timing_typed_contract_migration

This task is the natural follow-up to `stage3_typed_contract_migration`.
Stage 1 + Stage 2 + Stage 3 now publish typed `StageResult` entries
into `PipelineRunResult.stages`. The Timing analysis stage
(`agents/timing/timing_agent.py`, run by the orchestrator between
Stage 3 and Stage 4) is the next stage that needs to publish so
`product_ready` can roll up the timing verdict alongside S1, S2, S3.

Read first:

- CLAUDE.md
- docs/TESTING_RULES.md
- docs/TASK_LIFECYCLE.md
- docs/TEST_REALISM_STANDARD.md
- docs/PIPELINE_CONTRACTS.md
- docs/PROMPT_PATTERNS.md §2 "Implementation task"
- shared/types.py (StageResult / Verdict / PipelineRunResult — locked)
- agents/timing/timing_agent.py (READ — modify in this task)
- orchestrator/pipeline_orchestrator.py (READ — `_run_timing` binding
  modifications belong here)
- runs/stage3_typed_contract_migration/RESULTS.md
- runs/stage3_typed_contract_migration/artifacts/claim_boundaries.md
- runs/stage2_typed_contract_migration/RESULTS.md (same pattern, one stage back)

## Goal

Add a typed `StageResult` surface to `TimingResult` (additive, default
None — legacy callers untouched). Populate it from
`TimingAgent.run()` based on sound timing evidence:

- `timing_passed=True` (WNS≥0, no setup/hold violations) + non-empty
  OpenSTA report + synthesized netlist exists → PASS, Verdict.UNDETERMINED
  (Timing is not a formal proof — bias INCONCLUSIVE on PASS).
- `timing_passed=False` (WNS<0) → FAIL, Verdict.UNDETERMINED.
- OpenSTA / Docker unavailable → ERROR (no timing claim possible).
- Timing exception → ERROR.

Wire the orchestrator's `_run_timing` to append the Timing typed
result into `result.stages_typed` and aggregate into
`pipeline_run_result`.

`product_ready` should reflect the worst typed status across Stage 1,
Stage 2, Stage 3, AND Timing once all four publish. Timing is the only
stage allowed to claim PASS with Verdict.UNDETERMINED — but it MUST
NEVER claim Verdict.EQUIVALENT (timing is not formal equivalence).

## Allowed files

- agents/timing/timing_agent.py
- orchestrator/pipeline_orchestrator.py
- tests/unit/test_timing_typed_contract.py (NEW)
- tests/integration/test_timing_typed_contract.py (NEW)
- runs/timing_typed_contract_migration/**

## Forbidden files

- shared/formal_equivalence.py (FEC engine — frozen)
- shared/types.py (locked contract layer)
- agents/stage1_healing/*, agents/stage2_verification/*,
  agents/stage3_optimization/* (frozen — prior task surfaces)
- agents/stage4_physical/*
- foundation/*, kg/*, core/*, dashboard.py, cli.py

## Required tests (REALISM GATE)

- `toy_unit` — at least 4 cases on Timing's typed surface
  (PASS / FAIL / ERROR / UNDETERMINED-when-Docker-skipped).
- `negative` — at least 2 cases (WNS<0; Docker missing).
- `regression` — pin "Timing reports WNS=0 freq=100MHz pass=True on
  designs Stage 4 disagrees with" as a regression case (CLAUDE.md §2
  Reality Check, agents/timing row).
- `artifact_inspection` — open the OpenSTA report log + synthesized
  netlist path on PASS; assert evidence content matches verdict.
- `real_inspired` — at least 1 cohort case on a small FSM design.
- `real_subset` — at least 1 integration case on a real upstream
  module (small picorv32 submodule or similar) end-to-end.

Required required tests (named):

1. **Unit.** Timing publishes typed StageResult with non-empty evidence
   whose status matches the timing outcome.
2. **Unit (negative).** WNS<0 → typed FAIL.
3. **Unit (negative).** OpenSTA / Docker unavailable → typed ERROR.
4. **Integration.** `tiny_counter` round-trip publishes Timing typed
   result alongside S1, S2, S3; `pipeline_run_result.stages` has
   length ≥ 4.
5. **Unit.** Timing typed PASS MUST NEVER carry Verdict.EQUIVALENT.

## Required metrics (in runs/timing_typed_contract_migration/results/results.json)

- `timing_typed_publish_rate` (target 1.0)
- `timing_pass_rate` / `timing_fail_rate` / `timing_error_rate`
- `false_pass_rate` (MUST be 0.0)
- `false_equivalent_rate` (MUST be 0.0)
- `mean_runtime_s` / `p95_runtime_s` / `reproducibility`

## Required artifacts

- runs/timing_typed_contract_migration/RESULTS.md
- runs/timing_typed_contract_migration/results/results.json
- runs/timing_typed_contract_migration/artifacts/claim_boundaries.md
- runs/timing_typed_contract_migration/artifacts/changed_files.txt
- runs/timing_typed_contract_migration/artifacts/allowed_files.txt
- runs/timing_typed_contract_migration/artifacts/test_realism_summary.json
- runs/timing_typed_contract_migration/artifacts/test_realism_summary.md
- runs/timing_typed_contract_migration/logs/pytest_unit.log
- runs/timing_typed_contract_migration/logs/pytest_integration.log
- runs/timing_typed_contract_migration/logs/cohort.log
- runs/timing_typed_contract_migration/logs/validation.log
- runs/timing_typed_contract_migration/scripts/run_cohort.py
- runs/timing_typed_contract_migration/prompts/next_prompt.md
- python scripts/validate_task_artifacts.py runs/timing_typed_contract_migration (PASS)
- python scripts/validate_test_realism.py runs/timing_typed_contract_migration (PASS)

## Done criteria

- `TimingResult.stage_result: Optional[StageResult]` field exists,
  defaults to None, populated by `TimingAgent.run()`.
- Orchestrator's `_run_timing` appends Timing's typed result into
  `result.stages_typed` after Timing runs.
- `PipelineRunResult.stages` carries entries for Stage 1, Stage 2,
  Stage 3, AND Timing after a clean run.
- `product_ready` reflects the worst typed status across all four
  published stages.
- All five required tests above pass; full unit + integration suites
  remain green (280+/0 unit baseline, 102+/0 integration baseline).
- `false_pass_rate = 0.0` and `false_equivalent_rate = 0.0` on the cohort.
- The realism gate validator returns PASS.

## Final summary must answer

create timing_typed_contract_migration_bundle.zip

1. files changed (paths, one per line)
2. commands run (copy-pasteable, in order)
3. tests run (what passed / what failed)
4. cohort metrics
5. blockers
6. bundle path (absolute) + SHA256
7. validation status (validate_task_artifacts.py + validate_test_realism.py)
8. readiness verdict (scoped to Timing typed contract migration)
9. exact next prompt
