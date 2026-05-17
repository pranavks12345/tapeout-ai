# claim_boundaries.md — s1_fec_gate_against_original

Anchored in [docs/CLAIM_BOUNDARY_STANDARD.md](../../../docs/CLAIM_BOUNDARY_STANDARD.md)
and [docs/TESTING_RULES.md](../../../docs/TESTING_RULES.md).

---

## What works (PROVEN by tests in this commit)

Every claim below is backed by a passing test in
`tests/unit/test_pipeline_contracts.py` or
`tests/integration/test_s1_fec_gate.py`, with logs at `logs/`.

- **The Stage 1 FEC gate against original RTL is wired and produces a typed
  `StageResult` alongside the legacy `Stage1Result`.** Both are populated
  by `apply_fec_gate_against_original`. Stage 1 callers that don't invoke
  the helper see no change.
- **A heal that closes FEC `EQUIVALENT` carries at least one
  `EvidenceKind.FEC` artifact.** Without it, `validate_stage_result` would
  raise `EQUIVALENT_WITHOUT_FEC_EVIDENCE` at `RiskLevel.FATAL` (CLAUDE.md §4).
- **A heal whose semantics diverge from the original surfaces as
  `Verdict.NOT_EQUIVALENT` with `CounterexampleRef.exists=True`, AND the
  legacy `final_code` is ROLLED BACK to `original_code`** (with
  `modified_files` cleared) before any downstream stage can see it.
- **A heal that did not modify the RTL (`final_code == original_code`)
  surfaces as `Verdict.UNDETERMINED`, NEVER auto-PASS** — this closes the
  compile-clean-equals-success hole from
  [stage1_healing_deep_audit.md §4](../../deep_stage_technical_audit/artifacts/stage1_healing_deep_audit.md).
- **A timed-out FEC surfaces as `StageStatus.UNDETERMINED + timed_out=True`,
  NEVER PASS or EQUIVALENT.** The `TimeoutPolicy.STRICT` clamp in
  `apply_fec_gate_against_original` enforces this even if the engine
  returned a partial EQUIVALENT verdict.
- **An engine exception surfaces as `StageStatus.ERROR + ClaimStrength.ERROR`,
  NEVER PASS.**
- **`false_equivalent_rate = 0.0`** on the 25-case labeled cohort
  (`results/cohort.json`).
- **Reproducibility: byte-identical verdicts across two cohort runs.**
- **Full unit suite: 228 passed / 1 skipped / 0 failed** (+6 over the
  222-test baseline from [pipeline_contract_lock](../../pipeline_contract_lock/RESULTS.md)).

## What does not work (left for follow-up tasks)

- **The gate is not yet invoked from the orchestrator.** That binding is
  task `orchestrator_budget_resume`
  ([migration_plan.md row 6](../../pipeline_contract_lock/artifacts/migration_plan.md)).
  Today a caller must invoke `apply_fec_gate_against_original(stage1_result, ...)`
  explicitly — `orchestrator/pipeline_orchestrator.py` is in this task's
  forbidden-files list.
- **Stage 2/3/4 timing data still uses the legacy untyped surface.** Their
  migration tasks (`s2_coverage_truth`, `s3_module_splice_fix`,
  `timing_truth_split`, `s4_truth_policy`) are unaffected.
- **The FEC log artifact is referenced by path but is NOT persisted to disk
  by the current Yosys-backed engine** (it returns inline log text). The
  gate attaches an `EvidenceArtifact(kind=FEC, exists=False)` when no log
  exists on disk, so `validate_stage_result` does not falsely promote it.
  Persisting the log is part of the `canonical_pipeline_bundle` task.
- **`canonical_pipeline_bundle` is unchanged** — the gate writes to its
  own `runs/<task>/` bundle for this task; the orchestrator-level JSON
  manifest still lives behind its own migration task.

## What is unknown

- **Behaviour on multi-file designs.** The cohort is single-file Verilog.
  picorv32 / ibex are multi-file; the gate's `extra_gold_files` /
  `extra_gate_files` parameters are forwarded to
  `formal_equivalence_check` but not exercised by the cohort here.
- **Behaviour on SystemVerilog input.** Frontend-agnostic by construction,
  but SV is not in this task's cohort (covered by `tests/integration/test_sv_*.py`
  out-of-scope).
- **CI integration.** No `make` target is added — running the cohort is
  `python runs/s1_fec_gate_against_original/scripts/run_cohort.py`.
- **Behaviour under explicit `gold_module` / `gate_module` mismatch.** The
  cohort runner's naive top-extractor picked the wrong module on
  `test_07_port_mismatch` (two-module file). The gate surfaced
  `Verdict.ERROR` — the correct refusal-to-guess behaviour — but a better
  top-detector belongs in the call-site task, not here.

## Evidence trail

| Claim | Evidence path |
|---|---|
| Five required tests pass | `logs/pytest_unit.log` + `logs/pytest_integration.log` |
| Full unit suite (228 / 1 skipped) | `logs/pytest_unit.log` |
| false_equivalent_rate = 0.0 | `results/cohort.json` + `logs/cohort.log` |
| Reproducibility | re-running `scripts/run_cohort.py` twice → identical verdicts |
| Typed StageResult validates clean | `tests/integration/test_s1_fec_gate.py::test_s1_fec_gate_end_to_end_equivalent_smoke` |
| No legacy behaviour change | `tests/unit/test_healer_window.py` (passes — 17 healer-window tests) |

## Allowed external claims after this task

- "Stage 1 returns a typed `StageResult` alongside the legacy `Stage1Result`,
  with `Verdict` populated from a Yosys-backed FEC check against the user's
  original RTL."
- "A Stage 1 heal that fails FEC against the original is automatically
  rolled back before downstream stages run."
- "`false_equivalent_rate = 0.0` on the 25-case
  `runs/s1_fec_gate_against_original/results/cohort.json` cohort."
- "A timed-out FEC surfaces UNDETERMINED, never EQUIVALENT or PASS."

## Forbidden external claims after this task

- "Stage 1 heals are forever-equivalent to the original." — The engine's
  EQUIVALENT verdict is bounded by its B9 contract; this task did not
  strengthen the engine.
- "Stage 1 is FEC-gated end-to-end in the orchestrator." — The orchestrator
  binding is a separate task.
- "Stage 1 is FEC-gated on multi-file Verilog / on SV." — Not exercised
  in this cohort.
- "The tape-out pipeline is product-ready." — Stage 1 is one of five
  gates; product-readiness is the orchestrator's `PipelineRunResult.product_ready`.
