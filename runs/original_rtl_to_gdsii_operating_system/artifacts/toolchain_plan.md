# TOOLCHAIN_PLAN.md

The toolchain for RTL-AUTOPILOT — every external binary the pipeline shells out to, plus the decisions about which AI / orchestration frameworks to use (or not use). Mirror at [runs/original_rtl_to_gdsii_operating_system/artifacts/toolchain_plan.md](../runs/original_rtl_to_gdsii_operating_system/artifacts/toolchain_plan.md).

This doc names **only deterministic, open-source-or-free** tools where possible. Closed-source EDA is out of scope.

---

## Toolchain map

| Concern | Tool today | Locus | Reset decision |
|---|---|---|---|
| RTL parse | Pyverilog + regex fallback | `foundation/design_database.py` | KEEP; harden SV pre-elab. |
| Dialect detection | regex classifier | `foundation/dialect_detector.py` | KEEP. |
| SV → V2001 | sv2v | `foundation/sv_converter.py` | KEEP; pin version. |
| Linting + compile | iverilog | `agents/stage1_healing/ultimate_verifier_agent.py` | KEEP. |
| Linting (Verilator) | Verilator | same | KEEP; fix lint-as-error miscount. |
| Synth lint | Yosys read_verilog | same | KEEP. |
| Sim | iverilog | `agents/stage2_verification/simulation_agent.py` | KEEP. |
| Coverage | Verilator `--coverage` | `agents/stage2_verification/verilator_coverage.py` | KEEP; fix coverage = 0 bug. |
| Formal-equivalence | Yosys equiv flow + miter+SAT | `shared/formal_equivalence.py` | KEEP — strongest asset. |
| Synth (45 nm dev cells) | Yosys + FreePDK45 library | `agents/stage3_optimization/{synthesis,tech_library}.py` | KEEP. |
| Static timing | OpenSTA (Docker) | `agents/timing/timing_agent.py` | KEEP; sanity for tiny designs. |
| Physical design | OpenROAD (Docker) | `agents/stage4_physical/openroad_client.py` | KEEP; add OpenLane2 evaluation. |
| DRC | Magic (Docker) | `agents/stage4_physical/drc_agent.py` | KEEP; Linux real-DRC default. |
| LVS | netgen (Docker) | `agents/stage4_physical/lvs_agent.py` | KEEP; Linux real-LVS default. |
| PDK | sky130hd installed; 4 configured | `core/pdk_config.py` | KEEP + install 2nd PDK (gf180mcu or asap7). |
| Container runtime | docker | called in S4 + timing | KEEP. Document Apple Silicon QEMU caveats. |
| LLM | Anthropic API (Claude) | `shared/config.py` | KEEP; use Claude Opus 4.7 for healers/optimizers; Haiku 4.5 for triage. |
| Orchestration runtime | in-house `PipelineOrchestrator` | `orchestrator/pipeline_orchestrator.py` | KEEP (with `RunState` rewrite). LangGraph evaluated; not adopted (yet). |
| Memory store (Tier 0) | per-run JSONL | NEW | ADD. |
| Memory store (Tier 1) | per-repo SQLite | NEW | ADD. |
| Memory store (Tier 2) | Neo4j (optional, advisory) | `utils/neo4j_client.py` | REWRITE; externalize credentials; opt-in. |
| MCP tool exposure | none | NEW | OPTIONAL: expose `fec_check`, `pipeline_run`, `stage_run` over MCP for AI-agent integrations. Phase 6+. |
| KG visualization | none | — | DEFER. |
| Waveform viewing | gtkwave (user side) | — | Mention in README; not pipeline-driven. |

---

## Per-tool spec

### Yosys

- **Role.** Synthesis (`agents/stage3_optimization/synthesis.py`), FEC (`shared/formal_equivalence.py`), Stage 4 synthesis (`openroad_client.py`).
- **Where called.** Stage 1 verifier (read-only lint), Stage 3 power+area, FEC, Timing-Agent, Stage 4 synthesis.
- **Version pin.** Yosys ≥ 0.40 (B9 contract validated against current). Pin in a `tools.yaml`.
- **Failure modes.** Missing `read_verilog -sv` support → fall back to sv2v + V2001 read. Missing PDK liberty → Stage 4 / Timing fail with `PDK_MISSING`. `equiv_induct` non-convergence → `UNDETERMINED`.
- **Testing strategy.** B9 regression suite + B3 SV cohort + B4 macro cohort + B6 module selection. Already in `tests/unit/test_formal_equivalence.py`.

### iverilog

- **Role.** Compile-clean check (Stage 1 verifier), simulation (Stage 2).
- **Version pin.** iverilog ≥ 11.0.
- **Failure modes.** `-g2005` doesn't cover SV → require sv2v upstream. Long sim hang → bounded by Stage 2 budget.
- **Testing strategy.** Per-tool fixtures in `tests/unit/test_simulation.py`.

### Verilator

- **Role.** Lint + coverage (`--coverage`).
- **Version pin.** Verilator ≥ 5.0.
- **Failure modes.** Lint warnings on clean RTL counted as errors (current bug). Coverage = 0 universally (current bug).
- **Testing strategy.** Unit on a known-FSM design — expect non-zero `case`-transition coverage.

### sv2v

- **Role.** SV → V2001 conversion before Pyverilog parses, before Yosys reads.
- **Version pin.** `sv2v ≥ 0.0.12`.
- **Failure modes.** Deep SV (ibex) — some files do not convert cleanly. Surface as `FoundationError(reason="sv2v_failed")`.
- **Testing strategy.** B3 SV cohort + ibex.

### OpenSTA (Docker)

- **Role.** Timing analysis between Stage 3 and Stage 4. Stage 4 also uses for pre-route STA.
- **Version pin.** Pin the OpenROAD/OpenSTA docker tag in `core/pdk_config.py`.
- **Failure modes.** Wrong clock name → all timing = 0. SDC parse error.
- **Testing strategy.** Compare to Yosys-only synth metrics on FSM cohort.

### OpenROAD (Docker)

- **Role.** Stage 4 synthesis, floorplan, place, CTS, route, GDS.
- **Version pin.** Pin docker tag. Document the digest in `core/pdk_config.py`.
- **Failure modes.** Routing congestion → healer reduces target_freq. Apple Silicon QEMU = slow + occasionally non-deterministic.
- **Testing strategy.** FSM cohort tape-out; second PDK; picorv32 attempt.

#### OpenLane vs OpenLane2 vs raw OpenROAD — open decision

- Today we call **raw OpenROAD** via Docker. Pros: simple, deterministic flow scripts; we own every step.
- **OpenLane** is a fuller flow wrapper that handles floorplan presets, SDC normalization, and GDS handoff in a single config. Adoption cost: rewrite `openroad_client.py` to drive `flow.tcl`.
- **OpenLane2** is the Python-rewrite of OpenLane (`openlane2`). Pros: native Python API; per-step intermediates first-class. Cons: less mature; API drift.
- **Decision (open).** Stay raw OpenROAD until Stage 4 stable across two PDKs and one real CPU. Evaluate OpenLane2 in Phase 6+ as a pluggable `FlowDriver`.

### Magic (Docker)

- **Role.** DRC.
- **Version pin.** Docker tag pinned.
- **Failure modes.** macOS docker timeouts → `drc_clean` currently inferred. Linux real runs default.
- **Testing strategy.** Known-DRC-clean GDS + known-violating GDS.

### netgen (Docker)

- **Role.** LVS.
- **Version pin.** Docker tag pinned.
- **Failure modes.** Schematic-vs-layout mismatch reporting noisy. Escalate to user.
- **Testing strategy.** Same fixtures as DRC.

### Docker

- **Role.** Runs OpenROAD, OpenSTA, Magic, netgen.
- **Version pin.** Document a working tag in `core/pdk_config.py`.
- **Failure modes.** Daemon down → pre-flight fail. Apple Silicon → QEMU slow. Disk space.
- **Testing strategy.** Pre-flight `docker info`; per-tool smoke.

### Anthropic API (Claude)

- **Role.** Every LLM agent's brain.
- **Models.**
  - **Claude Opus 4.7** (default) — healers, optimizers, physical reasoner/healer, designer.
  - **Claude Haiku 4.5** — verifier triage, intent doc, root-cause classifier (fast + cheap, when output is small).
  - **Claude Sonnet 4.6** — fallback if Opus is unavailable.
- **Caching.** Use prompt caching for system prompts + intent doc (5-minute TTL window). See `.claude/skills/agent-design/SKILL.md`.
- **Failure modes.** API down → rule-based fallback for Stage 1; abort with clear message for other stages.
- **Cost discipline.** Per-stage USD budget surfaced in `results.json`.
- **Testing strategy.** Stage-level eval cohorts.

### LangGraph / Temporal / Airflow (orchestration runtime)

**Decision: do not adopt yet.**

- Our pipeline is **sequential with one bounded outer loop**. Not a directed graph requiring a graph runtime.
- LangGraph would force a state model that competes with `RunState`. The shape we need is more like *"deterministic resumable sequencer with audit log"* than *"agent graph with conditional edges"*.
- Temporal would force a server install — kills the "local-first reproducible" property.
- Airflow is a heavy-weight DAG scheduler — wrong shape.
- **Revisit when** (a) inter-agent negotiation arises (e.g. P&R / retiming bargain) or (b) we are running batch evals across cohorts that benefit from graph-style fan-out.

If we adopt later, the entry is: wrap `PipelineOrchestrator.run()` behind a LangGraph node; preserve `RunState` as the source of truth.

### MCP

**Decision: optional, Phase 6+.**

- Expose a small MCP server `rtl-autopilot-verify` with tools:
  - `fec_check(gold, gate, **opts)` — calls `shared/formal_equivalence`.
  - `foundation_parse(path)` — calls `foundation.build_foundation`.
  - `stage_run(stage, run_id)` — calls `orchestrator.run_stage`.
  - `pipeline_run(project)` — calls `orchestrator.run`.
- Useful for users who want to drive RTL-AUTOPILOT from Claude / Cursor / ChipAgents / their own agent.
- Not a *replacement* for the CLI; an *additional* surface.
- See `runs/billion_dollar_wedge_discovery/artifacts/api_mcp_strategy.md` for the prior MCP proposal — reuse the shape, drop the wedge framing.

### Embedding RAG (FAISS / Chroma / pgvector)

**Decision: deferred.** See [MEMORY_KG_RAG_DESIGN.md](MEMORY_KG_RAG_DESIGN.md) Tier 3.

### Cursor / Continue / aider integrations

**Decision: deferred.** RTL-AUTOPILOT is the engine; IDE plugins are downstream surfaces.

---

## Reproducibility / dev container

To eliminate "works on my Mac but not your Linux" drift:

- **`Dockerfile.dev`** (NEW). Ubuntu 22.04 + iverilog + verilator + sv2v + yosys + OpenROAD CLI + Magic + netgen + Python 3.11 + repo `requirements.txt`. Pin every version. Document in README.
- **`devcontainer.json`** (NEW). VS Code dev container pointer at `Dockerfile.dev`.
- **`tools.yaml`** (NEW). Single source of truth for every external tool's version. Read by pre-flight check.
- **`scripts/install_pdk.sh`** (NEW). Reproducible install of sky130hd + gf180mcu. Idempotent.

Caveats:

- Apple Silicon: Docker on M-series → linux/amd64 emulation. OpenROAD container runs but slow. Document.

---

## Tools we explicitly do not adopt

| Tool | Why not |
|---|---|
| **Commercial EDA** (Synopsys, Cadence, Mentor) | Closed; not the wedge; reproducibility impossible in OSS. |
| **DeepSeek-RTL / RTL-Coder / commercial AI-EDA** | Black-box; not auditable in our pipeline. We can *benchmark against* them; we do not embed them. |
| **Custom embedding stack** | See Tier 3 deferral. |
| **Custom Verilog parser** | Pyverilog + regex fallback is enough. The B3 SV path uses sv2v upstream. |
| **Generic agent platform (AutoGen / CrewAI)** | Wrong shape (see LangGraph above). |
| **Cloud queue / serverless runner** | Local-first. |
| **Hosted dashboard SaaS** | The dashboard reads bundles; users host their own (or run it locally). |

---

## Research queries (for later or for online research)

When online tooling research is available, run these queries and cite sources. Until then they live here as backlog:

1. *"OpenLane2 vs raw OpenROAD for AI-driven RTL flows 2026"* — should we adopt OpenLane2?
2. *"sv2v limitations on ibex 2026"* — what subset fails today; which patches help.
3. *"Yosys equiv vs ABC cec for formal equivalence soundness"* — second engine candidates.
4. *"OpenSTA multi-corner reproducibility"* — corner pinning policy.
5. *"Verilator coverage best practices 2026"* — what flag combinations produce real numbers on FSM cohorts.
6. *"Open-source PDK matrix 2026: sky130 / gf180mcu / asap7 / ihp_sg13g2"* — install cost + corner support.
7. *"LangGraph for deterministic resumable pipelines 2026"* — does the latest API map to our `RunState`?
8. *"MCP server reference impl 2026"* — minimum viable server.
9. *"Anthropic prompt caching for long system prompts"* — exact eligibility rules.
10. *"Reproducible PDK install scripts open-source"* — what existing scripts to base on.

---

## Failure-mode summary (per tool, per stage)

| Stage | Tool | Most common failure | Surface |
|---|---|---|---|
| Foundation | Pyverilog | LALR table generation noisy / fallback to regex | `parse_report.md` line per file |
| Foundation | sv2v | Deep SV pre-elab fails | `FoundationError(reason="sv2v_failed", file=…)` |
| Stage 1 | iverilog/Verilator/Yosys | Lint count mis-attributed | `s1.remaining_errors` reflects only real errors |
| Stage 1 | Anthropic API | Rate limit / outage | Rule-based fixer fallback |
| Stage 2 | Verilator coverage | 0.0 numbers | Surface as `coverage_unavailable` (post-fix) |
| Stage 3 | Yosys | Per-module synth mismatch | Revert via FEC |
| Stage 3 | FEC | UNDETERMINED | Revert technique; record |
| Timing | OpenSTA | Wrong clock name | `clock_name_detected` heuristic + user override |
| Stage 4 | OpenROAD | Routing congestion | Healer reduces freq |
| Stage 4 | Magic | macOS Docker timeout | Surface `drc_clean=null` with reason — do NOT silently `True` |
| Stage 4 | netgen | LVS mismatch | Escalate to user (design bug) |

---

## Testing strategy per tool

Each external tool gets:

- A version assertion in pre-flight.
- A smoke test in `tests/integration/test_toolchain_smoke.py` (NEW).
- A negative-case test (the tool *should* fail on this input; we record the failure cleanly).

Today only `tests/unit/test_formal_equivalence.py` is the gold standard. Pattern-match it for every other tool.
