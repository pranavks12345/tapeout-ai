# Claim boundaries — timing_typed_contract_migration

Anchored in docs/CLAIM_BOUNDARY_STANDARD.md and docs/TESTING_RULES.md.

## What this task *claims*

- `TimingResult.stage_result: Optional[StageResult]` exists, defaults
  to `None`, and is populated by `TimingAgent.analyze()` on every
  invocation (success, partial, Docker-missing early return, PDK
  missing early return, synth failure, STA crash, agent exception).
  Evidence: `tests/unit/test_timing_typed_contract.py::test_pass_path_publishes_typed_stage_result_with_evidence`,
  `::test_timing_typed_publish_rate_is_one_when_attempted`.
- Timing's typed status follows sound-by-construction rules driven by
  legacy fields with the timing outcome as the source of truth:
    - sta_ran + WNS≥0 + no setup violations + synth passed → PASS +
      `Verdict.UNDETERMINED` + `ClaimStrength.INCONCLUSIVE`
    - sta_ran + (WNS<0 OR setup_violations>0) → FAIL +
      `Verdict.UNDETERMINED` + `ClaimStrength.COUNTEREXAMPLE`
    - docker_available=False → ERROR + Verdict.ERROR
    - liberty file missing → ERROR
    - synthesis_passed=False → ERROR
    - sta_ran=False after synth OK → ERROR
    - any "Timing agent error: ..." in result.errors → ERROR
  Evidence: every test in `tests/unit/test_timing_typed_contract.py`.
- **Timing MUST NEVER surface `Verdict.EQUIVALENT`.** That is a
  formal-proof claim; timing analysis is a numeric margin check.
  Evidence: `tests/unit/test_timing_typed_contract.py::test_pass_never_carries_verdict_equivalent`,
  `::test_fail_never_carries_verdict_equivalent_or_not_equivalent`.
- The orchestrator's `_record_timing_typed` appends Timing's typed
  result into `PipelineResult.stages_typed` after `_run_timing` runs.
  Guarded so that early-pipeline binding tests (where Stage 2/3 stubs
  don't publish) keep their pre-Timing-migration shapes; in production
  runs (Stage 3 published its typed entry) Timing always publishes.
  Evidence: `tests/unit/test_timing_typed_contract.py::test_orchestrator_appends_timing_typed_result_to_stages_typed`,
  `tests/integration/test_timing_typed_contract.py::test_orchestrator_end_to_end_publishes_timing_typed_entry`.
- `pipeline_run_result.product_ready` reflects the worst typed status
  across Stage 1, Stage 2, Stage 3, AND Timing — a single non-PASS
  verdict drags it False. Evidence:
  `tests/unit/test_timing_typed_contract.py::test_product_ready_false_when_timing_fails`,
  `::test_product_ready_false_when_timing_errors`,
  `::test_product_ready_true_when_all_four_published_pass`.
- The legacy `TimingResult.timing_passed` heuristic (sta_ran AND
  wns_ns≥0) is decoupled from the typed `stage_result.status`. The
  regression case — WNS=0 with setup_violations>0 — surfaces typed
  FAIL even though legacy `timing_passed` says True. Evidence:
  `tests/unit/test_timing_typed_contract.py::test_regression_wns_zero_with_unflagged_violations_does_not_surface_pass_silently`,
  cohort case `09_regression_wns_zero_with_violations_fail`.
- On the cohort (`runs/timing_typed_contract_migration/results/cohort.json`):
  `timing_typed_publish_rate = 1.0`, `false_pass_rate = 0.0`,
  `false_equivalent_rate = 0.0`, `regression_safe_rate = 1.0`,
  `reproducibility = byte_identical` across two runs.

## What this task does **not** claim

- Timing is "product-ready" — it is not. Stage 4 typed surface still
  needs to migrate before any end-to-end run can claim
  product-ready.
- Timing PASS is a behavioural-equivalence proof. It is not. Timing
  PASS is a *numeric margin* claim. The typed `Verdict.UNDETERMINED`
  on PASS encodes that explicitly: "the implementation meets the
  declared period, but its behavioural equivalence to the input RTL
  is not verified by this step."
- Timing catches all real-world timing failures. Bounded SDC checks
  and a single PVT corner (Sky130 tt 1.80V 25°C) are not exhaustive.
  Cross-corner / SI / EMI failures are out of scope.
- Real OpenSTA runs land in the cohort. The cohort drives the typed
  publisher on synthetic legacy inputs (TimingResult fields).
  Real OpenSTA via Docker is covered in unit / integration tests
  with `_check_docker()` stubbed False (publisher path) and via
  monkeypatched `_run_timing` returning a publisher-shaped result
  for the orchestrator binding tests.
- The `StageName.TIMING` enum value exists. It does not — the
  contract layer (`shared/types.py`) is frozen for this task and the
  typed Timing entry is published under `StageName.ORCHESTRATOR`
  with `metrics["stage_kind"] == "TIMING"` for disambiguation. A
  follow-up `shared_types_timing_enum` task can extend the enum and
  migrate this field.
- The S1 binding / re-heal binding tests publish a Timing entry. They
  do not — the orchestrator gates Timing publication on Stage 3
  having published its typed result, so those pre-Timing-migration
  tests (which stub Stage 3 without `.stage_result`) keep their
  prior `stages_typed` shape.

## What is unknown

- How the typed surface behaves under multi-corner / multi-PVT real
  OpenSTA runs (the unit tests use single-corner Sky130; the
  integration tests stub Docker for the agent-direct cases).
- Performance of the typed builder on very large designs (ibex,
  picorv32 full file). The unit + cohort tests are sub-millisecond
  on synthetic legacy inputs.
- Interaction with Stage 4: Stage 4 currently consumes
  `timing_result.netlist_path` directly. Stage 4's typed migration
  may want to consume Timing's typed surface instead — out of scope
  for this task.

## Evidence trail

| Claim | Evidence path |
|---|---|
| Timing publishes typed StageResult | `tests/unit/test_timing_typed_contract.py` (22 tests) |
| Orchestrator appends Timing typed entry | `tests/integration/test_timing_typed_contract.py` (5 tests) |
| Cohort: publish_rate=1.0, false_pass=0, false_equiv=0 | `results/cohort.json` |
| Reproducibility = byte_identical | `logs/cohort.log` |
| Unit + integration suites green | `logs/pytest_unit.log`, `logs/pytest_integration.log` |
| Realism gate PASS | `logs/validation.log` |

## Allowed external claims after this task

- "Timing publishes a typed `StageResult` on every `TimingAgent.analyze()`
  invocation; the typed verdict reflects the WNS / synth / Docker /
  PDK outcomes — compile-clean alone is not PASS."
- "`PipelineRunResult.stages` carries entries for Stage 1, Stage 2,
  Stage 3, AND Timing after a clean run with all four stages
  publishing."
- "`pipeline_run_result.product_ready` rolls up over Stage 1, Stage 2,
  Stage 3, AND Timing."
- "Timing PASS NEVER claims Verdict.EQUIVALENT — timing analysis is
  not formal equivalence."
- "On the timing_typed_contract_migration cohort:
  timing_typed_publish_rate = 1.0, false_equivalent_rate = 0.0,
  reproducibility = byte_identical."

## Forbidden external claims after this task

- "Timing is product-ready."
- "Timing PASS proves the design works."
- "Timing catches all bugs."
- "The TapeOut AI pipeline is product-ready end-to-end" — Stage 4
  typed surface is still pending; no end-to-end run can claim
  product-ready until Stage 4 migrates.
