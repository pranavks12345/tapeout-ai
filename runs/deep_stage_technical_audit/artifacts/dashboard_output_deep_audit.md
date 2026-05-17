# dashboard_output_deep_audit.md

**Subsystem.** Dashboard + output.
**Code locus.** [dashboard.py](../../../dashboard.py) (300 LOC, ~18 KB), [dashboard_preview.html](../../../dashboard_preview.html) (38 KB), [report_generator.py](../../../report_generator.py) (281 LOC). Output dirs: [output/](../../../output/), [outputs/](../../../outputs/), [test_output/](../../../test_output/). Per-task runs: [runs/](../../../runs/).
**Companion doc.** [docs/DASHBOARD_AND_OUTPUT_PLAN.md](../../../docs/DASHBOARD_AND_OUTPUT_PLAN.md).

---

## 1. What the dashboard does today

[dashboard.py](../../../dashboard.py):
- Single-process `http.server` (`module-level state dict at line 26; threading.Lock at line 34`).
- File-upload UX (RTL / SDC / VCD / libs / testbench).
- Live progress streamed to the browser (regex-routes log lines to stages via the patterns at lines 104-114).
- Stage-boundary checkpoint UX wired to the orchestrator's `user_callback`. Decisions: `continue / retry / skip / abort`.
- AI sidebar via `anthropic` for design discussion.
- Output file downloads from the run's output dir.

[dashboard_preview.html](../../../dashboard_preview.html) is a single-file SPA-ish HTML+JS — file upload, progress log, decision gate, download list, AI chat. ~2,000 lines. Demoable.

---

## 2. What is demoable

- Drop an RTL file in the upload zone.
- Watch the progress log (per-stage entries).
- Approve / retry at a stage gate.
- Download the optimized RTL / GDS / report.

Sufficient for a small-design demo. **Not multi-user.**

---

## 3. What is unsafe / single-user / global state

[dashboard.py:26](../../../dashboard.py):

```python
state = {
    "config": {},
    "progress": [],
    "decisions_pending": [],
    "wizard_step": 0,
    "user_context": "",
    "upload_dir": "",
    "output_dir": "",
    # ...
}
lock = threading.Lock()
```

A **single global dict** guarded by a single lock. Any browser session sees the same `state`. Two simultaneous users → race; one user's progress is the other user's progress. Acceptable for local demos; unacceptable for hosting.

The downstream rewrite (Phase 5+ per [docs/DASHBOARD_AND_OUTPUT_PLAN.md](../../../docs/DASHBOARD_AND_OUTPUT_PLAN.md) §"Implementation contract") replaces `dashboard.py` with a FastAPI service that **only reads from `runs/<task>/`** + per-repo SQLite. The orchestrator writes; the dashboard reads.

---

## 4. What output artifacts exist

| Path | Source | Status |
|---|---|---|
| `output/optimized_*.v` | `_write_outputs` | active |
| `output/project/*.v` | same | multi-file projects |
| `output/testbench.v` | Stage 2 | active |
| `output/constraints.sdc` | Timing | active |
| `output/synth.v` | Timing | active |
| `output/<top>.gds` | Stage 4 | active when Stage 4 ran |
| `output/<top>.def` | Stage 4 | active when Stage 4 ran |
| `output/metrics.json` | `PipelineResult.get_metrics` | active |
| `output/report.html` | `report_generator.py` | active |
| `outputs/counter.gds` | a legacy dashboard demo | stale |
| `test_output/demo_motor_ctrl/` | older test runs | stale |
| `runs/<task>/RESULTS.md` | task lifecycle (this audit + every prior task) | active |
| `runs/<task>/results/results.json` | task lifecycle | active where written |
| `runs/<task>/artifacts/*` | task lifecycle | active where written |
| `runs/<task>/state.json` | NOT WRITTEN TODAY | target |
| `runs/<task>/manifest.json` | NOT WRITTEN TODAY | target |
| `runs/<task>/reproducer.sh` | NOT WRITTEN TODAY | target |

**Three live output conventions** = no canonical bundle. The dashboard reads from one place; CI from another; humans from a third.

---

## 5. What a run bundle should contain

Per [docs/DASHBOARD_AND_OUTPUT_PLAN.md](../../../docs/DASHBOARD_AND_OUTPUT_PLAN.md):

```
runs/<task>/
├── RESULTS.md
├── state.json
├── manifest.json
├── claim_boundaries.md
├── reproducer.sh
├── results/results.json
├── artifacts/
│   ├── foundation/
│   ├── stage1/
│   ├── stage2/
│   ├── stage3/
│   ├── timing/
│   ├── stage4/
│   ├── pipeline_fec/
│   ├── memory/
│   ├── changed_files.txt
│   └── allowed_files.txt
├── prompts/
└── logs/
```

Every dir has a `manifest.json` with SHA256 hashes. The bundle is **self-describing** + **self-reproducing** (`bash reproducer.sh` regenerates `results.json` byte-identically).

---

## 6. What users should see after each stage

| Stage | Key surface |
|---|---|
| Foundation | `parse_report.md` per-file status + `db.json` summary |
| Stage 1 | per-iteration log + `fec_verdicts.jsonl` + healed RTL diff |
| Stage 2 | testbench + coverage % + CDC report |
| Stage 3 | per-technique attempt + FEC verdict + before/after metrics |
| Timing | WNS / TNS / freq (or `unmeasurable` with reason) |
| Stage 4 | GDS preview + DRC/LVS verdicts (real, with raw `.rpt`) |
| Gate F | pipeline FEC verdict |
| End | `RESULTS.md` + `claim_boundaries.md` + `reproducer.sh` |

---

## 7. What should be downloadable

| File | Why |
|---|---|
| `optimized.v` | the optimized RTL |
| `testbench.v` | the generated TB |
| `synth.v` | gate-level netlist |
| `constraints.sdc` | normalised SDC |
| `design.gds` | tape-out artifact |
| `design.def` | floorplan |
| `drc.rpt` / `lvs.rpt` | sign-off reports |
| `results.json` | machine-readable summary |
| `RESULTS.md` | human report |
| `reproducer.sh` | reproducibility |
| `bundle.zip` | the whole thing |

---

## 8. How the dashboard should map to memory / orchestrator

- **Orchestrator writes; dashboard reads.** No in-process state. The dashboard reads `runs/<task>/state.json` to render live progress.
- **Memory inspector.** Tier 0 (current run JSONL) + Tier 1 (per-repo SQLite) — searchable by topic / scope / evidence.
- **Counterexample inspector.** FEC `NOT_EQUIVALENT` CEX from `artifacts/<stage>/cex/` rendered as input table + diff.
- **A vs B compare.** Pick two runs; diff `results.json` side-by-side.

The dashboard becomes a *renderer* of the bundle. Nothing it shows is computed in-process.

---

## 9. First output experience fix

**`output_canonical_bundle`** (roadmap task 14).

Allowed files:
- `shared/bundle/__init__.py` (NEW)
- `shared/bundle/writer.py` (NEW) — atomic per-stage writes + manifest.json + SHA256.
- `cli.py` (flag surface: `--output` → `runs/<run>/`; deprecate writes to `output/` / `outputs/`).
- `report_generator.py` (rewrite — read `results.json`; no in-process `PipelineResult` consumption).
- `tests/integration/test_canonical_bundle.py` (NEW).
- `runs/output_canonical_bundle/`.

Forbidden: any agent / orchestrator implementation code.

**Tests.**
1. CLI run on FSM4 writes `runs/<run>/{RESULTS.md, state.json, manifest.json, claim_boundaries.md, reproducer.sh, results/results.json, artifacts/<stage>/manifest.json}`.
2. `make validate-task TASK=<run>` exits 0.
3. `bash runs/<run>/reproducer.sh` regenerates `results.json` byte-identically.

**Done.** Every CLI run produces a canonical bundle. `dashboard.py` stays as demo (not extended).

See [../prompts/dashboard_output_prompt.md](../prompts/dashboard_output_prompt.md).

---

## 10. Dashboard / output contract

### Bundle contract
```python
@dataclass
class ArtifactBundle:
    run_id: RunId
    paths: dict[Stage, Path]                       # per-stage manifests
    results_json: Path
    results_md: Path
    state_json: Path
    claim_boundaries_md: Path
    reproducer_sh: Path
    manifest_json: Path                            # SHA256 list of every file
    schema_version: str = "1.0"
```

### Run report contract

[results/results.json schema](../../../docs/DASHBOARD_AND_OUTPUT_PLAN.md) §"results.json schema (machine-readable)". Repeated here for the audit, but canonical version stays in the dashboard plan.

### Dashboard contract (Phase 5+)
- **Backend.** FastAPI; reads `runs/` + per-repo SQLite.
- **Frontend.** Single SPA.
- **Auth.** None for MVP (localhost). Basic auth / OAuth later.
- **Deployment.** `python -m rtl_autopilot.dashboard --runs ./runs --memory .rtl-autopilot/memory.sqlite --port 8080`.

---

## 11. Output anti-patterns to refuse

- `output/optimized_*.v` alongside `outputs/counter.gds` alongside `test_output/demo/`. **Forbid: all writes → `runs/<task>/`.**
- `metrics.json` without `claim_boundaries.md`. **Forbid.**
- `report.html` whose numbers don't match `results.json`. **Forbid: reporter reads from `results.json` only.**
- Inferred verdicts (`drc_clean=True` from `routing_passed`). **Forbid: real DRC only; macOS skip → `drc.clean=None` with reason.**
- Bundles with `*_2.v` / `*_2.sdc` macOS Finder duplicates. **Forbid: cleanup task before bundle is published.**
