# EVAL_HARNESS_PLAN.md

End-to-end evaluation harness for RTL-AUTOPILOT. Companion to [runs/deep_stage_technical_audit/artifacts/eval_benchmark_deep_audit.md](../runs/deep_stage_technical_audit/artifacts/eval_benchmark_deep_audit.md), [.claude/skills/eval-harness/SKILL.md](../.claude/skills/eval-harness/SKILL.md), [.claude/skills/pipeline-testing/SKILL.md](../.claude/skills/pipeline-testing/SKILL.md), [docs/TESTING_RULES.md](TESTING_RULES.md).

---

## 1. Goal

A single command (`python benchmarks/run_e2e_eval.py --cohort fsm --pdk sky130hd`) produces per-stage 8-metric numbers + reproducibility + cost for the full pipeline on a labelled cohort.

Until this exists, "is the pipeline getting better?" cannot be answered.

---

## 2. Eight required metrics (per stage that produces a verdict)

Per [docs/TESTING_RULES.md](TESTING_RULES.md) §3:

| Metric | Definition |
|---|---|
| `false_safe_rate` | Fraction of mutated cases the engine called `EQUIVALENT` |
| `false_unsafe_rate` | Fraction of identity cases the engine called `NOT_EQUIVALENT` |
| `undetermined_rate` | Fraction the engine could not decide |
| `timeout_rate` | Fraction that timed out |
| `cex_extraction_success_rate` | Fraction of `NOT_EQUIVALENT` whose CEX re-simulates and reproduces divergence |
| `mean_runtime_s` | Mean wall-clock |
| `p95_runtime_s` | p95 wall-clock |
| `reproducibility` | `results.json` byte-identical across two runs |

Foundation + Timing are not verdict-producing per se — they report `runtime + reproducibility` and mark the other six as `n/a` with justification.

---

## 3. Cohorts

| Cohort | Path | Size | Purpose |
|---|---|---|---|
| FSM | `benchmarks/designs/fsms/` | 100 | Foundation parse + Stage 1 healer + Stage 2 coverage + Stage 4 tape-out |
| FSM mutation | runtime-generated from FSM cohort × 9 mutators | ~600 (after seeder fix) | Stage 1 FEC-against-original; soundness |
| picorv32 | `benchmarks/designs/picorv32/` | 1 | Real CPU; Stage 3 splice fix unblocker |
| ibex | `benchmarks/designs/ibex/` | 1 | Real SV CPU; Foundation SV pre-elab |
| Golden tests | `golden_tests/` | 18 | Stage 1 on simple bugs |
| Negative — unrecoverable | synthetic | small | Stage 1 must surface `UNDETERMINED` |
| Negative — bad SDC | synthetic | small | Timing must surface `timing_passed=False` |
| Negative — design bug LVS | synthetic | small | Stage 4 LVS must escalate |

---

## 4. Per-stage metrics emitted

| Stage | Verdict metrics | Quality metrics |
|---|---|---|
| Foundation | n/a (not verdict-producing) | `parse_ok_rate`, `runtime` |
| Stage 1 | 8 required + `iter_count` | `errors_fixed`, `errors_remaining` |
| Stage 2 | 8 required (CDC auto-fix verdict + coverage) | `coverage`, `cdc_violations` |
| Stage 3 | 8 required per technique | `power_reduction_pct`, `area_reduction_pct`, `techniques_accepted` |
| Timing | n/a (analysis) | `wns_ns`, `tns_ns`, `freq_mhz`, `num_cells` |
| Stage 4 | 8 required (synth pass + DRC + LVS) | `gds_produced`, `num_cells_final` |
| Gate F | 8 required (pipeline FEC) | — |

---

## 5. The reproducibility check

Every cohort entry runs **twice**. The two `results.json` are diff'd; mismatched fields outside the whitelist (`timestamp`, `runtime_s`, `cost_usd` rounded) → reproducibility violation.

---

## 6. Implementation order

| Order | Task | Allowed files | Done criterion |
|---|---|---|---|
| 1 | `eval_harness_e2e_v1` | `benchmarks/run_e2e_eval.py` (NEW), `benchmarks/eval_cohort.py` (NEW), `tests/integration/test_eval_harness.py` (NEW) | 8 metrics × stages × FSM cohort + picorv32 emitted |
| 2 | `eval_harness_negative_cohort` | `benchmarks/eval_negative_cohort.py` (NEW) | negative cohort emits expected verdicts |
| 3 | `eval_harness_reproducibility` | small edits to runner | every cohort entry passes byte-identical |
| 4 | `eval_harness_cost_regression` | `benchmarks/cost_regression.py` (NEW) | per-commit cost regression in CI |
| 5 | `eval_harness_e2e_v2_full` | rolls 1-4 together | one-command full eval; CI-gated |

Tasks are small. Task 1 unlocks the rest.

---

## 7. results.json schema (whole-pipeline)

Single canonical JSON per cohort entry, plus an aggregated `cohort_summary.json`:

```jsonc
{
  "cohort": "fsm",
  "case": "FSM4",
  "schema_version": "1.0",
  "run_id": {...},
  "input": {...},
  "pipeline_verdict": "product_ready | not_product_ready | failed",
  "pipeline_fec": {"verdict": "EQUIVALENT", "cex_path": null, "runtime_s": 4.2},
  "stages": {
    "foundation": {...},
    "stage1":     {...},
    "stage2":     {...},
    "stage3":     {...},
    "timing":     {...},
    "stage4":     {...}
  },
  "evidence": {
    "false_safe_rate": 0.0,
    "false_unsafe_rate": 0.0,
    "undetermined_rate": 0.0,
    "timeout_rate": 0.0,
    "cex_extraction_success_rate": null,
    "mean_runtime_s": 12.5,
    "p95_runtime_s": 18.2,
    "reproducibility": "byte_identical"
  },
  "claim_boundaries": {"what_works": [...], "what_does_not_work": [...], "what_is_unknown": [...]},
  "cost": {"total_usd": 0.45, "by_stage_usd": {...}, "by_model": {...}}
}
```

`cohort_summary.json` aggregates per-case results: mean + p95 + per-metric histogram + cohort-wide `false_safe_rate`.

---

## 8. Gates

A cohort run is "green" iff:
- `false_safe_rate == 0.0` (release-blocker).
- `false_unsafe_rate <= threshold` (declared per cohort).
- `reproducibility == "byte_identical"`.
- Cost within budget.
- All required artifacts present per task.

---

## 9. CI integration (Phase 6+)

After the harness exists:
- Run on every PR touching FEC / Foundation / agents / orchestrator.
- Compare `cohort_summary.json` to baseline; fail if a metric regresses beyond tolerance.

Not in scope for the first task; the harness itself comes first.

---

## 10. What this plan is NOT

- Not a "build a benchmark JSON" plan — the JSON shape is already in [docs/DASHBOARD_AND_OUTPUT_PLAN.md](DASHBOARD_AND_OUTPUT_PLAN.md).
- Not a "tune for a number" plan. See [docs/TESTING_RULES.md](TESTING_RULES.md) §5 anti-pattern: "Tuning per-case knobs until a specific benchmark passes."
- Not a way to claim numbers we have not produced. Until task 1 ships, claims about pipeline behaviour stay "not measured" in `claim_boundaries.md`.
