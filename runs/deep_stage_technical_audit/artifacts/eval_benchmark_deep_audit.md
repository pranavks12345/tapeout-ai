# eval_benchmark_deep_audit.md

**Subsystem.** Benchmarks + evals.
**Code locus.** [benchmarks/](../../../benchmarks/), [golden_tests/](../../../golden_tests/), [tests/](../../../tests/), prior runs under [runs/](../../../runs/).

---

## 1. Benchmarks that exist

| Path | Purpose | Status |
|---|---|---|
| [benchmarks/fsm_baseline.py](../../../benchmarks/fsm_baseline.py) | Foundation × 100 FSMs | WORKING — 99/100 pass |
| [benchmarks/run_10_fsms_full.py](../../../benchmarks/run_10_fsms_full.py) | Curated 10-FSM full pipeline | WORKING — 8 attempted, 3 succeed |
| [benchmarks/run_benchmark.py](../../../benchmarks/run_benchmark.py) | Generic runner (any subset of stages) | WORKING |
| [benchmarks/fsm_mutation_seeder.py](../../../benchmarks/fsm_mutation_seeder.py) | 9 mutators × FSM cohort | PARTIAL — 4/15 still `not_applicable` in latest run |
| [benchmarks/designs/fsms/](../../../benchmarks/designs/fsms/) | NYU GUIDE 100 FSMs | corpus |
| [benchmarks/designs/picorv32/](../../../benchmarks/designs/picorv32/) | YosysHQ picorv32 (submodule) | Foundation pass; Stage 3 fails |
| [benchmarks/designs/ibex/](../../../benchmarks/designs/ibex/) | lowRISC ibex (submodule) | not yet end-to-end |
| [golden_tests/test_01..18/](../../../golden_tests/) | 18 buggy/fixed Verilog pairs | 6/9 pass; 12 unmeasured |
| [tests/unit/test_formal_equivalence.py](../../../tests/unit/test_formal_equivalence.py) | 84 FEC unit tests | passing |
| [tests/integration/test_sv_*.py](../../../tests/integration/) | B3C/D/E SV cohort | passing |

---

## 2. Which are meaningful

| Benchmark | Measures | Useful? |
|---|---|---|
| `fsm_baseline.py` | Foundation parse robustness | YES — locks 99/100 |
| `run_10_fsms_full.py` | Full pipeline on small designs | YES — but DRC/LVS inferred |
| `tests/unit/test_formal_equivalence.py` | FEC soundness | **YES** — strongest asset |
| `tests/integration/test_sv_*.py` | FEC × sv2v cohort | YES |
| `golden_tests/` 1–6 | Stage 1 on simple bugs | YES |
| `fsm_mutation_seeder.py` (post-fix) | Stage 1 FEC-against-original | YES — once Stage 1 FEC gate ships |

---

## 3. Which are broken

| Benchmark | Failure |
|---|---|
| `fsm_mutation_seeder.py` | partially fixed; 4/15 `not_applicable` in latest run; older runs all `not_applicable` |
| Coverage reporting in `run_10_fsms_full.py` | `coverage: 0.0` universally (Verilator flag propagation) |
| `golden_tests/` 7–18 | not measured |
| `picorv32_*.json` | Stage 3 produces `optimization_fec_passed=false` (the splice bug) |
| `FSM*/metrics.json` | `drc_clean`/`lvs_match` inferred, not real |

---

## 4. Why mutation seeder says `not_applicable`

[benchmarks/fsm_mutation_seeder.py:387](../../../benchmarks/fsm_mutation_seeder.py):

```python
if not _site_found:
    res.error_reason = "mutation_not_applicable"
```

The mutator's site-detection regexes are over-specific. They look for `<=` / `=` / `default:` / sensitivity-list patterns at offsets the Foundation may have re-emitted differently. When Foundation rewrites RTL (e.g. normalising whitespace), the seeder's regex misses the site → `not_applicable`.

The latest run [mutation_run_1777181694.json](../../../benchmarks/results/fsm_mutation/) shows 4/15 `not_applicable` — i.e. the seeder is partially fixed but not fully. The earlier `0/27` framing in CLAUDE.md is outdated; the bug is now intermittent rather than universal.

The clean fix: site detection should use AST positions from `UnifiedDatabase`, not raw-text regex.

---

## 5. What 100-FSM benchmark proves

- **Foundation parse robustness.** 99/100 FSMs parse without crash. The 1 failure is captured (the seeder bug is downstream of this).
- It does **not** prove Stage 1/2/3/4 work on those 100 — only Foundation.

---

## 6. What picorv32 benchmark proves

- **Foundation handles a 3,049-LOC real CPU** in 2.03 s.
- **Stage 3 FEC gate correctly refuses** the broken splice's output.
- It does **not** prove Stage 1 healing, Stage 2 coverage, Stage 3 optimization, Timing meaningfulness, or Stage 4 tape-out on picorv32 (none of those work today on it).

---

## 7. What ibex benchmark does NOT prove

- ibex is a submodule but Foundation has not been demonstrated end-to-end on it. The SV pre-elab fragility is the blocker. No ibex-anything is proven today.

---

## 8. Integration tests missing

- End-to-end pipeline test (Foundation → S1 → S2 → S3 → Timing → S4) on a small FSM.
- Resume-after-failure test.
- Budget-overage test.
- Reproducibility test (byte-identical `results.json` across two runs).
- Cost regression test (per-stage USD bound).
- Stage 1 FEC-against-original cohort.
- Stage 3 splice fixture (multi-module).
- Stage 4 real-DRC fixture (known-clean GDS + known-violating GDS).

---

## 9. Whole-pipeline metrics schema

Per [.claude/skills/pipeline-testing/SKILL.md](../../../.claude/skills/pipeline-testing/SKILL.md) + [docs/DASHBOARD_AND_OUTPUT_PLAN.md](../../../docs/DASHBOARD_AND_OUTPUT_PLAN.md) §"results.json schema":

```json
{
  "schema_version": "1.0",
  "run_id": {...},
  "input": {...},
  "pipeline_verdict": "product_ready | not_product_ready | failed",
  "pipeline_fec": {"verdict": "...", "cex_path": null, "runtime_s": 0.0},
  "stages": {
    "foundation": {"status": "OK", "runtime_s": 2.1, "metrics": {...}, "error": null},
    "stage1":     {"status": "OK", "runtime_s": ..., "iterations": ..., "errors_fixed": ..., "errors_remaining": ..., "fec_against_original": "...", "cost_usd": ..., "error": null},
    "stage2":     {"status": "...", "runtime_s": ..., "cdc_violations": ..., "coverage": ..., "testbench_compiled": ..., "cost_usd": ..., "error": null},
    "stage3":     {"status": "...", "techniques_attempted": [...], "power_reduction_pct": ..., "area_reduction_pct": ..., "fec_verdicts": [...], "cost_usd": ..., "error": null},
    "timing":     {"status": "...", "wns_ns": null, "tns_ns": null, "achieved_freq_mhz": null, "num_cells": null, "clock_name": null, "error": null},
    "stage4":     {"status": "...", "synthesis_passed": false, "timing_passed": false, "drc_clean": null, "lvs_clean": null, "gds_file": null, "num_cells": null, "error": null}
  },
  "evidence": {
    "false_safe_rate": null,
    "false_unsafe_rate": null,
    "undetermined_rate": null,
    "timeout_rate": null,
    "cex_extraction_success_rate": null,
    "mean_runtime_s": null,
    "p95_runtime_s": null,
    "reproducibility": "byte_identical | drifted | not_measured"
  },
  "claim_boundaries": {"what_works": [], "what_does_not_work": [], "what_is_unknown": []},
  "cost": {"total_usd": 0.0, "by_stage_usd": {}, "by_model": {}}
}
```

`null` is mandatory when a metric is not measured — never inferred.

---

## 10. Reproducibility plan

Every run task must produce `runs/<task>/reproducer.sh`:

```bash
#!/usr/bin/env bash
set -euo pipefail
git checkout <commit_sha>
pip install -r requirements.txt
python cli.py run <input_path> [flags] --output runs/<task>/ --seed <seed>
diff runs/<task>/results/results.json /tmp/expected_results.json
```

A repro check passes if `diff` exits 0 (modulo timestamps in a whitelist of fields).

---

## 11. First eval harness task

**`eval_harness_e2e_v1`** (roadmap task 23).

Allowed files:
- `benchmarks/run_e2e_eval.py` (NEW)
- `benchmarks/eval_cohort.py` (NEW) — labelled FSM cohort + picorv32.
- `tests/integration/test_eval_harness.py` (NEW)
- `runs/eval_harness_e2e_v1/`.

Forbidden: any agent / orchestrator implementation.

Done: per-stage 8-metric numbers emitted for each cohort entry; reproducibility byte-identical across two runs; cost recorded.

See [../prompts/eval_harness_prompt.md](../prompts/eval_harness_prompt.md).

---

## 12. Eval gaps summary

| Gap | Impact |
|---|---|
| No Stage 1 mutation-cohort eval with FEC gate | can't measure `false_safe_rate` on Stage 1 |
| No Stage 2 coverage cohort | can't measure real coverage |
| No Stage 3 per-technique fixture | can't measure technique efficacy |
| No Stage 4 DRC/LVS cohort | can't measure tape-out pass rate |
| No reproducibility check | can't prove byte-identical |
| No cost regression | can't catch a 10× cost regression |
| No retrieval-assist eval | can't measure if memory helps |
