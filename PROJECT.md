# TapeOut AI — Project Description

A detailed, repo-grounded description of every component in this repository.
Section-by-section, with file scaffolds and brief notes on what each piece
actually does (vs. what it is intended to do).

---

## 0. Repository Layout

```
rtl-autopilot/
├── PROJECT.md                  ← (this file)
├── README.md                   ← currently empty (0 bytes)
├── cli.py                      ← top-level CLI entry point
├── dashboard.py                ← single-file HTTP dashboard server
├── dashboard_preview.html      ← static HTML UI (38 KB)
├── main.py                     ← legacy entry (small)
├── verify_pipeline.py          ← legacy verification harness
├── report_generator.py         ← legacy report writer
├── run_tests.py                ← legacy test runner
├── load_pd_knowledge_graph.py  ← orphan KG loader
├── pd_kg_data.py               ← orphan PD KG static data (43 KB)
├── test_neo4j.py               ← orphan Neo4j smoke test
│
├── foundation/                 ← Stage 0: parse + unify the design
├── agents/
│   ├── stage1_healing/         ← Stage 1: AI-driven RTL repair
│   ├── stage2_verification/    ← Stage 2: CDC, testbench, coverage
│   ├── stage3_optimization/    ← Stage 3: power / area / FEC gate
│   ├── stage4_physical/        ← Stage 4: OpenROAD P&R / DRC / LVS
│   ├── timing/                 ← OpenSTA timing analysis agent
│   └── support/                ← (empty)
├── orchestrator/               ← cross-stage pipeline driver
├── shared/                     ← FEC, validation, config, cost tracker
├── core/                       ← project state, PDK config, metrics
├── kg/                         ← Neo4j knowledge graph code
├── utils/                      ← Neo4j client
├── src/                        ← legacy parsers (largely orphan)
├── tools/                      ← (empty)
│
├── benchmarks/
│   ├── designs/
│   │   ├── fsms/               ← 100 FSM designs (NYU GUIDE)
│   │   ├── ibex/               ← submodule: lowRISC ibex CPU
│   │   └── picorv32/           ← submodule: YosysHQ picorv32 CPU
│   ├── fsm_baseline.py
│   ├── fsm_mutation_seeder.py
│   ├── run_benchmark.py
│   ├── run_10_fsms_full.py
│   └── results/                ← per-run JSON output
│
├── golden_tests/               ← 18 buggy/fixed Verilog test cases
├── tests/
│   ├── unit/                   ← FEC (84), CDC, sim, testbench, healer-window
│   ├── integration/            ← (empty)
│   ├── fixtures/               ← shared test fixtures
│   └── results/                ← saved run output
│
├── docs/
│   ├── SYSTEM_STATE.md         ← internal status snapshot
│   └── TapeOutAI_ONE_PAGER.md  ← external pitch document
│
├── data/knowledge/             ← scraped knowledge corpus
├── backups/                    ← Stage 1 original-file backups
├── output/, outputs/, test_output/  ← run outputs (multiple legacy dirs)
└── Extra/                      ← legacy scratch (deletable)
```

Top-level files of historical/uncommitted noise that should be cleaned:
`parser.out` (2.2 MB), `parsetab.py` (217 KB), `temp.vvp`, zero-byte
sentinels (`_762_:`, `_771_:`, `_812_:`, `_816_:`).

---

## 1. Stage 0 — Foundation (`foundation/`)

Builds a single in-memory "unified design database" from a directory or
file of RTL plus optional SDC and VCD inputs. Every downstream stage
queries this database instead of re-parsing.

### Scaffold

```
foundation/
├── foundation_orchestrator.py   ← entry point: build_foundation(path) → UnifiedDB
├── design_database.py           ← AST + dataflow + control-flow (Pyverilog + fallback)
├── design_enricher.py           ← multi-modal fusion (signals × clocks × FSMs × VCD)
├── design_metrics.py            ← derived metrics (gate estimates, FSM counts)
├── query_interface.py           ← single API used by all downstream agents
├── fsm_extractor.py             ← 1-process / 2-process / anonymous-state FSMs
├── dialect_detector.py          ← classifies file as Verilog-2001 vs SystemVerilog
├── sv_converter.py              ← wraps `sv2v` for SV → V conversion
├── sdc_parser.py                ← clock / I-O delay / constraint extraction
├── vcd_parser.py                ← switching activity / toggle rates
├── project_bundle.py            ← multi-file project packaging
├── constraint_validator.py      ← sanity-checks user-supplied constraints
└── tool_integration.py          ← iverilog / Verilator / Yosys wrappers
```

### What runs

- `build_foundation(path)` discovers all `*.v`/`*.sv` files, classifies
  each, runs `sv2v` if needed, parses via Pyverilog with a regex-based
  fallback, extracts FSMs, parses SDC and VCD if provided, computes
  metrics, and returns a queryable `UnifiedDatabase`.
- Verified on picorv32 (3,049 LOC) → 259 signals, 8 modules, 2 clocks,
  2 FSMs in ~2 s.
- Verified on 100-FSM NYU GUIDE corpus → 99/100 parse without crash; 43
  of the 99 actually contain `case`-style FSMs that the extractor recognises.

### Known gaps

- ibex (SystemVerilog) is not yet end-to-end through Foundation.
- Anonymous-state FSMs (numeric labels) are recognized but not always
  named consistently across enricher / metrics.

---

## 2. Stage 1 — Healing (`agents/stage1_healing/`)

Multi-strategy AI loop that repairs broken Verilog until iverilog,
Verilator, and Yosys all report no errors (or until a user-supplied
testbench passes).

### Scaffold

```
agents/stage1_healing/
├── stage1_orchestrator.py        ← loop driver + user-gate UX
├── ultimate_designer_agent.py    ← infers original design intent
├── ultimate_verifier_agent.py    ← runs iverilog / Verilator / Yosys lint
├── ultimate_reasoner_agent.py    ← maps errors → signals → root cause
├── ultimate_healer_agent.py      ← generates fixes (5 strategies)
│
├── designer_agent.py             ← legacy duplicate of ultimate_designer
├── verifier_agent.py             ← legacy duplicate
├── reasoner_agent.py             ← legacy duplicate
└── healer_agent.py               ← legacy duplicate
```

Note: only the `ultimate_*` files are imported by `stage1_orchestrator.py`.
The other four are dead duplicates.

### What runs

- `Stage1Orchestrator.run(path, user_testbench=None)` iterates up to
  `max_heal_iterations` (default 5):
  1. Verifier collects every error from all three tools.
  2. Reasoner classifies and root-causes them.
  3. Healer picks a strategy (`DIRECT`, `KG_PATTERN`, `TARGETED`,
     `REWRITE`, `LAST_RESORT`) and emits new RTL.
  4. `shared.validation` rejects non-compiling output.
  5. Loop until clean or budget exhausted.
- A deterministic `RuleBasedFixer` handles common cases (missing
  semicolons, blocking/non-blocking mix, undeclared signals) before any
  API call.
- A prompt window of the most recent 3 failed attempts is kept (see
  `PREVIOUS_ATTEMPTS_WINDOW` in `ultimate_healer_agent.py`).
- Successful fixes are written to the KG via `kg.auto_updater`.

### Known gaps

- Healed code is **not currently FEC-gated against the original** — only
  compile / lint clean is enforced.
- Verilator lint warnings are sometimes counted as "remaining errors"
  on clean inputs (e.g., picorv32 reports phantom remaining errors).
- Healer success on multi-error designs is limited; mutation-seeder
  results so far show 0/27 verified.

---

## 3. Stage 2 — Verification (`agents/stage2_verification/`)

Clock-domain-crossing detection, AI testbench generation, simulation,
and coverage-gap-driven iteration.

### Scaffold

```
agents/stage2_verification/
├── stage2_orchestrator.py     ← CDC → testbench → sim → coverage loop
├── cdc_agent.py               ← detects unsynchronized crossings; inserts 2-FF sync
├── testbench_agent.py         ← AI-generated testbench from design intent
├── simulation_agent.py        ← iverilog runner with assertion checks
├── coverage_agent.py          ← Verilator coverage analysis + targeted re-gen
├── verilator_coverage.py      ← thin wrapper over `verilator --coverage`
└── utils.py
```

### What runs

- For FSM designs the loop measures `case`-state transition coverage,
  formats uncovered transitions as explicit feedback, and asks the
  testbench agent for more cases (up to 5 iterations).
- For non-FSM designs the success criterion collapses to
  compile-pass + assertion-pass.

### Known gaps

- Recorded coverage in benchmark JSONs is universally `0.0` — the
  coverage measurement is not yet producing meaningful numbers.
- CDC auto-fix has not been demonstrated on a multi-clock real design.

---

## 4. Stage 3 — Optimization (`agents/stage3_optimization/`)

Power and area optimization with a hard Formal Equivalence Checking
gate. Each candidate transformation is rejected if FEC cannot prove
behavior preservation.

### Scaffold

```
agents/stage3_optimization/
├── stage3_orchestrator.py     ← power → area → FEC gate → final validate
├── power_optimizer.py         ← 5 techniques + targeted AI rewrites
├── area_optimizer.py          ← 6 techniques + targeted AI rewrites
├── ast_analyzer.py            ← CSE / shareable resource detection
├── tech_library.py            ← 45 nm cell library (FreePDK45-based)
└── synthesis.py               ← Yosys synthesis wrapper
```

### What runs

- Power techniques: clock gating, operand isolation, FSM re-encoding,
  glitch reduction, multi-Vt assignment.
- Area techniques: resource sharing, CSE, FSM state minimization,
  redundant logic removal, expression simplification, retiming.
- All "before/after" numbers come from real Yosys synthesis output;
  no fabricated metrics.
- FEC is invoked after each transformation; failures revert the change
  and (when wired) record a `FECFailure` node in the KG.

### Known gaps

- On picorv32 (the only real-CPU benchmark) the optimizer currently
  produces ~0 % reduction and FEC fails owing to a known module-splice
  off-by-one bug in `_split_modules()` (see `stage3_orchestrator.py`).
- The closed loop "FEC counterexample → re-prompt" is **not yet wired**.
  Counterexamples are logged but not fed back into the next attempt.

---

## 5. Timing Analysis (`agents/timing/`)

Static timing analysis via OpenSTA inside Docker. Reports WNS, TNS,
critical path, achieved frequency vs. target.

### Scaffold

```
agents/timing/
└── timing_agent.py    ← Yosys synth + OpenSTA inside Docker
```

### Known gaps

- Requires Docker. Output is inconsistent on small designs (WNS = 0 ns,
  freq = 100 MHz, both reported as "pass" even when downstream Stage 4
  disagrees).

---

## 6. Stage 4 — Physical Design (`agents/stage4_physical/`)

Full OpenROAD physical-design flow with a healing loop on synthesis
or timing failures.

### Scaffold

```
agents/stage4_physical/
├── openroad_client.py           ← Docker wrapper: yosys, openroad, magic
├── stage4_orchestrator.py       ← synth → timing → P&R → DRC → LVS → GDS
├── physical_reasoner_agent.py   ← analyses synthesis/timing/DRC failures
├── physical_healer_agent.py     ← proposes constraint or RTL fixes
├── drc_agent.py                 ← Magic DRC runner
├── lvs_agent.py                 ← netgen LVS runner
└── pd_knowledge_graph/          ← Neo4j patterns mined from OpenROAD logs
```

### What runs

- `openroad_client.py` shells out to `docker run` with the configured
  PDK image, drives Yosys synthesis, OpenSTA, floorplanning, placement,
  CTS, routing, and GDS generation.
- `stage4_orchestrator.run(verilog, top_module, freq)` chains all
  phases and, on failure, calls `physical_reasoner` + `physical_healer`
  for up to 3 healing iterations.
- Successfully tapes out tiny FSMs (2–292 cells) to `.gds`.

### Known gaps

- Has only been demonstrated end-to-end on toy FSMs and a small
  motor-controller test case.
- Magic DRC / LVS are skipped on macOS Docker because of timeouts;
  `drc_clean` is *inferred*, not verified.
- Five PDKs are *configured* but only `sky130hd` is *installed* and
  exercised. `asap7`, `gf180mcu`, `ihp_sg13g2`, `freepdk45` are stubs.

---

## 7. Shared Infrastructure (`shared/`)

Reusable services used by every stage.

### Scaffold

```
shared/
├── formal_equivalence.py    ← FEC: Yosys equiv flow + miter+SAT
├── validation.py            ← compile-check, SV detection, sanitization
├── config.py                ← Anthropic client singleton, model + token defaults
├── constraints.py           ← ConstraintManager (frequency, coverage, etc.)
├── context_injection.py     ← injects user constraints into stage calls
├── cost_tracker.py          ← per-stage token + USD accounting
└── temp_manager.py          ← temp-directory lifecycle helper
```

### Formal Equivalence Checker

`shared/formal_equivalence.py` is the strongest single asset in the
repo. Two independent verification methods, both must agree:

1. **Equiv Flow** — Yosys `equiv_make` → `equiv_struct` → `equiv_simple`
   → `equiv_induct`. Best on optimization-style transforms.
2. **Miter + SAT** — Builds a miter circuit with `clk2fflogic` for
   sequential support, runs SAT to prove output difference is zero, and
   captures full counterexamples (`-show-inputs -show-outputs`).

`FECResult` carries the verdict, the runtime, the counterexample, and
the raw Yosys log for audit. Coverage: 84 unit tests in
`tests/unit/test_formal_equivalence.py`.

### Cost tracker

Records `{model, input_tokens, output_tokens, calls, cost_usd}` per
stage. Visible in every benchmark JSON.

---

## 8. Orchestrator (`orchestrator/`)

The top-level pipeline driver.

### Scaffold

```
orchestrator/
├── pipeline_orchestrator.py   ← Foundation → S1 → S2 → S3 → Timing → S4
└── interactive_controller.py  ← user-checkpoint UX, wired to dashboard
```

### What runs

- `PipelineOrchestrator.run(path)` chains all five stages, carries the
  unified DB and user constraints through, and supports an outer healing
  loop: if Stage 3 breaks compilation, re-enter Stage 1 (up to 3 times).
- Per-stage decision gates can pause for user input (via dashboard
  callback) or auto-resolve.

---

## 9. Core State (`core/`)

Project-level state, PDK abstraction, and metrics.

### Scaffold

```
core/
├── project_context.py    ← user goals, NLP constraints
├── project_manager.py    ← file/project lifecycle
├── design_state.py       ← cross-stage state object
├── metrics.py            ← QoR rollup
├── pdk_config.py         ← 5 PDK configs (sky130hd, gf180mcu, asap7,
│                            ihp_sg13g2, freepdk45)
└── pdk_planned/          ← scratch for future PDK definitions
```

### PDK abstraction

`core/pdk_config.py` parameterizes liberty/LEF/tech-LEF paths, std-cell
names, VDD/VSS nets, routing layers, and Yosys synthesis commands per
PDK. Switching PDK is `OpenROADClient(pdk_name="…")`.

---

## 10. Knowledge Graph (`kg/` + `utils/`)

Neo4j-backed knowledge store of error patterns and verified fixes.

### Scaffold

```
kg/
├── deterministic_seeder.py   ← 40 gold-standard before/after Verilog
│                                patterns hand-coded from IEEE / industry
├── opensource_miner.py       ← mines git history of 19 RTL repos
├── auto_updater.py           ← writes pipeline-verified fixes back to KG
├── knowledge_scraper.py      ← legacy scraper (StackOverflow / GitHub)
└── neo4j_loader.py           ← bulk loader for scraped data

utils/
└── neo4j_client.py           ← query API used by Stage 1 healer
```

### Current data (as of last snapshot)

| Node type      | Count |
|----------------|------:|
| ErrorPattern   | 3,965 |
| GitHubFix      | 2,163 |
| StackOverflowQA|   987 |
| Tag            |    80 |
| Source         |    78 |
| ErrorType      |    17 |
| DesignPattern  |    10 |
| Tool           |     8 |
| PipelineFix    |     1 |
| **Total**      | **7,309** |
| Relationships  | 33,712 |

### Known gaps

- Pipeline auto-learned data is tiny (~1 PipelineFix in
  `SYSTEM_STATE.md`); the closed learning loop is not yet producing
  meaningful new patterns.
- Credentials for the Neo4j instance are hardcoded in
  `utils/neo4j_client.py` — must be rotated and externalized.

---

## 11. Benchmarks (`benchmarks/`)

Repeatable measurement of the pipeline against fixed designs.

### Scaffold

```
benchmarks/
├── run_benchmark.py            ← generic runner for any subset of stages
├── run_10_fsms_full.py         ← curated 10-FSM full-pipeline driver
├── fsm_baseline.py             ← Foundation-only on 100 FSMs
├── fsm_mutation_seeder.py      ← 9 deterministic mutators × 100 FSMs
│
├── designs/
│   ├── fsms/FSM1 … FSM100/     ← NYU GUIDE / Karri–Bhandari dataset
│   ├── ibex/                   ← lowRISC ibex CPU (git submodule)
│   └── picorv32/               ← YosysHQ picorv32 CPU (git submodule)
│
└── results/
    ├── fsm_baseline/                ← 100× Foundation JSON
    ├── fsm_full_pipeline/           ← 8× full-stage JSON
    ├── fsm_mutation/                ← mutation-seeder runs
    └── picorv32_*.json              ← picorv32 timestamped runs
```

### Headline numbers

| Benchmark                              | Result |
|----------------------------------------|--------|
| Foundation parse on 100 FSMs            | 99 / 100 (43 of those contain real FSMs) |
| picorv32 Foundation                     | 259 signals, 8 modules, 2 clocks, 2 FSMs in ~2 s |
| picorv32 Stage 3 optimization           | ~0 % reduction, FEC fails (known splice bug) |
| FSM full-pipeline RTL-to-GDS attempts   | 8 designs attempted; 3 fully succeed (FSM4, FSM83, FSM88) |
| Mutation seeder verified fixes          | 0 / 27 (mutators flag "not applicable" — bug) |
| Cost per FSM full-pipeline run          | ~$0.10–$0.40 |

---

## 12. Golden Tests (`golden_tests/`)

Hand-curated buggy / fixed Verilog pairs covering 18 common bug classes
(syntax, semantic, structural, timing).

### Scaffold

```
golden_tests/
├── test_01_missing_semicolon/
│   ├── buggy.v
│   ├── fixed.v
│   └── metadata.json
├── test_02_undefined_signal/
├── test_03_width_mismatch/
├── … (18 total) …
└── test_18_timing_nested/
```

Each `metadata.json` records `name`, `bug_type`, `difficulty`,
`expected_error_type`, `expected_fix`. Used as a smoke regression for
Stage 1 healing.

---

## 13. Tests (`tests/`)

### Scaffold

```
tests/
├── unit/
│   ├── test_formal_equivalence.py   ← 84 tests (passing)
│   ├── test_cdc.py                  ← CDC agent
│   ├── test_simulation.py           ← simulation agent
│   ├── test_testbench.py            ← testbench agent
│   └── test_healer_window.py        ← prompt-window bounded-size test
├── integration/                     ← (empty)
├── fixtures/golden_tests/           ← shared with top-level golden tests
└── results/test_results/            ← saved historical run output
```

### Notes

- FEC tests are the only large, passing test suite.
- Integration tests directory exists but is empty.
- Several stages have no automated test coverage at all.

---

## 14. CLI and Dashboard

### `cli.py`

Top-level command-line entry. Wraps `PipelineOrchestrator.run()` with
flags for target frequency, optimize-power, optimize-area, target
coverage, dashboard mode, and benchmark mode.

### `dashboard.py` + `dashboard_preview.html`

A single-process `http.server` exposing:

- File upload (RTL, SDC, VCD, libs, testbench).
- Live progress log streamed to the browser.
- User-checkpoint resolution (approve / reject / modify per stage).
- Output file download.
- A small Anthropic-backed "AI chat" sidebar for design discussion.

`dashboard_preview.html` is a 38 KB static HTML/JS single-file UI.

### Known gaps

- Single-threaded server; not suitable for concurrent users.
- All state lives in a module-level `state` dict guarded by a single
  `threading.Lock` — easy to corrupt in a real deployment.

---

## 15. Docs (`docs/`)

- `docs/SYSTEM_STATE.md` — internal status snapshot listing every
  module, LOC count, what works, what doesn't.
- `docs/TapeOutAI_ONE_PAGER.md` — external pitch document. Marketing
  tone; some claims (e.g., "20–40 % power savings", "99 % FSM pass
  rate") are not yet supported by the benchmark JSON in
  `benchmarks/results/`.

---

## 16. Legacy / Orphan Code

Listed here so a future cleanup pass can find them:

```
parser.out                          ← 2.2 MB Pyverilog/PLY artifact
parsetab.py                         ← 217 KB PLY artifact
temp.vvp                            ← stray iverilog binary
_762_:, _771_:, _812_:, _816_:      ← zero-byte sentinel files
main.py                             ← legacy small entry point
verify_pipeline.py                  ← superseded by pipeline_orchestrator
report_generator.py                 ← superseded by per-run JSON
run_tests.py                        ← superseded by pytest
test_neo4j.py                       ← KG connectivity smoke test
pd_kg_data.py                       ← orphan PD KG static data
load_pd_knowledge_graph.py          ← orphan loader

agents/stage1_healing/designer_agent.py     ← legacy duplicate
agents/stage1_healing/healer_agent.py       ← legacy duplicate
agents/stage1_healing/reasoner_agent.py     ← legacy duplicate
agents/stage1_healing/verifier_agent.py     ← legacy duplicate
agents/support/                              ← empty
tools/                                       ← empty
src/                                         ← orphan parser suite (only
                                                yosys_parser.py is used)
Extra/                                       ← legacy scratch
backups/                                     ← Stage 1 original copies
output/, outputs/, test_output/              ← duplicated run-output dirs
tests/fixtures 2/                            ← macOS duplicate
```

---

## 17. External Dependencies

### Python (`requirements.txt`)

```
anthropic>=0.18.0       ← LLM client
python-dotenv>=1.0.0    ← .env loader
pyverilog>=1.2.0        ← Verilog AST
networkx>=3.0           ← graph ops in KG / dataflow
pandas>=2.0.0           ← reports
neo4j>=5.0.0            ← KG client
scipy>=1.11.0           ← optimization
cvxpy>=1.4.0            ← constraint solving
requests>=2.31.0        ← scraping
beautifulsoup4>=4.12.0  ← scraping
tqdm>=4.66.0            ← progress bars
matplotlib>=3.7.0       ← plots
pytest>=7.4.0           ← tests
```

### External tools

- `yosys` — synthesis and FEC (required).
- `iverilog`, `verilator` — simulation and lint (required for Stage 1 / Stage 2).
- `sv2v` — SystemVerilog → Verilog-2001 conversion (required for SV input).
- `docker` — runs OpenROAD, OpenSTA, Magic in Stage 4 / timing.
- `neo4j` — knowledge graph (cloud Neo4j Aura instance).

### Secrets (`.env`)

```
NEO4J_URI, NEO4J_USER, NEO4J_PASSWORD, NEO4J_DATABASE
PD_NEO4J_URI, PD_NEO4J_USERNAME, PD_NEO4J_PASSWORD
ANTHROPIC_API_KEY
STACKOVERFLOW_API_KEY
PDK_ROOT, PDK
```

`utils/neo4j_client.py` currently hardcodes credentials in source —
this must be moved to `.env` and the password rotated.

---

## 18. End-to-End Data Flow

```
        ┌──────────────────────────────────────────────────────────┐
        │  User input: *.v / *.sv  +  *.sdc  +  *.vcd  +  goals    │
        └──────────────────────────────────────────────────────────┘
                                  │
                                  ▼
                        Stage 0: Foundation
                  builds UnifiedDatabase (single source of truth)
                                  │
                                  ▼
                       Stage 1: RTL Healing
                  iverilog / Verilator / Yosys clean
                                  │
                                  ▼
                     Stage 2: Verification
                  CDC + testbench + simulation + coverage
                                  │
                                  ▼
                     Stage 3: Optimization
                  power + area  →  FEC hard gate (revert on fail)
                                  │
                                  ▼
                       Timing Analysis
                  Yosys synth + OpenSTA → WNS / TNS / freq
                                  │
                                  ▼
                    Stage 4: Physical Design
                  synth → floorplan → place → CTS → route
                       → DRC → LVS → GDSII
                                  │
                                  ▼
                          Verified GDSII
```

A `ConstraintManager` (`shared/constraints.py`) carries user goals
across all stages, and the `CostTracker` (`shared/cost_tracker.py`)
accumulates per-stage token and dollar costs.

---

## 19. What Works Today vs. What Is Aspirational

| Component                              | Reality |
|----------------------------------------|---------|
| Foundation parsing                     | Works on real CPUs (picorv32). |
| Stage 1 healing on simple golden tests | Works on 6 / 9 (≈67 %). |
| Stage 1 healing on multi-error designs | Fragile; mutation seeder 0 / 27 verified. |
| Stage 2 CDC / coverage                 | Scaffold present; coverage numbers are 0 in benchmarks. |
| Stage 3 optimization on FSMs           | Works; gains are small. |
| Stage 3 optimization on picorv32       | ≈0 % gain, FEC fails (known splice bug). |
| FEC (`shared/formal_equivalence.py`)   | Production-grade; 84 / 84 tests pass. |
| Timing analysis via Docker             | Works on small designs. |
| Stage 4 RTL → GDSII on FSMs            | Works (2–292 cells); skips Magic DRC/LVS on mac. |
| Stage 4 on picorv32 / ibex             | Not yet demonstrated end-to-end. |
| Multi-PDK support                      | 1 of 5 PDKs (sky130hd) actually installed. |
| KG: scraped + seeded patterns          | 7,300+ nodes; useful as a prior. |
| KG: pipeline-auto-learned fixes        | ~1 entry; closed loop not yet productive. |
| Mutation seeder                        | Bug: every mutation reports "not_applicable". |
| Dashboard                              | Functional for demo; not multi-user. |
| Cost tracking                          | Works on every Claude call. |

---

## 20. Quick Reference

| Want to …                              | Start here |
|----------------------------------------|------------|
| Run the whole pipeline on a file       | `python cli.py path/to/design.v` |
| Just parse + analyse a design          | `foundation/foundation_orchestrator.py` |
| Prove two Verilog files are equivalent | `shared/formal_equivalence.py` |
| Run Stage 1 healing standalone         | `agents/stage1_healing/stage1_orchestrator.py` |
| Run Stage 4 P&R standalone             | `agents/stage4_physical/stage4_orchestrator.py` |
| Run the 100-FSM Foundation benchmark   | `benchmarks/fsm_baseline.py` |
| Run the mutation-seeder pipeline       | `benchmarks/fsm_mutation_seeder.py` |
| Add a new PDK                          | `core/pdk_config.py` |
| Query the KG from code                 | `utils/neo4j_client.py` |
| Run the test suite                     | `pytest tests/unit/` |
| Launch the dashboard                   | `python dashboard.py --port 8080` |

---

*This document describes the repository as-is. Sections 19 and 20
prioritise honest current state over marketing language; the public
pitch lives in `docs/TapeOutAI_ONE_PAGER.md`.*
