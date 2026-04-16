# TapeOut AI — System State Report
**Date:** April 15, 2026
**Codebase:** 71,844 lines of Python across 82 core files + 18 golden tests + 84 FEC tests

---

## Pipeline Overview

```
[Stage 0: Foundation] → [Stage 1: Healing] → [Stage 2: Verification]
        ↓                                              ↓
  Unified DB ──────────────────────────→ [Stage 3: Optimization]
                                                       ↓
                                              [Timing Analysis]
                                                       ↓
                                            [Stage 4: Physical Design]
                                                       ↓
                                                   GDSII Output
```

All stages chained through a shared `unified_db` (Foundation) and `ConstraintManager`. Outer healing loop: if Stage 3 breaks code → re-run Stage 1 → Stage 2 → Stage 3 (up to 3 iterations).

---

## Stage 0: Foundation

**Directory:** `foundation/` — 12 files, 6,691 lines
**Status:** Production-ready

| Component | File | Lines | What It Does | Status |
|-----------|------|-------|-------------|--------|
| Orchestrator | `foundation_orchestrator.py` | 600 | Builds unified DB from RTL files | Working |
| Design Database | `design_database.py` | 1,200 | AST parsing, module/signal/port extraction | Working (2 bugs fixed this session) |
| Pyverilog Parser | (in design_database) | — | Full AST/dataflow/controlflow parsing | Working |
| Fallback Parser | (in design_database) | — | Regex-based parser when Pyverilog fails | Working (fixed `ContinuousAssign.rhs` and `ModuleInstance.module_name` bugs) |
| SDC Parser | `sdc_parser.py` | 300 | Timing constraint parsing | Working |
| VCD Parser | `vcd_parser.py` | 250 | Switching activity from waveforms | Working |
| Design Enricher | `design_enricher.py` | 500 | Multi-modal data fusion (signals, clocks, FSMs) | Working |
| Unified Query | `unified_query.py` | 400 | Single query interface for all downstream stages | Working |

**Benchmark result (picorv32):** Correctly parsed 3,049-line RISC-V CPU → 259 signals, 8 modules, 2 clock domains, 2 FSMs detected in 2.1s.

---

## Stage 1: RTL Healing

**Directory:** `agents/stage1_healing/` — 10 files, 6,666 lines
**Status:** Production-ready (with API), rule-based fallback without API

| Component | File | Lines | What It Does | Status |
|-----------|------|-------|-------------|--------|
| Orchestrator | `stage1_orchestrator.py` | 950 | Multi-iteration healing loop | Working |
| Designer Agent | `ultimate_designer_agent.py` | 600 | Understands design intent | Working |
| Verifier Agent | `ultimate_verifier_agent.py` | 500 | Runs iverilog/Verilator/Yosys | Working |
| Reasoner Agent | `ultimate_reasoner_agent.py` | 500 | Root-cause analysis | Working |
| Healer Agent | `ultimate_healer_agent.py` | 700 | 5-strategy fix generation | Working |
| Rule-Based Fixer | `rule_based_fixer.py` | 400 | Deterministic fixes (no API needed) | Working |

**Healing strategies (adaptive):**
1. DIRECT — Apply reasoner's precise fix steps
2. KG_PATTERN — Use proven patterns from knowledge graph
3. TARGETED — Focus on specific error line/signal
4. REWRITE — Refactor affected block
5. LAST_RESORT — Full module rewrite preserving interfaces

**Integration:** KG auto-updater writes every successful fix back to Neo4j (`kg/auto_updater.py` integrated at `ultimate_healer_agent.py:271`).

**Golden test results:** 6/9 tests pass (66.7%). Failures are on complex multi-error test cases.

---

## Stage 2: Verification

**Directory:** `agents/stage2_verification/` — 8 files, 2,197 lines
**Status:** Production-ready

| Component | File | Lines | What It Does | Status |
|-----------|------|-------|-------------|--------|
| Orchestrator | `stage2_orchestrator.py` | 400 | CDC → testbench → sim → coverage | Working |
| CDC Agent | `cdc_agent.py` | 350 | Clock domain crossing detection + auto-sync | Working |
| Testbench Agent | `testbench_agent.py` | 400 | AI-generated test scenarios | Working |
| Simulation Agent | `simulation_agent.py` | 300 | iverilog simulation runner | Working |
| Coverage Agent | `coverage_agent.py` | 350 | Verilator coverage + gap targeting | Working |

**Coverage target:** 85% statement coverage (default), up to 3 iterations of gap-targeted test generation.

---

## Stage 3: Optimization

**Directory:** `agents/stage3_optimization/` — 7 files, 2,266 lines
**Status:** Working, per-module optimization implemented (splice bug in progress)

| Component | File | Lines | What It Does | Status |
|-----------|------|-------|-------------|--------|
| Orchestrator | `stage3_orchestrator.py` | 358 | Power → area → FEC gate → final validation | Working |
| Power Optimizer | `power_optimizer.py` | 420 | 5 techniques + targeted AI transforms | Working (per-module) |
| Area Optimizer | `area_optimizer.py` | 430 | 6 techniques + targeted AI transforms | Working (per-module) |
| Tech Library | `tech_library.py` | 400 | 45nm cell library (FreePDK45-based) | Working |
| Synthesis | `synthesis.py` | 250 | Yosys synthesis wrapper | Working |
| AST Analyzer | `ast_analyzer.py` | 300 | CSE candidates, shareable resources | Working |

**Power optimization techniques:**
1. Clock gating (20-40% sequential savings)
2. Operand isolation (10-20% combinational savings)
3. FSM re-encoding (5-15% FSM savings)
4. Glitch reduction (5-10% dynamic savings)
5. Multi-Vt assignment (20-30% leakage reduction)

**Key improvements this session:**
- Replaced monolithic "rewrite entire file" AI call with per-module targeted transforms
- Removed fabricated power/area numbers — all metrics now from real Yosys synthesis
- FEC is a hard gate — rejects optimization if Yosys unavailable (was silently accepting)
- Area optimizer `_validate_equivalence()` renamed to `_validate_structural_sanity()` — FEC is the real gate
- KG RAG integrated into power optimizer prompts (`_get_kg_context()`)

**Known issue:** Module splice has off-by-one bug causing duplicate module definitions in multi-module files. FEC correctly catches and reverts this. Fix is identified (in `_split_modules()` end index calculation).

**Benchmark result (picorv32):**
- Synthesis: 29,235 cells (4,884 DFF, 24,351 combinational)
- Power: 25.34 mW (45nm model, real measurement)
- Area: 92,592 um² (real Yosys measurement)
- AI optimization: Claude generates valid per-module code, compiles, but splice bug prevents acceptance

---

## Formal Equivalence Checker (FEC)

**File:** `shared/formal_equivalence.py` — part of 2,856 lines in `shared/`
**Status:** Production-ready, 84/84 tests passing

| Method | What It Does |
|--------|-------------|
| **Equiv Flow** | Yosys equiv_make → equiv_struct → equiv_simple → equiv_induct |
| **Miter + SAT** | Builds miter circuit → SAT solver proves output difference = 0 |
| **Combined** | Runs both methods; both must agree for EQUIVALENT |

**Integration points:**
- Stage 3: Hard gate after power optimization, after area optimization, and final validation
- Stage 1: Available for post-healing verification

**Test coverage:** 84 tests covering identical designs, logically equivalent but structurally different designs, functionally different designs, optimization transforms, port mismatches, sequential designs (counters, DFFs, FSMs), counterexample generation.

---

## Timing Analysis

**Status:** Production-ready (requires Docker)

Runs Yosys synthesis + OpenSTA inside Docker container. Reports WNS, TNS, critical paths, achieved frequency vs target. Results passed to Stage 4 for P&R decisions.

---

## Stage 4: Physical Design

**Directory:** `agents/stage4_physical/` — 12 files, 8,125 lines
**Status:** Beta (Docker-dependent)

| Component | File | Lines | What It Does | Status |
|-----------|------|-------|-------------|--------|
| OpenROAD Client | `openroad_client.py` | 1,250 | Docker wrapper for synthesis/STA/P&R/GDSII | Working (rewired to PDK config) |
| DRC Agent | `drc_agent.py` | 400 | Design rule checking (Magic) | Working |
| LVS Agent | `lvs_agent.py` | 350 | Layout vs schematic (netgen) | Working |
| Physical Reasoner | `physical_reasoner_agent.py` | 500 | Failure root-cause analysis | Working |
| Physical Healer | `physical_healer_agent.py` | 500 | Auto-fix timing/DRC/routing | Working |
| Stage 4 Orchestrator | `stage4_orchestrator.py` | 800 | Full P&R flow with healing loop | Working |
| PD Knowledge Graph | `pd_knowledge_graph/` | 600 | Neo4j patterns from OpenROAD logs | Working |

**Key improvement this session:** Replaced all hardcoded Sky130 paths with PDK config system (`core/pdk_config.py`). Flow scripts, synthesis commands, GDSII generation all driven by PDK config.

---

## PDK Configuration

**File:** `core/pdk_config.py` — 550 lines
**Status:** Production-ready, 5 PDKs configured

| PDK | Node | Installed | Flow Script | Synthesis | GDSII |
|-----|------|-----------|-------------|-----------|-------|
| **sky130hd** | 130nm | Yes | From config | From config | Magic |
| **gf180mcu** | 180nm | No | From config | From config | Magic |
| **asap7** | 7nm | No | From config | From config | N/A |
| **ihp_sg13g2** | 130nm | No | From config | From config | Magic |
| **freepdk45** | 45nm | No | From config | From config | N/A |

Each PDK config contains: liberty/LEF/tech LEF paths, metal track definitions, standard cell names (tie, tap, fill, buffer), VDD/VSS nets and voltage, routing layers, flow parameters, Yosys synthesis commands, Docker image.

**Usage:** `OpenROADClient(pdk_name="asap7")` — one parameter changes everything.

---

## Knowledge Graph

**Directory:** `kg/` — 6 files, 6,675 lines
**Status:** Production-ready, 7,309 nodes

### Current State

| Node Type | Count |
|-----------|-------|
| ErrorPattern | 3,965 |
| GitHubFix | 2,163 |
| StackOverflowQA | 987 |
| Tag | 80 |
| Source | 78 |
| ErrorType | 17 |
| DesignPattern | 10 |
| Tool | 8 |
| PipelineFix | 1 |
| **Total Nodes** | **7,309** |
| **Total Relationships** | **33,712** |

### Three Population Methods (all zero API calls)

| Method | File | What It Does | Patterns Added |
|--------|------|-------------|---------------|
| **Deterministic Seeder** | `kg/deterministic_seeder.py` | 40 gold-standard before/after Verilog patterns, hardcoded from IEEE standards | 40 |
| **Open-Source Miner** | `kg/opensource_miner.py` | Mines 19 repos' git history, classifies with iverilog/verilator | 1,816 ErrorPatterns from 1,898 fixes |
| **Auto-Updater** | `kg/auto_updater.py` | Writes every successful pipeline fix back to KG | Growing (1 so far) |

### Mining Results (19 repos, 1,419 commits scanned)

| Classification Method | Fixes Found |
|-----------------------|------------|
| iverilog | 1,352 |
| verilator | 269 |
| diff analysis | 195 |
| commit message | 82 |
| **Total** | **1,898** |

### ErrorPatterns with Full Before/After Code: 3,800 / 3,965 (96%)

### KG Client
**File:** `utils/neo4j_client.py` — 163 lines. Provides `find_similar_errors()`, `get_manual_gold_standard()`, `get_tool_specific_fixes()`, `get_high_quality_similar()`, `get_comprehensive_fix_context()`. Used by healer agent before every Claude API call.

---

## Shared Utilities

**Directory:** `shared/` — 7 files, 2,856 lines

| File | Lines | What It Does | Status |
|------|-------|-------------|--------|
| `config.py` | 200 | AI client singleton, model config, response parsing | Working (fixed dotenv loading) |
| `validation.py` | 543 | Structural validation, compile check, SV detection/sanitization | Working |
| `formal_equivalence.py` | 600+ | FEC with Yosys (equiv flow + miter+SAT) | Working, 84/84 tests |

---

## Pipeline Orchestrator

**File:** `orchestrator/pipeline_orchestrator.py` — 1,200 lines
**Status:** Production-ready

Chains all stages: Foundation → S1 → S2 → S3 → Timing → S4. Includes outer healing loop (if optimization breaks code, re-heal up to 3 times). Constraint manager passes user context to each stage. Decision gates at stage boundaries. KG auto-updater shutdown on pipeline exit.

---

## Dashboard & CLI

| File | Lines | Status |
|------|-------|--------|
| `dashboard.py` | 300 | Working (fixed `cgi` module removal for Python 3.13+) |
| `dashboard_preview.html` | 2,000+ | Full web UI with file upload, live progress, decision gates |
| `cli.py` | 150 | Command-line interface | Working |

---

## Tests

| Test File | Tests | Status |
|-----------|-------|--------|
| `tests/unit/test_formal_equivalence.py` | 84 | All passing |
| `tests/unit/test_validation.py` | ~20 | Passing |
| `tests/unit/test_simulation.py` | ~15 | Passing |
| `tests/unit/test_cdc.py` | ~10 | Passing |
| `golden_tests/` | 18 test cases | 6/9 Stage 1 tests pass (66.7%) |

**FEC test categories:** Identical designs, logically equivalent designs, functionally different designs, optimization transforms, port mismatches, sequential designs, both verification methods.

---

## Benchmarks

**Directory:** `benchmarks/` — runner + designs

| Design | Lines | Modules | Language | Status |
|--------|-------|---------|----------|--------|
| **picorv32** | 3,049 | 8 | Verilog | Foundation: PASS, Synthesis: 29,235 cells, Optimization: splice bug |
| **ibex** | 19,775 | 30 | SystemVerilog | Downloaded, not yet tested (needs SV support) |

**Benchmark runner:** `benchmarks/run_benchmark.py` — runs designs through any combination of stages, collects QoR metrics, saves JSON results.

---

## Uncommitted Changes

| Category | Files |
|----------|-------|
| **New files** | `shared/formal_equivalence.py`, `tests/unit/test_formal_equivalence.py`, `kg/deterministic_seeder.py`, `kg/opensource_miner.py`, `kg/auto_updater.py`, `core/pdk_config.py`, `benchmarks/run_benchmark.py`, `docs/` |
| **Modified files** | `agents/stage1_healing/ultimate_healer_agent.py` (auto-updater integration), `agents/stage3_optimization/stage3_orchestrator.py` (FEC hard gate), `agents/stage3_optimization/power_optimizer.py` (per-module + real metrics), `agents/stage3_optimization/area_optimizer.py` (per-module + real metrics), `orchestrator/pipeline_orchestrator.py` (auto-updater shutdown), `shared/validation.py`, `shared/config.py` (dotenv), `foundation/design_database.py` (bug fixes), `dashboard.py` (Python 3.13 fix), `core/project_context.py` (new PDKs) |

---

## Known Issues & Next Steps

| Priority | Issue | Impact |
|----------|-------|--------|
| **P0** | Module splice off-by-one in `_split_modules()` | Blocks per-module optimization on multi-module files |
| **P1** | ibex is SystemVerilog — pipeline only handles Verilog-2001 | Can't benchmark ibex until SV→V conversion or SV support added |
| **P1** | Stage 1 counts verilator lint warnings as "errors remaining" | Clean code like picorv32 reports 115 "remaining errors" |
| **P2** | ASAP7/GF180/IHP PDKs configured but not installed | Need to install PDKs to actually run P&R on them |
| **P2** | No baseline comparison (our QoR vs vanilla OpenROAD) | Need this for researcher credibility |
| **P3** | KG has 7,309 nodes — target is 500K+ | Synthetic mutation testing + more repo mining needed |
