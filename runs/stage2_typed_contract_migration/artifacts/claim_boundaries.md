# Claim boundaries — stage2_typed_contract_migration

Anchored in docs/CLAIM_BOUNDARY_STANDARD.md and docs/TESTING_RULES.md.

## What this task *claims*

- Stage 2 publishes a typed `StageResult` on every invocation
  (`stage2_typed_publish_rate = 1.0` on the 8-case cohort).
- Stage 2's typed status follows sound-by-construction rules:
  errors → ERROR; no coverage → UNDETERMINED;
  `coverage_data.overall < 0.01` → UNDETERMINED; otherwise → PASS.
  `compile-clean + 0% coverage` MUST surface UNDETERMINED — the
  regression case is pinned in the unit + cohort suite and the
  cohort's `regression_safe_rate = 1.0`.
- Stage 2's typed verdict is NEVER `Verdict.EQUIVALENT`. The cohort's
  `false_equivalent_rate = 0.0`. EQUIVALENT remains reserved for
  Stage 1's FEC gate (the only formal-proof surface).
- The orchestrator appends Stage 2's typed result to
  `PipelineResult.stages_typed`; `PipelineRunResult.stages` carries
  entries for BOTH Stage 1 and Stage 2 after a clean run.
- `PipelineRunResult.product_ready` rolls up the worst status across
  Stage 1 AND Stage 2. A Stage 2 UNDETERMINED forces
  `product_ready=False`; an all-PASS run publishes
  `product_ready=True`.
- A Stage 2 ERROR typed verdict short-circuits the pipeline —
  Stage 3 is NOT invoked.
- The new surface is additive: legacy callers reading
  `Stage2Result.success` / `.coverage` are unchanged.
- All 12 new unit tests pass; all 3 new integration tests pass.
  Full focused unit sweep is 261 / 1 skipped / 0 failed.
  Full focused integration sweep is 10 passed / 0 failed.

## What this task does **not** claim

- It does NOT claim Stage 2's coverage measurement is correct. The
  typed contract only asserts the typed verdict reflects the coverage
  number; whether that number is correct is a measurement task
  (CLAUDE.md Reality Check §`stage2_verification`).
- It does NOT claim Stage 2 catches all behaviour-changing mutations.
  Stage 2 has no formal engine. The mutation test only proves Stage 2
  refuses to PASS when its evidence is weak, NOT that it detects the
  mutation.
- It does NOT claim end-to-end pipeline correctness on multi-module
  designs (picorv32 top, ibex). Today's end-to-end fixtures are
  single-module; the picorv32 `_regs` test only exercises Stage 2,
  not the full pipeline.
- It does NOT change `shared/types.py` (locked) or any FEC engine
  code. The typed surface is consumed verbatim.
- It does NOT touch Stage 1 / Stage 3 / Timing / Stage 4 / Foundation
  / KG / core / dashboard / CLI (forbidden file list verified — see
  `artifacts/changed_files.txt` ⊆ `artifacts/allowed_files.txt`).

## What is unknown

- How `product_ready=True` should surface on the dashboard and CLI
  when downstream stages (3 / Timing / 4) have not migrated yet —
  the aggregate rollup only sees Stage 1 + Stage 2 today. The
  dashboard task tracks this.
- Whether the 0.01 coverage floor is too low for production. The
  number is chosen to be unambiguous (any signal toggled at all
  qualifies) but is NOT calibrated to designs of larger size.
- Whether multi-iteration Stage 2 runs publish a typed result per
  iteration. Today they publish one typed result per outer-loop
  `_run_stage2` call; iteration history is in `result.iteration_log`
  (legacy) but not yet surfaced in `stages_typed`.

## Evidence trail

| Claim | Evidence path |
|---|---|
| Stage 2 publishes typed StageResult on every run | runs/stage2_typed_contract_migration/results/cohort.json (`stage2_typed_publish_rate=1.0`) |
| compile-clean + 0% coverage → UNDETERMINED | runs/stage2_typed_contract_migration/results/cohort.json (case `03_regression_zero_coverage_undetermined`) |
| Stage 2 never surfaces EQUIVALENT | runs/stage2_typed_contract_migration/results/cohort.json (`false_equivalent_rate=0.0`) |
| product_ready rolls up across Stage 1 + Stage 2 | tests/unit/test_stage2_typed_contract.py::test_product_ready_reflects_worst_status_across_stages |
| ERROR blocks Stage 3 | tests/unit/test_stage2_typed_contract.py::test_orchestrator_does_not_advance_to_stage3_on_stage2_error |
| End-to-end pipeline carries Stage 1 + Stage 2 typed entries | tests/integration/test_stage2_typed_contract.py::test_pipeline_orchestrator_appends_both_stage1_and_stage2_typed |
| Real RTL (picorv32_regs) round-trips through Stage 2 | tests/integration/test_stage2_typed_contract.py::test_stage2_publishes_typed_result_on_picorv32_regs |
| Reproducibility | runs/stage2_typed_contract_migration/logs/cohort.log ("Reproducibility: byte_identical") |

## Allowed external claims after this task

- "Stage 2 publishes a typed contract result alongside its legacy
  Stage2Result; the orchestrator rolls product_ready up across
  Stage 1 and Stage 2."
- "compile-clean + 0% coverage no longer surfaces success at the
  Stage 2 typed contract layer."
- "Stage 2 typed verdict is never EQUIVALENT (not a proof surface)."

## Forbidden external claims after this task

- "Stage 2 verification is complete." (the measurement layer is
  still partial — CLAUDE.md Reality Check)
- "Stage 2 catches all RTL bugs." (Stage 2 has no proof engine; only
  Stage 1's FEC gate makes that claim.)
- "End-to-end pipeline is product-ready on picorv32." (multi-module
  end-to-end was not exercised in this task.)
- "Stage 2 coverage numbers are accurate." (this task did not touch
  the coverage measurement code path.)
