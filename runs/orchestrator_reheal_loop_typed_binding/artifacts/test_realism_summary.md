# Test realism summary — orchestrator_reheal_loop_typed_binding

Anchored in [docs/TEST_REALISM_STANDARD.md](../../../docs/TEST_REALISM_STANDARD.md)
and [docs/TEST_REALISM_SUMMARY_TEMPLATE.md](../../../docs/TEST_REALISM_SUMMARY_TEMPLATE.md).

## What this task tested

The orchestrator's typed FEC-gate binding for the OUTER healing loop —
i.e. that EVERY Stage 1 invocation (initial entry plus every re-heal
inside the outer loop) flows through the same proof-gated semantics
as the initial entry. Tests cover the unit-level branching (stubbed
gate) AND the end-to-end Yosys-backed soundness statement (real
engine) on real-inspired RTL fixtures plus one real_subset
integration.

## Surface and gate

- **Surface.** `fec` (orchestrator-side binding for the FEC gate)
- **Task kind.** `implementation`
- **Behavior-changing.** Yes — the binding gates whether the next
  Stage 2 invocation runs at all. Without the binding, a non-PASS
  re-heal silently advanced to Stage 2.
- **Proof / FEC surface.** Yes — the binding wires the FEC verdict
  into the orchestrator's control flow.

## Toy unit tests

[tests/unit/test_orchestrator_reheal_loop_binding.py](../../../tests/unit/test_orchestrator_reheal_loop_binding.py):

- `test_initial_pass_advances_to_stage2_no_reheal` — clean Stage 3 →
  no re-heal, gate fires once.
- `test_count_equals_stages_typed_length` — invariant I1 from
  retry_state_matrix.md (count == len(stages_typed)).
- `test_max_outer_loops_one_fires_gate_once` — `max_outer_loops=1` →
  no re-heal possible.
- `test_legacy_success_field_not_consulted_on_reheal` — re-affirms
  the prior task's contract on the re-heal path.
- `test_silent_reheal_failure_is_treated_as_error` — E1 silent
  failure → ERROR synthesized inline, gate stub not re-invoked.
- `test_reheal_compares_against_user_original_not_broken_stage3` —
  E7 from the audit; the re-heal gate compares against user RTL.
- `test_initial_neq_short_circuits` — initial NEQ blocks Stage 2.
- `test_artifact_log_propagation_survives_retries` — evidence list
  per typed StageResult is preserved across invocations.

## Synthetic tests

None — no random / fuzzed input. All RTL is hand-authored.

## Real-inspired tests

Cohort cases driven through the REAL Yosys engine via
[runs/orchestrator_reheal_loop_typed_binding/scripts/run_cohort.py](../scripts/run_cohort.py):

- `01_initial_pass_no_reheal` — `tiny_counter` FSM (4-bit synchronous
  counter — mirrors the pattern in `benchmarks/designs/picorv32`'s
  small ALU register).
- `03_pass_then_reheal_pass` — same FSM, two-invocation path through
  the binding.
- `05_pass_then_reheal_no_change_undetermined` — same FSM, exercises
  the helper's `run_fec_when_unchanged=False` contract on a re-heal.
- `07_andgate_pass_then_reheal_pass` — `andgate` (combinational AND;
  mirrors a primitive cell in the FSM cohort's signal path).
- Integration tests
  ([tests/integration/test_orchestrator_reheal_loop_binding.py](../../../tests/integration/test_orchestrator_reheal_loop_binding.py))
  drive the `tiny_counter` design end-to-end through the REAL
  apply_fec_gate_against_original + REAL Yosys, with the orchestrator
  forced into the re-heal path.

## Real / real-subset tests

- `tests/integration/test_orchestrator_reheal_loop_binding.py::test_real_yosys_catches_reheal_mutation_and_halts`
  uses the same `tiny_counter` fixture as
  `tests/integration/test_s1_fec_gate.py` and
  `tests/integration/test_orchestrator_s1_binding.py`. The fixture is
  a single-module subset of the larger picorv32 / ibex coverage that
  downstream tasks will add — counted as `real_subset` because it is
  the same artifact used by the prior task's integration suite as the
  real-Yosys smoke fixture, and because its size is governed by
  Yosys solve-time budgets, not by hand-authoring choices.

## Negative tests

- `test_reheal_undetermined_fails_closed` — UNDETERMINED-on-reheal MUST
  not advance.
- `test_reheal_timeout_propagates` — `timed_out=True` MUST clamp to
  UNDETERMINED at the orchestrator boundary even if the inner gate
  leaks PASS.
- `test_silent_reheal_failure_is_treated_as_error` — Stage 1 raises
  on re-heal; orchestrator MUST surface ERROR, not recycle prior
  PASS.
- Cohort case `09_pass_then_silent_reheal_failure` — same as above,
  end-to-end through the cohort runner.

## Mutation tests

- `test_reheal_neq_halts_outer_loop` — re-heal returns NEQ; Stage 2
  re-entry blocked.
- `test_mutation_neq_never_reaches_stage2_after_reheal` — explicit
  mutation case re-asserting the same contract.
- Cohort `04_pass_then_reheal_neq_blocks` — `q+1` → `q-1` re-heal on
  `tiny_counter` through real Yosys; verdict observed:
  `NOT_EQUIVALENT`; Stage 2 invocation count: 1 (initial only).
- Cohort `06_andgate_initial_pass_then_reheal_neq` — `a&b` → `a|b`
  re-heal on `andgate` through real Yosys; same outcome.
- Integration `test_real_yosys_catches_reheal_mutation_and_halts` —
  end-to-end real Yosys: `q+1` → `q-1` re-heal, observed verdict
  `NOT_EQUIVALENT`, Stage 2 not re-entered.

All five mutation cases: 0/5 surfaced EQUIVALENT
(`false_equivalent_rate=0.0`).

## Regression tests

- `test_regression_unsafe_bypass_path_is_closed` — pins the
  previously-open soundness gap documented in
  [runs/orchestrator_s1_typed_binding/artifacts/claim_boundaries.md](../../orchestrator_s1_typed_binding/artifacts/claim_boundaries.md).
  A re-heal that returns NEQ MUST NOT advance to Stage 2. If this
  test ever fails, the bypass has reopened.

## Artifact inspection

- `test_artifact_log_propagation_survives_retries` opens the evidence
  list of every typed StageResult in `result.stages_typed` and asserts
  the FEC artifact path from each invocation is preserved (none
  stomped by the next).
- `runs/orchestrator_reheal_loop_typed_binding/results/cohort.json` is
  written and re-read by the validator gate at the bottom of
  `run_cohort.py` (false_equivalent_rate, retry_safety_rate,
  count_eq_stages_typed_len_invariant, all asserted as gate
  conditions before the script exits 0).
- Integration test asserts `EvidenceKind.FEC` artifact exists on the
  initial typed StageResult (production helper produces this).

## Reproducibility runs

`python runs/orchestrator_reheal_loop_typed_binding/scripts/run_cohort.py --repro`

Two back-to-back runs over the 9-case cohort. Signature compared:
`(case_name, observed_verdicts_tuple, observed_stage2_invocations)`.
Observed: `byte_identical`. See
[logs/cohort.log](../logs/cohort.log) for the verbatim "Reproducibility:
byte_identical" line.

## What was NOT tested

- Stage 4's internal "back-to-Stage-1" cross-stage re-heal (Stage 4 in
  this task's forbidden file list).
- Multi-module / multi-file projects — cohort uses single-module
  fixtures. Inherited measurement limitation from prior task.
- Whole-pipeline product-readiness on picorv32 / ibex — out of scope;
  the binding here is a wiring contract, not a whole-pipeline claim.
- Healing-stage user checkpoint asymmetry (re-heal does not surface a
  separate `_checkpoint("healing", ...)`). Documented as L2 in
  retry_state_matrix.md; it is a UX gap, not a soundness gap.

## Allowed claims after this task

See [artifacts/claim_boundaries.md](claim_boundaries.md). Headline:

- "EVERY Stage 1 invocation in the orchestrator (initial + every
  outer-loop re-heal) is gated by the typed FEC verdict against the
  user's original RTL. A re-heal that compile-cleanly mutates RTL
  cannot reach Stage 2 unless the FEC engine closes EQUIVALENT."
- "`false_equivalent_rate=0.0` and `retry_safety_rate=1.0` on a
  9-case cohort with byte-identical reproducibility, plus 14 unit
  tests + 2 real-Yosys integration tests."

## Forbidden claims after this task

See [artifacts/claim_boundaries.md](claim_boundaries.md). Headline:

- "Every transformation in the pipeline is FEC-gated." — Stage 4's
  cross-stage re-heal is out of scope.
- "The orchestrator publishes `product_ready=True`." — Requires every
  published stage to PASS; only Stage 1 publishes typed results today.
- "Verified end-to-end on picorv32 / ibex." — Cohort is single-module
  fixtures.

## Realism gate verdict

- **Self-assessed.** PASS
- **Validator output.** See `logs/validation.log` after running
  `python scripts/validate_test_realism.py runs/orchestrator_reheal_loop_typed_binding`
  and `python scripts/validate_task_artifacts.py runs/orchestrator_reheal_loop_typed_binding`.
