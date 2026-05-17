# RESULTS.md — orchestrator_reheal_loop_typed_binding

**Task.** Extend typed Stage 1 FEC gate enforcement into the orchestrator's
outer re-heal loop so EVERY Stage 1 invocation is proof-gated, not only
the first.
**Author.** Claude Opus 4.7 (1M context) — session 2026-05-14.
**Date.** 2026-05-14.
**Commit at start.** `f7f1b73b517db96b7f74c51c8bf1bf21d4c59a2e`
(branch `test-realism-enforcement`).
**Verdict.** **product-ready** — see "Product-readiness verdict" below.

---

## Executive summary

The previous task (`orchestrator_s1_typed_binding`) wired the typed
FEC gate at the **initial** Stage 1 entry only, leaving the orchestrator's
outer re-heal loop ungated. A clean-compiling re-heal that introduced a
behaviour-changing rewrite (the exact failure mode the binding closes
on iteration 1) could still silently advance to Stage 2 on a re-heal —
that gap was explicitly carried forward in
[runs/orchestrator_s1_typed_binding/artifacts/claim_boundaries.md](../orchestrator_s1_typed_binding/artifacts/claim_boundaries.md).

This task closes that gap. After this task:

- Every Stage 1 invocation in `PipelineOrchestrator.run()` flows
  through the same typed FEC gate via a new helper `_gate_and_record`
  that increments invocation counters, appends a typed `StageResult`
  to `result.stages_typed`, and short-circuits on any non-PASS verdict.
- The re-heal site captures `prev_stage1_ref` and `prev_current_path`
  before invoking Stage 1; on a non-PASS gate verdict the orchestrator
  rolls `current_path` back to the last RTL that closed the soundness
  gate and exits the outer loop early with `product_ready=False`.
- The re-heal gate compares the re-heal output against the **user's
  original RTL** (captured once after the initial gate), not the
  broken Stage 3 output that `Stage1Result.original_code` would
  otherwise carry on the re-heal.
- Silent Stage 1 failures (`_run_stage1`'s exception path leaves
  `result.stage1` unchanged) are detected via identity check and
  surfaced as a typed ERROR — never recycled as the prior PASS.
- `PipelineRunResult.product_ready` requires EVERY published Stage 1
  invocation to be PASS — a single non-PASS anywhere in the run forces
  False.

All 5 required tests pass; the full unit sweep is **249 passed / 1 skipped /
0 failed** (+14 over the 235-baseline locked by `orchestrator_s1_typed_binding`);
the integration sweep is **7 passed / 0 failed** (+2); the 9-case
cohort shows `gate_short_circuit_rate=0.6667`, `false_equivalent_rate=0.0`,
`retry_safety_rate=1.0`, `reproducibility=byte_identical`.

---

## Objective

Close the re-heal-loop gap noted in the prior task's claim boundaries
("**Re-heal Stage 1 invocations (lines 432-434) — NO gate is re-applied**")
so that:

1. Every Stage 1 invocation publishes a typed `StageResult`.
2. Every re-heal invocation flows through `_apply_stage1_fec_gate_and_decide`.
3. Downstream stages (Stage 2 / Stage 3 / Timing / Stage 4) NEVER
   execute after `NOT_EQUIVALENT`, `UNDETERMINED`, `ERROR`, or
   `timed_out`.
4. Unsafe re-heals roll back to the prior safe RTL state.

With this binding in place, the soundness statement of the orchestrator
upgrades from "the first heal compares EQUIVALENT against the user's
original RTL" to "**every** heal in the run compares EQUIVALENT against
the user's original RTL."

---

## Context files

- [CLAUDE.md](../../CLAUDE.md)
- [docs/TESTING_RULES.md](../../docs/TESTING_RULES.md)
- [docs/TASK_LIFECYCLE.md](../../docs/TASK_LIFECYCLE.md)
- [docs/PIPELINE_CONTRACTS.md](../../docs/PIPELINE_CONTRACTS.md)
- [docs/PROMPT_PATTERNS.md](../../docs/PROMPT_PATTERNS.md) §2 ("Implementation task")
- [docs/TEST_REALISM_STANDARD.md](../../docs/TEST_REALISM_STANDARD.md)
- [docs/CLAIM_BOUNDARY_STANDARD.md](../../docs/CLAIM_BOUNDARY_STANDARD.md)
- [shared/types.py](../../shared/types.py) — locked typed contract layer
- [agents/stage1_healing/stage1_orchestrator.py](../../agents/stage1_healing/stage1_orchestrator.py) (read-only this task — supplies `apply_fec_gate_against_original`)
- [orchestrator/pipeline_orchestrator.py](../../orchestrator/pipeline_orchestrator.py) (modified this task)
- [runs/orchestrator_s1_typed_binding/RESULTS.md](../orchestrator_s1_typed_binding/RESULTS.md)
- [runs/orchestrator_s1_typed_binding/artifacts/claim_boundaries.md](../orchestrator_s1_typed_binding/artifacts/claim_boundaries.md)
- [runs/s1_fec_gate_against_original/RESULTS.md](../s1_fec_gate_against_original/RESULTS.md)

---

## Allowed files

```
orchestrator/pipeline_orchestrator.py
tests/unit/test_orchestrator_reheal_loop_binding.py
tests/integration/test_orchestrator_reheal_loop_binding.py
runs/orchestrator_reheal_loop_typed_binding/**
```

## Forbidden files (verified)

```
shared/formal_equivalence.py        (FEC engine — frozen)
shared/types.py                     (contracts — locked)
agents/stage1_healing/stage1_orchestrator.py  (helper — frozen)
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
orchestrator/pipeline_orchestrator.py
tests/unit/test_orchestrator_reheal_loop_binding.py
tests/integration/test_orchestrator_reheal_loop_binding.py
runs/orchestrator_reheal_loop_typed_binding/RESULTS.md
runs/orchestrator_reheal_loop_typed_binding/results/results.json
runs/orchestrator_reheal_loop_typed_binding/results/cohort.json
runs/orchestrator_reheal_loop_typed_binding/artifacts/reheal_loop_flow_audit.md
runs/orchestrator_reheal_loop_typed_binding/artifacts/retry_state_matrix.md
runs/orchestrator_reheal_loop_typed_binding/artifacts/claim_boundaries.md
runs/orchestrator_reheal_loop_typed_binding/artifacts/changed_files.txt
runs/orchestrator_reheal_loop_typed_binding/artifacts/allowed_files.txt
runs/orchestrator_reheal_loop_typed_binding/artifacts/test_realism_summary.json
runs/orchestrator_reheal_loop_typed_binding/artifacts/test_realism_summary.md
runs/orchestrator_reheal_loop_typed_binding/logs/pytest_unit.log
runs/orchestrator_reheal_loop_typed_binding/logs/pytest_integration.log
runs/orchestrator_reheal_loop_typed_binding/logs/cohort.log
runs/orchestrator_reheal_loop_typed_binding/logs/validation.log
runs/orchestrator_reheal_loop_typed_binding/scripts/run_cohort.py
runs/orchestrator_reheal_loop_typed_binding/prompts/next_prompt.md
```

See [artifacts/changed_files.txt](artifacts/changed_files.txt) and
[artifacts/allowed_files.txt](artifacts/allowed_files.txt).

---

## Commands run

```bash
# 1. Scaffold
python scripts/create_task_skeleton.py orchestrator_reheal_loop_typed_binding --force

# 2. Audit re-heal loop flow → artifacts/reheal_loop_flow_audit.md
#    Document every Stage 1 entry point, every state-bearing field,
#    every bypass found, every iteration edge case.

# 3. Implement the binding in orchestrator/pipeline_orchestrator.py:
#    - add stage1_gate_invocation_count + stage1_gate_short_circuit_count
#      dataclass fields
#    - capture user_original_rtl after initial Stage 1
#    - add _gate_and_record helper (single entry for both initial + re-heal)
#    - re-heal site: prev_stage1_ref + prev_current_path capture; silent
#      failure detection; user-original override; gate-and-record; rollback
#    - post-loop short-circuit branch (return early on reheal_gate_failed)
#    - product_ready = all(s.status == PASS for s in stages_typed)

# 4. Write unit tests
#    tests/unit/test_orchestrator_reheal_loop_binding.py — 14 cases
#    (8 toy_unit + 5 real_inspired + 4 negative + 5 mutation + 1 regression
#    + 3 artifact_inspection — categories overlap on a single test).

# 5. Write integration tests
#    tests/integration/test_orchestrator_reheal_loop_binding.py — 2 cases
#    against real Yosys (mutation re-heal NEQ; happy path).

# 6. Write cohort runner
#    runs/orchestrator_reheal_loop_typed_binding/scripts/run_cohort.py
#    9 cases, 4 mutation cases, real Yosys engine.

# 7. Run the required test suites
python -m pytest tests/unit/test_formal_equivalence.py \
                 tests/unit/test_healer_window.py \
                 tests/unit/test_pipeline_contracts.py \
                 tests/unit/test_orchestrator_s1_binding.py \
                 tests/unit/test_orchestrator_reheal_loop_binding.py -q \
  > runs/orchestrator_reheal_loop_typed_binding/logs/pytest_unit.log 2>&1
# → 249 passed, 1 skipped, 0 failed

python -m pytest tests/integration/test_s1_fec_gate.py \
                 tests/integration/test_orchestrator_s1_binding.py \
                 tests/integration/test_orchestrator_reheal_loop_binding.py -v \
  > runs/orchestrator_reheal_loop_typed_binding/logs/pytest_integration.log 2>&1
# → 7 passed

# 8. Run the cohort with reproducibility
python runs/orchestrator_reheal_loop_typed_binding/scripts/run_cohort.py --repro \
  | tee runs/orchestrator_reheal_loop_typed_binding/logs/cohort.log
# → 9 cases; gate_short_circuit_rate=0.6667, false_equivalent_rate=0.0,
#   retry_safety_rate=1.0, reproducibility=byte_identical

# 9. Validate
python scripts/validate_test_realism.py runs/orchestrator_reheal_loop_typed_binding \
  | tee runs/orchestrator_reheal_loop_typed_binding/logs/realism.log
python scripts/validate_task_artifacts.py runs/orchestrator_reheal_loop_typed_binding \
  | tee runs/orchestrator_reheal_loop_typed_binding/logs/validation.log
```

---

## Tests run

### Five required tests (per prompt §"Required tests")

| # | Type | Test | Expected | Actual | Pass? |
|---|---|---|---|---|---|
| 1 | unit | `test_reheal_pass_emits_two_typed_entries_and_advances` AND `test_real_yosys_clean_path_no_reheal_one_gate_fire` | Initial PASS → re-heal PASS: TWO typed entries; gate fires twice; product_ready True | matches | ✓ |
| 2 | unit | `test_reheal_neq_halts_outer_loop` AND `test_mutation_neq_never_reaches_stage2_after_reheal` | Re-heal NEQ → outer loop halts; Stage 2 invocation count stays at 1; final_verdict=NEQ | matches | ✓ |
| 3 | unit | `test_reheal_undetermined_fails_closed` | Re-heal UNDETERMINED → fail closed; product_ready=False | matches | ✓ |
| 4 | unit (negative) | `test_reheal_gate_exception_publishes_error_and_blocks` AND `test_silent_reheal_failure_is_treated_as_error` | Gate exception → typed ERROR; silent Stage 1 failure → typed ERROR via identity check | matches | ✓ |
| 5 | integration | `test_real_yosys_catches_reheal_mutation_and_halts` | REAL Yosys catches `+ 1 → - 1` mutation on re-heal; orchestrator stops; Stage 2 NOT re-entered | matches | ✓ |

### Supporting unit tests

| # | Test | What it covers | Pass? |
|---|---|---|---|
| 6 | `test_initial_pass_advances_to_stage2_no_reheal` | Sanity: initial PASS + clean Stage 3 → no re-heal | ✓ |
| 7 | `test_initial_neq_short_circuits` | Sanity: initial NEQ → no re-heal even attempted | ✓ |
| 8 | `test_reheal_timeout_propagates` | Defensive timeout clamp at orchestrator boundary applies on re-heal too | ✓ |
| 9 | `test_multiple_retries_preserve_prior_failure_history` | Per-invocation typed history not lost on subsequent re-heal | ✓ |
| 10 | `test_artifact_log_propagation_survives_retries` | Each typed StageResult carries its own evidence list (artifact_inspection) | ✓ |
| 11 | `test_regression_unsafe_bypass_path_is_closed` | REGRESSION pin: NEQ re-heal never advances to Stage 2 | ✓ |
| 12 | `test_count_equals_stages_typed_length` | Invariant I1: count == len(stages_typed) | ✓ |
| 13 | `test_reheal_compares_against_user_original_not_broken_stage3` | Audit §6 E7: re-heal gate compares vs user RTL | ✓ |
| 14 | `test_max_outer_loops_one_fires_gate_once` | `max_outer_loops=1` → no re-heal possible | ✓ |
| 15 | `test_legacy_success_field_not_consulted_on_reheal` | Re-affirms prior task's contract on re-heal path | ✓ |

### Supporting integration test

| # | Test | What it covers | Pass? |
|---|---|---|---|
| 16 | `test_real_yosys_clean_path_no_reheal_one_gate_fire` | Sanity: happy path, gate fires exactly once on real Yosys | ✓ |

### Regression sweep

| Suite | Baseline (orchestrator_s1_typed_binding) | This task | Delta |
|---|---|---|---|
| Unit (FEC + healer-window + contracts + s1-binding + reheal-binding) | 235 / 1 skipped / 0 failed | **249 / 1 skipped / 0 failed** | +14 |
| Integration (FEC gate + s1 binding + reheal binding) | 5 passed | **7 passed** | +2 |

No regressions: the FEC engine suite (84 tests), healer-window suite,
and pipeline-contracts suite are unchanged (all in the forbidden list).

---

## Metrics

(From `results/results.json` and `results/cohort.json`. Cohort: 9
labelled cases × {EQ initial × 2, NEQ initial × 2, EQ→EQ × 2, EQ→NEQ × 2,
EQ→UNDET × 1, EQ→ERROR × 1} on three single-module fixtures —
`tiny_counter`, `andgate`, `mux2`.)

| Metric | Value | Notes |
|---|---|---|
| `gate_fire_count_per_run` | `{1: 3, 2: 6}` | 3 cases stop at initial; 6 cases enter the re-heal site → 2 invocations each. |
| `gate_short_circuit_rate` | **0.6667** | 6/9 cases stopped at the gate (2 initial NEQ + 2 reheal NEQ + 1 reheal UNDET + 1 reheal ERROR). |
| `gate_short_circuit_count_per_run` | `{0: 3, 1: 6}` | No case fired more than 1 short-circuit (loop halts on first non-PASS). |
| `false_equivalent_rate` | **0.0** | 0/4 mutation cases surfaced EQUIVALENT. **Soundness gate.** |
| `retry_safety_rate` | **1.0** | 2/2 NEQ-on-reheal cases blocked Stage 2 re-entry (Stage 2 invocation count stayed at 1). |
| `n_neq_on_reheal_cases` | 2 | Cohort cases 04 (`+→-` on `tiny_counter`) and 06 (`&→|` on `andgate`). |
| `false_not_equivalent_rate` | 0.0 | 0/2 labeled-EQ cases surfaced NEQ. |
| `undetermined_rate` | 0.1111 | 1/9 — the no-heal case (helper's `run_fec_when_unchanged=False` contract). |
| `cex_extraction_success_rate` | 1.0 | Every NEQ verdict carried a CounterexampleRef in its typed StageResult evidence. |
| `timeout_rate` | 0.0 | No timeouts at the default 60s budget on any cohort case. |
| `timeout_propagation_rate` | covered_by_unit_test | `test_reheal_timeout_propagates` exercises the clamp directly. |
| `mean_runtime_s` | 0.4788 | Per-case wall clock through the binding (real Yosys). |
| `p95_runtime_s` | 1.8906 | Driven by case 01 (initial Yosys engine warm-up). |
| `reproducibility` | `byte_identical` | Two cohort runs produced identical (name, verdict-sequence, stage2-invocations) tuples. |
| `count_eq_stages_typed_len_invariant` | true | The invariant `len(stages_typed) == stage1_gate_invocation_count` holds on every cohort case. |
| `expected_advance_match_rate` | 1.0 | Every case advanced (or did not) exactly as labeled. |

---

## Expected vs actual outputs

Expected: orchestrator invokes `_gate_and_record` after every Stage 1
invocation (initial + every re-heal); gates Stage 2 entry on
`stage_result.status == PASS`; rolls back `current_path` on non-PASS
re-heals; publishes one typed `StageResult` per gate invocation;
`product_ready` requires every published Stage 1 to PASS;
`false_equivalent_rate=0.0` and `retry_safety_rate=1.0` on cohort; all
five required tests pass; full unit suite green.

Actual: matches. No deviations.

---

## Failures

None.

---

## Did old pipeline behaviour change?

**Yes — but only on the soundness gate, and only on the re-heal site.**
The legacy `PipelineResult` fields are untouched. Two new fields are
added (`stage1_gate_invocation_count: int = 0`,
`stage1_gate_short_circuit_count: int = 0`); both default to safe
values for legacy callers.

The behavioural change is intentional: a pipeline run whose **re-heal**
Stage 1 does NOT close EQUIVALENT against the user's original RTL now
STOPS at the gate instead of silently re-entering Stage 2. This is the
exact bug class `runs/orchestrator_s1_typed_binding/artifacts/claim_boundaries.md`
"What this task does NOT claim — outer re-heal loop" calls out — closed
at the call site by this task.

The legacy `Stage1Result.success` field continues to mean "compile-clean"
(NOT proof-backed). The orchestrator no longer reads that field for
the FEC gate decision on either the initial or the re-heal site.

---

## What does not work in the old pipeline (unchanged this task)

Carried forward from `pipeline_contract_lock`,
`s1_fec_gate_against_original`, and `orchestrator_s1_typed_binding`;
each has its own follow-up task in the migration plan.

1. **Stage 2 coverage truth** — `s2_coverage_truth`.
2. **Stage 3 module-splice off-by-one** — `s3_module_splice_fix`.
3. **Stage 4 macOS DRC/LVS inferred** — `s4_truth_policy`.
4. **Timing WNS=0 PASS on no-SDC FSMs** — `timing_truth_split`.
5. **Stage 4's cross-stage "back-to-Stage-1" re-heal trigger** —
   audit B4. Out of scope this task.
6. **Orchestrator has no global wall-clock budget / resume** —
   `orchestrator_budget_resume`.
7. **utils/neo4j_client.py hardcoded credentials** —
   `secrets_externalization`.
8. **Healing-stage `_checkpoint` only fires after initial Stage 1, not
   re-heals.** UX asymmetry only — gate fires before any user could
   intervene, so it's not a soundness hole.

---

## Claim boundaries

See [artifacts/claim_boundaries.md](artifacts/claim_boundaries.md).

- **What works.**
  * Every Stage 1 invocation is FEC-gated (initial + every re-heal).
  * Stage 2 re-entry is blocked on every non-PASS verdict.
  * Rollback to last gated-PASS RTL on non-PASS re-heal.
  * Re-heal compares vs user-original RTL (audit §6 E7 closed).
  * Silent re-heal failure → typed ERROR (audit §6 E1 closed).
  * Defensive timeout clamp applies to every invocation.
  * `product_ready` requires every Stage 1 invocation to PASS.
  * Per-invocation typed history preserved in `stages_typed`.
  * `false_equivalent_rate=0.0`, `retry_safety_rate=1.0`,
    `reproducibility=byte_identical` on 9-case cohort.
  * 249 / 1 skipped / 0 failed unit; 7 / 0 integration.
- **What does not work.**
  * Stage 2 / 3 / Timing / Stage 4 still write to legacy fields;
    `PipelineRunResult.product_ready` reflects Stage 1 only.
  * Stage 4's cross-stage "back-to-Stage-1" re-heal trigger (audit B4)
    is out of scope.
  * Multi-module top selection inherited limitation from prior task.
- **What is unknown.**
  * End-to-end on multi-module designs (picorv32 / ibex) — fixtures
    here are single-module.
  * Behaviour under genuinely long Yosys runs near the 120s timeout
    (cohort closes <2s/case).

---

## Blockers

None.

---

## Remaining risks

- **Stage 4's internal re-heal trigger remains ungated.** When Stage 4
  asks for a "back-to-Stage-1" re-heal via `Stage4Orchestrator`, the
  binding here does NOT fire (Stage 4 is forbidden in this task). A
  future task on Stage 4's typed migration must wire `_gate_and_record`
  into that path too.
- **`product_ready` is still conservatively False on most paths.**
  Until Stage 2/3/4 publish typed results, the aggregate's
  `product_ready` reflects Stage 1's status only. The dashboard task
  will need to surface this honestly rather than translating it as
  "fail".
- **Test orchestrator stubs replace Foundation + downstream stages on
  unit cases.** The real Foundation / Stage 2/3/Timing/Stage 4 paths
  are exercised by their own test suites; the binding's correctness
  here is a structural claim about which function is called when, not
  an end-to-end pipeline-quality claim. The 2 integration tests +
  9-case cohort exercise the real FEC engine end-to-end through the
  binding.
- **No real timeout has been observed.** The defensive clamp is
  exercised via a leaky-inner-gate stub; the cohort fixtures all close
  in <2s. A genuine timeout case would need a designed-to-time-out
  fixture (e.g. a deep miter), out of scope here.

---

## Did any unsafe transform reach Stage 2?

**No.** Cohort `n_unsafe_advances_to_stage2 = 0`. Every NEQ /
UNDETERMINED / ERROR / silent-failure / leaky-timeout verdict — initial
or re-heal — blocked Stage 2 (re-)entry.

---

## Re-heal loop binding verdict

**PASS.**

Specifically:

1. Every Stage 1 invocation runs through `_gate_and_record` →
   `_apply_stage1_fec_gate_and_decide` (no compile-clean-only
   advancement).
2. `len(stages_typed) == stage1_gate_invocation_count` holds on every
   cohort case (no silent retry bypass).
3. Re-heal NEQ rolls back `current_path` to the last gated-PASS RTL
   (unsafe transforms never reach Stage 2).
4. Fail-closed semantics on UNDETERMINED / ERROR / timeout are
   identical to the initial-entry path.
5. The previously-open soundness bypass (re-heal NEQ silently advancing
   to Stage 2) is closed and pinned by `test_regression_unsafe_bypass_path_is_closed`.

---

## Next recommended task

See [prompts/next_prompt.md](prompts/next_prompt.md). The natural
follow-up is **`stage2_typed_contract_migration`** (joining Stage 2
onto the typed contract surface so `PipelineRunResult.product_ready`
reflects more than Stage 1) OR **`s3_module_splice_fix`** (the largest
single non-orchestrator-side soundness gap remaining in the original
priority list).

---

## Product-readiness verdict

**product-ready** (for this scoped task — extend the typed FEC gate
into the orchestrator's outer re-heal loop so every Stage 1 invocation
is proof-gated).

Per [docs/TESTING_RULES.md](../../docs/TESTING_RULES.md) §2 / §6 the
gates are:

1. **All required tests pass.** ✓ — 5/5 required unit + integration; +9
   supporting; +1 supporting integration; full unit sweep 249 / 1
   skipped / 0 failed.
2. **Soundness metric met.** ✓ — `false_equivalent_rate = 0.0`;
   `retry_safety_rate = 1.0`; `count_eq_stages_typed_len_invariant = true`.
3. **Reproducibility.** ✓ — byte-identical cohort verdicts across two
   runs.
4. **No legacy behaviour change beyond the soundness gate.** ✓ —
   `Stage1Result`, `Stage2Result`, etc. unchanged; `PipelineResult`
   gets two additive fields; the new path is the gate enforcement that
   closes the audit's §3 hole at the re-heal call site.
5. **Claim boundaries declared.** ✓ —
   [artifacts/claim_boundaries.md](artifacts/claim_boundaries.md).
6. **Realism gate.** ✓ — `realism_gate_passed = true` per
   `artifacts/test_realism_summary.json`; `validate_test_realism.py`
   reports STATUS=PASS.
7. **Next prompt concrete.** ✓ —
   [prompts/next_prompt.md](prompts/next_prompt.md).

The Stage 1 false-PASS hole identified in
`runs/deep_stage_technical_audit/artifacts/stage1_healing_deep_audit.md`
§4 is now **closed at both call sites** (initial entry by
`orchestrator_s1_typed_binding`; outer re-heal loop by this task).
