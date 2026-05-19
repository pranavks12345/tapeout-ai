# RESULTS.md — timing_typed_contract_migration

**Task.** Add a typed `StageResult` surface to the Timing analysis
stage, driven by the legacy WNS / synth / Docker / PDK outcomes, and
wire the orchestrator to roll up `product_ready` over Stage 1 +
Stage 2 + Stage 3 + Timing.
**Author.** Claude Opus 4.7 (1M context) — single session
**Date.** 2026-05-17
**Commit at start.** `2928491a167b029aa62908e9fcba9e6ed672c61a` (branch
`test-realism-enforcement`).
**Verdict.** **product-ready** — scoped to Timing typed contract
migration; see "Product-readiness verdict" below.

## Objective

`stage3_typed_contract_migration` published Stage 3's typed result.
This task lands the same pattern for Timing — the
stage that sits between Stage 3 and Stage 4 — so the aggregate
`PipelineRunResult.stages` carries entries for all four migrated
stages (S1 + S2 + S3 + Timing) and `product_ready` rolls up
correspondingly.

Timing differs from Stage 1/2/3 in one critical way: it is a *numeric
margin* surface, not a formal-proof surface. The typed PASS verdict
therefore stays `Verdict.UNDETERMINED` with
`ClaimStrength.INCONCLUSIVE` — Timing is allowed to PASS but MUST
NEVER claim `Verdict.EQUIVALENT`. This is enforced by a dedicated
unit test and by the cohort's `false_equivalent_rate=0.0` soundness
gate.

The migration is additive: legacy callers reading
`TimingResult.timing_passed` / `.wns_ns` / `.netlist_path` are
unaffected. `product_ready` now rolls up over S1 + S2 + S3 + Timing.

## Context files

- CLAUDE.md
- docs/TESTING_RULES.md
- docs/TASK_LIFECYCLE.md
- docs/TEST_REALISM_STANDARD.md
- docs/PIPELINE_CONTRACTS.md
- docs/PROMPT_PATTERNS.md §2
- shared/types.py
- agents/timing/timing_agent.py
- orchestrator/pipeline_orchestrator.py
- runs/stage3_typed_contract_migration/RESULTS.md (prior task)
- runs/stage3_typed_contract_migration/artifacts/claim_boundaries.md
- runs/stage2_typed_contract_migration/RESULTS.md

## Allowed files

```
agents/timing/timing_agent.py
orchestrator/pipeline_orchestrator.py
tests/unit/test_timing_typed_contract.py
tests/integration/test_timing_typed_contract.py
runs/timing_typed_contract_migration/**
```

## Forbidden files

```
shared/formal_equivalence.py    (FEC engine — frozen)
shared/types.py                 (locked contract layer)
agents/stage1_healing/*         (frozen — prior task surface)
agents/stage2_verification/*    (frozen — prior task surface)
agents/stage3_optimization/*    (frozen — prior task surface)
agents/stage4_physical/*
foundation/*  kg/*  core/*  dashboard.py  cli.py
```

## Implementation summary

1. **`TimingResult.stage_result: Optional[StageResult] = None`** added
   as an additive field on the legacy dataclass
   ([agents/timing/timing_agent.py](../../agents/timing/timing_agent.py)).
2. **`TimingAgent._build_stage_result()`** added. Pure data shaping
   from the legacy `TimingResult` fields into a typed `StageResult`:
   - sta_ran + WNS≥0 + no setup_violations + synth passed → PASS +
     `Verdict.UNDETERMINED` + `ClaimStrength.INCONCLUSIVE`. OpenSTA
     log + synth netlist artifacts marked required-and-met.
   - sta_ran + (WNS<0 OR setup_violations>0) → FAIL +
     `Verdict.UNDETERMINED` + `ClaimStrength.COUNTEREXAMPLE`. OpenSTA
     log is the concrete counterexample, required-and-met.
   - docker_available=False / liberty missing / synthesis_passed=False
     / sta_ran=False / "Timing agent error: ..." → ERROR.
   The publisher NEVER returns `Verdict.EQUIVALENT` (asserted by
   unit test `test_pass_never_carries_verdict_equivalent` and by the
   cohort's `false_equivalent_rate=0.0` gate).
3. **`TimingAgent.analyze()`** now populates `result.stage_result` on
   every return path (Docker missing, PDK missing, synth fail, STA
   fail, success).
4. **`PipelineOrchestrator._record_timing_typed()`** added. Mirrors
   `_record_stage2_typed` / `_record_stage3_typed`. Idempotent per
   Timing invocation. Tags typed entries with
   `metrics["stage_kind"]="TIMING"` (because `shared/types.py` has no
   `StageName.TIMING` enum value and the contract layer is frozen for
   this task — the entry is published under
   `StageName.ORCHESTRATOR`).
5. **Orchestrator binding**: after `_run_timing` returns,
   `_record_timing_typed` is called, GATED on Stage 3 having
   published its typed entry. This preserves the pre-Timing-migration
   shape of binding tests in `test_orchestrator_s1_binding.py` /
   `test_orchestrator_reheal_loop_binding.py` (which stub Stage 3 with
   classes that don't carry `.stage_result`).

## Commands run

```bash
# 1. Quick smoke check on the typed builder
python -c "from agents.timing.timing_agent import TimingAgent, TimingResult; \
           from shared.types import StageStatus; \
           r = TimingResult(); \
           a = TimingAgent.__new__(TimingAgent); a.docker_image='x'; a.timeout=30; a.verbose=False; \
           typed = a._build_stage_result(r, started_at=0.0, finished_at=0.05); \
           print(typed.status, typed.verdict, typed.metrics.get('stage_kind'))"

# 2. Run the new unit tests
python -m pytest tests/unit/test_timing_typed_contract.py --tb=short

# 3. Run the new integration tests
python -m pytest tests/integration/test_timing_typed_contract.py --tb=short

# 4. Run the cohort with reproducibility check
python runs/timing_typed_contract_migration/scripts/run_cohort.py --repro \
  > runs/timing_typed_contract_migration/logs/cohort.log 2>&1

# 5. Run the full unit suite (excluding pre-existing broken collection)
python -m pytest tests/unit/ \
  --ignore=tests/unit/test_cdc.py \
  --ignore=tests/unit/test_simulation.py \
  --ignore=tests/unit/test_testbench.py \
  --tb=short -q \
  | tee runs/timing_typed_contract_migration/logs/pytest_unit.log

# 6. Run the full integration suite
python -m pytest tests/integration/ --tb=short -q \
  | tee runs/timing_typed_contract_migration/logs/pytest_integration.log

# 7. Validate task artifacts + realism gate
{ python scripts/validate_task_artifacts.py runs/timing_typed_contract_migration; \
  echo "==="; \
  python scripts/validate_test_realism.py runs/timing_typed_contract_migration; \
} | tee runs/timing_typed_contract_migration/logs/validation.log

# 8. Package the bundle
python scripts/package_task_artifacts.py runs/timing_typed_contract_migration
```

## Tests run

### Unit (`tests/unit/test_timing_typed_contract.py`) — 22 / 22 passed

| Case | Type | Expected | Pass? |
|---|---|---|---|
| `test_pass_path_publishes_typed_stage_result_with_evidence` | toy_unit | PASS + Verdict.UNDETERMINED + INCONCLUSIVE + OpenSTA log + synth artifact required-and-met | ✓ |
| `test_wns_negative_surfaces_fail` | negative | FAIL + Verdict.UNDETERMINED + COUNTEREXAMPLE | ✓ |
| `test_docker_unavailable_surfaces_error` | negative | ERROR + Verdict.ERROR | ✓ |
| `test_liberty_file_missing_surfaces_error` | negative | ERROR + Verdict.ERROR + PDK in message | ✓ |
| `test_pass_never_carries_verdict_equivalent` | toy_unit | iterates 5 WNS values; verdict never EQUIVALENT | ✓ |
| `test_fail_never_carries_verdict_equivalent_or_not_equivalent` | toy_unit | FAIL verdict is UNDETERMINED, not NEQ | ✓ |
| `test_synthesis_failed_surfaces_error` | negative | ERROR; "synth" / "yosys" in message | ✓ |
| `test_sta_did_not_run_surfaces_error` | negative | ERROR; "OpenSTA" in message | ✓ |
| `test_timing_agent_exception_surfaces_error` | negative | ERROR; "agent" in message | ✓ |
| `test_regression_wns_zero_with_unflagged_violations_does_not_surface_pass_silently` | regression | WNS=0 + setup_violations=1 → FAIL (legacy timing_passed=True ignored) | ✓ |
| `test_typed_stage_result_evidence_kinds_match_observed_outcome` | artifact_inspection | OpenSTA log + synth netlist + SDC artifact metadata round-trip | ✓ |
| `test_wns_exactly_zero_no_violations_surfaces_pass` | toy_unit | WNS=0 + no violations → PASS | ✓ |
| `test_runtime_and_timestamps_are_populated` | toy_unit | runtime_seconds + ISO8601 | ✓ |
| `test_top_module_metric_passthrough_via_record_helper` | toy_unit | metrics["top_module"] propagated by recorder | ✓ |
| `test_no_publication_when_timing_result_is_none` | toy_unit | None TimingResult → no entry (backward compat) | ✓ |
| `test_defensive_fallback_when_publisher_missed_stage_result` | toy_unit | TimingResult without stage_result → synthesized ERROR | ✓ |
| `test_orchestrator_appends_timing_typed_result_to_stages_typed` | toy_unit (binding) | stages_typed has S1+S2+S3+Timing entries; len ≥ 4 | ✓ |
| `test_product_ready_false_when_timing_fails` | toy_unit (binding) | Timing FAIL → product_ready=False, status=FAIL | ✓ |
| `test_product_ready_false_when_timing_errors` | toy_unit (binding) | Timing ERROR → product_ready=False | ✓ |
| `test_product_ready_true_when_all_four_published_pass` | toy_unit (binding) | All four PASS → product_ready=True | ✓ |
| `test_timing_typed_publish_rate_is_one_when_attempted` | toy_unit | 6 timing outcomes → all publish typed entry | ✓ |
| `test_legacy_timing_passed_field_is_independent_of_typed_status` | regression | legacy timing_passed=True + typed FAIL coexist; rollup follows typed | ✓ |

### Integration (`tests/integration/test_timing_typed_contract.py`) — 5 / 5 passed

| Case | Type | Pass? |
|---|---|---|
| `test_timing_agent_publishes_typed_result_on_tiny_counter_when_docker_unavailable` | real_inspired | ✓ |
| `test_timing_agent_publishes_typed_result_on_picorv32_regs_real_subset` | real_subset | ✓ |
| `test_timing_agent_typed_surface_branches_on_real_rtl` | real_inspired | ✓ |
| `test_orchestrator_end_to_end_publishes_timing_typed_entry` | real_inspired (binding) | ✓ |
| `test_orchestrator_end_to_end_timing_fail_drags_product_ready_false` | real_inspired (binding) | ✓ |

### Cohort (`runs/timing_typed_contract_migration/scripts/run_cohort.py --repro`)

9 cases, 0 mismatches, byte-identical reproducibility across two
runs. Status histogram: 2 PASS / 2 FAIL / 5 ERROR / 0 UNDETERMINED.

### Full unit suite (excluding 3 pre-existing broken collection files)

- **302 passed, 1 skipped, 0 failed** (baseline: 280; +22 new Timing
  tests).
- Pre-existing broken files (out of scope; ignored same as Stage 3
  task): `tests/unit/test_cdc.py`, `tests/unit/test_simulation.py`,
  `tests/unit/test_testbench.py` (legacy import paths).

### Full integration suite

- **107 passed, 0 failed** (baseline: 102; +5 new Timing tests).

## Metrics

| Metric | Value |
|---|---|
| timing_typed_publish_rate | **1.0** (target) |
| timing_pass_rate | 0.222 |
| timing_fail_rate | 0.222 |
| timing_undetermined_rate | 0.0 |
| timing_error_rate | 0.556 |
| false_pass_rate | **0.0** (target) |
| false_equivalent_rate | **0.0** (target — Timing MUST NEVER claim EQUIVALENT) |
| regression_safe_rate | 1.0 |
| mean_runtime_s | 7.9e-05 |
| p95_runtime_s | 0.000566 |
| reproducibility | byte_identical |
| expected_status_match_rate | 1.0 |
| expected_verdict_match_rate | 1.0 |
| stage_kind_is_timing_rate | 1.0 |

## Claim boundaries

See [artifacts/claim_boundaries.md](artifacts/claim_boundaries.md).

- **What works.** Timing publishes a typed `StageResult` on every
  `TimingAgent.analyze()` invocation. The typed verdict reflects WNS
  sign + setup_violations count + synth/STA/Docker/PDK outcomes — NOT
  the legacy `timing_passed` heuristic. The orchestrator appends
  Timing's typed entry into `PipelineResult.stages_typed`,
  gated on Stage 3 having published its typed entry.
  `product_ready` rolls up over S1+S2+S3+Timing. Timing PASS NEVER
  claims `Verdict.EQUIVALENT`.
- **What does not work.** Stage 4 typed surface is still pending; no
  end-to-end run can claim `product_ready=True` until Stage 4
  migrates. Cross-corner / SI / EMI timing analysis is out of scope.
- **What is unknown.** Behaviour of the typed publisher under multi-PVT
  real OpenSTA runs (the cohort uses single-corner synthetic legacy
  fields). Performance on very large designs (ibex full, picorv32 full).

## Blockers

None.

## Remaining risks

- The `StageName` enum in `shared/types.py` does not have a `TIMING`
  value. The Timing typed entry is published under
  `StageName.ORCHESTRATOR` with `metrics["stage_kind"]="TIMING"` for
  disambiguation. A follow-up `shared_types_timing_enum` task can
  extend the enum and migrate this field; the contract layer was
  frozen for this task.
- The orchestrator's typed gate for Timing FAIL / ERROR does not yet
  short-circuit Stage 4 entry. Stage 4 will still run; `product_ready`
  reflects the worst typed status across all published stages, but
  Stage 4 may produce additional ERROR entries on top of a Timing
  FAIL. The `stage4_typed_contract_migration` task can introduce
  Timing-aware gating.
- Real OpenSTA runs via Docker are NOT exercised in this task's
  cohort (they would add 30s+ per case and require a live
  installation). The integration tests do exercise the agent's
  Docker-missing publisher path on real RTL fixtures
  (`tiny_counter`, `picorv32_regs`).

## Next recommended task

See [prompts/next_prompt.md](prompts/next_prompt.md). The natural
next task is `stage4_typed_contract_migration` — apply the same
pattern to Stage 4 (Physical Design) so the typed rollup spans the
full pipeline (S1 + S2 + S3 + Timing + S4) and `product_ready` can
be claimed end-to-end.

## Product-readiness verdict

**product-ready** (for this scoped task — add Timing typed contract
surface and orchestrator binding so `pipeline_run_result.stages`
reflects Timing and `product_ready` rolls up across Stage 1, Stage 2,
Stage 3, AND Timing).

Per [docs/TESTING_RULES.md](../../docs/TESTING_RULES.md) §2 / §6 the
gates are:

1. **All required tests pass.** ✓ — 5/5 required + 22 supporting (22
   unit + 5 integration); focused unit sweep 302 / 1 skipped / 0
   failed; integration 107 passed / 0 failed.
2. **Soundness metric met.** ✓ — `false_pass_rate = 0.0`,
   `false_equivalent_rate = 0.0`, `regression_safe_rate = 1.0`,
   `timing_typed_publish_rate = 1.0`.
3. **Reproducibility.** ✓ — byte-identical cohort verdicts across two
   runs.
4. **No legacy behaviour change beyond the typed surface.** ✓ —
   `TimingResult` gets one additive field; the new path is the typed
   Timing binding + product_ready rollup. Legacy callers reading
   `TimingResult.timing_passed` / `.wns_ns` / `.netlist_path` are
   unaffected.
5. **Claim boundaries declared.** ✓ — [`artifacts/claim_boundaries.md`](artifacts/claim_boundaries.md).
6. **Next prompt concrete.** ✓ — [`prompts/next_prompt.md`](prompts/next_prompt.md).
7. **Realism gate passed.** ✓ — `scripts/validate_test_realism.py`
   reports PASS (see `logs/validation.log`).

**Scope.** The product-ready verdict applies to *this task's
deliverable* — Timing's typed contract surface and the orchestrator's
Timing binding. The end-to-end TapeOut AI pipeline is **not**
product-ready: Stage 4 typed surface still needs to migrate before any
end-to-end run can claim `product_ready=True`. The Timing gap noted in
[runs/stage3_typed_contract_migration/artifacts/claim_boundaries.md](../stage3_typed_contract_migration/artifacts/claim_boundaries.md)
is **closed for Timing**.
