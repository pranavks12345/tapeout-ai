# CLAUDE.md

This file provides guidance to Claude Code (claude.ai/code) when working with code in this repository.

It is the operating manual for **RTL-AUTOPILOT** — an AI-agentic RTL-to-GDSII automation pipeline. Read it before doing anything. If a request contradicts it, push back and cite the section.

> **History (do not re-litigate):** This repo was briefly steered toward a narrow FEC / GitHub PR-review wedge (see [docs/PIVOT_DECISION.md](docs/PIVOT_DECISION.md), [docs/BILLION_DOLLAR_WEDGE_DISCOVERY.md](docs/BILLION_DOLLAR_WEDGE_DISCOVERY.md), [docs/AGENT_REUSE_DECISION.md](docs/AGENT_REUSE_DECISION.md), [docs/KG_RAG_REUSE_DECISION.md](docs/KG_RAG_REUSE_DECISION.md), [docs/REPO_REUSE_STRATEGY.md](docs/REPO_REUSE_STRATEGY.md)). **As of 2026-05-13 that pivot is reversed.** The project direction is the original RTL-to-GDSII autopilot. Those docs stay on disk as artifacts; their priority order, "DEFER / DELETE_LATER" classifications, and Phase 2–8 wedge framing are **superseded** by this file and by [docs/ORIGINAL_PIPELINE_EXECUTION_ROADMAP.md](docs/ORIGINAL_PIPELINE_EXECUTION_ROADMAP.md).

---

## 1. Project thesis

**RTL-AUTOPILOT is an AI-agentic system that takes RTL (Verilog / SystemVerilog) plus user intent and drives it to verified GDSII.**

A human engineer brings: design source, constraints, target frequency, target PDK, optional testbench. The system brings: a multi-stage pipeline of agents, deterministic tool wrappers (Yosys, iverilog, Verilator, sv2v, OpenSTA, OpenROAD, Magic, netgen), formal-equivalence gates, a shared design database, and a memory layer of verified fixes.

Endpoint: a tape-out-ready GDSII (or, when the design or PDK cannot get there, a precise verdict on **why**, with reproducible counterexamples).

Tagline: **"From RTL to GDSII, with proofs at every gate."**

We are building:

- A 5-stage agentic pipeline: **Foundation → Heal → Verify → Optimize → Physical-Design**, joined by formal-equivalence and timing checkpoints.
- One **unified design database** every stage queries (no re-parsing).
- A **constraint manager** that carries user intent (SDC, VCD, NL goals, target freq/PDK/power/area) through every stage.
- A **memory layer** (proof-verified fix store, plus optional KG / RAG) advisory to agents, never authoritative on verdicts.
- A **toolchain abstraction** that lets us swap PDKs and back-end tools without rewriting the pipeline.
- An **output experience** (CLI + dashboard + per-run artifact bundle) that lets a hardware engineer trust and reproduce every step.

We are **NOT** building:

- A generic AI workflow platform.
- A broad code copilot.
- A PR-review-only GitHub Action (that's a downstream surface, not the product).
- A single-agent monolith.
- A KG-first or dashboard-first product.

---

## 2. Reality check (read before you change anything)

| Subsystem | What's here | What works | What is broken / partial |
|---|---|---|---|
| `foundation/` (~6,700 LOC) | Pyverilog AST + regex fallback, SDC/VCD parsers, FSM extractor, sv2v wrapper, tool integration. | Parses real designs (picorv32, FSM cohort). Single source of truth via `UnifiedDatabase`. | SV pre-elaboration fragile; some metrics inconsistent across enricher/metrics; ibex not yet end-to-end. |
| `agents/stage1_healing/` | 5-strategy healer (`DIRECT`, `KG_PATTERN`, `TARGETED`, `REWRITE`, `LAST_RESORT`), rule-based fallback, KG writeback. | Works on simple golden tests (6/9). | **Not FEC-gated against the original** — only compile-clean. Counts Verilator lint as "errors remaining" on clean RTL. 0/27 verified on mutation seeder. Two parallel agent families (`*_agent.py` + `ultimate_*_agent.py`) — only `ultimate_*` are imported. |
| `agents/stage2_verification/` | CDC, AI testbench gen, iverilog sim, Verilator coverage loop. | Compiles + runs; CDC scaffolding exists. | Coverage numbers are universally 0 in benchmark JSONs — measurement not real. CDC auto-fix not demonstrated end-to-end. |
| `agents/stage3_optimization/` | Power (5 techniques), area (6 techniques), Yosys synth, tech_library, AST analyzer, **FEC hard gate**. | FEC gate works; per-module optimization wired. | Module-splice off-by-one in `_split_modules()` — picorv32 yields ~0 % gain. CEX → re-prompt loop **not wired**. |
| `agents/timing/` | OpenSTA timing via Docker. | Works on small designs. | Reports `WNS=0, freq=100MHz, pass=True` on FSMs even when Stage 4 disagrees. Inconsistent for sub-cell designs. |
| `agents/stage4_physical/` | OpenROAD Docker client, DRC (Magic), LVS (netgen), physical reasoner/healer, PD-KG. | Tapes out tiny FSMs end-to-end (2–292 cells). | Magic DRC/LVS skipped on macOS → `drc_clean` inferred, not verified. 4 of 5 PDKs configured but uninstalled. Not yet demonstrated on picorv32 / ibex. |
| `shared/formal_equivalence.py` (~1,900 LOC) | Yosys equiv flow + miter+SAT, B9 soundness contract. | **Strongest single asset.** 182 unit tests passing (2026-12-04). Counterexamples extractable. | Honest `UNDETERMINED` when out of depth — that's a feature. |
| `shared/{constraints,context_injection,cost_tracker,validation}` | ConstraintManager (NL/SDC/VCD → unified), per-stage context, $ tracking. | Works. | — |
| `orchestrator/pipeline_orchestrator.py` | Foundation → S1 → S2 → S3 → Timing → S4 chain with outer healing loop and checkpoint UX. | Wired end-to-end. | Outer healing loop bounded but never measured. Checkpoint UX only via dashboard callback. |
| `kg/` (~6,700 LOC) | Deterministic seeder (40 patterns), open-source miner (1,898 fixes from 19 repos), auto-updater, Neo4j loader. 7,309 nodes / 33,712 rels. | Population pipelines work zero-API. | Pipeline-auto-learned fixes ≈ 1. Hardcoded credentials in `utils/neo4j_client.py`. Closed learning loop not productive. |
| `core/` | `ProjectManager`, `ProjectContext`, `pdk_config` (5 PDKs). | PDK abstraction is real and used by Stage 4. | `legacy/main.py` imports `PerfectOrchestrator` that does not exist — legacy. |
| `dashboard.py` + `dashboard_preview.html` | Single-process `http.server`, file upload, live progress, checkpoint UI, AI sidebar. | Demoable. | Single-threaded; module-level mutable state; not multi-user. |
| `benchmarks/` | 100-FSM NYU cohort, picorv32 + ibex submodules, mutation seeder, full-pipeline runner. | Foundation passes 99/100 FSMs. picorv32 parses in ~2 s. | Mutation seeder reports "not_applicable" on every mutation — bug. ibex (SV) not yet integrated. |
| `golden_tests/` | 18 buggy/fixed Verilog pairs (syntax / semantic / structural / timing). | 6/9 pass on Stage 1. | The 12 timing/structural cases not yet measured. |
| `tests/` | Unit: FEC (182), pipeline contracts, per-stage typed contracts, orchestrator bindings. Integration: S1 FEC gate, per-stage typed contracts, SV benchmarks, end-to-end real corpus. | 2026-12-04: unit 328 passed / 1 skipped; integration 120 passed / 1 skipped. | 3 pre-reset scripts (`test_cdc.py`, `test_simulation.py`, `test_testbench.py`) fail at import; excluded in `pytest.ini`. Coverage of agent behaviour (vs. contracts) is thin. |
| `legacy/` | Pre-reset entry points and demo output, moved out of the repo root by `runs/repo_organization/`: `main.py`, `verify_pipeline.py`, `run_tests.py` + `test_suite/`, `pd_kg_data.py`, `load_pd_knowledge_graph.py`, `test_neo4j.py`, `Extra/`, `backups/`, `output/`, `outputs/`, `test_output/`. See [legacy/README.md](legacy/README.md). | `verify_pipeline.py` (import/tool self-check) and `run_tests.py` still run from here. | `main.py` is broken (imports nonexistent `PerfectOrchestrator`). Generated `parser.out` / `parsetab.py` / `temp.vvp` / `_NNN_:` are now git-ignored. Do **not** delete during a feature task. |

The complete file-by-file map lives in [PROJECT.md](PROJECT.md). The most accurate working/partial/broken snapshot is [docs/SYSTEM_STATE.md](docs/SYSTEM_STATE.md) (April 2026). The file-level inventory for this reset is at [runs/original_rtl_to_gdsii_operating_system/artifacts/file_inventory.csv](runs/original_rtl_to_gdsii_operating_system/artifacts/file_inventory.csv).

---

## 3. Current priority order

Work the list top-down. **Do not jump ahead without explicit user direction.**

The full multi-horizon plan lives in [docs/ORIGINAL_PIPELINE_EXECUTION_ROADMAP.md](docs/ORIGINAL_PIPELINE_EXECUTION_ROADMAP.md). The summary:

1. **Repo OS reset** — this file + execution roadmap + skills/commands/agents. *(current)*
2. **Pipeline contracts.** Lock the typed data contracts between Foundation ↔ S1 ↔ S2 ↔ S3 ↔ Timing ↔ S4 ↔ artifact bundle.
3. **Foundation hardening.** SV pre-elaboration, FSM extractor consistency, ibex parse-through, design-database contract tests.
4. **Stage 1 FEC gating.** Heal-then-FEC; collapse legacy duplicates; fix the Verilator-lint-as-error miscount.
5. **Stage 3 splice fix + CEX-driven re-prompt.** Unblock picorv32 optimization; close the FEC → repair loop.
6. **Stage 2 real coverage.** Make Verilator coverage produce non-zero, gap-targeted numbers.
7. **Stage 4 robustness.** Real DRC/LVS on Linux; second installed PDK (gf180mcu or asap7); ibex end-to-end attempt with explicit failure boundaries.
8. **Memory layer reboot.** Replace the implicit "Neo4j-or-bust" with a tiered memory: per-run JSON → SQLite per-repo → optional Neo4j (advisory only).
9. **Eval harness for the whole pipeline.** Per-stage and end-to-end metrics, reproducibility, cost.
10. **Output experience.** Single per-run artifact bundle (RTL, netlists, SDC, GDS, reports, metrics, claim boundary, reproducer commands).
11. **Distribution surfaces.** CLI hardening, dashboard improvements, optional GitHub Action for partial pipelines, optional MCP tool exposure.

---

## 4. Hard rules (non-negotiable)

If a task seems to require breaking one of these, stop and ask.

- **No unsupported claims.** Any number in a doc, README, commit message, or PR body must be traceable to a checked-in run log (`runs/<task>/results/results.json` or equivalent).
- **No speculative benchmark claims.** If a benchmark has not been run, the result is "not measured" — never "expected to be ~X".
- **Evals before features.** New verification or optimization capability ships with the eval that would have caught its absence. See [.claude/skills/pipeline-testing/SKILL.md](.claude/skills/pipeline-testing/SKILL.md) and [docs/TESTING_RULES.md](docs/TESTING_RULES.md).
- **No new agent without an evaluation plan.** Adding an agent costs more than it appears to; specify how its behavior is measured *before* writing it.
- **Stay inside the declared blast radius.** Each task declares `allowed_files.txt`. `make forbidden-file-check TASK=<name>` must pass.
- **FEC is a hard gate on every transformation.** Heal, optimize, retime, splice — none ship to the next stage without FEC `EQUIVALENT` or an explicit user override.
- **Bounded BMC success NEVER implies forever-equivalence.** B9 contract, encoded in [shared/formal_equivalence.py](shared/formal_equivalence.py). Do not weaken it.
- **A false `EQUIVALENT` is fatal.** Bias the engine toward `UNDETERMINED` when in doubt.
- **No silent deletes.** Old files stay until a dedicated cleanup task. Especially: legacy duplicates in `agents/stage1_healing/`, everything under `legacy/` (incl. `legacy/backups/`, `legacy/Extra/`).
- **No edits to implementation code under `agents/`, `orchestrator/`, `kg/`, `core/`, `foundation/`, `shared/formal_equivalence.py` during a planning task.** Planning tasks only touch `CLAUDE.md`, `docs/`, `.claude/`, `scripts/`, `runs/`.
- **No core implementation code changes without a `RESULTS.md`** under `runs/<task>/`. See [docs/TASK_LIFECYCLE.md](docs/TASK_LIFECYCLE.md).

### Every major task must output

A task is not "done" until the report exists:

1. **Files changed** — paths only, one per line, in `runs/<task>/artifacts/changed_files.txt`.
2. **Commands run** — copy-pastable, in order, in `RESULTS.md`.
3. **Tests run** — what was executed, what passed, what failed.
4. **Claim boundaries** — what works / what does not work / what is unknown (`claim_boundaries.md`).
5. **Blockers** — anything that stopped progress.
6. **Next prompt** — the exact prompt the next session should run (`prompts/next_prompt.md`).

Template + lifecycle in [docs/TASK_LIFECYCLE.md](docs/TASK_LIFECYCLE.md) and [docs/TESTING_RULES.md](docs/TESTING_RULES.md). Use `make new-task TASK=<name>` to scaffold.

---

## 5. Pipeline architecture (one diagram, one place)

```
User input  ─►  Foundation (Stage 0)         ─►  UnifiedDatabase + ConstraintManager
                  │ Pyverilog AST + regex fallback
                  │ sv2v + dialect detection
                  │ SDC/VCD parsers, FSM extractor, design enricher
                  ▼
              Stage 1: Healing
                  │ Verifier (iverilog + Verilator + Yosys lint)
                  │ Reasoner (error → signal → root cause)
                  │ Healer (5 strategies + rule-based fixer)
                  │ FEC against original (when applicable)
                  │ KG writeback on verified fixes
                  ▼
              Stage 2: Verification
                  │ CDC detection + auto-sync
                  │ AI testbench generation
                  │ iverilog simulation + assertions
                  │ Verilator coverage + gap targeting
                  ▼
              Stage 3: Optimization
                  │ Power (clock-gating, op-isolation, FSM re-encode, glitch, multi-Vt)
                  │ Area (resource share, CSE, FSM-min, redundancy, simplify, retime)
                  │ Yosys synthesis (real cells, real metrics)
                  │ FEC hard gate after every transform
                  │ CEX → re-prompt loop
                  ▼
              Timing analysis
                  │ Yosys synth (target PDK) + OpenSTA (Docker)
                  │ WNS / TNS / freq / critical path
                  ▼
              Stage 4: Physical Design
                  │ OpenROAD: floorplan → place → CTS → route → GDS
                  │ Magic DRC, netgen LVS
                  │ Physical reasoner + healer (timing/DRC/routing)
                  │ Per-PDK config via core/pdk_config.py
                  ▼
              Verified GDSII + per-run artifact bundle
```

Cross-cutting:

- **`shared/constraints.ConstraintManager`** — central system carrying SDC, VCD, NL goals, freq/power/area targets, coverage goals through every stage.
- **`shared/formal_equivalence`** — FEC primitive callable from every stage.
- **`shared/cost_tracker`** — per-call token and USD accounting.
- **Memory layer** — per-run JSON (always on), SQLite per-repo (default), Neo4j KG (optional, advisory only). See [docs/MEMORY_KG_RAG_DESIGN.md](docs/MEMORY_KG_RAG_DESIGN.md).
- **Artifact bundle** — every run produces a `runs/<task>/` (or `output/<run>/`) bundle with `RESULTS.md` + `results.json` + RTL + netlists + SDC + GDS + logs + claim boundary. See [docs/DASHBOARD_AND_OUTPUT_PLAN.md](docs/DASHBOARD_AND_OUTPUT_PLAN.md).

Detailed per-stage contracts in [docs/RTL_TO_GDSII_PIPELINE.md](docs/RTL_TO_GDSII_PIPELINE.md). Agent-by-agent design in [docs/AGENT_SYSTEM_DESIGN.md](docs/AGENT_SYSTEM_DESIGN.md). Orchestrator semantics (retries, rollback, resume, budget, checkpoints) in [docs/ORCHESTRATOR_DESIGN.md](docs/ORCHESTRATOR_DESIGN.md).

---

## 6. Common commands

```bash
# Run the full pipeline on a file or project
python cli.py run path/to/design.v --freq 100 --output ./out
python cli.py run path/to/project_dir/ --sdc timing.sdc --vcd waveform.vcd \
    --constraints "active-low reset, low power" --priority power

# Run a single stage from Python
python -c "from foundation.foundation_orchestrator import build_foundation; \
           db = build_foundation('benchmarks/designs/picorv32'); \
           print(db.get_health_check())"

# Tests
pytest tests/unit/                                # full unit suite
pytest tests/unit/test_formal_equivalence.py -v   # FEC (182 tests)
pytest tests/unit/test_formal_equivalence.py::test_<name> -v   # single test
pytest tests/integration/ -v                       # integration (~3 min; needs EDA tools)

# Benchmarks
python benchmarks/run_benchmark.py --help          # generic runner
python benchmarks/fsm_baseline.py                  # Foundation × 100 FSMs
python benchmarks/run_10_fsms_full.py              # full pipeline × 10 FSMs

# Dashboard (single-process demo server)
python dashboard.py --port 8080

# Task lifecycle (Makefile wrappers; full docs in docs/TASK_LIFECYCLE.md)
make new-task TASK=<name>                          # scaffold runs/<name>/
make validate-task TASK=<name>                     # structural validation
make package-task TASK=<name>                      # produce bundles/<name>_bundle.zip
make changed-files TASK=<name> BASE=main           # write changed_files.txt
make forbidden-file-check TASK=<name>              # blast-radius check
make task-status TASK=<name>                       # terminal dashboard
make bootstrap-worktree BRANCH=<b> DIR=<d>         # parallel session worktree
```

External tools the pipeline shells out to:

- `yosys` — synthesis + FEC (required).
- `iverilog`, `verilator` — sim + lint (required for S1 / S2).
- `sv2v` — SystemVerilog → Verilog-2001 (required for SV input).
- `docker` — OpenROAD / OpenSTA / Magic / netgen (Stage 4 + timing).
- `neo4j` — optional KG (off by default).

Secrets in `.env`: `ANTHROPIC_API_KEY`, `NEO4J_*`, `PDK_ROOT`. `utils/neo4j_client.py` still hardcodes credentials — rotate and externalize as a dedicated task.

---

## 7. Skills and commands available here

Skills live under `.claude/skills/`. Invoke implicitly when the task matches.

| Skill | When to use |
|---|---|
| [rtl-intake](.claude/skills/rtl-intake/SKILL.md) | Loading RTL/SDC/VCD into Foundation; deciding Verilog vs SV path. |
| [flow-orchestration](.claude/skills/flow-orchestration/SKILL.md) | Stage scheduling, retry policy, checkpoint UX, healing-loop discipline. |
| [openroad-openlane-flow](.claude/skills/openroad-openlane-flow/SKILL.md) | Stage 4 / OpenROAD specifics — flow scripts, PDK config, GDS handoff. |
| [report-analysis](.claude/skills/report-analysis/SKILL.md) | Parsing Yosys / iverilog / Verilator / OpenSTA / DRC / LVS reports. |
| [timing-debug](.claude/skills/timing-debug/SKILL.md) | WNS / TNS investigations, SDC sanity, clock-name detection. |
| [drc-lvs-debug](.claude/skills/drc-lvs-debug/SKILL.md) | Magic DRC + netgen LVS failures; Linux-only fallbacks. |
| [agent-design](.claude/skills/agent-design/SKILL.md) | Adding/modifying agents — contracts, evals, blast radius. |
| [kg-rag-memory](.claude/skills/kg-rag-memory/SKILL.md) | When (and when not) to use KG / RAG / memory for an agent. |
| [dashboard-output](.claude/skills/dashboard-output/SKILL.md) | Per-run artifact bundle shape; what users actually need to see. |
| [old-code-reuse](.claude/skills/old-code-reuse/SKILL.md) | Decision matrix on KEEP_NOW / REWRITE / REFERENCE_ONLY / DELETE_LATER. |
| [pipeline-testing](.claude/skills/pipeline-testing/SKILL.md) | The eight required metrics, JSON schema, real-RTL + negative case rules. |
| [toolchain-research](.claude/skills/toolchain-research/SKILL.md) | When to research new tools (LangGraph, MCP, OpenLane2, etc.) instead of building. |
| [fec-soundness](.claude/skills/fec-soundness/SKILL.md) *(legacy, still valid)* | Diagnosing/fixing FEC soundness bugs. |
| [formal-review](.claude/skills/formal-review/SKILL.md) *(legacy)* | How verdicts surface to humans. Useful for output design even outside PR review. |
| [eval-harness](.claude/skills/eval-harness/SKILL.md) *(legacy)* | Eight-metric schema. Reused verbatim by `pipeline-testing`. |

Commands live under `.claude/commands/`. Invoke explicitly with `/`.

| Command | Purpose |
|---|---|
| [original-repo-scan](.claude/commands/original-repo-scan.md) | Re-scan the repo for stage/agent/tool coverage. |
| [old-code-audit](.claude/commands/old-code-audit.md) | Classify a directory tree against the reuse matrix. |
| [pipeline-plan](.claude/commands/pipeline-plan.md) | Re-plan a stage or the whole pipeline from current state. |
| [agent-plan](.claude/commands/agent-plan.md) | Spec one agent (purpose, IO, tools, evidence, evals). |
| [orchestrator-plan](.claude/commands/orchestrator-plan.md) | Spec orchestrator behavior for a scenario (retry/rollback/resume). |
| [toolchain-plan](.claude/commands/toolchain-plan.md) | Research/decide a tool (e.g. OpenLane vs raw OpenROAD, LangGraph vs in-house). |
| [memory-plan](.claude/commands/memory-plan.md) | Decide what an agent should read from / write to memory. |
| [dashboard-plan](.claude/commands/dashboard-plan.md) | Decide what the next dashboard / artifact view exposes. |
| [stage-build-plan](.claude/commands/stage-build-plan.md) | Step-by-step build plan for one stage. |
| [scoped-implement](.claude/commands/scoped-implement.md) | Implement a single scoped change under `runs/<task>/`. |
| [run-review](.claude/commands/run-review.md) | Review a finished run for claim-boundary discipline + reproducibility. |
| [artifact-review](.claude/commands/artifact-review.md) | Review a packaged bundle as if received from a stranger. |
| [next-step](.claude/commands/next-step.md) | Decide the single best next task from current state. |
| Legacy (still valid) | [b9-diagnose](.claude/commands/b9-diagnose.md), [fec-fix](.claude/commands/fec-fix.md), [build-check-flow](.claude/commands/build-check-flow.md), [new-task](.claude/commands/new-task.md), [validate-task](.claude/commands/validate-task.md), [package-task](.claude/commands/package-task.md), [task-status](.claude/commands/task-status.md), [forbidden-file-check](.claude/commands/forbidden-file-check.md), [next-prompt](.claude/commands/next-prompt.md), [soundness-review](.claude/commands/soundness-review.md), [bundle-review](.claude/commands/bundle-review.md), [claim-boundary-check](.claude/commands/claim-boundary-check.md). |

Subagent designs (Claude Code Agent-tool subagents) are listed in [docs/CLAUDE_SUBAGENTS_DESIGN.md](docs/CLAUDE_SUBAGENTS_DESIGN.md). Files under `.claude/agents/` when present.

---

## 8. Working with old code

The repo has substantial pre-pivot scaffolding. The contract:

1. **Inspect before deciding.** Old files are not assumed correct nor assumed useless. Use [.claude/skills/old-code-reuse/SKILL.md](.claude/skills/old-code-reuse/SKILL.md) and [runs/original_rtl_to_gdsii_operating_system/artifacts/file_inventory.csv](runs/original_rtl_to_gdsii_operating_system/artifacts/file_inventory.csv).
2. **Do not silently delete.** Every removal is a dedicated cleanup task with its own `runs/<task>/`.
3. **Do not silently refactor.** Edits to `agents/` / `orchestrator/` / `kg/` / `core/` / `foundation/` need a `RESULTS.md` and a forbidden-file check.
4. **Do not extend code that was DEFER'd in `docs/AGENT_REUSE_DECISION.md` or `docs/KG_RAG_REUSE_DECISION.md` without re-classifying it** in this reset. The reclassification is in [runs/original_rtl_to_gdsii_operating_system/artifacts/subsystem_audit.md](runs/original_rtl_to_gdsii_operating_system/artifacts/subsystem_audit.md).

---

## 9. When in doubt

- Prefer reading [docs/ORIGINAL_PIPELINE_EXECUTION_ROADMAP.md](docs/ORIGINAL_PIPELINE_EXECUTION_ROADMAP.md) over guessing what's next.
- Prefer one bounded task in `runs/<name>/` over an unbounded refactor.
- Prefer a smaller diff with a regression test over a larger diff without one.
- Prefer surfacing `UNDETERMINED` over claiming `EQUIVALENT`.
- Prefer "not measured" over speculated.
- Prefer asking the user when scope is unclear (overrides any "no clarifying questions" mode for irreversible or scope-changing actions).
