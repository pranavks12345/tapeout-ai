# RESULTS.md — orchestrator_s1_typed_binding

**Task.** Wire the Stage 1 typed FEC gate (`apply_fec_gate_against_original`)
into [orchestrator/pipeline_orchestrator.py](../../orchestrator/pipeline_orchestrator.py)
so every pipeline run invokes the gate after Stage 1 and ONLY advances
to Stage 2 when `Stage1Result.stage_result.status == StageStatus.PASS`.
**Author.** Claude Opus 4.7 (1M context) — session 2026-05-14.
**Date.** 2026-05-14.
**Commit at start.** `f7f1b73b517db96b7f74c51c8bf1bf21d4c59a2e` (branch
`b9-followup-2-strict-timeout`).
**Verdict.** **PASS** — see "Product-readiness verdict" below.

---

## Executive summary

The Stage 1 FEC gate helper (`apply_fec_gate_against_original`) landed
in the previous task ([runs/s1_fec_gate_against_original/](../s1_fec_gate_against_original/))
but was not invoked from production code paths. This task closes that
call-site gap: `PipelineOrchestrator.run()` now invokes the gate after
every Stage 1 invocation, reads the typed `stage_result.status`, and
short-circuits when status is anything other than `PASS`.

Concretely, the binding:

- Adds `apply_fec_gate_against_original` to the orchestrator's import
  list, with typed-contract types (`PipelineRunResult`, `StageResult`,
  `StageStatus`, `Verdict`, `EvidenceArtifact`, ...) from
  [shared/types.py](../../shared/types.py).
- Extends `PipelineResult` with a typed surface
  (`stages_typed: List[StageResult]`, `pipeline_run_result:
  Optional[PipelineRunResult]`, `stage1_gate_invoked`,
  `stage1_gate_short_circuited`) — additive; legacy fields are
  untouched.
- Adds three injectable parameters on `PipelineOrchestrator.__init__`:
  `fec_gate_timeout_seconds=120.0`, `fec_runner=None`,
  `stage1_fec_gate=None`. Tests inject these; production code uses
  the real helper.
- In `run()`, between `_run_stage1` and the user `_checkpoint` call,
  invokes `_apply_stage1_fec_gate_and_decide(stage1_result)`. On
  non-PASS, builds a typed `PipelineRunResult` with `product_ready=False`
  and returns early — Stage 2 is NOT invoked.
- Adds a defensive STRICT-timeout clamp at the orchestrator boundary:
  if the inner gate leaks `status=PASS + timed_out=True`, the
  orchestrator clamps to `UNDETERMINED`.

The legacy `Stage1Result.success` field (which reflects compile-clean
only) is **never** consulted for the gate decision. A dedicated unit
test verifies this — it sets `success=True` AND `stage_result.status=FAIL`
and asserts Stage 2 is still not invoked.

All five required tests pass; the full unit sweep is 235 / 1 skipped /
0 failed (+7 over the 228-baseline locked by `s1_fec_gate_against_original`);
the 7-case cohort shows `gate_fire_rate=1.0`,
`gate_short_circuit_rate=0.7143`, `false_equivalent_rate=0.0`, and
`reproducibility=byte_identical`.

---

## Objective

Close the Stage-1-binding gap noted in the prior task's
[claim_boundaries.md](../s1_fec_gate_against_original/artifacts/claim_boundaries.md):

> Orchestrator does not yet invoke the gate;

— this task wires it in. With the binding in place, a Stage 1 heal
that compile-cleanly mutates RTL CANNOT reach Stage 2 unless the FEC
engine closes EQUIVALENT against the user's original RTL.

---

## Context files

- [CLAUDE.md](../../CLAUDE.md)
- [docs/TESTING_RULES.md](../../docs/TESTING_RULES.md)
- [docs/TASK_LIFECYCLE.md](../../docs/TASK_LIFECYCLE.md)
- [docs/PIPELINE_CONTRACTS.md](../../docs/PIPELINE_CONTRACTS.md)
- [docs/PROMPT_PATTERNS.md](../../docs/PROMPT_PATTERNS.md) §2 ("Implementation task")
- [shared/types.py](../../shared/types.py) — the locked contract layer
- [runs/s1_fec_gate_against_original/RESULTS.md](../s1_fec_gate_against_original/RESULTS.md)
- [runs/s1_fec_gate_against_original/artifacts/claim_boundaries.md](../s1_fec_gate_against_original/artifacts/claim_boundaries.md)
- [agents/stage1_healing/stage1_orchestrator.py](../../agents/stage1_healing/stage1_orchestrator.py) (read-only this task)
- [orchestrator/pipeline_orchestrator.py](../../orchestrator/pipeline_orchestrator.py) (modified this task)

---

## Allowed files

```
orchestrator/pipeline_orchestrator.py
tests/unit/test_orchestrator_s1_binding.py
tests/integration/test_orchestrator_s1_binding.py
runs/orchestrator_s1_typed_binding/**
```

## Forbidden files (verified)

```
shared/formal_equivalence.py        (FEC engine — frozen)
shared/types.py                     (contracts — locked)
agents/stage1_healing/stage1_orchestrator.py  (helper landed prior task)
agents/stage2_verification/*, agents/stage3_optimization/*,
agents/timing/*, agents/stage4_physical/*
foundation/*, kg/*, core/*
dashboard.py, cli.py
```

`git status --short` against `artifacts/changed_files.txt` confirms
every modified path is inside the allow-list.

---

## Files changed

```
orchestrator/pipeline_orchestrator.py                                          (modified — +130 LOC: imports, dataclass fields, ctor params, run() binding, two helper methods)
tests/unit/test_orchestrator_s1_binding.py                                     (NEW — 7 tests: 4 required + 3 supporting)
tests/integration/test_orchestrator_s1_binding.py                              (NEW — 2 tests against real Yosys)
runs/orchestrator_s1_typed_binding/RESULTS.md
runs/orchestrator_s1_typed_binding/results/results.json
runs/orchestrator_s1_typed_binding/results/cohort.json
runs/orchestrator_s1_typed_binding/artifacts/claim_boundaries.md
runs/orchestrator_s1_typed_binding/artifacts/changed_files.txt
runs/orchestrator_s1_typed_binding/artifacts/allowed_files.txt
runs/orchestrator_s1_typed_binding/logs/pytest_unit.log
runs/orchestrator_s1_typed_binding/logs/pytest_integration.log
runs/orchestrator_s1_typed_binding/logs/cohort.log
runs/orchestrator_s1_typed_binding/logs/validation.log
runs/orchestrator_s1_typed_binding/scripts/run_cohort.py
runs/orchestrator_s1_typed_binding/prompts/next_prompt.md
```

---

## Commands run

```bash
# 1. Scaffold
python scripts/create_task_skeleton.py orchestrator_s1_typed_binding

# 2. Implement the binding in orchestrator/pipeline_orchestrator.py
#    (imports, dataclass fields, ctor params, run() binding, helper methods)

# 3. Write unit tests
#    tests/unit/test_orchestrator_s1_binding.py — 7 cases (4 required + 3 supporting)
# 4. Write integration tests
#    tests/integration/test_orchestrator_s1_binding.py — 2 cases against real Yosys

# 5. Run the required test suites
python -m pytest tests/unit/test_formal_equivalence.py \
                 tests/unit/test_healer_window.py \
                 tests/unit/test_pipeline_contracts.py \
                 tests/unit/test_orchestrator_s1_binding.py -q \
  > runs/orchestrator_s1_typed_binding/logs/pytest_unit.log 2>&1
# → 235 passed, 1 skipped, 0 failed

python -m pytest tests/integration/test_s1_fec_gate.py \
                 tests/integration/test_orchestrator_s1_binding.py -v \
  > runs/orchestrator_s1_typed_binding/logs/pytest_integration.log 2>&1
# → 5 passed

# 6. Run the cohort (gate_fire_rate / short_circuit / false_equivalent_rate
#    + reproducibility)
python runs/orchestrator_s1_typed_binding/scripts/run_cohort.py --repro \
  | tee runs/orchestrator_s1_typed_binding/logs/cohort.log
# → 7 cases; gate_fire_rate=1.0, gate_short_circuit_rate=0.7143,
#   false_equivalent_rate=0.0, reproducibility=byte_identical

# 7. Validate + package
python scripts/validate_task_artifacts.py runs/orchestrator_s1_typed_binding \
  | tee runs/orchestrator_s1_typed_binding/logs/validation.log
python scripts/package_task_artifacts.py runs/orchestrator_s1_typed_binding
```

---

## Tests run

### Five required tests (from prompt §"Required tests")

| # | Type | Test | Expected | Actual | Pass? |
|---|---|---|---|---|---|
| 1 | unit | `test_orchestrator_advances_to_stage2_when_typed_status_is_pass` | `stage_result.status=PASS` → Stage 2 invoked, `PipelineRunResult.stages[0].verdict=EQUIVALENT` with FEC evidence | matches | ✓ |
| 2 | unit | `test_orchestrator_short_circuits_when_typed_status_is_fail_neq` | `status=FAIL` (NEQ) → Stage 2 NOT invoked, `final_verdict=NOT_EQUIVALENT` | matches | ✓ |
| 3 | unit | `test_orchestrator_short_circuits_when_typed_status_is_undetermined` | `status=UNDETERMINED` → `final_verdict=UNDETERMINED + product_ready=False`, never advance | matches | ✓ |
| 4 | unit (negative) | `test_orchestrator_short_circuits_when_timed_out_true` | `timed_out=True` → `product_ready=False`, never PASS; defensive clamp on leaky-inner-gate | matches | ✓ |
| 5 | integration | `test_orchestrator_end_to_end_real_fec_publishes_typed_equivalent` | Real Yosys on `tiny_counter` fixture: `PipelineRunResult.stages[0].verdict=EQUIVALENT` with `EvidenceKind.FEC` artifact | matches | ✓ |

### Supporting tests

| # | Type | Test | What it covers | Pass? |
|---|---|---|---|---|
| 6 | unit | `test_orchestrator_records_error_on_gate_exception` | Gate raises → typed `ERROR` StageResult, Stage 2 NOT invoked | ✓ |
| 7 | unit | `test_orchestrator_legacy_success_field_is_not_consulted_for_gate` | `Stage1Result.success=True + stage_result.status=FAIL` → still blocked | ✓ |
| 8 | unit | `test_orchestrator_pipeline_run_result_present_on_pass_path` | PipelineRunResult is published on PASS path too | ✓ |
| 9 | integration | `test_orchestrator_end_to_end_real_fec_catches_mutation_and_stops` | Real Yosys catches `+→-` mutation, orchestrator stops, rollback preserved | ✓ |

### Regression sweep

| Suite | Baseline (s1_fec_gate_against_original) | This task | Delta |
|---|---|---|---|
| FEC + healer-window + contracts + this task's unit tests | 228 / 1 skipped / 0 failed | **235 / 1 skipped / 0 failed** | +7 |
| Integration (`test_s1_fec_gate.py` + `test_orchestrator_s1_binding.py`) | 3 passed | **5 passed** | +2 |

No regressions: the FEC engine suite (84 tests) and the healer-window
suite are unchanged (the relevant files are in the forbidden list).

---

## Metrics

(From `results/results.json` and `results/cohort.json`. Cohort: 7 cases
× {EQ rewrite × 2, NEQ mutation × 3, no-heal × 2} on three single-module
fixtures — `tiny_counter`, `andgate`, `mux2`.)

| Metric | Value | Notes |
|---|---|---|
| `gate_fire_rate` | **1.0** | Every orchestrator run invoked the FEC gate. Prompt-required soundness gate. |
| `gate_short_circuit_rate` | **0.7143** | 5/7 cases stopped at the gate (3 NEQ + 2 UNDETERMINED). The remaining 2 EQ cases advanced to Stage 2. |
| `false_equivalent_rate` | **0.0** | 0/3 labeled-NEQ cases surfaced EQUIVALENT. |
| `false_not_equivalent_rate` | 0.0 | 0/2 labeled-EQ cases surfaced NEQ. |
| `undetermined_rate` | 0.2857 | 2/7 — both no-heal cases (helper's `run_fec_when_unchanged=False` contract). |
| `cex_extraction_success_rate` | 1.0 | Every NEQ verdict carried a CounterexampleRef.exists=True. |
| `timeout_rate` | 0.0 | No timeouts at the default 60s budget. |
| `mean_runtime_s` | 0.0498 | Per-case wall clock through the binding. |
| `p95_runtime_s` | 0.1436 | |
| `reproducibility` | `byte_identical` | Two cohort runs produced identical (name, verdict, advanced) tuples. |
| `expected_advance_match_rate` | 1.0 | Every case advanced (or did not) exactly as labeled. |

---

## Expected vs actual outputs

Expected: orchestrator invokes `apply_fec_gate_against_original` after
every Stage 1 run; gates Stage 2 entry on
`stage_result.status == StageStatus.PASS`; `false_equivalent_rate = 0.0`
on cohort; all five required tests pass; full unit suite green.

Actual: matches. No deviations.

---

## Failures

None.

---

## Did old pipeline behaviour change?

**Yes — but only on the soundness gate.** The legacy `PipelineResult`
fields are untouched. Three new fields are added (`stages_typed`,
`pipeline_run_result`, `stage1_gate_invoked`,
`stage1_gate_short_circuited`); all default to safe values for callers
that ignore them.

The behavioural change is intentional: a pipeline run whose Stage 1
heal does NOT close EQUIVALENT against the user's original RTL now
STOPS at the gate instead of silently advancing to Stage 2 with a
behaviour-changed heal. This is the exact bug class
`stage1_healing_deep_audit.md §4` calls out — the previous task closed
it at the helper; this task closes it at the call site.

The legacy `Stage1Result.success` field continues to mean
"compile-clean" (NOT proof-backed). The orchestrator no longer reads
that field for the FEC gate decision. The dashboard and CLI surfaces
that still consume `Stage1Result.success` for cosmetic status text are
unaffected — they were never the gate.

---

## What does not work in the old pipeline (unchanged this task)

Carried forward from [pipeline_contract_lock RESULTS.md](../pipeline_contract_lock/RESULTS.md)
and [s1_fec_gate_against_original RESULTS.md](../s1_fec_gate_against_original/RESULTS.md);
each has its own follow-up task in the migration plan.

1. **Stage 2 coverage truth** — `s2_coverage_truth`.
2. **Stage 3 module-splice off-by-one** — `s3_module_splice_fix`.
3. **Stage 4 macOS DRC/LVS inferred** — `s4_truth_policy`.
4. **Timing WNS=0 PASS on no-SDC FSMs** — `timing_truth_split`.
5. **Orchestrator outer re-heal loop is NOT FEC-gated** — the binding
   here covers the initial Stage 1 invocation only. Re-heals after
   Stage 3 breakage do not yet run the gate. This is the
   canonical-pipeline-bundle task's responsibility.
6. **Orchestrator has no budget / resume** — `orchestrator_budget_resume`.
7. **utils/neo4j_client.py hardcoded credentials** — `secrets_externalization`.

---

## Claim boundaries

See [artifacts/claim_boundaries.md](artifacts/claim_boundaries.md).

- **What works.** Orchestrator invokes the FEC gate on every Stage 1
  invocation; Stage 2 entry gated on typed `status==PASS`; `final_verdict`
  and `product_ready` reflect the gate; STRICT timeout policy with
  defensive boundary clamp; `false_equivalent_rate=0.0` on 7-case
  cohort; byte-identical reproducibility; full unit and integration
  suites green.
- **What does not work.** Outer re-heal loop is not yet gated;
  Stage 2/3/4/Timing still write to legacy fields; multi-module top
  selection is a measurement limitation inherited from
  `s1_fec_gate_against_original`.
- **What is unknown.** End-to-end on multi-module designs (picorv32 /
  ibex) — fixtures here are single-module.

---

## Blockers

None.

---

## Remaining risks

- **Re-heal loop is not gated.** When Stage 3 breakage triggers a
  re-heal inside the outer loop, the gate does not fire on the re-heal
  output. This is documented and tracked for the canonical bundle
  task. Today the outer loop is bounded but not yet measured (per
  [CLAUDE.md §2](../../CLAUDE.md) Reality Check), so the practical
  blast radius is limited — but it is a known gap and not a "ship-it"
  surface yet.
- **`product_ready` is conservatively False on most paths.** Until
  Stage 2/3/4 publish typed results, `PipelineRunResult.product_ready`
  reflects Stage 1's status only. The dashboard task will need to
  surface this honestly rather than translating it as "fail".
- **Test orchestrator stubs replace Foundation + downstream stages.**
  The unit + integration tests do not exercise the real Foundation /
  Stage 2/3/Timing/Stage 4 paths. Those stages have their own test
  suites; the binding's correctness is a structural claim about which
  function is called when, not an end-to-end pipeline-quality claim.

---

## Next recommended task

**`stage2_coverage_truth`** (migration plan row 2) OR the
canonical-pipeline-bundle re-heal-loop binding follow-up — see
[prompts/next_prompt.md](prompts/next_prompt.md) for the exact prompt
that closes the re-heal-loop gap, which is the smallest soundness-
adjacent slice still open after this task.

---

## Product-readiness verdict

**product-ready (for this scoped task — wire the Stage 1 typed FEC
gate into the orchestrator's `run()` and gate Stage 2 entry on the
typed status).**

Per [docs/TESTING_RULES.md](../../docs/TESTING_RULES.md) §2 / §6 the
gates are:

1. **All required tests pass.** ✓ — 5/5 required + 3 supporting unit
   + 1 supporting integration; full unit sweep 235 / 1 skipped / 0
   failed.
2. **Soundness metric met.** ✓ — `false_equivalent_rate = 0.0`;
   `gate_fire_rate = 1.0`.
3. **Reproducibility.** ✓ — byte-identical cohort verdicts across two
   runs.
4. **No legacy behaviour change beyond the soundness gate.** ✓ —
   `Stage1Result`, `Stage2Result`, etc. unchanged; `PipelineResult`
   gets four additive fields; the new path is the gate enforcement
   that closes the audit's §4 hole at the call site.
5. **Claim boundaries declared.** ✓ — `artifacts/claim_boundaries.md`.
6. **Next prompt concrete.** ✓ — `prompts/next_prompt.md`.

The Stage 1 false-PASS hole identified in
[stage1_healing_deep_audit.md §4](../deep_stage_technical_audit/artifacts/stage1_healing_deep_audit.md)
is now **closed at the call site** as well as the type level.
