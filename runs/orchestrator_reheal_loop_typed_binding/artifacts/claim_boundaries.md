# Claim boundaries — orchestrator_reheal_loop_typed_binding

Anchored in [docs/CLAIM_BOUNDARY_STANDARD.md](../../../docs/CLAIM_BOUNDARY_STANDARD.md)
and [docs/TESTING_RULES.md](../../../docs/TESTING_RULES.md). Every claim
below traces to either `results/results.json`, `results/cohort.json`,
a checked-in log under `logs/`, or a checked-in source file.

## What this task *claims*

- The orchestrator at
  [orchestrator/pipeline_orchestrator.py](../../../orchestrator/pipeline_orchestrator.py)
  invokes `apply_fec_gate_against_original` on EVERY Stage 1
  invocation in `PipelineOrchestrator.run()` — initial entry plus
  every outer-loop re-heal. *(Evidence: cohort.json
  `metrics.gate_fire_count_per_run = {1: 3, 2: 6}` — every case fires
  the gate at least once; the 6 cases that triggered re-heal fire it
  twice.)*
- Each Stage 1 invocation publishes one entry into
  `result.stages_typed`. The invariant
  `len(result.stages_typed) == result.stage1_gate_invocation_count`
  holds for every cohort case. *(Evidence: cohort.json
  `metrics.count_eq_stages_typed_len_invariant = true`; unit test
  `test_count_equals_stages_typed_length`.)*
- Each typed `StageResult` carries a `metrics["gate_label"]` of
  `"initial"` or `"reheal_iter_N"` so a downstream consumer can
  distinguish invocations without re-deriving from list indices.
  *(Evidence: cohort.json `cases[*].observed_labels`; unit tests
  assert `gate_label == "initial"` and `gate_label ==
  "reheal_iter_1"`.)*
- The orchestrator NEVER advances to Stage 2 (or re-enters Stage 2 on
  the next outer-loop iteration) when the most recent Stage 1 typed
  status is anything other than `PASS`. NOT_EQUIVALENT, UNDETERMINED,
  ERROR, and `timed_out=True` all halt the loop and return early
  with `pipeline_run_result.product_ready=False`. *(Evidence: cohort
  `retry_safety_rate = 1.0` — both NEQ-on-reheal cases blocked Stage 2
  re-entry; unit tests `test_reheal_neq_halts_outer_loop`,
  `test_reheal_undetermined_fails_closed`,
  `test_reheal_timeout_propagates`,
  `test_silent_reheal_failure_is_treated_as_error`.)*
- `false_equivalent_rate = 0.0` on the 9-case cohort (5
  mutation-class invocations, all caught). *(Evidence: cohort.json
  `metrics.false_equivalent_rate = 0.0`. The cohort flag at the
  bottom of `run_cohort.py` exits non-zero if this is non-zero.)*
- The re-heal gate compares against the USER ORIGINAL RTL, not the
  broken Stage 3 output that Stage 1 was handed as input on the
  re-heal call. *(Evidence: unit test
  `test_reheal_compares_against_user_original_not_broken_stage3`
  captures `legacy.original_code` on every gate invocation and
  asserts both invocations see the user RTL.)*
- A silent `_run_stage1` failure on re-heal (Stage 1 raises; the
  orchestrator's try/except swallows the exception) MUST NOT recycle
  the prior PASS verdict. The orchestrator synthesizes an ERROR
  typed result inline; the gate stub is NOT re-invoked. *(Evidence:
  unit test `test_silent_reheal_failure_is_treated_as_error` —
  asserts `gate.state["invocations"] == 1` after a re-heal that
  raised; cohort case `09_pass_then_silent_reheal_failure` asserts
  the same end-to-end.)*
- On `timed_out=True`, the orchestrator boundary clamps `PASS +
  timed_out` to `UNDETERMINED`. *(Evidence: unit test
  `test_reheal_timeout_propagates` exercises a leaky inner gate that
  returns `PASS + timed_out=True` on the re-heal; the orchestrator
  rewrites the typed result to UNDETERMINED.)*
- A re-heal that introduces a real semantic mutation (`q + 1 → q -
  1`) is caught by the REAL Yosys engine and blocks Stage 2
  re-entry. *(Evidence: integration test
  `test_real_yosys_catches_reheal_mutation_and_halts`; cohort cases
  `04_pass_then_reheal_neq_blocks` and
  `06_andgate_initial_pass_then_reheal_neq` — both with real Yosys.)*
- The previously-open soundness gap documented in the prior task's
  claim_boundaries ("outer re-heal loop is not yet gated") is
  closed. *(Evidence: regression test
  `test_regression_unsafe_bypass_path_is_closed` — asserts the exact
  bypass.)*
- Reproducibility: two back-to-back cohort runs produce identical
  `(case_name, observed_verdicts_tuple,
  observed_stage2_invocations)` signatures. *(Evidence:
  `logs/cohort.log` line "Reproducibility: byte_identical".)*
- Full unit suite remains green: 249 passed / 1 skipped / 0 failed
  (+14 over the 235-baseline locked by `orchestrator_s1_typed_binding`).
  *(Evidence: `logs/pytest_unit.log`.)*
- Full integration suite remains green: 7 passed / 0 failed (+2 over
  the 5-baseline). *(Evidence: `logs/pytest_integration.log`.)*

## What this task does **not** claim

- It does NOT claim Stage 2 / 3 / Timing / Stage 4 are wired onto the
  typed contract surface — those migrations are separate follow-up
  tasks. Only Stage 1 publishes typed results today, and
  `PipelineRunResult.stages` reflects that.
- It does NOT claim Stage 4's internal "back-to-Stage-1" cross-stage
  re-heal (inside `Stage4Orchestrator`) is gated. Stage 4 is in this
  task's forbidden file list. The Stage-4-cross-stage-binding
  follow-up is documented in §"Remaining risks" of RESULTS.md.
- It does NOT claim soundness of the underlying FEC engine — that is
  owned by `shared/formal_equivalence.py` and the 84-test FEC suite.
  This task wires the gate; it does not modify the proof primitive.
- It does NOT claim the cohort is a soundness measurement of the FEC
  engine. The 4 NEQ mutators (`+→-` × 2, `&→|`, `mux a/b swap`) are a
  cohort for the BINDING wiring — they prove the orchestrator
  faithfully transmits whatever verdict the engine produces. Engine
  soundness on this cohort is inherited from prior tasks.
- It does NOT claim multi-file / SystemVerilog / picorv32 / ibex
  cohorts. Those need design-database support not exercised here.
- It does NOT claim the existing `_checkpoint("healing", ...)`
  user-callback path runs on re-heals — it still runs only after the
  initial Stage 1. The re-heal gate runs BEFORE the next Stage 2
  iteration's checkpoint, so a user who chooses "retry" / "skip" at
  the verification-stage checkpoint still cannot bypass the
  soundness gate.
- It does NOT claim a global wall-clock budget on the orchestrator —
  the gate is bounded by `fec_gate_timeout_seconds=120s`, but a
  pathological run with many re-heals could spend N×120s. The
  `orchestrator_budget_resume` follow-up will close this.

## What is unknown

- Behaviour on real-world re-heal loops where Foundation +
  Stage 2 / Stage 3 actually run (rather than stubs). The
  unit/integration tests stub Foundation and downstream stages so the
  surface tested is only the orchestrator's binding logic. End-to-end
  on the full pipeline is the next-task scope.
- Behaviour when the gate runs on multi-module top-level designs
  (e.g. picorv32, ibex). The cohort uses single-module fixtures.
  Multi-module selection is a measurement limitation inherited from
  the prior task.
- The dashboard / CLI / GitHub Action have NOT yet been updated to
  surface `stage1_gate_invocation_count` and the per-invocation
  `gate_label`. They will continue to consume the legacy
  `Stage1Result.success` for cosmetic status until those surfaces
  migrate (separate task).

## Evidence trail

| Claim | Evidence path |
|---|---|
| Gate fires on every Stage 1 invocation | results/cohort.json `metrics.gate_fire_count_per_run` |
| count == len(stages_typed) invariant | results/cohort.json `metrics.count_eq_stages_typed_len_invariant` |
| Stage 2 blocked on every non-PASS re-heal | results/cohort.json `metrics.retry_safety_rate = 1.0` |
| `false_equivalent_rate = 0.0` | results/cohort.json `metrics.false_equivalent_rate` |
| Real Yosys catches re-heal mutation | logs/pytest_integration.log `test_real_yosys_catches_reheal_mutation_and_halts PASSED` |
| Per-invocation `gate_label` recorded | results/cohort.json `cases[*].observed_labels` |
| Reproducibility = byte_identical | logs/cohort.log line "Reproducibility: byte_identical" |
| Silent reheal failure → ERROR (no recycling) | tests/unit/test_orchestrator_reheal_loop_binding.py `test_silent_reheal_failure_is_treated_as_error` |
| Reheal compares against USER ORIGINAL RTL | tests/unit/test_orchestrator_reheal_loop_binding.py `test_reheal_compares_against_user_original_not_broken_stage3` |
| Regression: unsafe bypass closed | tests/unit/test_orchestrator_reheal_loop_binding.py `test_regression_unsafe_bypass_path_is_closed` |
| 249/1/0 unit sweep | logs/pytest_unit.log |
| 7/0 integration | logs/pytest_integration.log |

## Allowed external claims after this task

- "The orchestrator's outer re-heal loop is now FEC-gated. EVERY
  Stage 1 invocation in a pipeline run (initial + every re-heal)
  flows through the same typed FEC verdict against the user's
  original RTL. A re-heal that compile-cleanly mutates RTL cannot
  reach Stage 2 unless the FEC engine closes EQUIVALENT."
- "Stage 1 false-PASS via compile-clean-only is closed at the call
  site on the re-heal path AS WELL AS the initial entry path
  (orchestrator_s1_typed_binding closed the initial; this task
  closes the re-heal). The previously-open soundness gap documented
  in runs/orchestrator_s1_typed_binding/artifacts/claim_boundaries.md
  is now pinned by a regression test."
- "`false_equivalent_rate=0.0` and `retry_safety_rate=1.0` on a
  9-case orchestrator-binding cohort with `byte_identical`
  reproducibility, plus 14 unit tests + 2 real-Yosys integration
  tests."
- "On non-PASS re-heal, the orchestrator rolls back `current_path`
  to the last RTL that DID close PASS — never advances downstream
  with a behaviour-changed heal."

## Forbidden external claims after this task

- "The full pipeline is on typed contracts." — Stage 2 / 3 /
  Timing / Stage 4 are not yet migrated.
- "Every transformation in the pipeline is FEC-gated." — Stage 4's
  cross-stage re-heal (inside `Stage4Orchestrator`) is not in this
  task.
- "The orchestrator publishes `product_ready=True`." — That requires
  every published stage to PASS. Today only Stage 1 publishes, and
  Stage 2/3/4 still write to legacy fields.
- "The orchestrator enforces a global wall-clock budget." — That is
  `orchestrator_budget_resume`, not this task. The gate is bounded
  per-call (120s default) but the orchestrator does not bound total
  wall-clock yet.
- "Verified end-to-end on picorv32 / ibex." — The cohort uses
  single-module fixtures. Multi-module top-selection is the
  measurement limitation inherited from the prior task.
