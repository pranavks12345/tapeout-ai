# Test realism summary — stage3_typed_contract_migration

Anchored in [docs/TEST_REALISM_STANDARD.md](../../../docs/TEST_REALISM_STANDARD.md)
and [docs/TEST_REALISM_SUMMARY_TEMPLATE.md](../../../docs/TEST_REALISM_SUMMARY_TEMPLATE.md).

## What this task tested

Stage 3 (optimization) now publishes a typed `StageResult` on every
invocation, gated by the FEC verdict on the final transformed RTL —
compile-clean alone is no longer sufficient for PASS. The orchestrator
appends Stage 3's typed result into `PipelineResult.stages_typed`
alongside Stage 1 and Stage 2, and `pipeline_run_result.product_ready`
now rolls up over all three stages.

## Surface and gate

- **Surface.** optimization
- **Task kind.** implementation
- **Behavior-changing.** yes — Stage 3 transforms RTL (power + area
  optimizations), and the typed surface is what downstream callers
  consume to decide whether the transformed RTL is safe to advance to
  Timing / Stage 4.
- **Proof / FEC surface.** yes — Stage 3 already runs an FEC hard gate
  on every transform; the typed contract surfaces that verdict directly
  (the only post-Stage-1 stage allowed to claim Verdict.EQUIVALENT).

## Toy unit tests

`tests/unit/test_stage3_typed_contract.py` — 19 tests, all green:

- `test_pass_path_publishes_typed_stage_result_with_fec_evidence` —
  FEC EQUIVALENT + compile_ok + non-empty optimized_code → PASS +
  Verdict.EQUIVALENT + FEC evidence required-and-met.
- `test_fec_neq_surfaces_fail_with_counterexample` — FEC NEQ →
  FAIL + Verdict.NOT_EQUIVALENT + CounterexampleRef.
- `test_compile_ok_false_without_fec_surfaces_error` — compile_ok=False
  without FEC verdict → ERROR.
- `test_fec_undetermined_surfaces_undetermined` — FEC UNDETERMINED →
  UNDETERMINED + FEC evidence not marked required-and-met.
- `test_fec_error_surfaces_error` — FECStatus.ERROR → ERROR.
- `test_regression_compile_ok_without_fec_is_undetermined_not_pass` —
  the prompt's regression case (compile_ok=True + success=True +
  fec_passed=False + no transform → UNDETERMINED).
- `test_typed_stage_result_evidence_kinds_match_what_was_observed` —
  artifact inspection across PASS / FAIL paths; opens optimized_code,
  FEC log, CounterexampleRef and asserts evidence metadata.
- `test_mutation_caught_by_fec_never_surfaces_pass` —
  behaviour-changing FEC NEQ never surfaces PASS / EQUIVALENT.
- `test_optimization_exception_without_fec_surfaces_error` —
  PowerOptimizer-exception path: errors list non-empty + no FEC → ERROR.
- `test_no_op_transform_evidence_does_not_claim_fec_evidence` — no-op
  transform path MUST NOT publish a false FEC evidence artifact.
- `test_fec_equivalent_but_empty_optimized_code_refuses_pass` —
  defensive: FEC EQUIVALENT + empty optimized_code is inconsistent
  → refuse PASS.
- `test_runtime_and_timestamps_are_populated` — runtime / ISO8601
  timestamps populated so cohort runner can compute mean / p95.
- `test_orchestrator_appends_stage3_typed_result` — orchestrator
  appends Stage 3 typed entry into stages_typed; aggregate
  PipelineRunResult.stages has length ≥ 3 (S1+S2+S3).
- `test_product_ready_true_when_all_three_published_pass` — positive
  path; product_ready=True when all of S1+S2+S3 PASS.
- `test_product_ready_false_when_stage3_undetermined` —
  product_ready=False when Stage 3 UNDETERMINED (regression case).
- `test_orchestrator_does_not_advance_to_timing_on_stage3_fail` —
  Stage 3 FAIL short-circuits before Timing/Stage 4.
- `test_orchestrator_does_not_advance_to_timing_on_stage3_error` —
  Stage 3 ERROR short-circuits before Timing/Stage 4.
- `test_stage3_typed_publish_rate_is_one_for_every_run` —
  publish-rate=1.0 across PASS/UNDETERMINED/FAIL/ERROR.
- `test_legacy_compile_ok_field_is_independent_of_typed_status` —
  legacy compile_ok / fec_passed are decoupled from typed rollup.

## Synthetic tests

None — Stage 3 unit tests use hand-shaped legacy `Stage3Result`
instances rather than synthetic RTL.

## Real-inspired tests

- `tests/integration/test_stage3_typed_contract.py::test_stage3_orchestrator_run_publishes_typed_result_on_tiny_counter`
  — `tiny_counter` (4-bit synchronous counter, real Verilog) round-trips
  through the REAL `Stage3Orchestrator.run()` with real Yosys-backed FEC.
- Cohort cases `01_tiny_counter_fec_equivalent_pass` and
  `02_andgate_fec_equivalent_pass` in
  `runs/stage3_typed_contract_migration/scripts/run_cohort.py` exercise
  the `_build_stage_result` path on tiny_counter + andgate RTL.

## Real / real-subset tests

- `tests/integration/test_stage3_typed_contract.py::test_stage3_orchestrator_run_publishes_typed_result_on_picorv32_regs`
  — `picorv32_regs` module extracted from `benchmarks/designs/picorv32/picorv32.v`
  (real upstream RTL); SKIP when the submodule is absent.
- `tests/integration/test_stage3_typed_contract.py::test_orchestrator_end_to_end_publishes_stage3_typed_entry`
  — full pipeline orchestrator round-trip with REAL Stage 3 + REAL
  Stage 2 publisher (Stage 1 stubbed to PASS); asserts the aggregate
  `PipelineRunResult.stages` carries entries for all three stages.

## Negative tests

- `test_compile_ok_false_surfaces_typed_error` — compile failure path.
- `test_fec_error_surfaces_typed_error` — FEC engine error.
- `test_orchestrator_does_not_advance_to_timing_on_stage3_error` —
  ERROR short-circuits Timing.

## Mutation tests

- `test_fec_neq_surfaces_fail_with_counterexample` — behaviour-changing
  optimization (FEC NEQ); typed surface MUST surface FAIL+NOT_EQUIVALENT
  with a CounterexampleRef.
- `test_mutation_with_fec_neq_never_surfaces_pass_or_equivalent` —
  same scenario with buggy legacy claim of `fec_passed=True`; the
  typed surface MUST ignore the legacy claim and surface FAIL.

## Regression tests

- `test_regression_compile_ok_true_without_fec_against_healed_input` —
  pins the exact regression named in the prompt: `compile_ok=True` +
  `success=True` + `fec_passed=False` + no transform (no FEC ran)
  MUST surface UNDETERMINED, never PASS / EQUIVALENT. Closes the
  "Stage 3 reports compile_ok=True without FEC against the healed
  input" miscount documented in the task brief.

## Artifact inspection

- `test_typed_stage_result_evidence_kinds_match_what_was_observed` —
  opens `Stage3Result.optimized_code`, FEC evidence, and the
  CounterexampleRef across PASS / FAIL / UNDETERMINED paths and
  asserts each artifact's content matches the typed verdict.

## Reproducibility runs

- 2 runs of the cohort via `--repro`; observed delta:
  `byte_identical` (typed status + verdict sequence is stable).
- Command:
  `python runs/stage3_typed_contract_migration/scripts/run_cohort.py --repro`

## What was NOT tested

- End-to-end RUNS with the real Stage 3 invoked from the full
  pipeline orchestrator on picorv32 / ibex (these are heavier
  benchmarks; Stage 3 + Stage 4 picorv32 end-to-end is gated on the
  Stage 3 splice fix and is out of scope here per the task
  brief's allowed_files list).
- Timing / Stage 4 typed surfaces — separate, follow-up migrations.
- Real failure modes from the AnthropicAI-driven power / area
  optimizers (the unit tests mock the optimizer outputs; the
  integration tests rely on the rule-based heuristic path).

## Allowed claims after this task

- "Stage 3 publishes a typed `StageResult` on every invocation."
- "Stage 3's typed verdict reflects the FEC hard-gate verdict on the
  final transformed RTL — compile-clean alone is not PASS."
- "The orchestrator appends Stage 3's typed entry into
  `PipelineResult.stages_typed` and the aggregate
  `PipelineRunResult.stages`."
- "`product_ready` rolls up over Stage 1, Stage 2, AND Stage 3."
- "Stage 3 FAIL / ERROR typed verdict short-circuits the pipeline
  before Timing / Stage 4."
- "On the cohort: `stage3_typed_publish_rate = 1.0`,
  `false_equivalent_rate = 0.0`, `false_pass_rate = 0.0`,
  reproducibility = byte_identical."

## Forbidden claims after this task

- "Stage 3 is product-ready" — it is not; Stage 4 / Timing typed
  surfaces are still pending.
- "Stage 3 catches all behaviour-changing optimizations" — the typed
  surface only reflects the FEC engine's verdict; UNDETERMINED is
  always possible.
- "Stage 3's typed surface guarantees the optimized RTL is correct
  forever" — bounded BMC success does NOT imply forever-equivalence
  (CLAUDE.md §4).

## Realism gate verdict

- **Self-assessed.** PASS
- **Validator output.** `python scripts/validate_test_realism.py
  runs/stage3_typed_contract_migration` → PASS (see
  `logs/validation.log`).
