# ORIGINAL_PROJECT_RECONSTRUCTION.md

**Date.** 2026-05-13.
**Anchor evidence.** [PROJECT.md](../PROJECT.md), [docs/SYSTEM_STATE.md](SYSTEM_STATE.md), [cli.py](../cli.py), [orchestrator/pipeline_orchestrator.py](../orchestrator/pipeline_orchestrator.py), `agents/stage1..4_*`, `foundation/`, `shared/`, `core/`, `kg/`, `dashboard.py`, `benchmarks/`, `golden_tests/`.

This doc reconstructs **what this repository was originally built to do**, derived from code evidence — not from strategy docs written after the fact. Mirror at [runs/original_rtl_to_gdsii_operating_system/artifacts/original_project_reconstruction.md](../runs/original_rtl_to_gdsii_operating_system/artifacts/original_project_reconstruction.md).

---

## 1. What this repo was originally trying to build

**An end-to-end, AI-agent-driven pipeline that takes RTL source files (Verilog / SystemVerilog) plus user intent and produces a tape-out-ready GDSII file, with formal-equivalence gates at every transformation.**

Evidence:

- `cli.py:42-48` banner: *"RTL → Verification → Optimization → Timing → GDS"*.
- `orchestrator/pipeline_orchestrator.py:1-13` docstring: *"Chains Foundation → Stage 1 (Healing) → Stage 2 (Verification) → Stage 3 (Optimization) → Stage 4 (Physical Design)"*.
- `cli.py:184-185`: `argparse.ArgumentParser(prog="tapeout_ai", description="TapeOut AI — TapeOut AI: Autonomous Chip Design")`.
- `PROJECT.md §18` data-flow diagram explicitly ending at *"Verified GDSII"*.
- `core/pdk_config.py` parameterizing 5 PDKs (sky130hd, gf180mcu, asap7, ihp_sg13g2, freepdk45) — only makes sense for physical-design output.
- `agents/stage4_physical/openroad_client.py` (1,332 LOC) shelling out to `docker run` against OpenROAD with floorplan/place/CTS/route/GDS steps.
- `tests/`, `benchmarks/`, `golden_tests/` measure RTL repair + optimization + tape-out, not isolated FEC checks.

The original product was **not** a PR review tool, not a narrow FEC primitive, and not a generic agent framework. It was a chip-design autopilot.

---

## 2. Intended stages

Six conceptual stages (Stage 0 is the data foundation; "Timing" sits between Stage 3 and Stage 4 as a checkpoint):

| Stage | Code dir | Goal | Key inputs | Key outputs |
|---|---|---|---|---|
| **Stage 0 — Foundation** | `foundation/` | Build one queryable `UnifiedDatabase` from RTL + SDC + VCD + user goals. Detect Verilog vs SV; run `sv2v` if needed. Extract FSMs, clocks, signals, ports, modules. | RTL files, SDC, VCD, target freq, NL constraints | `UnifiedDatabase` + `ConstraintManager` |
| **Stage 1 — Healing** | `agents/stage1_healing/` | Repair broken RTL until iverilog + Verilator + Yosys all agree it compiles cleanly. AI loop (5 strategies) + rule-based fallback. KG advisory. | Original RTL (possibly broken) | Healed RTL + per-iteration log + KG writeback |
| **Stage 2 — Verification** | `agents/stage2_verification/` | Detect clock-domain crossings (auto-insert 2-FF sync). Generate AI testbench from intent + foundation. Run iverilog sim + assertions. Run Verilator coverage and target gaps. | Healed RTL, Foundation DB | Testbench, sim results, coverage report, CDC report |
| **Stage 3 — Optimization** | `agents/stage3_optimization/` | Reduce power and area while preserving behavior. Per-module AI transforms, real Yosys synthesis for metrics. **FEC hard gate** rejects any change that does not prove equivalent to the input. | Verified RTL, Foundation DB | Optimized RTL + before/after metrics + FEC verdicts |
| **Timing analysis** | `agents/timing/` | Synthesize at the target PDK and run OpenSTA. Surface WNS / TNS / freq / critical paths. Stage 4 reuses this netlist + SDC. | Optimized RTL, target freq, PDK | Synthesized netlist, SDC, timing report |
| **Stage 4 — Physical Design** | `agents/stage4_physical/` | OpenROAD synth (PDK-aware) → floorplan → place → CTS → route → GDS. Magic DRC, netgen LVS. Heal on synthesis / timing / DRC failures. | Synthesized netlist, SDC, PDK config | GDSII + DEF + DRC/LVS reports |

Cross-stage: `orchestrator/pipeline_orchestrator.py` chains all of the above with an **outer healing loop** — if Stage 3 breaks compile, re-enter Stage 1 up to 3 times.

---

## 3. Role of agents

Each stage is implemented as a **small team of single-purpose agents** coordinated by a stage orchestrator. The pattern is consistent across all four stages:

- **Designer / Reasoner** — understands intent, root-causes failures.
- **Verifier / Validator** — runs deterministic tools (iverilog/Verilator/Yosys/OpenSTA/DRC/LVS).
- **Healer / Transformer** — proposes a change.
- **Stage orchestrator** — runs the loop, picks strategy, decides when to give up.

| Stage | Agents (evidence) |
|---|---|
| 1 | `ultimate_designer_agent.py`, `ultimate_verifier_agent.py`, `ultimate_reasoner_agent.py`, `ultimate_healer_agent.py`. Legacy duplicates: `designer_agent.py`, `verifier_agent.py`, `reasoner_agent.py`, `healer_agent.py`. |
| 2 | `cdc_agent.py`, `testbench_agent.py`, `simulation_agent.py`, `coverage_agent.py`. |
| 3 | `power_optimizer.py`, `area_optimizer.py`, `ast_analyzer.py`, `synthesis.py`. |
| 4 | `physical_reasoner_agent.py`, `physical_healer_agent.py`, `drc_agent.py`, `lvs_agent.py`, `openroad_client.py`. |
| Timing | `timing_agent.py`. |

**Important:** the "agents" here are **prompted LLM functions + tool wrappers**, not LangGraph nodes, AutoGen actors, or CrewAI roles. Each agent is a Python class with a small interface (`run`, `analyze`, `heal`, `optimize`). No multi-agent runtime is in use today.

---

## 4. Role of the orchestrator

`orchestrator/pipeline_orchestrator.py` (1,259 LOC) is the **top-level driver**:

- Builds `ConstraintManager` from CLI / SDC / VCD / NL inputs.
- Runs Foundation once.
- Loops: S1 heal → S2 verify → S3 optimize → quick re-verify → if optimization broke compile, re-heal (up to 3 outer iterations).
- Runs timing analysis once optimized code stabilizes.
- Runs Stage 4 if Docker + OpenROAD available.
- Writes a final output directory containing optimized RTL, testbench, SDC, synth netlist, GDS, `metrics.json`, sibling project files.
- Per-stage checkpoint UX via `user_callback` — paused for `continue` / `retry` / `skip`.

`orchestrator/interactive_controller.py` (559 LOC) is the dashboard side of that checkpoint UX.

**This is where multi-stage AI workflow logic lives today** — it is not delegated to LangGraph, Temporal, Airflow, or any external orchestrator.

---

## 5. Role of the knowledge graph

`kg/` was built to provide RTL repair patterns as **advisory context** for the Stage 1 healer (and, in `pd_knowledge_graph/`, for the Stage 4 physical healer).

- 7,309 nodes / 33,712 relationships on Neo4j Aura.
- Populated by three pipelines (deterministic seeder, open-source miner, auto-updater) — all zero-API.
- Queried by `utils/neo4j_client.py:find_similar_errors()`, used by Stage 1 healer before every Claude API call.
- Auto-updater writes pipeline-verified fixes back (closed loop).

**Reality check:** the pipeline-auto-learned slice is ~1 fix. The closed learning loop is not yet productive. The static slice (3,965 ErrorPatterns + 2,163 GitHub fixes) is real and useful as a prior; the dynamic slice is essentially empty.

**Design intent vs implementation:** the KG was intended as a learning substrate. Today it is a static prior. Re-plan in [MEMORY_KG_RAG_DESIGN.md](MEMORY_KG_RAG_DESIGN.md).

---

## 6. Role of RAG

There is **no separate vector / embedding RAG layer** in the code. "RAG" in this repo refers to **KG retrieval** wrapped in prompt formatting (`utils/neo4j_client.get_comprehensive_fix_context`). The healer agent's prompt is augmented with KG hits before each call.

No FAISS / Chroma / pgvector / OpenSearch index is present. No embedding model is loaded. The "RAG" labeling in past docs (e.g. `agents/stage3_optimization/power_optimizer.py:_get_kg_context`) is **KG-based RAG by retrieval**, not embedding-based.

---

## 7. Role of dashboard / UI

`dashboard.py` (300 LOC) + `dashboard_preview.html` (~2,000 LOC, 38 KB) form a single-file demo UI:

- File upload (RTL / SDC / VCD / libs / testbench).
- Live progress log streamed to the browser.
- Stage-boundary checkpoint resolution (approve / reject / modify).
- Output file download.
- Anthropic-backed "AI chat" sidebar for design discussion.

Single-process `http.server` with module-level mutable state guarded by a lock. **For demos, not multi-user production.**

The dashboard's intended role: a hardware engineer pastes RTL + goals, watches the pipeline run, intervenes at each stage gate. The "human-in-the-loop autopilot" UX.

---

## 8. Role of outputs / reports

`output/`, `outputs/`, `test_output/`, plus per-run JSON under `benchmarks/results/` and per-task `runs/<name>/`. **Three different output conventions coexist** — to be consolidated.

`report_generator.py` (281 LOC) generates an HTML report from `PipelineResult` (called by `cli.py:159-165`). Per-run JSON (`metrics.json`) is also written.

The pieces a finished run currently produces:

- `optimized_<input_name>.v` — optimized RTL.
- `project/*.v` — sibling files for multi-file projects.
- `testbench.v` — Stage 2 testbench.
- `constraints.sdc` — generated SDC (when timing ran).
- `synth.v` — synthesized netlist (when timing ran).
- `<top>.gds` — GDSII (when Stage 4 succeeded).
- `<top>.def` — DEF (when Stage 4 succeeded).
- `metrics.json` — `PipelineResult.get_metrics()`.
- `report.html` — generated HTML.

What's missing: a single canonical bundle with logs, claim boundaries, reproducer command, per-stage QoR deltas, and FEC verdict trail.

---

## 9. Intended flow from RTL input to final GDSII

Reconstructed end-to-end:

```
user        engineer brings: design.v (or project_dir/), --freq 100, --sdc x.sdc,
            --vcd x.vcd, --constraints "active-low reset, low power", --priority power
             │
cli.py       parses flags, prints banner, builds PipelineOrchestrator, calls .run()
             │
orchestrator builds ConstraintManager from (freq, optimize_power, optimize_area,
             coverage, SDC, VCD, NL)
             │
Foundation   reads all .v/.sv in the input path, classifies dialect, runs sv2v on
             SV, parses with Pyverilog (regex fallback on failure), extracts FSMs,
             clocks, ports, signals; parses SDC/VCD; computes derived metrics;
             returns a UnifiedDatabase
             │
Stage 1      iterates up to max_heal_iterations (default 5):
             - Verifier collects iverilog + Verilator + Yosys errors
             - Reasoner classifies + roots them
             - Healer picks DIRECT / KG_PATTERN / TARGETED / REWRITE / LAST_RESORT
             - shared.validation rejects non-compiling output
             - KG auto-updater writes successful fixes back
             returns: healed RTL (or original if clean)
             │  ⓘ FEC against original is intended but not yet wired
             ▼
Stage 2      CDC detection (auto-insert 2-FF sync where needed);
             AI testbench generation (uses Foundation intent);
             iverilog simulation + assertion check;
             Verilator coverage; if target coverage not met, generate gap-targeted
             tests and re-simulate (up to 5 iterations)
             │
Stage 3      synthesize baseline (Yosys) → real before-metrics;
             apply power techniques per-module (clock-gating, op-isolation, FSM
             re-encode, glitch, multi-Vt) → FEC after each;
             apply area techniques per-module → FEC after each;
             final synthesis → real after-metrics;
             returns: optimized RTL + per-technique FEC verdicts
             │
re-verify    quick iverilog compile check on the optimized RTL; if broken, the
             orchestrator goes back to Stage 1 (outer healing loop)
             │
Timing       Yosys synth at the PDK (default sky130hd) + OpenSTA (via Docker);
             returns WNS / TNS / achieved_freq_mhz / num_cells / clock_name +
             writes synth.v + .sdc that Stage 4 reuses
             │
Stage 4      OpenROADClient drives Docker:
             - Yosys synthesis (PDK-aware)
             - OpenSTA pre-route timing
             - floorplan → place → CTS → route
             - Magic DRC, netgen LVS
             - on failure, physical_reasoner → physical_healer (up to 3 iterations)
             returns: GDS path, DEF, timing, DRC/LVS verdict
             │
output       writes optimized RTL + testbench + SDC + synth.v + .gds + .def +
             metrics.json + report.html to --output dir
             │
done         CLI prints per-stage status; exits 0 on success, 1 on failure
```

---

## 10. What appears to work

Verified from `docs/SYSTEM_STATE.md`, `benchmarks/results/`, and code:

- **Foundation** on real designs: 99/100 FSMs parse; picorv32 (3,049 LOC, 8 modules, 2 clocks, 2 FSMs) parses in ~2 s.
- **FEC primitive** (`shared/formal_equivalence.py`): 84/84 unit tests pass. Sound by the B9 contract.
- **Stage 1 on simple bugs**: 6/9 golden tests pass.
- **Stage 3 FEC hard gate**: rejects unsound transformations correctly on small designs.
- **Stage 4 on tiny FSMs**: end-to-end tape-out demonstrated (2–292 cells; FSM4/FSM83/FSM88 succeed in the 10-FSM full-pipeline run; 8 of 10 attempted, 3 fully succeed).
- **Cost tracking**: per-call token + USD accounting on every Claude call.
- **PDK abstraction**: 5 PDKs configured, sky130hd installed and exercised; `OpenROADClient(pdk_name=…)` switches everything.
- **CDC scaffolding**: detection + 2-FF sync insertion (not yet demonstrated on a multi-clock real design).
- **CLI + Dashboard**: demoable end-to-end with a small RTL file.

---

## 11. What appears partial

- **Stage 1 ↔ FEC integration.** Healed code is not FEC-gated against the original — compile/lint only.
- **Stage 2 coverage.** Reported as 0.0 universally in benchmark JSONs. Either Verilator coverage not enabled correctly or coverage agent miscounts.
- **Stage 3 on real CPUs.** picorv32 yields ~0 % gain because of the `_split_modules()` off-by-one splice bug.
- **CEX → re-prompt loop.** Counterexamples are extracted but not fed back into the healer for re-prompt.
- **KG closed loop.** Auto-updater writes work, but pipeline-learned KG slice is ~1 fix.
- **Stage 4 DRC/LVS on macOS.** Skipped on timeouts; `drc_clean` inferred, not verified.
- **Stage 4 on non-FSM designs.** picorv32 / ibex not yet end-to-end.
- **ibex (SystemVerilog) end-to-end.** SV pre-elab fragile.
- **Timing on small designs.** Reports `WNS=0, freq=100MHz, pass=True` even when Stage 4 disagrees.
- **Mutation seeder.** Reports "not_applicable" on every mutation — bug.
- **Output convention.** `output/` vs `outputs/` vs `test_output/` vs `runs/<task>/` — three live conventions, no canonical bundle.

---

## 12. What appears only scaffolded

- **`agents/support/`** — empty placeholder.
- **`tools/`** — empty placeholder.
- **`tests/integration/`** — empty.
- **`agents/stage1_healing/{designer, verifier, reasoner, healer}_agent.py`** — legacy duplicates of the `ultimate_*` family; not imported.
- **4 of 5 PDKs in `core/pdk_config.py`** — configured but not installed.
- **`utils/neo4j_client.py`** with hardcoded credentials — works, but security-broken.

---

## 13. What is missing

- **Stage-1 ↔ FEC gating.** No proof that the healed RTL preserves behavior of the original (when an original existed and intent allows it).
- **CEX → repair loop.** Counterexamples → next prompt → re-verify.
- **Cross-stage state.** `core/design_state.py` exists but is not the canonical state object — orchestrator passes the `UnifiedDatabase` and `PipelineResult` instead.
- **Resume-after-failure.** If a stage crashes, you re-run from the start (no checkpointing).
- **Per-stage budget.** No explicit time or token budget per stage.
- **Eval harness for the whole pipeline.** Each subsystem measures itself; no end-to-end metric set with reproducibility.
- **Memory layer beyond Neo4j.** Per-run memory writes to local JSON, per-repo persistent memory, and optional Neo4j are all missing.
- **Canonical artifact bundle.** A single `runs/<task>/` shape with RTL + netlist + SDC + GDS + reports + metrics + claim boundary.
- **Second installed PDK.** gf180mcu or asap7.
- **Public README.** Top-level `README.md` is 0 bytes.

---

## 14. Why a reset is required (not just a continuation)

Between February 2026 and May 2026 the project was steered toward a narrow "FEC + GitHub PR review" wedge (see [PIVOT_DECISION.md](PIVOT_DECISION.md), [AGENT_REUSE_DECISION.md](AGENT_REUSE_DECISION.md), [KG_RAG_REUSE_DECISION.md](KG_RAG_REUSE_DECISION.md), [REPO_REUSE_STRATEGY.md](REPO_REUSE_STRATEGY.md)). Those decisions classified most of the original pipeline (`agents/stage*`, `orchestrator/`, `kg/`, `dashboard.py`) as **DEFER / DELETE_LATER**, with hard rules forbidding Stage 4 and dashboard/KG/MCP work.

That framing is incompatible with continuing the original RTL-to-GDSII direction. The reset:

- **Reinstates** Stages 1–4 + timing as the product.
- **Reclassifies** the old code (see [runs/original_rtl_to_gdsii_operating_system/artifacts/subsystem_audit.md](../runs/original_rtl_to_gdsii_operating_system/artifacts/subsystem_audit.md)).
- **Reverses** the "no Stage 4 / no dashboard / no KG" hard rules.
- **Keeps** the testing discipline (`TESTING_RULES.md`, `CLAIM_BOUNDARY_STANDARD.md`, task lifecycle).
- **Keeps** the FEC engine + B9 contract — they are now a load-bearing **gate inside the pipeline**, not the product itself.
- **Keeps** the PR-review-flavored skills (`fec-soundness`, `formal-review`, `eval-harness`) because they remain useful inside the pipeline.

The new direction is: **finish the autopilot the original code was building, with NVIDIA-grade discipline.**
