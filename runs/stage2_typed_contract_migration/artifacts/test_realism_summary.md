# Test realism summary — stage2_typed_contract_migration

Anchored in [docs/TEST_REALISM_STANDARD.md](../../../docs/TEST_REALISM_STANDARD.md)
and [docs/TEST_REALISM_SUMMARY_TEMPLATE.md](../../../docs/TEST_REALISM_SUMMARY_TEMPLATE.md).

## What this task tested

Stage 2's new typed contract surface (`Stage2Result.stage_result:
Optional[StageResult]`) and the orchestrator's binding that appends
Stage 2's typed result to `PipelineResult.stages_typed` and rolls
`pipeline_run_result.product_ready` up across Stage 1 AND Stage 2.
The behaviour-changing claim is "Stage 2 publishes a typed
StageResult whose status follows sound-by-construction rules — never
PASS without coverage evidence."

## Surface and gate

- **Surface.** verification
- **Task kind.** implementation
- **Behavior-changing.** yes — adds a new gate (Stage 2 typed status)
  that the orchestrator consults before advancing to Stage 3.
- **Proof / FEC surface.** no — Stage 2 is sim/coverage, not formal.
  EQUIVALENT is reserved for Stage 1.

## Toy unit tests

- `tests/unit/test_stage2_typed_contract.py::test_pass_path_publishes_typed_stage_result_with_evidence`
- `tests/unit/test_stage2_typed_contract.py::test_undetermined_path_when_no_coverage_object`
- `tests/unit/test_stage2_typed_contract.py::test_orchestrator_appends_stage2_typed_result`
- `tests/unit/test_stage2_typed_contract.py::test_product_ready_reflects_worst_status_across_stages`
- `tests/unit/test_stage2_typed_contract.py::test_product_ready_true_when_all_published_stages_pass`
- `tests/unit/test_stage2_typed_contract.py::test_stage2_typed_publish_rate_is_one_for_every_run`

## Synthetic tests

- None — every case carries a typed `Stage2Result` shaped like a real
  Stage 2 run, never a synthetic-generator output.

## Real-inspired tests

- `tests/integration/test_stage2_typed_contract.py::test_stage2_publishes_typed_result_on_tiny_counter`
  drives the real `Stage2Orchestrator` against a tiny counter RTL
  through iverilog + Verilator + foundation enrichment.

## Real / real-subset tests

- `tests/integration/test_stage2_typed_contract.py::test_stage2_publishes_typed_result_on_picorv32_regs`
  runs the real Stage 2 against the `picorv32_regs` register-file
  module extracted verbatim from the picorv32 submodule.
- `tests/integration/test_stage2_typed_contract.py::test_pipeline_orchestrator_appends_both_stage1_and_stage2_typed`
  end-to-end pipeline orchestrator run on tiny_counter — Stage 1 stub
  PASS + REAL Stage 2 publisher + assertion that both stages appear
  in `pipeline_run_result.stages`.

## Negative tests

- `tests/unit/test_stage2_typed_contract.py::test_compile_ok_but_zero_coverage_surfaces_undetermined_not_pass`
  — legacy `success=True` + `coverage_data.overall=0.0` MUST surface
  UNDETERMINED, never PASS.
- `tests/unit/test_stage2_typed_contract.py::test_testbench_compile_failure_surfaces_typed_error`
  — testbench compile error → typed ERROR.
- `tests/unit/test_stage2_typed_contract.py::test_orchestrator_does_not_advance_to_stage3_on_stage2_error`
  — Stage 2 ERROR → orchestrator stops before Stage 3.

## Mutation tests

- `tests/unit/test_stage2_typed_contract.py::test_mutation_with_weak_evidence_never_surfaces_pass`
  A behaviour-changing RTL whose only Stage 2 evidence is 0% coverage
  MUST NOT surface PASS — Stage 2 has no proof engine, so the bound
  is "never PASS without coverage evidence". UNDETERMINED is the
  expected verdict; EQUIVALENT is forbidden.

## Regression tests

- `tests/unit/test_stage2_typed_contract.py::test_compile_ok_but_zero_coverage_surfaces_undetermined_not_pass`
  AND cohort case `03_regression_zero_coverage_undetermined` pin the
  existing "Stage 2 always reports `success=True` with
  `coverage_data.overall=0`" miscount as a regression. The cohort's
  `regression_safe_rate = 1.0` means the regression case did NOT
  surface PASS.

## Artifact inspection

- `tests/unit/test_stage2_typed_contract.py::test_typed_stage_result_evidence_kinds_match_what_was_observed`
  opens the `coverage_data` fields and the typed result's `evidence`
  list and asserts their content matches the typed verdict (PASS
  evidence is marked required-and-exists; UNDETERMINED evidence is
  marked required-but-not-met).

## Reproducibility runs

- 2 runs, byte-identical. Cohort harness writes `(case, status,
  verdict)` triples per case; the diff is empty across the two
  consecutive runs (see `logs/cohort.log` "Reproducibility:
  byte_identical").

## What was NOT tested

- Multi-module pipelines (picorv32 top, ibex). Today's cohort
  fixtures are single-module; the typed surface is the same shape on
  multi-module designs but real end-to-end runs there are still
  gated on Stage 1 multi-module top selection.
- Coverage thresholds OTHER than the 0.01 floor. The PASS path uses
  a flat threshold today; a per-design / per-config threshold is a
  follow-up task.
- Coverage measurement quality. The typed contract claims "coverage
  ≥ floor → PASS"; it does NOT claim the coverage number is correct.
  CLAUDE.md Reality Check §`stage2_verification` still flags coverage
  numbers as universally 0 in benchmark JSONs (a measurement
  limitation, not a contract limitation).

## Allowed claims after this task

- "Stage 2 publishes a typed `StageResult` on every invocation."
- "Stage 2 typed verdict is never EQUIVALENT (not a proof surface)."
- "compile-clean + 0% coverage no longer surfaces PASS at the typed
  contract layer."
- "Orchestrator does not advance to Stage 3 on a Stage 2 ERROR typed
  verdict."
- "`product_ready` rolls up the worst status across Stage 1 AND
  Stage 2."

## Forbidden claims after this task

- "Stage 2 measures coverage correctly." (measurement limitation,
  NOT closed by this task)
- "Stage 2 catches all behaviour-changing mutations." (it cannot —
  no formal engine; the contract only asserts it never PASSes on
  weak evidence)
- "End-to-end pipeline runs on picorv32 publish a typed result."
  (only single-module fixtures were exercised end-to-end through the
  full pipeline; picorv32_regs was exercised through Stage 2 alone.)

## Realism gate verdict

- **Self-assessed.** PASS
- **Validator output.** see
  `runs/stage2_typed_contract_migration/logs/validation.log`
