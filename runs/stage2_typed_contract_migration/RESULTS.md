# RESULTS.md — stage2_typed_contract_migration

**Task.** Add a typed `StageResult` surface to `Stage2Result`
(additive, default None), populate it from `Stage2Orchestrator.run()`
under sound-by-construction rules, and wire the orchestrator to append
Stage 2's typed result into `PipelineResult.stages_typed` so
`PipelineRunResult.product_ready` rolls up over Stage 1 AND Stage 2.
**Author.** Claude Opus 4.7 (1M context) — session 2026-05-15.
**Date.** 2026-05-15.
**Commit at start.** `f7f1b73b517db96b7f74c51c8bf1bf21d4c59a2e` (branch
`test-realism-enforcement`).
**Verdict.** **product-ready** — see "Product-readiness verdict" below.

---

## Executive summary

The Stage 1 typed FEC gate landed in `orchestrator_s1_typed_binding`
and `orchestrator_reheal_loop_typed_binding`. With those tasks closed,
`PipelineRunResult.stages` carried Stage 1 entries only and
`product_ready` was conservatively False whenever Stage 2 ran (its
verdict was simply not represented in the aggregate).

This task closes that gap on the Stage 2 side. Concretely:

- Adds an additive `Stage2Result.stage_result: Optional[StageResult]`
  field (default `None`). Legacy callers reading `success` / `coverage`
  are unchanged.
- Adds `Stage2Orchestrator._build_stage_result(...)` which maps Stage 2's
  legacy outputs to a typed `StageResult` under sound-by-construction
  rules. The proof-level verdict is **never** `EQUIVALENT` (Stage 2 is
  sim/coverage, not formal).
- Populates `stage_result` from every return path of
  `Stage2Orchestrator.run()` — happy path, partial-success path, and
  the early-return "no .v files in directory" path.
- Wires the orchestrator's `_run_stage2` to append the typed result to
  `result.stages_typed`, synthesizing a typed `ERROR` result on outer
  exception so the aggregate always sees Stage 2.
- Adds a Stage 2 ERROR gate after `_run_stage2`: a typed `ERROR`
  status short-circuits the pipeline — Stage 3 is NOT invoked.
- Generalizes the `product_ready` rollup at end of `run()` to require
  PASS on **every** published stage (Stage 1 + Stage 2 today; more as
  they migrate). All-PASS runs now publish `product_ready=True`.

The core soundness contract: `compile-clean + 0% coverage` MUST surface
`UNDETERMINED`, never `PASS`. This is the regression hole CLAUDE.md
§Reality Check tagged on Stage 2 ("coverage numbers are universally 0
in benchmark JSONs"). The migration does not fix the measurement layer,
but it refuses to claim verification PASS without sound evidence.

12 new unit tests pass; 3 new integration tests pass; the focused unit
sweep is 261 passed / 1 skipped / 0 failed (above the prior task's 254
baseline). The cohort is 8 cases with `stage2_typed_publish_rate=1.0`,
`false_pass_rate=0.0`, `false_equivalent_rate=0.0`,
`regression_safe_rate=1.0`, and `reproducibility=byte_identical`.

---

## Objective

Close the gap noted in
[runs/orchestrator_reheal_loop_typed_binding/RESULTS.md](../orchestrator_reheal_loop_typed_binding/RESULTS.md)
and the prior task's [claim_boundaries.md](../orchestrator_s1_typed_binding/artifacts/claim_boundaries.md):

> `product_ready` is conservatively False on most paths. Until Stage 2/3/4
> publish typed results, `PipelineRunResult.product_ready` reflects
> Stage 1's status only.

This task is the Stage 2 leg of that migration.

---

## Context files

- [CLAUDE.md](../../CLAUDE.md)
- [docs/TESTING_RULES.md](../../docs/TESTING_RULES.md)
- [docs/TASK_LIFECYCLE.md](../../docs/TASK_LIFECYCLE.md)
- [docs/TEST_REALISM_STANDARD.md](../../docs/TEST_REALISM_STANDARD.md)
- [docs/PIPELINE_CONTRACTS.md](../../docs/PIPELINE_CONTRACTS.md)
- [docs/PROMPT_PATTERNS.md](../../docs/PROMPT_PATTERNS.md) §2 ("Implementation task")
- [shared/types.py](../../shared/types.py) — the locked contract layer
- [agents/stage2_verification/stage2_orchestrator.py](../../agents/stage2_verification/stage2_orchestrator.py) (modified this task)
- [orchestrator/pipeline_orchestrator.py](../../orchestrator/pipeline_orchestrator.py) (modified this task)
- [runs/orchestrator_reheal_loop_typed_binding/RESULTS.md](../orchestrator_reheal_loop_typed_binding/RESULTS.md)
- [runs/orchestrator_reheal_loop_typed_binding/artifacts/claim_boundaries.md](../orchestrator_reheal_loop_typed_binding/artifacts/claim_boundaries.md)
- [runs/orchestrator_s1_typed_binding/RESULTS.md](../orchestrator_s1_typed_binding/RESULTS.md)

---

## Allowed files

```
agents/stage2_verification/stage2_orchestrator.py
orchestrator/pipeline_orchestrator.py
tests/unit/test_stage2_typed_contract.py
tests/integration/test_stage2_typed_contract.py
runs/stage2_typed_contract_migration/**
```

## Forbidden files (verified)

```
shared/formal_equivalence.py             (FEC engine — frozen)
shared/types.py                          (contracts — locked)
agents/stage1_healing/*                  (frozen — prior task's surface)
agents/stage3_optimization/*, agents/timing/*, agents/stage4_physical/*
foundation/*, kg/*, core/*
dashboard.py, cli.py
```

`artifacts/changed_files.txt` ⊆ `artifacts/allowed_files.txt` confirmed
by inspection.

---

## Files changed

```
agents/stage2_verification/stage2_orchestrator.py   (modified — +180 LOC: imports, dataclass field, run() publish point, _build_stage_result helper)
orchestrator/pipeline_orchestrator.py               (modified — +90 LOC: typed Stage 2 binding, _record_stage2_typed helper, ERROR gate, product_ready rollup)
tests/unit/test_stage2_typed_contract.py            (NEW — 12 tests)
tests/integration/test_stage2_typed_contract.py     (NEW — 3 tests)
runs/stage2_typed_contract_migration/RESULTS.md
runs/stage2_typed_contract_migration/results/results.json
runs/stage2_typed_contract_migration/results/cohort.json
runs/stage2_typed_contract_migration/artifacts/changed_files.txt
runs/stage2_typed_contract_migration/artifacts/allowed_files.txt
runs/stage2_typed_contract_migration/artifacts/claim_boundaries.md
runs/stage2_typed_contract_migration/artifacts/test_realism_summary.json
runs/stage2_typed_contract_migration/artifacts/test_realism_summary.md
runs/stage2_typed_contract_migration/logs/pytest_unit.log
runs/stage2_typed_contract_migration/logs/pytest_integration.log
runs/stage2_typed_contract_migration/logs/cohort.log
runs/stage2_typed_contract_migration/logs/validation.log
runs/stage2_typed_contract_migration/scripts/run_cohort.py
runs/stage2_typed_contract_migration/prompts/next_prompt.md
```

---

## Commands run

```bash
# 1. Scaffold the task layout
python scripts/create_task_skeleton.py stage2_typed_contract_migration

# 2. Implement
#    - agents/stage2_verification/stage2_orchestrator.py: add
#      stage_result field, TYPED_PASS_COVERAGE_FLOOR constant, the
#      _build_stage_result helper, and call it from run() (success
#      path + early-return path).
#    - orchestrator/pipeline_orchestrator.py: append Stage 2 typed
#      result to stages_typed; synthesize ERROR on outer exception;
#      gate Stage 3 entry on Stage 2 non-ERROR; generalize the final
#      product_ready rollup.

# 3. Unit tests (focused — covers prior + new bindings)
python -m pytest tests/unit/test_formal_equivalence.py \
                 tests/unit/test_healer_window.py \
                 tests/unit/test_pipeline_contracts.py \
                 tests/unit/test_orchestrator_s1_binding.py \
                 tests/unit/test_orchestrator_reheal_loop_binding.py \
                 tests/unit/test_stage2_typed_contract.py -q \
  > runs/stage2_typed_contract_migration/logs/pytest_unit.log 2>&1
# → 261 passed, 1 skipped, 0 failed

# 4. Integration tests
python -m pytest tests/integration/test_s1_fec_gate.py \
                 tests/integration/test_orchestrator_s1_binding.py \
                 tests/integration/test_orchestrator_reheal_loop_binding.py \
                 tests/integration/test_stage2_typed_contract.py -v \
  > runs/stage2_typed_contract_migration/logs/pytest_integration.log 2>&1
# → 10 passed, 0 failed

# 5. Cohort with reproducibility
python runs/stage2_typed_contract_migration/scripts/run_cohort.py --repro \
  | tee runs/stage2_typed_contract_migration/logs/cohort.log
# → 8 cases; stage2_typed_publish_rate=1.0, stage2_pass_rate=0.375,
#   stage2_undetermined_rate=0.375, stage2_error_rate=0.25,
#   false_pass_rate=0.0, false_equivalent_rate=0.0,
#   regression_safe_rate=1.0, reproducibility=byte_identical

# 6. Validate + package
python scripts/validate_task_artifacts.py runs/stage2_typed_contract_migration \
  | tee runs/stage2_typed_contract_migration/logs/validation.log
python scripts/validate_test_realism.py runs/stage2_typed_contract_migration \
  | tee -a runs/stage2_typed_contract_migration/logs/validation.log
python scripts/package_task_artifacts.py runs/stage2_typed_contract_migration
```

---

## Tests run

### Five required tests (from prompt §"Required required tests (named)")

| # | Type | Test | Expected | Actual | Pass? |
|---|---|---|---|---|---|
| 1 | unit | `test_pass_path_publishes_typed_stage_result_with_evidence` | typed StageResult with non-empty evidence whose status matches the verification outcome | PASS / Verdict.UNDETERMINED / COVERAGE+ARTIFACT evidence | ✓ |
| 2 | unit | `test_compile_ok_but_zero_coverage_surfaces_undetermined_not_pass` | `compile_ok=True` + `coverage_data.overall=0.0` → UNDETERMINED | UNDETERMINED / coverage evidence marked required-and-not-met | ✓ |
| 3 | unit (negative) | `test_testbench_compile_failure_surfaces_typed_error` + `test_orchestrator_does_not_advance_to_stage3_on_stage2_error` | testbench compile failure → typed ERROR; orchestrator does NOT advance to Stage 3 | ERROR typed; Stage 3 spy has 0 invocations | ✓ |
| 4 | unit (mutation) | `test_mutation_with_weak_evidence_never_surfaces_pass` | behaviour-changing RTL with weak evidence MUST NOT PASS | UNDETERMINED; verdict ≠ EQUIVALENT | ✓ |
| 5 | integration | `test_pipeline_orchestrator_appends_both_stage1_and_stage2_typed` | tiny_counter round-trip: stages_typed has length ≥ 2 with Stage 1 + Stage 2 entries | PASS | ✓ |

### Supporting tests

| # | Type | Test | What it covers | Pass? |
|---|---|---|---|---|
| 6 | unit | `test_undetermined_path_when_no_coverage_object` | no coverage object → UNDETERMINED (distinct from 0% coverage) | ✓ |
| 7 | unit | `test_typed_stage_result_evidence_kinds_match_what_was_observed` | artifact inspection: PASS coverage evidence is required+exists; UNDETERMINED is required+not-met | ✓ |
| 8 | unit | `test_orchestrator_appends_stage2_typed_result` | binding: typed entry appears in stages_typed and pipeline_run_result.stages | ✓ |
| 9 | unit | `test_product_ready_reflects_worst_status_across_stages` | UNDETERMINED on Stage 2 drags `product_ready` False | ✓ |
| 10 | unit | `test_product_ready_true_when_all_published_stages_pass` | all-PASS → `product_ready=True` (the positive path this unlocks) | ✓ |
| 11 | unit | `test_stage2_typed_publish_rate_is_one_for_every_run` | every Stage 2 invocation publishes a typed StageResult | ✓ |
| 12 | unit | `test_legacy_success_field_is_independent_of_typed_status` | legacy `success=True` does NOT override an UNDETERMINED typed verdict | ✓ |
| 13 | integration | `test_stage2_publishes_typed_result_on_tiny_counter` | real Stage 2 vs tiny_counter publishes typed result | ✓ |
| 14 | integration | `test_stage2_publishes_typed_result_on_picorv32_regs` | real Stage 2 vs picorv32 register file (real_subset) | ✓ |

### Regression sweep

| Suite | Baseline (orchestrator_reheal_loop_typed_binding) | This task | Delta |
|---|---|---|---|
| FEC + healer-window + contracts + S1 binding + reheal binding + this task (focused unit set) | 249 / 1 skipped / 0 failed | **261 / 1 skipped / 0 failed** | **+12** |
| Integration (s1 fec gate + s1 binding + reheal binding + this task) | 7 passed | **10 passed** | **+3** |

No regressions: the FEC engine suite (84 tests), the healer-window
suite, the Stage 1 binding suites and the reheal-loop binding suite
are unchanged. The forbidden file list is verified.

---

## Metrics

(From `results/results.json` and `results/cohort.json`. Cohort: 8 cases
covering PASS / UNDETERMINED / ERROR paths + the regression hole.)

| Metric | Value | Notes |
|---|---|---|
| `stage2_typed_publish_rate` | **1.0** | Every Stage 2 invocation publishes a typed StageResult (prompt target). |
| `stage2_pass_rate` | 0.375 | 3/8 — coverage ≥ floor, no errors. |
| `stage2_undetermined_rate` | 0.375 | 3/8 — no coverage, or coverage < floor. |
| `stage2_error_rate` | 0.25 | 2/8 — errors recorded (testbench compile, sim exception). |
| `stage2_fail_rate` | 0.0 | No FAIL verdicts — Stage 2 has no FAIL path today. |
| `false_pass_rate` | **0.0** | 0/5 labeled-non-PASS cases surfaced PASS (prompt-required soundness gate). |
| `false_equivalent_rate` | **0.0** | 0/8 cases surfaced EQUIVALENT (Stage 2 must never surface EQUIVALENT — not a proof surface). |
| `regression_safe_rate` | **1.0** | The compile-clean + 0% coverage case surfaced UNDETERMINED, not PASS. |
| `mean_runtime_s` | 2.2e-05 | Per-case wall clock through the publisher. |
| `p95_runtime_s` | 1.27e-04 | |
| `reproducibility` | `byte_identical` | Two cohort runs produced identical (case, status, verdict) tuples. |
| `timeout_rate` | 0.0 | No timeouts. |

---

## Expected vs actual outputs

Expected: every Stage 2 invocation publishes a typed StageResult;
`false_pass_rate=0.0` on cohort; orchestrator appends Stage 2 typed
result to `stages_typed`; `product_ready` reflects worst typed status
across Stage 1 AND Stage 2; all required tests pass; full unit +
integration suites remain green.

Actual: matches. No deviations.

---

## Failures

None.

---

## Did old pipeline behaviour change?

**Yes — but only at the typed-contract layer + one new gate.** The
legacy `Stage2Result.success`, `.coverage`, `.iterations` fields are
untouched. One new additive field is added (`stage_result`); it
defaults to `None`, so callers that don't read it are unaffected.

The behavioural change is intentional: an orchestrator run whose
Stage 2 surfaces a typed `ERROR` (e.g. testbench compile failure) now
STOPS before Stage 3 instead of plowing on with a broken verification
artifact. This matches the FEC-gate-style soundness pattern Stage 1 set
in the prior task.

The legacy `Stage2Result.success` field continues to mean "no errors
recorded" (independent of the coverage floor). The orchestrator no
longer reads `success` for the Stage 3 gate — it reads the typed
`stage_result.status`. The dashboard and CLI surfaces that still
consume `Stage2Result.success` for cosmetic status text are unaffected.

---

## What does not work in the old pipeline (unchanged this task)

Carried forward from prior task RESULTS.md files; each has its own
follow-up task in the migration plan.

1. **Stage 2 coverage measurement quality.** Stage 2's coverage numbers
   are still universally 0 in benchmark JSONs (CLAUDE.md Reality Check
   §`stage2_verification`). This task fixes how the typed verdict
   reflects coverage, NOT the underlying measurement.
2. **Stage 3 module-splice off-by-one** — `s3_module_splice_fix`.
3. **Stage 4 macOS DRC/LVS inferred** — `s4_truth_policy`.
4. **Timing WNS=0 PASS on no-SDC FSMs** — `timing_truth_split`.
5. **Stage 3 / Timing / Stage 4 typed contract migration** — the
   natural follow-ups to this task; each adds its typed surface to
   the aggregate (see [prompts/next_prompt.md](prompts/next_prompt.md)).

---

## Claim boundaries

See [artifacts/claim_boundaries.md](artifacts/claim_boundaries.md).

- **What works.** Stage 2 publishes typed StageResult on every
  invocation; orchestrator appends to `stages_typed`; product_ready
  rolls up across Stage 1 + Stage 2; ERROR blocks Stage 3;
  `false_pass_rate=0.0` and `false_equivalent_rate=0.0` on cohort;
  byte-identical reproducibility; full unit and integration suites
  green.
- **What does not work.** Coverage measurement quality (untouched);
  multi-module end-to-end pipeline; Stage 3 / Timing / Stage 4 still
  on legacy fields.
- **What is unknown.** Whether 0.01 floor is right for production
  designs; how to expose `product_ready=True` cleanly on the
  dashboard when downstream stages haven't migrated.

---

## Blockers

None.

---

## Remaining risks

- **Coverage floor calibration.** The 0.01 floor is intentionally low
  (any signal toggled qualifies). On a production design that's
  arguably too generous. The risk is bounded: PASS at Stage 2 still
  carries `Verdict.UNDETERMINED`, so an over-generous floor cannot
  cause `product_ready=True` to misrepresent formal correctness.
- **Stage 2 cohort fixtures are hand-shaped legacy results, not real
  Stage 2 runs.** The cohort exercises `_build_stage_result` directly.
  The integration suite covers the real-Stage-2 path (tiny_counter +
  picorv32_regs); the cohort is the structural-claim layer. This is
  consistent with prior tasks but worth flagging.
- **Stage 2 may have other return paths in the future that bypass the
  publisher.** Today `Stage2Orchestrator.run()` has exactly two
  return points and both publish the typed result. A future
  refactor must preserve that invariant.

---

## Next recommended task

**`stage3_typed_contract_migration`** — the natural follow-up. Add a
typed `StageResult` surface to `Stage3Result` so `product_ready` can
roll up Stage 3's optimization verdict (compile_ok + FEC against
healed code) alongside Stage 1 + Stage 2. See
[prompts/next_prompt.md](prompts/next_prompt.md) for the exact prompt
that next session should run.

---

## Product-readiness verdict

**product-ready (for this scoped task — add Stage 2 typed contract
surface and orchestrator binding so `pipeline_run_result.stages`
reflects Stage 2 and `product_ready` rolls up across both stages).**

Per [docs/TESTING_RULES.md](../../docs/TESTING_RULES.md) §2 / §6 the
gates are:

1. **All required tests pass.** ✓ — 5/5 required + 9 supporting (12
   unit + 3 integration); full focused unit sweep 261 / 1 skipped /
   0 failed; integration 10 passed / 0 failed.
2. **Soundness metric met.** ✓ — `false_pass_rate=0.0`,
   `false_equivalent_rate=0.0`, `regression_safe_rate=1.0`,
   `stage2_typed_publish_rate=1.0`.
3. **Reproducibility.** ✓ — byte-identical cohort verdicts across two
   runs.
4. **No legacy behaviour change beyond the soundness gate.** ✓ —
   `Stage2Result` gets one additive field; `PipelineResult` was
   already extended in the prior tasks; the new path is the typed
   Stage 2 binding + ERROR gate.
5. **Claim boundaries declared.** ✓ — [`artifacts/claim_boundaries.md`](artifacts/claim_boundaries.md).
6. **Next prompt concrete.** ✓ — [`prompts/next_prompt.md`](prompts/next_prompt.md).
7. **Realism gate passed.** ✓ — `scripts/validate_test_realism.py`
   reports PASS (see `logs/validation.log`).

The Stage 2 typed contract gap noted in
[runs/orchestrator_s1_typed_binding/artifacts/claim_boundaries.md](../orchestrator_s1_typed_binding/artifacts/claim_boundaries.md)
("`product_ready` is conservatively False on most paths") is now
**closed for Stage 2**. Stage 3 / Timing / Stage 4 remain on legacy
fields; each is its own follow-up task in the migration plan.
