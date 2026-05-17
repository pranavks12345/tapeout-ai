# Claim boundaries — orchestrator_s1_typed_binding

Anchored in [docs/CLAIM_BOUNDARY_STANDARD.md](../../../docs/CLAIM_BOUNDARY_STANDARD.md)
and [docs/TESTING_RULES.md](../../../docs/TESTING_RULES.md). Every claim
below traces to either `results/results.json`, `results/cohort.json`,
a checked-in log under `logs/`, or a checked-in source file.

## What this task *claims*

- The orchestrator at [orchestrator/pipeline_orchestrator.py](../../../orchestrator/pipeline_orchestrator.py)
  invokes `apply_fec_gate_against_original` on every Stage 1 invocation
  during `PipelineOrchestrator.run()`. *(Evidence: cohort.json
  `metrics.gate_fire_rate=1.0` over 7 labeled cases.)*
- The orchestrator gates Stage 2 entry on `Stage1Result.stage_result.status
  == StageStatus.PASS` — the typed surface from `shared/types.py`, not
  the legacy `Stage1Result.success` field. *(Evidence: unit test
  `test_orchestrator_legacy_success_field_is_not_consulted_for_gate`
  sets `Stage1Result.success=True` AND `stage_result.status=FAIL`, then
  verifies Stage 2 is not invoked.)*
- On `StageStatus.FAIL` (FEC `NOT_EQUIVALENT`), the orchestrator publishes
  `PipelineRunResult.final_verdict=Verdict.NOT_EQUIVALENT` and
  `product_ready=False`. *(Evidence: unit test
  `test_orchestrator_short_circuits_when_typed_status_is_fail_neq` +
  cohort cases `tiny_counter__plus_to_minus_mutation`,
  `and__and_to_or_mutation`, `mux__swap_inputs_mutation`.)*
- On `StageStatus.UNDETERMINED`, the orchestrator NEVER advances to
  Stage 2, sets `final_verdict=Verdict.UNDETERMINED + product_ready=False`.
  *(Evidence: unit test
  `test_orchestrator_short_circuits_when_typed_status_is_undetermined`
  + cohort cases `tiny_counter__no_heal`, `mux__no_heal`.)*
- On `timed_out=True`, the orchestrator NEVER surfaces PASS — defensive
  STRICT clamp at the orchestrator boundary clamps `PASS + timed_out`
  to `UNDETERMINED`. *(Evidence: unit test
  `test_orchestrator_short_circuits_when_timed_out_true`'s second
  assertion exercises the leaky-inner-gate scenario.)*
- On gate exception, the orchestrator publishes a typed
  `StageResult.status=ERROR + verdict=Verdict.ERROR` and short-circuits;
  Stage 2 is NOT invoked. *(Evidence: unit test
  `test_orchestrator_records_error_on_gate_exception`.)*
- The integration suite confirms end-to-end behaviour against the real
  Yosys-backed FEC gate on the `tiny_counter` fixture (the same fixture
  used by `tests/integration/test_s1_fec_gate.py`). *(Evidence:
  `logs/pytest_integration.log`, 5 passed.)*
- The full unit suite (FEC engine + healer window + pipeline contracts
  + this task's new tests) remains green: 235 passed / 1 skipped / 0
  failed. *(Evidence: `logs/pytest_unit.log`. Baseline locked by
  `s1_fec_gate_against_original` was 228/1/0; +7 from this task.)*
- The cohort run is byte-identical across two independent runs:
  `reproducibility=byte_identical`. *(Evidence: `logs/cohort.log`,
  `results/cohort.json`.)*
- `false_equivalent_rate = 0.0` on the 7-case cohort (3 NEQ-labeled
  cases, all caught). *(Evidence: `results/cohort.json
  metrics.false_equivalent_rate`.)*

## What this task does **not** claim

- It does NOT claim the rest of the pipeline (Stage 2 / 3 / Timing /
  Stage 4) is wired onto the typed contract surface — those migrations
  are separate follow-up tasks. Only Stage 1 publishes typed results
  today, and `PipelineRunResult.stages` reflects that. The orchestrator's
  `product_ready` flag is conservatively False whenever the overall
  pipeline did not complete cleanly OR Stage 1 was not typed-PASS.
- It does NOT claim the FEC gate is invoked on the **outer re-heal
  loop** (when Stage 3 breaks compilation and Stage 1 re-runs). The
  binding fires once at the initial Stage 1 invocation, per the prompt
  scope. The re-heal binding lives in the canonical-pipeline-bundle /
  `orchestrator_budget_resume` follow-up.
- It does NOT claim soundness of the underlying FEC engine — that is
  owned by `shared/formal_equivalence.py` and the 84-test FEC suite.
  This task wires the gate; it does not modify the proof primitive.
- It does NOT claim the cohort is a soundness measurement of the FEC
  engine. The 3 NEQ mutators (`+→-`, `and→or`, `mux a/b swap`) are a
  cohort for the BINDING wiring — they prove the orchestrator
  faithfully transmits whatever verdict the engine produces. Engine
  soundness on this cohort is inherited from prior tasks.
- It does NOT claim multi-file / SystemVerilog / picorv32 / ibex
  cohorts. Those need design-database support not exercised here.
- It does NOT claim the existing `_checkpoint` user-callback path
  changed shape — the FEC gate runs BEFORE the checkpoint, so a user
  who chooses "retry" / "skip" at the checkpoint cannot bypass the
  soundness gate.

## What is unknown

- Behaviour on real-world re-heal loops (Stage 3 breakage → re-heal):
  not exercised here; deferred to the orchestrator-budget-resume task.
- Behaviour when the gate runs on multi-module top-level designs (e.g.
  picorv32, ibex). The cohort uses single-module fixtures. Multi-module
  selection is the `test_07_port_mismatch__self` measurement limitation
  documented in [runs/s1_fec_gate_against_original/](../../s1_fec_gate_against_original/).
- Cost of a budget overrun on the gate (the gate is bounded by
  `fec_gate_timeout_seconds=120s`; the orchestrator does not
  separately bound total wall-clock yet — that is
  `orchestrator_budget_resume`).

## Evidence trail

| Claim | Evidence path |
|---|---|
| Gate is invoked on every run | results/cohort.json `metrics.gate_fire_rate=1.0` |
| Stage 2 blocked on non-PASS | results/cohort.json `cases[*].advanced_to_stage2 ↔ matches_expected_advance` |
| Typed `final_verdict` reflects gate | results/cohort.json `cases[*].verdict` |
| `product_ready=False` on non-PASS | results/cohort.json `cases[*].product_ready` |
| 5 required tests pass | logs/pytest_unit.log + logs/pytest_integration.log |
| 235 / 1 / 0 unit sweep | logs/pytest_unit.log |
| `false_equivalent_rate = 0.0` | results/cohort.json `metrics.false_equivalent_rate` |
| `reproducibility = byte_identical` | logs/cohort.log line "Reproducibility: byte_identical" |
| Legacy `success` field ignored | tests/unit/test_orchestrator_s1_binding.py `test_orchestrator_legacy_success_field_is_not_consulted_for_gate` |

## Allowed external claims after this task

- "The orchestrator's Stage 1 binding is on the typed contract layer.
  A clean-compiling heal that is FEC-NOT_EQUIVALENT against the
  user's original RTL is blocked from Stage 2."
- "Stage 1 false-PASS via compile-clean-only is closed at the call
  site: tests/unit/test_orchestrator_s1_binding.py demonstrates the
  legacy `success=True` field is no longer consulted for the gate
  decision."
- "`false_equivalent_rate=0.0` on a 7-case orchestrator-binding cohort
  with `gate_fire_rate=1.0` and `reproducibility=byte_identical`."

## Forbidden external claims after this task

- "The full pipeline is on typed contracts." — Stage 2 / 3 / Timing /
  Stage 4 are not yet migrated.
- "Every transformation in the pipeline is FEC-gated." — The outer
  re-heal loop binding is not in this task.
- "The orchestrator publishes `product_ready=True`." — That requires
  every published stage to PASS. Today only Stage 1 publishes, and
  Stage 2/3/4 still write to legacy fields, so `product_ready` is
  conservatively False on every run except a clean PASS path where
  Stage 1 closed EQUIVALENT and no downstream stage flagged errors.
- "The orchestrator enforces a global budget." — That is
  `orchestrator_budget_resume`, not this task.
