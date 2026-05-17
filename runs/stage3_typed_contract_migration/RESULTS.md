# RESULTS.md — stage3_typed_contract_migration

**Task.** Add a typed `StageResult` surface to Stage 3, driven by the
final FEC verdict on the transformed RTL, and wire the orchestrator to
roll up `product_ready` over Stage 1 + Stage 2 + Stage 3.
**Author.** Claude Opus 4.7 (1M context) — single session
**Date.** 2026-05-15
**Commit at start.** `f7f1b73b517db96b7f74c51c8bf1bf21d4c59a2e` (branch
`test-realism-enforcement`).
**Verdict.** **product-ready** — scoped to Stage 3 typed contract
migration; see "Product-readiness verdict" below.

## Objective

`stage2_typed_contract_migration` published Stage 2's typed result.
This task lands the same pattern for Stage 3 — the optimization stage —
so the aggregate `PipelineRunResult.stages` carries entries for all
three migrated stages. Stage 3 already runs an FEC hard gate on every
transform; this task surfaces that verdict directly to downstream
callers without re-encoding the soundness rules at every call site.

The migration is additive: legacy callers reading
`Stage3Result.compile_ok` / `.fec_passed` / `.optimized_code` are
unaffected. `product_ready` now rolls up over S1 + S2 + S3; a single
non-PASS verdict at any of the three stages forces it False.

## Context files

- CLAUDE.md
- docs/TESTING_RULES.md
- docs/TASK_LIFECYCLE.md
- docs/TEST_REALISM_STANDARD.md
- docs/PIPELINE_CONTRACTS.md
- docs/PROMPT_PATTERNS.md §2
- shared/types.py
- agents/stage3_optimization/stage3_orchestrator.py
- orchestrator/pipeline_orchestrator.py
- runs/stage2_typed_contract_migration/RESULTS.md (prior task)
- runs/orchestrator_reheal_loop_typed_binding/RESULTS.md
- shared/formal_equivalence.py (FECResult / FECStatus / CounterExample)

## Allowed files

```
agents/stage3_optimization/stage3_orchestrator.py
orchestrator/pipeline_orchestrator.py
tests/unit/test_stage3_typed_contract.py
tests/integration/test_stage3_typed_contract.py
runs/stage3_typed_contract_migration/**
```

## Forbidden files

```
shared/formal_equivalence.py    (FEC engine — frozen)
shared/types.py                 (locked contract layer)
agents/stage1_healing/*         (frozen — prior task surface)
agents/stage2_verification/*    (frozen — prior task surface)
agents/timing/*
agents/stage4_physical/*
foundation/*  kg/*  core/*  dashboard.py  cli.py
```

## Commands run

```bash
# 1. Scaffold the task skeleton
python scripts/create_task_skeleton.py stage3_typed_contract_migration

# 2. Quick smoke test the typed builder before wiring orchestrator
python -c "from agents.stage3_optimization.stage3_orchestrator import \
  Stage3Orchestrator, Stage3Result; ..."

# 3. Run the unit tests for Stage 3's typed contract
python -m pytest tests/unit/test_stage3_typed_contract.py -x --tb=short

# 4. Run the integration tests for Stage 3's typed contract
python -m pytest tests/integration/test_stage3_typed_contract.py -x --tb=short

# 5. Run the cohort with reproducibility check
python runs/stage3_typed_contract_migration/scripts/run_cohort.py --repro \
  | tee runs/stage3_typed_contract_migration/logs/cohort.log

# 6. Run the full unit suite (excluding pre-existing broken collection)
python -m pytest tests/unit/ \
  --ignore=tests/unit/test_cdc.py \
  --ignore=tests/unit/test_simulation.py \
  --ignore=tests/unit/test_testbench.py \
  --tb=short \
  | tee runs/stage3_typed_contract_migration/logs/pytest_unit.log

# 7. Run the full integration suite
python -m pytest tests/integration/ --tb=short \
  | tee runs/stage3_typed_contract_migration/logs/pytest_integration.log

# 8. Validate task artifacts + realism gate
python scripts/validate_task_artifacts.py runs/stage3_typed_contract_migration
python scripts/validate_test_realism.py runs/stage3_typed_contract_migration

# 9. Package the bundle
python scripts/package_task_artifacts.py runs/stage3_typed_contract_migration
```

## Tests run

### Unit (`tests/unit/test_stage3_typed_contract.py`) — 19 / 19 passed

| Case | Type | Input | Expected | Actual | Pass? |
|---|---|---|---|---|---|
| `test_pass_path_publishes_typed_stage_result_with_fec_evidence` | toy_unit | FEC=EQUIV + compile_ok + opt!=orig | PASS + EQUIVALENT + FEC evidence req-met | matches | ✓ |
| `test_fec_neq_surfaces_fail_with_counterexample` | mutation | FEC=NEQ + CEX | FAIL + NOT_EQUIVALENT + CounterexampleRef | matches | ✓ |
| `test_compile_ok_false_without_fec_surfaces_error` | negative | compile_ok=False, no FEC | ERROR | matches | ✓ |
| `test_mutation_caught_by_fec_never_surfaces_pass` | mutation | FEC=NEQ on optimized RTL | not PASS, not EQUIVALENT | matches | ✓ |
| `test_regression_compile_ok_without_fec_is_undetermined_not_pass` | regression | success=True+compile_ok=True+fec_passed=False+no transform | UNDETERMINED, never PASS/EQUIVALENT | matches | ✓ |
| `test_typed_stage_result_evidence_kinds_match_what_was_observed` | artifact_inspection | PASS/FAIL legacy inputs | evidence kinds + CEX cycle + metadata match | matches | ✓ |
| `test_fec_undetermined_surfaces_undetermined` | toy_unit | FEC=UNDETERMINED | UNDETERMINED + FEC ev not req-met | matches | ✓ |
| `test_fec_error_surfaces_error` | toy_unit | FECStatus.ERROR | ERROR + Verdict.ERROR | matches | ✓ |
| `test_optimization_exception_without_fec_surfaces_error` | negative | "Power: <exc>" in errors, no FEC | ERROR | matches | ✓ |
| `test_no_op_transform_evidence_does_not_claim_fec_evidence` | toy_unit | no transform, no FEC | no FEC evidence artifact | matches | ✓ |
| `test_fec_equivalent_but_empty_optimized_code_refuses_pass` | toy_unit | FEC=EQUIV + opt empty | not PASS (defensive) | matches | ✓ |
| `test_runtime_and_timestamps_are_populated` | toy_unit | basic Stage3Result | runtime_seconds + ISO8601 timestamps | matches | ✓ |
| `test_orchestrator_appends_stage3_typed_result` | toy_unit (orch) | stub S1/S2 PASS + S3 PASS | S3 entry in stages_typed; len ≥ 3 | matches | ✓ |
| `test_product_ready_true_when_all_three_published_pass` | toy_unit (orch) | S1+S2+S3 PASS | product_ready=True | matches | ✓ |
| `test_product_ready_false_when_stage3_undetermined` | toy_unit (orch) | S3 UNDETERMINED | product_ready=False, status=UNDETERMINED | matches | ✓ |
| `test_orchestrator_does_not_advance_to_timing_on_stage3_error` | negative (binding) | S3 ERROR (compile_ok=False) | Timing spy never invoked | matches | ✓ |
| `test_orchestrator_does_not_advance_to_timing_on_stage3_fail` | mutation (binding) | S3 FAIL (FEC NEQ) | Timing spy never invoked | matches | ✓ |
| `test_stage3_typed_publish_rate_is_one_for_every_run` | toy_unit | 4 statuses | publish_rate=1.0 | matches | ✓ |
| `test_legacy_compile_ok_field_is_independent_of_typed_status` | toy_unit | legacy compile_ok=True+no transform | typed=UNDETERMINED, product_ready=False | matches | ✓ |

### Integration (`tests/integration/test_stage3_typed_contract.py`) — 3 / 3 passed

| Case | Type | Input | Expected | Actual | Pass? |
|---|---|---|---|---|---|
| `test_stage3_orchestrator_run_publishes_typed_result_on_tiny_counter` | real_inspired | `tiny_counter.v` through real Stage 3 + yosys | typed StageResult populated, FEC evidence on PASS | matches | ✓ |
| `test_stage3_orchestrator_run_publishes_typed_result_on_picorv32_regs` | real_subset | `picorv32_regs` module body through real Stage 3 | typed StageResult populated, EQUIVALENT only with FEC ev | matches | ✓ |
| `test_orchestrator_end_to_end_publishes_stage3_typed_entry` | real_inspired (binding) | full orchestrator, real S2 + real S3 | stages_typed has S1+S2+S3 entries | matches | ✓ |

### Cohort (`runs/stage3_typed_contract_migration/scripts/run_cohort.py --repro`)

8 cases, 0 mismatches, byte-identical reproducibility across two runs.

### Full unit suite (excluding 3 pre-existing broken collection files)

- **280 passed, 1 skipped, 0 failed** (baseline: 261; +19 new Stage 3 tests).
- Pre-existing broken files (out of scope; ignored same as Stage 2 task):
  `tests/unit/test_cdc.py`, `tests/unit/test_simulation.py`,
  `tests/unit/test_testbench.py` (legacy import paths).

### Full integration suite

- **102 passed, 0 failed** (baseline: 10; +3 new Stage 3 tests; existing 99 also green; SV benchmark suite included).

## Metrics

| Metric | Value |
|---|---|
| stage3_typed_publish_rate | **1.0** (target) |
| stage3_pass_rate | 0.25 |
| stage3_fail_rate | 0.125 |
| stage3_undetermined_rate | 0.25 |
| stage3_error_rate | 0.375 |
| false_pass_rate | **0.0** (target) |
| false_equivalent_rate | **0.0** (target) |
| regression_safe_rate | 1.0 |
| mutation_caught_rate | 1.0 |
| mean_runtime_s | 0.000635 |
| p95_runtime_s | 0.00497 |
| reproducibility | byte_identical |

## Claim boundaries

See [artifacts/claim_boundaries.md](artifacts/claim_boundaries.md).

- **What works.** Stage 3 publishes a typed `StageResult` on every
  invocation. The typed verdict reflects the FEC hard-gate verdict on
  the final transformed RTL. The orchestrator appends Stage 3's typed
  entry into `PipelineResult.stages_typed`. `product_ready` rolls up
  over Stage 1 + Stage 2 + Stage 3. Stage 3 FAIL / ERROR
  short-circuits the pipeline before Timing / Stage 4.
- **What does not work.** Stage 3 still has the legacy module-splice
  off-by-one on picorv32 (unchanged in this task). The CEX → re-prompt
  loop is still not wired (also unchanged). Stage 4 / Timing typed
  surfaces are still pending.
- **What is unknown.** Behaviour of the typed surface under the real
  AI-driven optimizer paths (the unit tests stub optimizer outputs;
  the integration tests run rule-based heuristics). Performance on
  very large designs.

## Blockers

None.

## Remaining risks

- An end-to-end run with real Stage 3 on `picorv32` / `ibex` is still
  out of scope here — the typed surface is exercised on small designs
  (`tiny_counter`, `andgate`, `picorv32_regs` module).
- The orchestrator's outer re-heal loop reacts to post-Stage-3 compile
  failure but does not yet trigger a re-heal on Stage 3 FAIL (FEC NEQ).
  That is a separate task (`orchestrator_stage3_neq_reheal_loop`).
- Stage 4 / Timing typed surfaces still pending; no end-to-end run can
  claim `product_ready=True` until all five gates publish.

## Next recommended task

See [prompts/next_prompt.md](prompts/next_prompt.md). The natural
next task is `timing_typed_contract_migration` — apply the same
pattern to the Timing analysis stage so the typed rollup spans the
full pre-Stage-4 chain. Stage 4 (`stage4_typed_contract_migration`)
follows after that.

## Product-readiness verdict

**product-ready** (for this scoped task — add Stage 3 typed contract
surface and orchestrator binding so `pipeline_run_result.stages`
reflects Stage 3 and `product_ready` rolls up across Stage 1, Stage 2,
AND Stage 3).

Per [docs/TESTING_RULES.md](../../docs/TESTING_RULES.md) §2 / §6 the
gates are:

1. **All required tests pass.** ✓ — 5/5 required + 14 supporting (19
   unit + 3 integration); focused unit sweep 280 / 1 skipped / 0
   failed; integration 102 passed / 0 failed.
2. **Soundness metric met.** ✓ — `false_pass_rate = 0.0`,
   `false_equivalent_rate = 0.0`, `regression_safe_rate = 1.0`,
   `mutation_caught_rate = 1.0`, `stage3_typed_publish_rate = 1.0`.
3. **Reproducibility.** ✓ — byte-identical cohort verdicts across two
   runs.
4. **No legacy behaviour change beyond the soundness gate.** ✓ —
   `Stage3Result` gets one additive field; the new path is the typed
   Stage 3 binding + ERROR/FAIL gate. Legacy callers reading
   `Stage3Result.compile_ok` / `.fec_passed` / `.optimized_code` are
   unaffected.
5. **Claim boundaries declared.** ✓ — [`artifacts/claim_boundaries.md`](artifacts/claim_boundaries.md).
6. **Next prompt concrete.** ✓ — [`prompts/next_prompt.md`](prompts/next_prompt.md).
7. **Realism gate passed.** ✓ — `scripts/validate_test_realism.py`
   reports PASS (see `logs/validation.log`).

**Scope.** The product-ready verdict applies to *this task's
deliverable* — Stage 3's typed contract surface and the orchestrator's
Stage 3 binding. The end-to-end TapeOut AI pipeline is **not**
product-ready: Timing + Stage 4 typed surfaces still need to migrate
before any end-to-end run can claim `product_ready=True`. The Stage 3
gap noted in
[runs/stage2_typed_contract_migration/artifacts/claim_boundaries.md](../stage2_typed_contract_migration/artifacts/claim_boundaries.md)
is **closed for Stage 3**.
