# Claim boundaries — stage3_typed_contract_migration

Anchored in docs/CLAIM_BOUNDARY_STANDARD.md and docs/TESTING_RULES.md.

## What this task *claims*

- `Stage3Result.stage_result: Optional[StageResult]` exists, defaults
  to `None`, and is populated by `Stage3Orchestrator.run()` on every
  invocation (success, partial, or empty-directory early return).
  Evidence: `tests/unit/test_stage3_typed_contract.py::test_pass_path_publishes_typed_stage_result_with_fec_evidence`,
  `::test_stage3_typed_publish_rate_is_one_for_every_run`.
- Stage 3's typed status follows sound-by-construction rules with
  the FEC verdict as the source of truth when present:
    - FEC EQUIVALENT + compile_ok + non-empty optimized_code → PASS +
      `Verdict.EQUIVALENT` (FEC evidence required-and-met)
    - FEC NOT_EQUIVALENT → FAIL + `Verdict.NOT_EQUIVALENT` + CounterexampleRef
    - FEC UNDETERMINED → UNDETERMINED + `Verdict.UNDETERMINED`
    - FEC ERROR → ERROR + `Verdict.ERROR`
    - no FEC + compile_ok=False → ERROR
    - no FEC + errors → ERROR
    - no FEC + compile_ok=True + no transform → UNDETERMINED
  Evidence: every test in `tests/unit/test_stage3_typed_contract.py`.
- The orchestrator appends Stage 3's typed result into
  `PipelineResult.stages_typed` after `_run_stage3` runs, and the
  aggregate `PipelineRunResult.stages` carries entries for Stage 1,
  Stage 2, AND Stage 3 after a clean run.
  Evidence: `tests/integration/test_stage3_typed_contract.py::test_orchestrator_end_to_end_publishes_stage3_typed_entry`,
  `tests/unit/test_stage3_typed_contract.py::test_orchestrator_appends_stage3_typed_result`.
- `pipeline_run_result.product_ready` reflects the worst typed status
  across Stage 1, Stage 2, AND Stage 3 — a single non-PASS verdict
  forces `product_ready=False`. Evidence:
  `tests/unit/test_stage3_typed_contract.py::test_product_ready_false_when_stage3_undetermined`,
  `::test_product_ready_true_when_all_three_published_pass`.
- A Stage 3 typed verdict of FAIL or ERROR short-circuits the
  pipeline before Timing / Stage 4. Evidence:
  `tests/unit/test_stage3_typed_contract.py::test_orchestrator_does_not_advance_to_timing_on_stage3_fail`,
  `::test_orchestrator_does_not_advance_to_timing_on_stage3_error`.
- On the cohort (`runs/stage3_typed_contract_migration/results/cohort.json`):
  `stage3_typed_publish_rate = 1.0`, `false_equivalent_rate = 0.0`,
  `false_pass_rate = 0.0`, `regression_safe_rate = 1.0`,
  `mutation_caught_rate = 1.0`, `reproducibility = byte_identical`.

## What this task does **not** claim

- Stage 3 is "product-ready" — it is not. Stage 4 / Timing typed
  surfaces still need to migrate before any end-to-end run can claim
  product-ready.
- Stage 3 catches all behaviour-changing optimizations. The typed
  surface only reflects the FEC engine's verdict; UNDETERMINED is
  always possible when BMC depth is insufficient.
- Stage 3's PASS verdict is a forever-equivalence proof — bounded
  BMC success does NOT imply forever-equivalence (CLAUDE.md §4).
- This task fixes the picorv32 module-splice off-by-one in
  `_split_modules()` or the CEX → re-prompt loop. Both remain known
  Stage 3 issues (PROJECT.md §Stage 3).
- This task wires Stage 3's typed surface into the dashboard or
  per-run artifact bundle — those consumers will adopt the new
  surface in dedicated follow-up tasks.

## What is unknown

- How Stage 3's typed surface behaves under the real AI-driven power
  / area optimizers (the unit tests stub the optimizer outputs; the
  integration tests rely on the rule-based heuristic path).
- Performance of the typed builder on very large designs (picorv32
  full file, ibex). The unit + integration tests are small; cohort
  runtimes are sub-millisecond on synthetic legacy inputs.
- Interaction with the outer re-heal loop when Stage 3 surfaces
  FAIL — the orchestrator short-circuits before Timing / Stage 4
  per the binding test, but the re-heal trigger from a Stage 3 FAIL
  is not exercised here (it is currently a separate orchestrator
  path that re-heals on post-optimization compile failure, not on
  FEC NEQ).

## Evidence trail

| Claim | Evidence path |
|---|---|
| Stage 3 publishes typed StageResult | `tests/unit/test_stage3_typed_contract.py` (19 tests) |
| Orchestrator appends Stage 3 typed entry | `tests/integration/test_stage3_typed_contract.py` (3 tests) |
| Cohort: publish_rate=1.0, false_pass=0, false_equiv=0 | `results/cohort.json` |
| Reproducibility = byte_identical | `logs/cohort.log` |
| Unit + integration suites green | `logs/pytest_unit.log`, `logs/pytest_integration.log` |
| Realism gate PASS | `logs/validation.log` |

## Allowed external claims after this task

- "Stage 3 publishes a typed `StageResult` on every invocation; the
  typed verdict reflects the FEC hard-gate verdict on the final
  transformed RTL — compile-clean alone is not PASS."
- "`PipelineRunResult.stages` carries entries for Stage 1, Stage 2,
  AND Stage 3 after a clean run."
- "`pipeline_run_result.product_ready` rolls up over Stage 1, Stage 2,
  AND Stage 3."
- "Stage 3 typed FAIL / ERROR short-circuits the pipeline before
  Timing / Stage 4."
- "On the stage3_typed_contract_migration cohort:
  stage3_typed_publish_rate = 1.0, false_equivalent_rate = 0.0,
  reproducibility = byte_identical."

## Forbidden external claims after this task

- "Stage 3 is product-ready."
- "Stage 3 catches all bugs in the optimized RTL."
- "Stage 3 PASS is a forever-equivalence proof."
- "The TapeOut AI pipeline is product-ready end-to-end" — Stage 4 /
  Timing typed surfaces are still pending; no end-to-end run can
  claim product-ready until those migrate.
