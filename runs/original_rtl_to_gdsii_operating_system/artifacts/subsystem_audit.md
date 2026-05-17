# subsystem_audit.md

Subsystem-level reclassification for the **RTL-AUTOPILOT (RTL-to-GDSII)** direction, replacing the pivot-era classifications in `docs/AGENT_REUSE_DECISION.md`, `docs/KG_RAG_REUSE_DECISION.md`, and `docs/REPO_REUSE_STRATEGY.md`.

See [subsystem_matrix.csv](subsystem_matrix.csv) for the machine-readable form.

---

## Subsystem groupings (15)

The repo decomposes into the following subsystems. The minimum cover requested by the reset is preserved (RTL intake, design understanding, verification, synthesis, physical-design flow, OpenROAD/OpenLane tooling, timing, DRC/LVS, agent orchestration, KG / RAG, dashboard / UI, output, eval, workflow / scripts, docs / prompts, stale).

| # | Subsystem | Code locus |
|---|---|---|
| 1 | RTL intake | `cli.py`, `core/project_context.py`, `core/project_manager.py`, `dashboard.py` upload path |
| 2 | Design understanding (Stage 0) | `foundation/` |
| 3 | Healing (Stage 1) | `agents/stage1_healing/` |
| 4 | Verification (Stage 2) | `agents/stage2_verification/` |
| 5 | Optimization + Synthesis (Stage 3) | `agents/stage3_optimization/` |
| 6 | Timing analysis | `agents/timing/`, `core/pdk_config.py`, `shared/constraints.py` |
| 7 | Physical design (Stage 4) | `agents/stage4_physical/`, `core/pdk_config.py` |
| 8 | DRC / LVS | `agents/stage4_physical/{drc_agent,lvs_agent}.py` |
| 9 | OpenROAD / OpenLane tooling | `agents/stage4_physical/openroad_client.py`, Docker images |
| 10 | Formal-equivalence (cross-cutting gate) | `shared/formal_equivalence.py`, `tests/unit/test_formal_equivalence.py` |
| 11 | Orchestration | `orchestrator/pipeline_orchestrator.py`, `orchestrator/interactive_controller.py` |
| 12 | KG / memory layer | `kg/`, `utils/neo4j_client.py`, `data/knowledge/` |
| 13 | Dashboard / UI | `dashboard.py`, `dashboard_preview.html` |
| 14 | Output / artifacts | `output/`, `outputs/`, `test_output/`, `report_generator.py`, per-run `runs/<task>/` |
| 15 | Benchmark / eval infrastructure | `benchmarks/`, `golden_tests/`, `tests/` |
| 16 | Workflow / scripts | `scripts/`, `Makefile`, `.claude/` |
| 17 | Docs / prompts | `docs/`, `PROJECT.md`, `AUDIT.md` |
| 18 | Stale / dead | top-level orphans, `Extra/`, `backups/`, `_*` sentinels, `test_suite/`, `tests/fixtures 2/` |

The cross-cutting subsystem (10 — Formal-equivalence) sits inside `shared/` but is conceptually a separate gate that every stage may call.

---

## Per-subsystem write-ups

### 1 — RTL intake

**What exists.** `cli.py` accepts a file or project directory, plus `--freq`, `--sdc`, `--vcd`, `--constraints`, `--priority`, `--no-stage4`, `--no-report`, `--quiet`. `core/project_context.py` carries user goals + NL constraints. `core/project_manager.py` handles file/project lifecycle. `dashboard.py` accepts uploads (RTL, SDC, VCD, libs, testbench).

**Works.** File/dir intake, SDC/VCD pass-through, NL constraints into `ConstraintManager`.

**Partial.** No project-bundle import format (JSON/YAML manifest) yet. Multi-top-module selection happens by heuristic (`_determine_top_module`) — fragile.

**Missing.** Explicit `tapeout.yml` / `rtl-autopilot.yaml` manifest (project name, top, freq, PDK, files, sdc, vcd, testbench, target metrics). Dependency on argparse only; no library-mode entry point that's stable across releases.

**Keep.** `cli.py` flag surface (with bundle-output fix), `core/project_context.py`, `core/project_manager.py`.
**Rewrite.** Output dir handling (canonical bundle path).
**Ignore.** —
**How it fits.** Stage 0 of every run; produces the `Project` object handed to the orchestrator.

### 2 — Design understanding (Stage 0)

**What exists.** `foundation/` — 12 files, ~6,700 LOC. `foundation_orchestrator.build_foundation(path)` is the entry point. Pyverilog AST + regex fallback. `sv2v` wrapper + dialect detector. SDC + VCD parsers. FSM extractor (1-process / 2-process / anonymous-state). Design enricher (multi-modal fusion). Design metrics (derived gate estimates). Query interface.

**Works.** picorv32 (3,049 LOC, 8 modules, 2 clocks, 2 FSMs) parses in ~2 s. 99/100 NYU FSMs parse without crash.

**Partial.** SV pre-elaboration fragile. Some metrics inconsistent across enricher vs. metrics. Anonymous-state FSM naming not consistent.

**Missing.** ibex (SystemVerilog) end-to-end. A `UnifiedDatabase` contract / typed schema doc. Round-trip serialization (`save/load`) so downstream stages can resume without re-parsing.

**Keep.** All of `foundation/`.
**Rewrite.** SV pre-elab path; FSM extractor consistency; `UnifiedDatabase` typed contract.
**Ignore.** —
**How it fits.** Stage 0 — every downstream stage queries this DB, never the raw files.

### 3 — Healing (Stage 1)

**What exists.** Multi-strategy AI loop + rule-based fallback. Two parallel agent families (`*_agent.py` + `ultimate_*_agent.py`) — **only the `ultimate_*` family is imported** by `stage1_orchestrator.py`. KG advisory via `utils/neo4j_client.py`. KG writeback via `kg/auto_updater.py`.

**Works.** Simple golden tests (6/9 = 67 %). Rule-based fixer (semicolons, blocking/non-blocking, undeclared signals).

**Partial.** Stage 1 success on multi-error designs is fragile (mutation seeder reports 0/27 verified — likely due to the seeder bug rather than the healer). Verilator-lint-as-error miscount on clean designs.

**Missing.** **FEC gate against the original** — healed code is only compile-clean today. CEX → re-prompt loop. Bounded budget per heal attempt.

**Keep.** `stage1_orchestrator.py`, `ultimate_*_agent.py`.
**Rewrite.** Add FEC-gate-against-original. Fix lint miscount.
**Delete later.** Legacy `*_agent.py` duplicates (4 files).
**How it fits.** Stage 1 — its output flows into Stage 2 only if FEC `EQUIVALENT` (under intent-allows-behavior-change policy) or if no original existed.

### 4 — Verification (Stage 2)

**What exists.** CDC detection + 2-FF sync insertion. AI testbench generation from intent. iverilog simulation + assertions. Verilator coverage + gap-targeted re-generation. Stage 2 orchestrator runs the loop up to 5 iterations.

**Works.** Compiles + runs. CDC scaffolding present.

**Partial.** Coverage reported as 0.0 universally in benchmark JSONs — either Verilator coverage flag not propagated or coverage aggregator miscounts.

**Missing.** Real, gap-targeted coverage numbers. CDC auto-fix verified on a multi-clock real design.

**Keep.** All of `agents/stage2_verification/`.
**Rewrite.** `coverage_agent` + `verilator_coverage` to produce real numbers.
**Ignore.** —
**How it fits.** Stage 2 — output is verified RTL + testbench + coverage report. Gates entry to Stage 3.

### 5 — Optimization + synthesis (Stage 3)

**What exists.** Power (5 techniques: clock-gating, operand-isolation, FSM re-encode, glitch, multi-Vt). Area (6 techniques: resource share, CSE, FSM-min, redundancy, simplify, retime). Per-module Yosys synthesis for **real** metrics. AST analyzer for CSE/share candidates. Tech library (45 nm FreePDK45-based). **FEC hard gate after every transformation.**

**Works.** Per-module mode landed. FEC gate rejects unsound transforms.

**Partial.** Module-splice off-by-one in `_split_modules()` causes duplicate module definitions — FEC catches and reverts; net gain is ~0 % on picorv32.

**Missing.** CEX → re-prompt loop. KG/memory advisory for optimization (currently power_optimizer pulls KG context; area_optimizer does not).

**Keep.** All of `agents/stage3_optimization/`.
**Rewrite.** `_split_modules()` (the picorv32 unblocker).
**Ignore.** —
**How it fits.** Stage 3 — output is optimized RTL + before/after QoR + FEC verdict trail.

### 6 — Timing analysis

**What exists.** `agents/timing/timing_agent.py` — Yosys synth at PDK + OpenSTA inside Docker. Returns `TimingResult` with `wns_ns`, `tns_ns`, `achieved_freq_mhz`, `num_cells`, `clock_name`, `netlist_path`, `sdc_path`. Pipeline writes the netlist and SDC for Stage 4 to reuse.

**Works.** Real WNS / freq on small designs.

**Partial.** Reports `WNS=0, freq=100MHz, pass=True` on tiny designs even when downstream Stage 4 disagrees. Clock-name detection heuristic.

**Missing.** Multi-corner timing. Skew + jitter modelling. Negative-edge clock handling.

**Keep.** All of `agents/timing/`.
**Rewrite.** Sanity check on small designs; better clock-name detection (currently in `pipeline_orchestrator._detect_clock_name`).
**How it fits.** Checkpoint between Stage 3 and Stage 4 — Stage 4 reuses the synth netlist + SDC.

### 7 — Physical design (Stage 4)

**What exists.** `Stage4Orchestrator` chains: synthesis → pre-route STA → floorplan → place → CTS → route → GDS. Healing loop on synth/timing/DRC failures (up to 3 iterations). PDK-aware via `core/pdk_config.py`. `OpenROADClient` shells out to Docker.

**Works.** Tape-out on tiny FSMs (2–292 cells; FSM4 / FSM83 / FSM88 succeed in the 10-FSM full-pipeline run).

**Partial.** Magic DRC + netgen LVS skipped on macOS — `drc_clean=True` is *inferred*. Only sky130hd is installed.

**Missing.** Linux box with real DRC/LVS. Second PDK installed (gf180mcu or asap7). picorv32 / ibex end-to-end attempt with explicit failure boundary. Power/clock-net analysis. Floorplan auto-tuning beyond defaults.

**Keep.** All of `agents/stage4_physical/`.
**Rewrite.** DRC/LVS path for Linux real runs. Add a `--require-real-drc-lvs` gate.
**How it fits.** Stage 4 — output is GDSII + DEF + DRC/LVS verdict.

### 8 — DRC / LVS

**What exists.** Magic DRC (`drc_agent.py`) + netgen LVS (`lvs_agent.py`).

**Works.** Path exists. Runs in Docker.

**Partial.** Inferred clean on macOS.

**Missing.** Linux real runs as the default. Sign-off DRC vs. design-rule DRC distinction (today only `drc_clean` boolean).

**Keep.** Both agents.
**Rewrite.** Surface raw DRC/LVS report into artifact bundle (today only the boolean).
**How it fits.** Last quality gate before declaring tape-out.

### 9 — OpenROAD / OpenLane tooling

**What exists.** `openroad_client.py` shells `docker run` with the OpenROAD image, executes per-PDK flow scripts from `core/pdk_config.py`, parses logs to extract WNS / TNS / cell count.

**Works.** Sky130hd end-to-end on small designs.

**Partial.** Single-tool path — no choice between raw OpenROAD vs. OpenLane / OpenLane2.

**Missing.** OpenLane2 as an alternate driver (worth researching; see [toolchain_plan.md](toolchain_plan.md)). Per-PDK docker image pinning. Reproducible PDK installation script.

**Keep.** `openroad_client.py`.
**Rewrite.** Consider `FlowDriver` abstraction so OpenLane2 can plug in without rewriting Stage 4.
**How it fits.** Stage 4 back-end driver.

### 10 — Formal-equivalence (cross-cutting)

**What exists.** `shared/formal_equivalence.py` (~1,900 LOC). Equiv flow (Yosys `equiv_make → equiv_struct → equiv_simple → equiv_induct`) + miter+SAT with `clk2fflogic` for sequential. Both methods must agree for `EQUIVALENT`. Counterexamples via `-show-inputs -show-outputs`. **B9 contract: bounded BMC success NEVER implies forever-equivalence.**

**Works.** 84+ unit tests pass. Honest `UNDETERMINED` when out of depth.

**Partial.** Some real-CPU CEX extraction succeeds; quality not measured on a labeled set.

**Missing.** Pipeline-wide cumulative FEC ledger (today FEC is invoked per transformation; no end-to-end "RTL_in vs RTL_out" verdict).

**Keep.** All of it.
**Rewrite.** Add pipeline-cumulative FEC at every stage boundary, recorded in the artifact bundle.
**How it fits.** Hard gate inside Stage 1, Stage 3, and (optionally) Stage 2. Pre-pivot the FEC was the wedge — post-reset it is a load-bearing gate in the pipeline.

### 11 — Orchestration

**What exists.** `pipeline_orchestrator.PipelineOrchestrator.run()` — chains Foundation → S1 → S2 → S3 → quick-reverify → timing → S4 → write outputs. Outer healing loop (up to 3) if S3 breaks compile. Per-stage `_checkpoint` callback for dashboard approval. `safe_call_with_context` wraps each stage with user-context injection. `KGAutoUpdater` shutdown in `finally`.

**Works.** End-to-end flow with cost tracking.

**Partial.** Retry/rollback/resume — partial. No checkpoint-and-resume across process restarts. No per-stage time/token budget. No structured failure classification (today errors → `result.errors` list).

**Missing.** Typed stage contracts (input/output dataclasses) so a stage can be swapped or re-run in isolation. Persistent run state (so a 30-minute Stage 4 doesn't restart from Foundation on crash). Per-stage budgets (wall-clock + token).

**Keep.** `pipeline_orchestrator.py`, `interactive_controller.py`.
**Rewrite.** Resume-after-failure. Typed contracts. Failure classifier. Budgets.
**Decision points (open).** LangGraph vs. extending the current `PipelineOrchestrator`? See [toolchain_plan.md](toolchain_plan.md) §"Orchestration runtime".
**How it fits.** The pipeline's spine.

### 12 — KG / memory layer

**What exists.** Neo4j-backed KG: 7,309 nodes / 33,712 rels. Three populators (deterministic seeder of 40 patterns, open-source miner of 1,898 fixes from 19 repos, auto-updater for pipeline-verified fixes). `utils/neo4j_client.py` is the query API.

**Works.** Static prior loaded. Healer queries before each Claude call.

**Partial.** Auto-updater writes — only 1 pipeline-learned fix in the snapshot. Hardcoded credentials.

**Missing.** A tiered memory model:
- **Tier 0 — per-run**: every run writes `runs/<task>/memory/{designer,verifier,reasoner,healer,coverage,opt,timing,phys}.jsonl`. Always on.
- **Tier 1 — per-repo SQLite**: `.rtl-autopilot/memory.sqlite` checked in (small) or git-ignored (large). Aggregates verified fixes for *that repo*.
- **Tier 2 — optional Neo4j (advisory)**: only enabled when `KG_ENABLED=1`. Advisory hints into agent prompts. **Never** influences FEC verdicts.

**Keep.** Mining/seeder shape. Auto-updater idea.
**Rewrite.** Substrate (JSON → SQLite → optional Neo4j). Externalize credentials.
**Defer.** Embedding/vector RAG. Re-evaluate after Tier 1 SQLite is loaded.
**How it fits.** Advisory to agents; never authoritative on verdicts. See [memory_kg_rag_design.md](memory_kg_rag_design.md).

### 13 — Dashboard / UI

**What exists.** `dashboard.py` (300 LOC) — single-process `http.server`. `dashboard_preview.html` (~2,000 LOC, 38 KB) — file upload + live progress + checkpoint UI + AI chat sidebar.

**Works.** Demo-grade end-to-end. Renders pipeline progress.

**Partial.** Single-threaded; module-level mutable state. Not multi-user.

**Missing.** Persistent project listing. Run history browser. Artifact bundle viewer. Comparison view (run A vs run B QoR).

**Keep.** As demo.
**Rewrite later.** Replace with FastAPI + a typed run-store backed by per-run JSON + SQLite, and a small SPA. **Not in this reset.**
**How it fits.** Output surface for human-in-the-loop runs. See [dashboard_and_output_plan.md](dashboard_and_output_plan.md).

### 14 — Output / artifacts

**What exists.** Three live conventions: `output/`, `outputs/`, `test_output/`. Per-run `metrics.json` and `report.html`. Per-task `runs/<name>/` (lifecycle).

**Works.** GDS / DEF / netlist / SDC / metrics / report written.

**Partial.** No canonical bundle. No claim-boundary file. No reproducer command.

**Missing.** A single `runs/<task>/artifacts/` shape (RTL_in.v, RTL_out.v, netlist.v, sdc, gds, def, drc/lvs reports, per-stage logs, per-stage QoR, FEC verdict trail, cost report, claim_boundary.md, reproducer.sh).

**Keep.** `runs/<task>/` convention (already exists for tasks).
**Rewrite.** Per-run output to follow the same convention. Single `report_generator` that consumes the bundle.
**How it fits.** Trust surface. See [dashboard_and_output_plan.md](dashboard_and_output_plan.md).

### 15 — Benchmark / eval infrastructure

**What exists.** `benchmarks/` (FSM cohort + picorv32 + ibex + generic runner + 10-FSM full-pipeline driver + mutation seeder). `golden_tests/` (18 buggy/fixed pairs). `tests/unit/` (84 FEC tests + small CDC / sim / testbench / healer-window).

**Works.** Foundation benchmark on 100 FSMs. Stage 4 on FSM cohort.

**Partial.** Mutation seeder bug → 0/27 verified. `tests/integration/` empty.

**Missing.** End-to-end pipeline eval harness (the eight metrics × stages × cohorts). Reproducibility test (byte-identical results across two runs of the same input). Cost regression.

**Keep.** All cohorts.
**Rewrite.** Mutation seeder bug. Build the end-to-end eval harness (see [.claude/skills/pipeline-testing/SKILL.md](../../../.claude/skills/pipeline-testing/SKILL.md)).
**How it fits.** Phase entry/exit gate.

### 16 — Workflow / scripts

**What exists.** `scripts/{create_task_skeleton,validate_task_artifacts,package_task_artifacts,task_status,check_forbidden_files,extract_changed_files,bootstrap_worktree}` + `Makefile`. `.claude/{skills,commands}/`.

**Works.** Lifecycle is real. `make new-task` / `make validate-task` / `make package-task` / `make forbidden-file-check` all wired.

**Partial.** No subagent (`.claude/agents/`) directory pre-reset.

**Missing.** Pipeline-flavored skills/commands/agents (added by this reset).

**Keep.** All scripts + Makefile + existing `.claude/`.
**Add.** New skills/commands/agents (this reset).
**How it fits.** The contract between sessions.

### 17 — Docs / prompts

**What exists.** `docs/` (29 docs) + `PROJECT.md` (canonical map) + `AUDIT.md` + `README.md` (empty).

**Works.** Lifecycle docs (`TESTING_RULES.md`, `TASK_LIFECYCLE.md`, `CLAIM_BOUNDARY_STANDARD.md`, `PROMPT_PATTERNS.md`, `PARALLEL_WORKFLOW.md`).

**Partial.** Strategy / wedge docs are pivot-flavored — kept as evidence but **superseded** in this reset (`PIVOT_DECISION.md`, `BILLION_DOLLAR_WEDGE_DISCOVERY.md`, `CATEGORY_CREATION_STRATEGY.md`, `COMPETITIVE_POSITIONING.md`, `STARTUP_STRATEGY.md`, `AGENT_REUSE_DECISION.md`, `KG_RAG_REUSE_DECISION.md`, `REPO_REUSE_STRATEGY.md`, `OSS_RELEASE_GATES.md`, `SCALING_OPERATING_MODEL.md`, `CONTRIBUTOR_OPERATING_MODEL.md`, `HOOKS_PLAN.md`, `WORKTREE_PLAYBOOK.md`, `EXECUTION_ROADMAP.md`, `ARCHITECTURE_ROADMAP.md`).

**Missing.** Original-pipeline docs (this reset adds them).

**Keep.** All docs.
**Add (this reset).** `ORIGINAL_PROJECT_RECONSTRUCTION.md`, `RTL_TO_GDSII_PIPELINE.md`, `AGENT_SYSTEM_DESIGN.md`, `ORCHESTRATOR_DESIGN.md`, `MEMORY_KG_RAG_DESIGN.md`, `DASHBOARD_AND_OUTPUT_PLAN.md`, `TOOLCHAIN_PLAN.md`, `CLAUDE_ORIGINAL_PIPELINE_OS.md`, `CLAUDE_SUBAGENTS_DESIGN.md`, `ORIGINAL_PIPELINE_EXECUTION_ROADMAP.md`.
**Rewrite (Phase 3+).** `README.md`.
**How it fits.** Trust surface for contributors + future sessions.

### 18 — Stale / dead

**What exists.** Top-level orphans (`main.py`, `verify_pipeline.py`, `run_tests.py`, `load_pd_knowledge_graph.py`, `pd_kg_data.py`, `test_neo4j.py`), `parser.out` / `parsetab.py` / `temp.vvp`, zero-byte sentinel files (`_762_:`, `_771_:`, `_812_:`, `_816_:`), `Extra/`, `backups/`, `tests/fixtures 2/`, `test_output/`, `output/*_2.*` macOS dups.

**Decision.** All `DELETE_LATER` — **but not in this reset.** Bundle into a single cleanup task after Phase 3 (artifact bundle) lands, so the cleanup itself produces a `runs/repo_cleanup/` with a manifest.

---

## How each subsystem fits the rebuilt pipeline

```
intake (1) ──► foundation (2) ──► healing (3) ──► verify (2) ──► verification (4) ──► optimization+synth (5)
                                       │                                                    │
                                       └──── FEC gate (10) ─────────────────────────────────┤
                                                                                            ▼
                                                                                    timing (6)
                                                                                            │
                                                                                            ▼
                                                                                    physical (7)
                                                                                            │
                                                                                    ┌───────┴───────┐
                                                                                  drc (8)        lvs (8)
                                                                                            │
                                                                                            ▼
                                                                                  output bundle (14)
                                                                                            │
                                                                                            ▼
                                                                                      dashboard (13)

cross-cutting (every stage):
  orchestration (11) · memory (12) · benchmarks/evals (15) · workflow/scripts (16) · docs/prompts (17)
```

Stale (18) is not in the pipeline; cleanup is deferred to a dedicated task.

---

## Decisions roll-up

| Decision class | Subsystems |
|---|---|
| **KEEP_NOW** | 1 RTL intake · 2 Foundation · 4 Verification · 5 Optimization · 6 Timing · 7 Physical · 8 DRC/LVS · 9 OpenROAD · 10 FEC · 15 Benchmarks · 16 Scripts · 17 Docs |
| **KEEP_NOW + collapse** | 3 Healing (collapse `ultimate_*` to one family; delete legacy duplicates later) |
| **REWRITE** | 11 Orchestration (resume/budget/contracts), 12 Memory (tiered substrate), 14 Output (canonical bundle) |
| **KEEP_LATER (rewrite)** | 13 Dashboard (FastAPI + SPA later) |
| **DELETE_LATER (dedicated task)** | 18 Stale |

No subsystem is ignored. No subsystem is deleted in this reset.
