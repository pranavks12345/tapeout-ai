# DASHBOARD_AND_OUTPUT_PLAN.md

The output experience for RTL-AUTOPILOT — the artifact bundle (always on) and the dashboard (demo today, replaced later). Mirror at [runs/original_rtl_to_gdsii_operating_system/artifacts/dashboard_and_output_plan.md](../runs/original_rtl_to_gdsii_operating_system/artifacts/dashboard_and_output_plan.md).

---

## What "output" must accomplish

The output is the trust surface. A hardware engineer must be able to:

1. **Understand at a glance** whether the run succeeded, partial-succeeded, or failed.
2. **Trace every number** to a deterministic source.
3. **Reproduce** the run with one command.
4. **Inspect counterexamples** when FEC, sim, DRC, or LVS surfaced one.
5. **Compare** two runs (A vs B) on the same design or two designs on the same pipeline.

The current output (`output/`, `outputs/`, `test_output/`, plus `runs/<task>/`) does not meet (3)–(5) and only partially meets (1)–(2). The reset replaces it with a canonical **per-run artifact bundle**.

---

## Canonical per-run artifact bundle

```
runs/<task>/
├── RESULTS.md                          # human report — pipeline verdict + per-stage status
├── state.json                          # orchestrator RunState (typed)
├── results/
│   └── results.json                    # machine-readable summary (schema below)
├── manifest.json                       # bundle manifest (file list + SHA256)
├── claim_boundaries.md                 # what works / what doesn't / what's unknown
├── reproducer.sh                       # `bash reproducer.sh` re-runs and produces byte-identical results.json
├── artifacts/
│   ├── foundation/
│   │   ├── manifest.json
│   │   ├── db.json | db.pkl            # UnifiedDatabase snapshot (typed)
│   │   ├── parse_report.md
│   │   ├── dialect.json
│   │   ├── fsm_extracted.json
│   │   ├── sdc_parsed.json
│   │   └── vcd_summary.json
│   ├── stage1/
│   │   ├── manifest.json
│   │   ├── iterations/                 # per-iteration agent invocations
│   │   ├── healed_rtl/*.v
│   │   ├── fec_verdicts.json
│   │   └── cost.json
│   ├── stage2/
│   │   ├── manifest.json
│   │   ├── cdc.json
│   │   ├── testbench.v
│   │   ├── scenarios.json
│   │   ├── sim.log
│   │   ├── waveform.vcd
│   │   └── coverage.json
│   ├── stage3/
│   │   ├── manifest.json
│   │   ├── baseline_synth.json
│   │   ├── technique_<n>_attempt_<m>.json
│   │   ├── optimized_rtl/*.v
│   │   ├── fec_verdicts.json
│   │   └── cost.json
│   ├── timing/
│   │   ├── manifest.json
│   │   ├── synth.v
│   │   ├── constraints.sdc
│   │   ├── sta.log
│   │   └── timing.json
│   ├── stage4/
│   │   ├── manifest.json
│   │   ├── synth.v
│   │   ├── post_route_sta.log
│   │   ├── floorplan.def
│   │   ├── place.def
│   │   ├── cts.def
│   │   ├── route.def
│   │   ├── design.gds
│   │   ├── drc.rpt
│   │   ├── lvs.rpt
│   │   └── healing_log.json
│   ├── pipeline_fec/
│   │   ├── verdict.json
│   │   └── cex/                        # counterexamples if NOT_EQUIVALENT
│   ├── memory/
│   │   └── curator_<n>.json
│   ├── changed_files.txt               # what code changed in this run (vs base)
│   └── allowed_files.txt               # blast radius for this run
├── prompts/
│   ├── next_prompt.md                  # next-session prompt
│   └── *.md                            # auxiliary prompts (this reset uses many)
└── logs/                               # raw stdout/stderr per stage (gzipped if > N MB)
```

The bundle is **self-describing** (every dir has a `manifest.json` with SHA256s) and **self-reproducing** (`reproducer.sh` regenerates it).

---

## `results.json` schema (machine-readable)

Single canonical JSON consumed by Bundle-Auditor, dashboards, eval harness, and CI gates:

```jsonc
{
  "schema_version": "1.0",
  "run_id": {
    "name": "picorv32_full_2026-05-13",
    "started_at": "2026-05-13T10:00:00Z",
    "ended_at": "2026-05-13T10:34:12Z",
    "commit_sha": "f7f1b73",
    "user": "pranav"
  },
  "input": {
    "path": "benchmarks/designs/picorv32/",
    "files": ["picorv32.v"],
    "top_module": "picorv32",
    "language": "verilog2001",
    "sdc": null,
    "vcd": null,
    "constraints": null,
    "target_freq_mhz": 100.0,
    "target_pdk": "sky130hd",
    "priority": "balanced"
  },
  "pipeline_verdict": "product_ready | not_product_ready | failed",
  "pipeline_fec": {
    "verdict": "EQUIVALENT | NOT_EQUIVALENT | UNDETERMINED | NOT_RUN",
    "cex_path": null,
    "runtime_s": 0.0
  },
  "stages": {
    "foundation": { "status": "OK", "runtime_s": 2.1, "metrics": { "modules": 8, "signals": 259, "clocks": 2, "fsms": 2 }, "error": null },
    "stage1":     { "status": "OK | UNDETERMINED | ERROR | SKIPPED", "runtime_s": 0.0, "iterations": 0, "errors_fixed": 0, "errors_remaining": 0, "fec_against_original": "EQUIVALENT|...|NOT_RUN", "cost_usd": 0.0, "error": null },
    "stage2":     { "status": "...", "runtime_s": 0.0, "cdc_violations": 0, "coverage": 0.0, "testbench_compiled": true, "cost_usd": 0.0, "error": null },
    "stage3":     { "status": "...", "runtime_s": 0.0, "techniques_attempted": [], "power_reduction_pct": 0.0, "area_reduction_pct": 0.0, "fec_verdicts": [], "cost_usd": 0.0, "error": null },
    "timing":     { "status": "...", "runtime_s": 0.0, "wns_ns": null, "tns_ns": null, "achieved_freq_mhz": null, "num_cells": null, "clock_name": null, "error": null },
    "stage4":     { "status": "...", "runtime_s": 0.0, "synthesis_passed": false, "timing_passed": false, "drc_clean": false, "lvs_clean": false, "gds_file": null, "num_cells": null, "error": null }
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
  "claim_boundaries": {
    "what_works": [],
    "what_does_not_work": [],
    "what_is_unknown": []
  },
  "cost": {
    "total_usd": 0.0,
    "by_stage_usd": {},
    "by_model": {}
  }
}
```

Fields not yet measured are explicitly `null` (never inferred). The `evidence` block is mandatory for any task involving FEC / sim / repair / optimization; for Foundation-only runs the eight metrics are `null` with a note.

---

## `RESULTS.md` (human report)

Template (full version in [TASK_LIFECYCLE.md](TASK_LIFECYCLE.md)):

```markdown
# RESULTS.md — <task_name>

**Task.** <one-sentence>
**Author.** <model + user>
**Date.** <YYYY-MM-DD>
**Commit.** <sha>
**Verdict.** product-ready | not product-ready | failed

## Pipeline summary

| Stage | Status | Runtime | Notes |
|---|---|---|---|
| Foundation | OK | 2.1 s | 8 modules / 259 signals / 2 clocks / 2 FSMs |
| Stage 1 | OK | … | … |
| Stage 2 | OK | … | … |
| Stage 3 | OK | … | … |
| Timing | OK | … | WNS=…, freq=… |
| Stage 4 | OK | … | GDS=picorv32.gds, DRC clean, LVS clean |
| Pipeline-FEC | EQUIVALENT | … | — |

## Commands run
…

## Test cases
…

## Metrics (eight required if applicable)
…

## Claim boundaries
- What works.
- What does not work.
- What is unknown.

## Blockers
…

## Remaining risks
…

## Next recommended test
…

## Product-readiness verdict
…
```

---

## Dashboard

Today: `dashboard.py` (300 LOC) + `dashboard_preview.html` (~2,000 LOC). Single-process `http.server` with module-level mutable state. **Keep as demo. Do NOT extend in this reset.**

The reset specifies the next dashboard's *contract*, not its code:

### Read-only views (MVP)

1. **Run list.** All `runs/<task>/` with verdict, runtime, cost, top design.
2. **Run detail.** A single bundle — per-stage status, claim boundaries, reproducer command, downloads (GDS, netlist, SDC, reports).
3. **Counterexample inspector.** FEC `NOT_EQUIVALENT` CEX from `artifacts/<stage>/cex/` rendered as an input table + diff against expected outputs.
4. **A vs B compare.** Pick two runs (same design or two designs); diff `results.json` side-by-side.
5. **Memory inspector.** Tier 0 (current run) + Tier 1 (per-repo SQLite) — searchable by `topic`, `scope`, `evidence`.

### Interactive views (later)

6. **Live run watcher.** WebSocket stream of `state.json` updates; render per-stage progress.
7. **Checkpoint approver.** Same `_checkpoint` UX, persisted to `runs/<task>/checkpoints/`.
8. **What-if.** Re-run a single stage with different params (e.g. `target_freq=80MHz`) from a finished bundle.

### What the dashboard is NOT

- Not multi-tenant (per-user state) until Phase 5+.
- Not a hosted SaaS.
- Not a real-time multi-run scheduler (that's the orchestrator's job).

### Implementation contract

- **Backend.** FastAPI service that *only reads from* `runs/<task>/` + per-repo SQLite. The orchestrator writes; the dashboard reads. (Today's `dashboard.py` holds run state in-process — this is exactly what to avoid in the rewrite.)
- **Frontend.** Single SPA. Mockups: tables for run lists, side-by-side diff for compares, monospace blocks for CEX inspection.
- **Auth.** None for MVP (localhost). Phase 6+: simple Basic auth or GitHub OAuth.
- **Deployment.** `python -m rtl_autopilot.dashboard --runs ./runs --memory .rtl-autopilot/memory.sqlite --port 8080`.

---

## What old dashboard code is useful

- `dashboard_preview.html` — extract the **layout shape** (file upload, progress log, decision gate, download list, AI chat). The Phase 5+ SPA can mirror this UX.
- `dashboard.py` — extract the **decision-gate UX contract** (already wired to `orchestrator._checkpoint`). Preserve in the rewrite.
- `report_generator.py` — extract the **HTML report shape**, but the new dashboard reads from `results.json` directly; report.html becomes redundant.

Discard: the single-process state model. Replace with bundle-driven reads.

---

## Minimum useful output experience (Phase 3 target)

To declare the output story shippable, the run must produce:

1. `runs/<task>/RESULTS.md` (human report).
2. `runs/<task>/results/results.json` (machine schema).
3. `runs/<task>/artifacts/<stage>/manifest.json` for every stage that ran.
4. `runs/<task>/claim_boundaries.md`.
5. `runs/<task>/reproducer.sh` that regenerates `results.json` byte-identically.
6. `make task-status TASK=<task>` shows a valid summary.
7. `make validate-task TASK=<task>` exits 0.

The dashboard is **not** required for the MVP — the bundle is. Dashboard is a *renderer* of the bundle.

---

## Output anti-patterns

- `output/optimized_*.v` written alongside `outputs/counter.gds` alongside `test_output/demo_motor_ctrl/` — three conventions, no canonical bundle. **Forbid in the reset; all writes go to `runs/<task>/`.**
- `metrics.json` without claim boundaries. **Forbid; bundle must include `claim_boundaries.md`.**
- HTML report whose numbers don't match `results.json`. **Forbid; reporter reads from `results.json` only.**
- Inferred verdicts. **Forbid; `drc_clean=True` only after Magic actually returned clean. macOS skip → `drc_clean=null` with reason.**
- Bundles with `*_2.v` / `*_2.sdc` macOS Finder dups. **Forbid; cleanup task before bundle is published.**

---

## Output ownership

- **Orchestrator** writes per-stage artifacts atomically.
- **Bundle-Auditor agent** runs at end-of-run, validates the bundle, writes `audit_report.md`.
- **Dashboard** (Phase 5+) reads only.
- **CI / eval harness** reads `results.json` only.
- **Hardware engineer** reads `RESULTS.md` first; drills into artifacts for evidence.
