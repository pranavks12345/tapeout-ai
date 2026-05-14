# TapeOut AI — Strategic Audit

A brutally honest, repo-grounded, file-cited audit of where TapeOut AI is
actually positioned versus the original full-stack RTL-to-GDSII pitch.

Author: Claude Opus 4.7 (1 M context), via Claude Code
Date: 2026-05-11
Scope: every directory and file in this repository, plus benchmark output
in `benchmarks/results/`.

---

## Section 1 — Reality Audit: What This Repo Actually Does

### 1A. Real working functionality

- **Formal Equivalence Checker (FEC).** `shared/formal_equivalence.py`
  (978 LOC) implements two independent Yosys-based provers:
  `equiv_make / equiv_struct / equiv_simple / equiv_induct` plus a
  miter+SAT path with `clk2fflogic` and `-show-inputs -show-outputs`.
  `tests/unit/test_formal_equivalence.py` has 84 `def test_*` functions
  covering identical designs, optimization transforms, sequential
  designs, port mismatches, counterexample generation. **This is the
  single most credible asset in the repo.**
- **Design database + AST parsing.** `foundation/design_database.py`
  (1,197 LOC) wraps Pyverilog with a regex fallback parser, FSM
  extraction (`foundation/fsm_extractor.py`, 418 LOC), SDC parsing
  (`foundation/sdc_parser.py`, 32 KB), VCD parsing
  (`foundation/vcd_parser.py`, 15 KB).
  `foundation/foundation_orchestrator.py:32-460` actually runs and
  parses picorv32 (3,049 lines, 8 modules, 259 signals — confirmed in
  `benchmarks/results/picorv32_20260416_012534.json`).
- **OpenROAD Docker integration.**
  `agents/stage4_physical/openroad_client.py` (1,332 LOC) really does
  shell out to `docker run ... yosys -s synth.ys` and
  `openroad -exit flow.tcl` (lines 444, 911-912, 1058-1059). For
  2–44-gate FSMs it produces real `.gds` files
  (`benchmarks/results/fsm_full_pipeline/FSM4/`, FSM29, FSM83, FSM88).
- **PDK abstraction.** `core/pdk_config.py` (689 LOC) parameterizes 5
  PDKs (`sky130hd`, `gf180mcu`, `asap7`, `ihp_sg13g2`, `freepdk45`) —
  but only sky130 has been exercised end-to-end on tiny FSMs.
- **Rule-based fixer + golden tests.**
  `agents/stage1_healing/stage1_orchestrator.py:99-130`
  (`RuleBasedFixer`) is real, deterministic, and tested by 18
  `golden_tests/` cases.
- **Cost tracker.** `shared/cost_tracker.py` (282 LOC) tracks tokens /
  USD per stage; benchmark JSONs confirm it works (FSM14 cost $0.40
  across 34 API calls).

### 1B. Partially working functionality

- **Stage 1 multi-agent healing.**
  `agents/stage1_healing/ultimate_healer_agent.py:96-609` and
  `stage1_orchestrator.py:188+` exist and work on small inputs, but in
  the 8-FSM full-pipeline run, Stage 1 failed on FSM14, FSM15, etc. (8
  errors remaining, 5 errors remaining —
  `benchmarks/results/fsm_full_pipeline/summary_1778545889.json`). It
  also reports 19 errors "fixed" on `demo_motor_ctrl`
  (`test_output/report.json`), but that's a contrived demo.
- **Stage 2 verification.**
  `agents/stage2_verification/stage2_orchestrator.py` chains CDC →
  testbench gen → simulation → coverage. In every full-pipeline FSM,
  `coverage` reported as `0.0` and Stage 2 was passed-by-default or
  failed silently. There is no real coverage data to back the
  "85 % iterative coverage" claim.
- **Stage 3 optimization.**
  `agents/stage3_optimization/stage3_orchestrator.py`,
  `power_optimizer.py:262-481`, `area_optimizer.py`. The Yosys
  synthesis and FEC gate are real, but the AI optimizer produced
  **essentially zero gain on picorv32**: `power_reduction_pct:
  -2.9e-06`, `area_reduction_pct: 0`, `fec_passed: false` — reproduced
  across 8 separate runs in `benchmarks/results/picorv32_*.json`. FEC
  catches its own duplicate-module bug (`Re-definition of module
  \picorv32_regs`). This is the most damaging finding for the marketing
  claim of "20–40 % savings".
- **Timing analysis.** `agents/timing/timing_agent.py` (639 LOC) works
  inside Docker. On the few FSMs that completed, timing reported, but
  FSM32 shows `timing_passed: false` while `s4_timing_passed: true`
  simultaneously — internal inconsistency.
- **Stage 4 P&R.** Works for 2–292-cell designs. Magic DRC / LVS are
  intentionally skipped on mac due to Docker timeouts
  (`stage4_orchestrator.py:301-326`) — `drc_clean = True` is
  **inferred**, not verified.

### 1C. Demo / scaffold functionality

- **Web dashboard.** `dashboard.py` (468 LOC) is a single-threaded
  `http.server` with global mutable `state` dict (line 25).
  `dashboard_preview.html` is a 38 KB single HTML blob. Functional for
  a screen recording, not a product.
- **Interactive controller / user gates.**
  `orchestrator/interactive_controller.py` (559 LOC) defines checkpoint
  UX but is wired to the dashboard's HTTP event loop, not to a real
  reviewer flow.
- **Mutation seeder.** `benchmarks/fsm_mutation_seeder.py` (22,994 LOC)
  runs, but **0 / 27 mutations produced a verified fix** in
  `benchmarks/results/fsm_mutation/mutation_run_1777181031.json` —
  every result is `mutation_not_applicable` or `other`. The "feeds KG
  with training pairs" claim is not supported by output.
- **PD knowledge graph.** `agents/stage4_physical/pd_knowledge_graph/`
  + `pd_kg_data.py` (43 KB) + `load_pd_knowledge_graph.py` — orphan
  scripts at repo root, not wired into the pipeline.

### 1D. Dead / duplicate code

- **Two parallel agent stacks in Stage 1**:
  `agents/stage1_healing/designer_agent.py` (40 KB) vs
  `ultimate_designer_agent.py` (22 KB); `healer_agent.py` (30 KB) vs
  `ultimate_healer_agent.py` (28 KB); same for reasoner and verifier.
  Only the `ultimate_*` ones are imported by the orchestrator
  (`stage1_orchestrator.py`).
- **`agents/support/`** is an empty directory.
- **`tests/fixtures 2/`** — macOS Finder duplicate.
- **`_762_:`, `_771_:`, `_812_:`, `_816_:`** zero-byte files in repo
  root — uncommitted dirt.
- **`parser.out` (2.2 MB) and `parsetab.py` (217 KB)** at repo root —
  Pyverilog / PLY artifacts committed by accident.
- **`temp.vvp`** (2.7 KB) — leftover iverilog binary in repo root.
- **`src/`** (`error_parser.py`, `lint_parser.py`, `verilog_parser.py`,
  `yosys_parser.py`) — 66 KB of parsers from an earlier architecture;
  only `yosys_parser.py` is imported (via `openroad_client.py`).
- **`tools/`** directory contains only `__init__.py`.
- **`output/`, `outputs/`, `test_output/`, `Extra/`, `backups/`** — five
  different "output" locations, several from old runs.

### 1E. Overbuilt architecture

- **`shared/constraints.py` (798 LOC)** for a "ConstraintManager" —
  vastly over-spec'd for the actual constraint surface (one frequency,
  one coverage target).
- **`shared/temp_manager.py` (200 LOC)** wraps `tempfile`. Not needed.
- **`core/project_manager.py`, `project_context.py`,
  `design_state.py`, `metrics.py`** — overlapping state objects.
- **`kg/deterministic_seeder.py` (2,789 LOC)** is 19 hand-rolled
  `_*_patterns()` functions returning before/after Verilog string
  literals. Gold-plated, but it's a static dictionary, not "learning".

### 1F. Reusable infrastructure (the parts worth keeping)

- `shared/formal_equivalence.py` — keep, productize.
- `foundation/design_database.py` + `foundation/fsm_extractor.py` +
  `foundation/dialect_detector.py` + `foundation/sv_converter.py` —
  useful general-purpose parsing.
- `core/pdk_config.py` — clean PDK abstraction (rare in OSS-EDA).
- `agents/stage4_physical/openroad_client.py` — usable as a generic
  OpenROAD-in-Docker wrapper.
- `shared/cost_tracker.py` — usable in any LLM product.
- `benchmarks/designs/fsms/` (100 FSMs from NYU GUIDE / Karri–Bhandari)
  — usable corpus.
- `shared/validation.py` (571 LOC) — bundles compile-check + SV
  detection + sanitization.

### 1G. Differentiated technical assets

Only two pass the bar of "hard to copy, real implementation,
defensible":

1. The FEC implementation + 84 tests + integration as a hard gate in
   Stage 3.
2. The PDK-agnostic OpenROAD Docker wrapper with 5 PDKs. (Not unique
   on its own — OpenLane and OpenROAD-flow-scripts exist — but the
   abstraction is clean.)

Everything else is either: (a) commodity LLM glue, (b) scraped data
with low information value, or (c) overbuilt orchestration.

### 1H. Risky / misleading claims

- **"99 % pass rate on 100-FSM benchmark."** This is foundation parse
  rate. 56 / 99 of those "passes" detect zero FSMs
  (`benchmarks/results/fsm_baseline/`, `"fsms": 0`). The benchmark
  proves Pyverilog runs without crashing, not that anything
  design-related works.
- **"Stage 3 power reduction 20–40 %."** Picorv32 (the only real
  design) shows `-2.9e-06 %` with `fec_passed: false`. Reproduced in
  8 separate JSON dumps.
- **"FEC failures stored as negative training signal."** No
  counterexample is currently linked to a re-attempt loop that
  succeeds. The KG `FECFailure` count is 3.
- **"KG auto-population, system gets smarter."** `auto_updater.py` is
  integrated, but `docs/SYSTEM_STATE.md` self-reports "Growing (1 so
  far)". There is no measurable closed loop.
- **"PDK-agnostic — 5 PDKs configured."** `docs/SYSTEM_STATE.md:185`
  admits only sky130 is installed; ASAP7 / GF180 / IHP / FreePDK45 are
  config stubs.
- **"Mutation-based KG seeding produces verified training pairs."**
  `mutation_run_1777181031.json` shows 0 / 27 verified.
- **GDSII paths in benchmark JSONs reference
  `/Users/sriyajammula/...`** — these results were generated on a
  different machine, raising reproducibility concerns on your side.
- **"Production-ready" labels in `SYSTEM_STATE.md`** for Stages 1–3 are
  not supported by the benchmark data.
- **Security: Neo4j credentials hardcoded in
  `utils/neo4j_client.py:21-23`.** A real password committed to the
  repo. Rotate immediately.

---

## Section 2 — Technical Asset Inventory

Scored 1–10 across maturity, reliability, uniqueness, strategic value,
hard-to-copy, productization effort (lower is better), pain fit, and
platform potential. Commodity glue dropped.

| # | Asset | Mat | Rel | Uniq | Strat | Hard-copy | Prod-effort | Pain-fit | Platform |
|---|-------|----:|----:|-----:|------:|----------:|------------:|---------:|---------:|
| 1 | FEC (`shared/formal_equivalence.py`) | 8 | 8 | 7 | 9 | 6 | 5 | 8 | 9 |
| 2 | Design DB + FSM extractor (`foundation/`) | 7 | 6 | 4 | 6 | 3 | 4 | 6 | 7 |
| 3 | OpenROAD Docker client | 6 | 5 | 4 | 6 | 4 | 6 | 5 | 7 |
| 4 | PDK abstraction (`core/pdk_config.py`) | 7 | 6 | 5 | 5 | 4 | 3 | 5 | 6 |
| 5 | Stage 1 multi-strategy healer | 5 | 4 | 4 | 4 | 3 | 7 | 6 | 5 |
| 6 | Stage 3 power/area opt (Yosys-driven, FEC-gated) | 4 | 3 | 5 | 6 | 5 | 8 | 6 | 7 |
| 7 | Cost tracker | 7 | 7 | 2 | 4 | 1 | 1 | 5 | 4 |
| 8 | KG (7,330 nodes, 96 % w/ before/after) | 5 | 5 | 3 | 4 | 4 | 5 | 4 | 5 |
| 9 | 100-FSM benchmark dataset | 6 | 7 | 3 | 5 | 1 | 2 | 5 | 5 |
| 10 | Golden tests (18) + FEC tests (84) | 7 | 7 | 4 | 6 | 3 | 2 | 6 | 6 |
| 11 | Dashboard | 3 | 3 | 1 | 2 | 1 | 8 | 3 | 2 |
| 12 | Mutation seeder | 2 | 2 | 4 | 3 | 4 | 7 | 4 | 4 |
| 13 | Verification stack (CDC / coverage / testbench) | 4 | 3 | 3 | 4 | 3 | 7 | 6 | 5 |
| 14 | Pipeline orchestrator | 5 | 4 | 3 | 4 | 2 | 5 | 4 | 5 |
| 15 | Physical healer agents | 4 | 3 | 5 | 5 | 5 | 7 | 5 | 5 |

### Top 10 strongest real assets

1. FEC — the only top-quartile asset on every axis.
2. The 84 FEC tests as evidence of correctness.
3. Design database + FSM extractor + dialect detector + sv2v bridge.
4. OpenROAD Docker client (boring but useful infra).
5. PDK abstraction.
6. 100-FSM benchmark dataset (corpus, even if many have no FSM).
7. Cost tracker (LLM eng infra).
8. Rule-based fixer + 18 golden tests (real determinism).
9. Stage 1 multi-strategy healer (works on toy cases).
10. The pattern of "FEC as a hard gate after every AI edit." This
    *pattern itself*, not the optimizer it gates, is the strategic
    asset.

---

## Section 3 — Original Vision Audit

Re-reading the original "AI-native chip design automation from RTL
through PD" against the repo.

1. **Is the full Stage 1–4 pipeline strategically meaningful?** No. It
   runs end-to-end on 2–292-cell FSMs and fails on the only chip-scale
   design (picorv32 Stage 3 fails FEC; Stage 4 was never demonstrated
   on picorv32 in the JSON results).
2. **Is it mostly a demo?** The full pipeline as a chained whole is
   currently a demo. Individual stages have real subcomponents.
3. **Which stages are genuinely useful?** Foundation (real), FEC
   (real), Stage 4 OpenROAD wrapper (real on small designs). Stage 3
   optimizer is real Yosys but produces no real gain.
4. **Which stages are unsafe / misleading?** Stage 3 ("optimized" but
   ~0 %). Stage 2 ("verified" but coverage = 0). Stage 4
   DRC/LVS-clean-by-inference on mac.
5. **Is full-stack integration itself a differentiator?** No.
   ChipAgents, Visibl, OpenLane all have orchestrators. Yours is
   bog-standard sequential glue (`pipeline_orchestrator.py`).
6. **Could this become a trust-bounded AI chip workflow engine?**
   Yes — *if* "trust-bounded" is collapsed onto the FEC. Everywhere AI
   edits Verilog, FEC must gate it. That's a real, narrow, defensible
   product.
7. **What would make the original idea credible?** End-to-end success
   on at least 3 real open-source CPUs (picorv32, ibex, darkriscv)
   with measurable QoR. You are not close.
8. **What is closest to productizable?** FEC-as-a-service /
   FEC-as-a-CI-gate. Period.
9. **What should remain long-term vision only?** Stage 4 P&R,
   multi-PDK, KG learning, autonomous timing closure.
10. **What should be removed from the pitch immediately?**
    "20–40 % power savings", "system gets smarter", "99 % pass rate on
    FSM benchmark", "5 PDKs supported", "production-ready" Stages 2
    and 3, the autonomous tapeout framing entirely.

**Honest reframe.** You have a working FEC and a toy demo of every
other stage. The defensible thing is FEC + AI editing — not the
pipeline.

---

## Section 4 — Strategic Direction Mapping

For each candidate direction, scored on market pain / WTP /
differentiation / defensibility / founder-market fit / repo reuse /
speed-to-MVP / customer access / YC fundability / platform potential /
commodity risk / too-small risk. (1–10, higher = better for that
dimension; commodity-risk and too-small-risk are reverse: lower is
worse.)

| Dir | Pain | WTP | Diff | Def | FMF | Reuse | Speed | Access | YC | Platf | Commod | Too-small |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| A. Verification / debug copilot | 8 | 8 | 4 | 4 | 6 | 5 | 6 | 4 | 6 | 7 | 3 | 7 |
| B. Persistent RTL reasoning layer | 6 | 5 | 4 | 4 | 6 | 6 | 5 | 4 | 5 | 8 | 3 | 6 |
| C. Physical design AI assistant | 8 | 9 | 4 | 5 | 4 | 5 | 3 | 3 | 6 | 8 | 5 | 8 |
| D. Cross-stage RTL ↔ PD reasoning | 7 | 7 | 5 | 5 | 4 | 6 | 3 | 3 | 6 | 8 | 4 | 7 |
| E. OSS EDA workflow intel | 6 | 4 | 5 | 5 | 7 | 7 | 6 | 6 | 4 | 6 | 4 | 4 |
| F. MCP/tooling infra for EDA | 5 | 4 | 4 | 3 | 5 | 4 | 7 | 5 | 5 | 6 | 2 | 5 |
| G. Autonomous Tiny Tapeout / education | 5 | 3 | 5 | 6 | 7 | 8 | 7 | 7 | 4 | 4 | 6 | 3 |
| H. AI timing-closure / congestion copilot | 9 | 9 | 5 | 6 | 4 | 4 | 3 | 3 | 7 | 8 | 5 | 8 |
| I. AI CI/regression intel for chips | 7 | 7 | 5 | 6 | 7 | 6 | 6 | 6 | 7 | 7 | 5 | 6 |
| **J. Trust-bounded full-stack AI workflow engine** | 8 | 8 | 6 | 7 | 6 | 7 | 4 | 4 | 8 | 9 | 6 | 7 |
| **K. FEC-gated AI RTL-change assistant ("equivalence-as-a-PR-gate")** | 8 | 7 | **8** | **8** | 8 | 8 | **8** | 7 | 7 | 7 | 6 | 5 |

### Per-direction commentary

- **A. Verification / debug copilot.** Repo supports: Stage 2
  testbench/CDC agents, golden tests, KG. Missing: waveform-grounded
  reasoning, real coverage closure, formal property generation. MVP
  gap ≈ 3–4 months. Competitors (ChipAgents, SiLogy, Cadence
  Verisium, Visibl) are funded and shipping. *Pursue: no.*
- **B. Persistent RTL reasoning layer.** Repo supports: design DB.
  Missing: vector index, multi-design memory, IDE/VSCode plug-in.
  Customer pain isn't sharp. *Pursue: as internal infra only.*
- **C. Physical design AI assistant.** Repo supports: OpenROAD client
  + a 49-cell GDS run. Missing: anything that runs on a real CPU.
  Cadence Cerebrus, Synopsys DSO.ai, Synopsys.ai are funded
  multi-billion. *Pursue: no.*
- **D. Cross-stage RTL ↔ PD reasoning.** Aspirational. Visibl pitches
  this already. Repo has no cross-stage feedback loop that
  demonstrably works. *Pursue: no.*
- **E. OSS EDA workflow intelligence.** Repo supports: orchestrator,
  FSM benchmarks. Niche, low WTP. OpenLane2 + LibreLane already
  orchestrate. *Pursue: no.*
- **F. MCP/tooling infra for EDA.** Repo has no MCP server. Commodity
  risk is high. *Pursue: no.*
- **G. Autonomous Tiny Tapeout / education.** Repo's closest fit. 8
  FSMs went all the way to GDS. But market is hobbyists + university
  — low WTP, slow growth. *Pursue: maybe a marketing surface, not a
  company.*
- **H. AI timing-closure / congestion debug.** Highest pain in
  industry. Repo has timing agent but never demonstrated closure on a
  non-trivial design. Big gap to MVP. *Pursue: defer 12 months.*
- **I. AI CI/regression intelligence.** Repo has Stage 1 golden
  tests, cost tracker, FEC. Plausible wedge as a "GitHub-Action-for-
  RTL". *Pursue: strong second.*
- **J. Trust-bounded full-stack AI workflow engine.** What you've
  been calling TapeOut AI. Repo supports the trust primitives (FEC,
  before/after, validation) but the full-stack claim is
  unsubstantiated. *Pursue: yes, but only after collapsing scope to a
  wedge.*
- **K. FEC-gated AI RTL-change assistant.** Repo's strongest narrow
  wedge. FEC is real, AI healing is real, golden tests exist. Wedge:
  "AI edits RTL; FEC proves it's equivalent (or shows you the
  counterexample). PR review + CI surface." Customer: open-source RTL
  maintainers, ASIC teams letting LLMs touch RTL. *Pursue: yes —
  primary.*

### Final ranked list

1. **K. FEC-gated AI RTL-change assistant.** (Primary wedge.)
2. **J. Trust-bounded full-stack** — but only after the wedge proves
   out.
3. I. AI CI / regression intelligence.
4. H. AI timing-closure (long-term).
5. A. Verification copilot.
6. G. Tiny Tapeout autonomy (marketing only).
7. D / B / C / E / F (deprioritize).

---

## Section 5 — Competitor-Resistance Audit

Capabilities that are genuinely hard to copy:

| Capability | Files | Why hard | Commercial? | Strategy |
|---|---|---|---|---|
| Dual-method FEC (equiv_flow + miter+SAT, both must agree, with counterexample capture) | `shared/formal_equivalence.py` (978 LOC); 84 tests | Yosys `equiv` and `clk2fflogic` semantics are not well documented; cascading both and parsing counterexamples is real engineering. | **Yes** — every AI RTL company needs this and most don't have it. | Direction K (primary). |
| FEC integrated as a *revert* gate after AI edits | `agents/stage3_optimization/stage3_orchestrator.py`, `shared/validation.py` | Trivial conceptually, hard to actually wire so every edit path goes through it. | Yes — this is the trust story. | K, J. |
| PDK-agnostic OpenROAD wrapper with config-driven flows | `core/pdk_config.py`, `agents/stage4_physical/openroad_client.py:444+` | OSS tools usually hard-code sky130. | Medium — OpenLane2 also abstracts this. | C / D (later). |
| Dialect-detection + sv2v bridge in foundation | `foundation/dialect_detector.py`, `foundation/sv_converter.py` | Most LLM-RTL pipelines die on SV. | Medium — `sv2v` is OSS but the plumbing is real. | K, A. |
| Counterexample-aware healing loop (FEC fails → store counterexample → re-prompt) | `kg/auto_updater.py`, `agents/stage3_optimization/stage3_orchestrator.py` | Architecture is unique-ish. Closed-loop data is currently empty (1 fix logged). | Big-if-it-works. | K (after data fills in). |

### Capabilities that look impressive but are easy to copy / commercially weak

- The 7,330-node KG. Scraping GitHub commits + StackOverflow is a
  weekend job; data is shallow because most "fixes" are mis-classified
  by `iverilog` / `verilator` lint heuristics. Not a moat.
- The web dashboard. A junior could rebuild it in a week.
- The multi-agent orchestration (Designer / Verifier / Reasoner /
  Healer). LangChain / Autogen-style; everyone has this.
- The 100-FSM "benchmark". Public NYU GUIDE dataset.
- The PD knowledge graph. Static seed file. No moat.
- The cost tracker. Off-the-shelf via `anthropic.usage`.

---

## Section 6 — Trust-Bounded Autonomy Assessment

| Question | Reality |
|---|---|
| Formal equivalence where needed? | Yes, in Stage 3 only (`stage3_orchestrator.py`). |
| Re-runs simulators after edits? | Stage 2 yes; Stage 3 yes (Yosys synth); Stage 1 only compile-check. |
| Before/after artifacts preserved? | Partial — `backups/stage1_originals/`, output-dir clutter. |
| Rollback? | Stage 3 yes (revert on FEC fail). Stage 1 no — overwrites within `_work_dir`. |
| Logs rationale/evidence? | Per-attempt logs exist but are not packaged as a reviewable diff. |
| Human checkpoints? | `orchestrator/interactive_controller.py` defines them, dashboard wires some. |
| Suggestion separated from execution? | No — Stage 1 directly mutates code. |
| Auditable outputs? | Partial — per-stage JSON in `benchmarks/results/`, but no unified ledger. |
| Reproducibility? | No — Docker-dependent + GDS paths show another machine's filesystem. |

**Verdict.** Can TapeOut AI credibly become "trust-bounded"? Only if
you collapse the system to: *every AI RTL edit goes through FEC before
it ever lands*. Today FEC gates one stage out of four. To be credible:

- Stage 1 healing must FEC-gate against the original RTL (currently
  doesn't).
- Stage 2 generated testbenches must be marked as "AI-suggested, not
  validated".
- Stage 3 must use FEC counterexamples to re-prompt (currently does
  not actually close the loop).
- Stage 4 RTL rewrites by `physical_healer_agent` must FEC-gate.
- Every accepted change must produce a signed audit record
  `{original, modified, FEC log, counterexample if any, prompt used,
  model, cost}`.

Achievable in 4–6 weeks. Would be a real, defensible product.

---

## Section 7 — Evals and Testing Audit

### What exists

1. **18 golden tests** (`golden_tests/`) — `buggy.v` / `fixed.v` /
   `metadata.json`. Real but tiny.
2. **84 FEC unit tests** (`tests/unit/test_formal_equivalence.py`).
   Strong.
3. **`tests/unit/test_cdc.py`** (584 LOC), **`test_simulation.py`**
   (454), **`test_testbench.py`** (455), **`test_healer_window.py`**
   (143). Unit-level only.
4. **100-FSM foundation baseline**
   (`benchmarks/results/fsm_baseline/`).
5. **8-FSM full-pipeline runs**
   (`benchmarks/results/fsm_full_pipeline/`).
6. **8 picorv32 runs** (`benchmarks/results/picorv32_*.json`).
7. **Mutation seeder** (27 trials, **0 verified**).

### What is measured

Parse pass/fail, error counts, gate counts, Yosys power-model numbers,
WNS, FEC pass/fail, cost.

### What is missing

- No eval of LLM reasoning quality. No metric for "did the model
  correctly diagnose the bug" vs. "did it produce code that happened
  to compile".
- No FEC-gated RTL-edit eval at scale. The mutation seeder was the
  candidate, but 0 / 27 verified means it's currently useless.
- No formal-equivalence eval against real open-source CPUs (no
  picorv32-pre-bug → picorv32-post-heal equivalence run).
- No physical-design QoR eval against vanilla OpenROAD baseline. You
  don't know if you make Stage 4 better or worse.
- No regression suite. Re-running won't tell you anything broke.
- No timing-closure eval. Timing agent never demonstrated closing a
  violation it was given.
- No coverage eval that produces a numeric improvement.
- No FSM-detect eval despite the FSM dataset.
- No evals that would impress YC. YC will ask "% of RTL bugs you fix
  end-to-end with formal proof, against [X] benchmark". You don't have
  that number for any benchmark.

### Proposed first eval harness (for Direction K)

**Dataset.** A 200-mutation-pair corpus built on top of
`benchmarks/designs/` (picorv32, ibex modules) and a curated subset of
30 FSMs that actually contain FSMs (43 of the 100 do — confirmed by
`grep "\"fsms\": [1-9]"` over `benchmarks/results/fsm_baseline/`).

- For each design, apply N deterministic mutations (the 9 mutators
  already in `benchmarks/fsm_mutation_seeder.py`) but **fix** the
  `mutation_not_applicable` bug.
- Ground truth = original RTL.

**Metrics.**

1. % of mutations the healer compiles back (compile-pass rate).
2. % of healed RTL that is FEC-equivalent to original (the actual
   product metric).
3. % of mutations where the *first* AI attempt was FEC-equivalent
   (zero-shot quality).
4. Median attempts to FEC-equivalence.
5. Cost per FEC-equivalent fix (USD).
6. Time per FEC-equivalent fix (s).
7. % of FEC-rejected attempts where the counterexample was used to
   re-prompt successfully (closed-loop metric).

**Thresholds / kill criteria.**

- If `% FEC-equivalent` < 30 % after 4 weeks → kill Direction K.
- If median attempts > 4 → kill (too expensive to ship).
- If cost > $2 per FEC-equivalent fix → unsellable at consumer scale.

**Files / modules to test.**
`agents/stage1_healing/ultimate_healer_agent.py`,
`shared/formal_equivalence.py`, `shared/validation.py`,
`foundation/foundation_orchestrator.py`.

**Run cadence.** GitHub Actions cron on a 30-mutation subset daily;
full 200 weekly.

**Claims the eval can support.** "On 200 mutation pairs across N
open-source RTL designs, TapeOut FEC-gates AI fixes with X %
formal-equivalence rate at $Y / fix and Z s / fix median."

---

## Section 8 — Productization Audit

| Component | Decision |
|---|---|
| FEC (`shared/formal_equivalence.py`) | **Customer-facing product** — wrap as CLI + GitHub Action + Python lib |
| Stage 1 Healer (`ultimate_*`) | **Customer-facing** — but only the FEC-gated path |
| Stage 1 Healer (non-`ultimate_*` duplicates) | **Delete** |
| Rule-based fixer | **Keep internal**, ship as fast path |
| Golden tests (18) | **Keep internal** as regression |
| Foundation / Design DB | **Internal infrastructure** |
| Dialect detector + sv2v bridge | **Internal infrastructure**, useful for product |
| Stage 2 verification | **Demo-only**; do not ship coverage / CDC claims |
| Stage 3 optimization | **Long-term research**, archive the public claim |
| Timing agent | **Archive** |
| Stage 4 OpenROAD client | **Archive for later** (post-wedge) |
| Physical reasoner / healer | **Archive** |
| PDK config | **Archive** (kept, but don't pitch) |
| KG (`kg/deterministic_seeder.py`) | **Internal**, treat as static prior |
| KG (`kg/opensource_miner.py`) | **Archive** — data quality not yet shown to help |
| KG (`kg/auto_updater.py`) | **Rewrite from scratch**, gate behind FEC-proven examples only |
| KG Neo4j credentials in repo | **Delete and rotate immediately** |
| Dashboard | **Demo-only**, do not pitch as product |
| Pipeline orchestrator | **Rewrite** to a single linear FEC-gated path; current 1,259 LOC is over-spec'd |
| Cost tracker | **Keep internal** |
| Mutation seeder | **Rewrite** — fix the "mutation_not_applicable" bug, become primary eval generator |
| `src/` directory | **Delete** (orphan parsers) |
| `tools/`, `agents/support/`, empty files in root | **Delete** |
| `parser.out`, `parsetab.py`, `temp.vvp`, `_762_:`, etc. | **Delete** |
| `Extra/`, `backups/`, `outputs/`, `output/`, `test_output/` | **Consolidate** to one `runs/` directory |
| `pd_kg_data.py`, `load_pd_knowledge_graph.py` at root | **Archive** |
| `README.md` (0 bytes) + `docs/TapeOutAI_ONE_PAGER.md` | **Rewrite** for new wedge |

### Smallest product surface for Direction K

Three artifacts, in priority order:

1. **CLI + Python library.** `tapeoutai check <before.v> <after.v>` →
   returns equivalence verdict + counterexample. This is what every
   customer touches first.
2. **GitHub Action.** Triggers on PRs that change `.v` / `.sv` files.
   Runs FEC against `HEAD~1` (or a manifest of "frozen" modules).
   Posts a status check and a comment with a Verilog-mod diff and FEC
   log. This is your wedge — meets engineers where they already are.
3. **Hosted "TapeOut Review" PR-comment bot.** Same as the action, but
   managed (no `docker`, no Yosys install). Paid tier.

**Justification.** Customers (RTL engineers) live in GitHub / GitLab.
They will not learn a dashboard. Today no one FEC-gates their
AI-generated RTL — you can be the default. CLI also doubles as your
own internal eval runner.

Defer: VSCode, MCP, on-prem package, full hosted dashboard.

---

## Section 9 — What Should We Actually Build First?

**Primary direction:** **K. FEC-gated AI RTL-change assistant.**

- **Company thesis.** Every AI-generated change to RTL must be formally
  proven equivalent (or explicitly flagged as a behavior change).
  TapeOut is the equivalence layer for AI-edited hardware.
- **Wedge.** A GitHub Action + CLI that takes any RTL diff (human or
  AI) and returns a formal equivalence verdict, a counterexample, and
  a one-line PR comment. Free for OSS, paid for ASIC teams.
- **First customer.** RTL engineers at ASIC startups (50–500 person
  teams) who already use Cursor / Copilot / Claude on Verilog and are
  nervous about silent functional changes. Secondary: OSS RTL
  maintainers (lowRISC, OpenHW, ZipCPU, BlackParrot) — for trust and
  distribution.
- **Painful workflow today.** "Cursor edited a Verilog block. I have
  no idea if it still passes regression. I run my testbench (4 hours),
  it's incomplete, and I never sleep well."
- **MVP.** `tapeoutai check before.v after.v` + GitHub Action wrapper.
  Returns one of `EQUIVALENT`, `NOT_EQUIVALENT (cycle N, input X=...,
  gold=Y vs. new=Z)`, `UNDETERMINED (timeout)`, with full Yosys log
  artifact.
- **Demo.** Live: take picorv32, ask Claude to "simplify the register
  file"; show the GitHub Action on the resulting PR catching it (or
  proving it).
- **Technical moat.** (1) The dual-method FEC tuned for sequential
  designs with `clk2fflogic`; (2) the counterexample-to-re-prompt
  feedback loop; (3) a growing corpus of FEC-verified AI edits as
  proprietary training / eval data.
- **Repo assets to reuse.** `shared/formal_equivalence.py`,
  `tests/unit/test_formal_equivalence.py`,
  `foundation/dialect_detector.py`, `foundation/sv_converter.py`,
  `foundation/design_database.py` (only for module / port extraction
  needed by FEC), `shared/validation.py`, `shared/cost_tracker.py`,
  `agents/stage1_healing/ultimate_healer_agent.py` (gated by FEC),
  the 18 golden tests, 30+ real-FSM subset from
  `benchmarks/designs/fsms/`, `benchmarks/fsm_mutation_seeder.py`
  (after bug fix).
- **Repo assets to archive.** Stage 2 verification, Stage 3 optimizer
  (keep only the FEC integration pattern), Stage 4 / physical healer,
  timing agent, dashboard, KG (everything except 40 deterministic
  patterns), `src/`, `tools/`, all empty / duplicate dirs and root
  junk.
- **Missing technical pieces.** GitHub Action wrapper; managed runner
  with Yosys baked in; cycle-bound auto-tuning for large designs;
  module-pair detection across renames; "intent change" tag (when user
  *wants* non-equivalent edits); evidence package for compliance /
  audit; pricing / auth.

### 30-day engineering plan

- **Week 1.** Ruthless repo cleanup. Carve out a new `tapeoutai/`
  package containing only FEC + dialect + sv2v + validation + cost.
  Delete root junk. Rotate Neo4j password. Set up CI.
- **Week 2.** Build CLI `tapeoutai check`, including module-pair
  auto-detect and SV → V on-the-fly. Add `--cycles N`, `--timeout S`,
  JSON output mode.
- **Week 3.** Fix mutation seeder so it actually mutates and re-heals;
  run on 200 pairs; publish QoR numbers per Section 7.
- **Week 4.** GitHub Action wrapper + first hosted runner image;
  PR-comment formatting; ship to one design partner.

### 90-day validation plan

- **Month 1.** As above; first design partner running it in CI.
- **Month 2.** 3 paid pilots (one ASIC team, one fabless startup, one
  OSS maintainer); measure % of AI-generated PRs caught / proved;
  collect testimonials.
- **Month 3.** Counterexample-driven re-prompt closed loop. Demo: AI
  edits picorv32 → FEC fails → counterexample fed back → second
  attempt passes FEC. Publish blog.

### YC narrative

"Cursor and Claude already write Verilog. No one formally verifies
what they write. We are the equivalence gate for AI-edited hardware —
like Sentry / Linter for chips. Today's regression-test approach takes
hours and misses subtle bugs; our two-method formal proof runs in
seconds. We've shipped [X] pilots, caught [Y] AI-introduced bugs, and
we sit between the AI and the chip."

### Biggest risk

FEC scaling. Yosys equiv / SAT will struggle on very large modules
(>50 k cells). Hierarchical FEC and partitioning are non-trivial.
Mitigation: per-module mode + abstraction; cycle bounds;
known-equivalence whitelisting.

### Kill criteria

- FEC-equivalence rate on mutation pairs < 30 % at 4 weeks.
- < 2 paying pilots by day 90.
- Big EDA (Cadence Verisium ECO, Synopsys Formality) ships a free
  "AI diff gate" — re-evaluate.
- You can't get FEC to handle picorv32-class modules in under 60 s —
  productization stalls.

If no direction were strong enough, the least-bad investigation would
be Direction I (CI / regression intelligence) — but K is strong enough.

---

## Section 10 — Kill List

| Status | Items |
|---|---|
| **1. Keep and productize now** | `shared/formal_equivalence.py`, `tests/unit/test_formal_equivalence.py`, `shared/validation.py`, `foundation/dialect_detector.py`, `foundation/sv_converter.py`, `shared/cost_tracker.py`, `cli.py` (rewrite). Reason: the wedge. Risk of keeping: must keep clean. Risk of deleting: catastrophic. Supports K: yes. |
| **2. Keep as internal infrastructure** | `foundation/design_database.py`, `foundation/fsm_extractor.py`, `shared/config.py`, `agents/stage1_healing/ultimate_healer_agent.py` (gated), `agents/stage1_healing/stage1_orchestrator.py` (slim), `golden_tests/`, `benchmarks/designs/fsms/` (curated subset of 43 real FSMs), `benchmarks/fsm_mutation_seeder.py` (after bug fix), `kg/deterministic_seeder.py` (40 hand-rolled patterns only — drop the 2,789 LOC bulk). Reason: useful, not customer-facing. Supports K: yes. |
| **3. Archive for later** | `agents/stage4_physical/`, `agents/timing/timing_agent.py`, `core/pdk_config.py`, `agents/stage3_optimization/`, `agents/stage4_physical/pd_knowledge_graph/`, `pd_kg_data.py`, `load_pd_knowledge_graph.py`, `orchestrator/pipeline_orchestrator.py` (later when J becomes the play). Reason: real work, wrong moment. Risk of deletion: rebuild later. |
| **4. Delete** | `parser.out` (2.2 MB), `parsetab.py` (217 KB), `temp.vvp`, `_762_:`, `_771_:`, `_812_:`, `_816_:`, `Extra/`, `backups/`, `tests/fixtures 2/`, `tools/` (empty), `agents/support/` (empty), `outputs/`, the older `output/` dir (consolidate to one), the non-`ultimate_*` Stage 1 agent files (after import check), `src/` (after import check), `dashboard_preview.html` (38 KB single-file blob), `verify_pipeline.py`, `report_generator.py`, `main.py`, `run_tests.py` (root-level), `test_neo4j.py` (root-level). Risk of deletion: none. Risk of keeping: noise, security (`parser.out` may include source paths), reviewer confusion. |
| **5. Rewrite from scratch** | `kg/auto_updater.py` (only store FEC-verified pairs), `dashboard.py` (replace with a small Flask / FastAPI service if and when needed), `orchestrator/pipeline_orchestrator.py` (much smaller), `README.md` + `docs/TapeOutAI_ONE_PAGER.md` (rewrite around K). |
| **6. Do not mention externally** | The "Stage 3 power 20–40 %" claim. The "99 % pass" framing of the FSM benchmark. The "5 PDKs supported" framing. The dashboard. The mutation seeder *until* it has nonzero verified rate. The PD knowledge graph. The full-stack autonomous RTL → GDSII pitch. The "system gets smarter" KG narrative — until it has measurable closed-loop wins. |
| **Security: act today** | Remove Neo4j credentials from `utils/neo4j_client.py:21-23`; rotate Neo4j password; rotate Anthropic and StackOverflow API keys in `.env`; add `.env` to `.gitignore`; audit git history for prior leaks. |

---

## Section 11 — Claude Code Operating System (going forward)

### A. Repo rules (always apply)

1. No code change to anything outside `tapeoutai/` (new wedge package)
   without an explicit user request. Legacy directories are frozen.
2. Every change to AI-edit logic must include a FEC test. A failing
   FEC test blocks merge.
3. No new dashboard work, no new dashboard files.
4. No new agents without (a) a measurable eval, (b) clear gating by
   FEC, (c) < 500 LOC budget.
5. No new KG nodes unless they originate from a FEC-verified fix pair.
6. Never re-introduce the duplicate `*_agent.py` files; delete on
   sight.
7. No claims in README / code comments not backed by
   `benchmarks/results/`. If a claim isn't reproducible by
   `make eval`, it doesn't ship.
8. Repo paths must be portable: no absolute `/Users/...` paths in
   tracked output. Fail CI if found.
9. No credentials in code or in a tracked `.env`. Pre-commit hook to
   detect.
10. Use the existing FEC; do not write a second equivalence checker.

### B. Architecture rules

1. Deterministic tools (Yosys, iverilog, Verilator) run **before** LLM
   reasoning — only call the model when the deterministic path can't
   fix it.
2. Validation before presentation — every AI-proposed edit returns
   `{proposed_code, FEC_result, counterexample, cost, latency}`, not
   just `proposed_code`.
3. No hallucinated claims — every QoR figure originates from a
   benchmark JSON, never from a comment.
4. Suggestion ≠ execution. AI proposes; FEC proves; user (or CI)
   accepts.
5. Evals before features. New features must include an eval case +
   threshold + kill criterion.
6. No dashboard work until the GitHub Action has 3 paid pilots.
7. One source of truth for state — kill the overlapping
   `core/project_*` files.
8. Bounded prompts. Keep the existing 3-attempt window pattern
   (`agents/stage1_healing/ultimate_healer_agent.py:53`).
9. Audit log — every accepted change writes
   `{ts, files, prompt, model, cost, FEC_status, counterexample}` to a
   single `runs/<id>.json`.
10. Reproducibility — every benchmark run must be runnable from a
    single command on a fresh machine; container-free Yosys path
    documented.

### C. First 10 implementation prompts

Each prompt is paste-ready; do not let the agent broaden scope.

**Prompt 1 — Repo cleanup & security**
- Goal: Delete dead code, rotate secrets, consolidate output dirs.
- Files to inspect: root listing, `utils/neo4j_client.py`, `.env`,
  `.gitignore`.
- Constraints: Do not touch `shared/formal_equivalence.py`,
  `foundation/`, `tests/`. Confirm with `grep -r` that any file slated
  for deletion is not imported.
- Expected output: PR removing `parser.out`, `parsetab.py`,
  `temp.vvp`, the zero-byte `_762_:` etc. files, `tests/fixtures 2/`,
  `tools/` (empty), `agents/support/` (empty), `Extra/`, `backups/`,
  the duplicate `outputs/` dir, the non-`ultimate_*` agent files
  (after import check), `src/` (after import check). Move Neo4j
  password to `.env`, rotate; add pre-commit hook for secrets.
- What not to do: Do not delete benchmark results; do not delete
  `foundation/`, `shared/`, `tests/unit/`.

**Prompt 2 — Eval harness for K (mutation pairs)**
- Goal: Make the mutation seeder actually produce verified pairs. Fix
  the `mutation_not_applicable` bug.
- Files to inspect: `benchmarks/fsm_mutation_seeder.py` (22,994 LOC),
  `shared/formal_equivalence.py`, the 43-FSM subset where
  `"fsms": > 0`.
- Constraints: Use the 43 FSMs that actually contain FSMs; don't try
  to mutate FSMs whose foundation extraction returned 0 — log why
  instead.
- Expected output: `make eval-mutation` produces a JSON with at least
  30 / 200 FEC-verified pairs; failures are categorized; cost tracked.
- What not to do: Do not add new mutators. Do not touch FEC. Do not
  enlarge the seeder beyond a bug fix.

**Prompt 3 — Wedge MVP CLI**
- Goal: `tapeoutai check before.v after.v` returns
  `EQUIVALENT | NOT_EQUIVALENT(cex) | UNDETERMINED`.
- Files to inspect: `shared/formal_equivalence.py`,
  `foundation/dialect_detector.py`, `foundation/sv_converter.py`,
  `cli.py`.
- Constraints: Reuse FEC API verbatim. Handle SV → V via
  `sv_converter`. Pretty-print counterexample. Max 300 LOC of new
  code.
- Expected output: `tapeoutai/cli.py`, `tapeoutai/__init__.py`,
  `pyproject.toml`, smoke tests against the 18 golden_tests
  `buggy.v` vs. `fixed.v` pairs.
- What not to do: Do not import any agent code. No LLM calls in the
  CLI.

**Prompt 4 — Evidence pipeline / retrieval (do NOT build until later)**
- Goal: Define the schema for an "audit record" emitted by every FEC
  run.
- Files to inspect: `shared/cost_tracker.py`, existing JSON in
  `benchmarks/results/`.
- Constraints: Define-only. Do not build a vector store. Do not
  introduce Neo4j.
- Expected output: A documented dataclass `AuditRecord` and a single
  `audit_log.append()` API plus per-run JSON writer.
- What not to do: Do not wire Neo4j / KG; do not add embeddings.

**Prompt 5 — Validation loop (close the AI → FEC → re-prompt loop)**
- Goal: When FEC returns a counterexample, automatically re-prompt the
  healer with the counterexample as additional context, capped at 3
  attempts.
- Files to inspect: `agents/stage1_healing/ultimate_healer_agent.py`,
  `shared/formal_equivalence.py`.
- Constraints: Existing `PREVIOUS_ATTEMPTS_WINDOW = 3` pattern. No new
  files outside healer.
- Expected output: An updated `heal()` path that, on FEC fail, formats
  the counterexample and calls back; the eval harness from Prompt 2
  reports a "% closed-loop pass" metric.
- What not to do: Do not change the FEC; do not redesign the healer
  architecture.

**Prompt 6 — Persistence / audit trail**
- Goal: Every `tapeoutai check` run writes `runs/<uuid>.json` with
  `{before_hash, after_hash, dialect, FEC_status, counterexample,
  yosys_log, runtime, model, cost}`.
- Files to inspect: `shared/formal_equivalence.py`,
  `shared/cost_tracker.py`.
- Constraints: No DB; local filesystem JSON only. Rotation: keep last
  1,000.
- Expected output: A small `tapeoutai/audit.py` (< 150 LOC), CLI flag
  `--audit-dir`.
- What not to do: Do not introduce Neo4j or SQLite.

**Prompt 7 — Product surface: GitHub Action**
- Goal: Action wraps `tapeoutai check` on PR-modified `.v` / `.sv`
  files vs. base.
- Files to inspect: the new CLI.
- Constraints: Single-container image; Yosys preinstalled; no
  Docker-in-Docker.
- Expected output: `actions/tapeoutai-check/action.yml`, `Dockerfile`,
  sample workflow in `.github/workflows/example.yml`.
- What not to do: Do not implement hosted runner billing yet.

**Prompt 8 — Demo flow on picorv32**
- Goal: Reproducible demo: take picorv32, mutate a register-file file,
  run `tapeoutai check`, get NOT_EQUIVALENT with cycle / counterexample.
- Files to inspect: `benchmarks/designs/picorv32/`.
- Constraints: Must run on a fresh laptop with `docker run yosys`
  available; no Anthropic API needed for the FEC step.
- Expected output: `demos/picorv32_mutation.sh`, README section with
  screenshot.
- What not to do: Do not introduce flaky timeouts; if Yosys can't
  finish a module in 60 s, document the limitation rather than work
  around it silently.

**Prompt 9 — Regression / testing**
- Goal: A daily CI job runs the 84 FEC tests + the 18 golden test
  pairs + the mutation-pair eval subset; fails the build if pass rate
  drops by > 2 pp.
- Files to inspect: `tests/unit/`, `golden_tests/`, eval harness from
  Prompt 2.
- Constraints: Single GitHub Actions workflow; no parallel matrices
  needed at first.
- Expected output: `.github/workflows/ci.yml`, a `make test` and
  `make eval-quick` target.
- What not to do: Do not gate CI on Stage 2 / 3 / 4 code.

**Prompt 10 — Documentation / YC proof**
- Goal: Replace the empty `README.md` and the
  `docs/TapeOutAI_ONE_PAGER.md` with documents that are 100 % backed
  by benchmark JSON.
- Files to inspect: `benchmarks/results/` (the new eval output).
- Constraints: Every QoR claim cites a JSON file in `runs/` or
  `benchmarks/results/`. No claim without a citation.
- Expected output: Rewritten README around Direction K + a one-pager
  that opens with the wedge ("formal equivalence for AI-edited RTL")
  and includes the day-90 numbers.
- What not to do: Do not include "20–40 % power", "99 % pass rate",
  "5 PDKs supported", autonomous tapeout framing, or "system gets
  smarter".

---

## Section 12 — Final Verdict

**Given the actual repo, TapeOut AI is closest to becoming a
FEC-gated AI RTL-change assistant (Direction K) — the equivalence
gate for AI-edited hardware.**

### Why this is the strongest direction

- It is the only direction where your strongest asset
  (`shared/formal_equivalence.py` + 84 passing tests) is the *core
  product*, not a side feature.
- It collapses to a wedge a single engineer can ship in 30 days
  (CLI + Action), then expand.
- Customer pain is real and rising: Cursor / Claude already write
  Verilog; nobody formally verifies the output today.
- Competitor coverage is weak: ChipAgents / Visibl focus on
  verification *generation*, not equivalence *proof*; commercial ECO
  tools (Cadence Conformal, Synopsys Formality) are expensive, slow,
  and not wired into AI workflows; OSS Yosys equiv is hard to use raw
  — you've already done the hard plumbing.
- Defensibility comes from a flywheel of FEC-verified before / after
  pairs accumulated under your CI, which over time become
  irreplaceable training / eval data for hardware-aware LLMs.

### Why the others are weaker (in one sentence each)

- A. Verification copilot — ChipAgents, SiLogy, Verisium are funded
  and shipping; your Stage 2 is shallow.
- B. RTL reasoning layer — research, no buyer.
- C. Physical design AI — billion-dollar incumbents; your demos top
  out at 292 cells.
- D. Cross-stage RTL ↔ PD — aspirational; pipeline doesn't actually
  loop.
- E. OSS EDA intelligence — no willingness to pay.
- F. MCP infra — commodity; OSS will eat it.
- G. Tiny Tapeout autonomy — too small a market.
- H. Timing closure — biggest pain but you have no demonstrated wins.
- I. CI / regression intelligence — strong second; subsumed by K's
  GitHub Action wedge.
- J. Trust-bounded full-stack — eventual destination, but pitching it
  today is not credible.

### What we should do next (week 1)

1. Rotate the Neo4j password leaked in
   `utils/neo4j_client.py:21-23`.
2. Cull the repo per Section 10 (Delete + Do-not-mention lists).
3. Carve out a new `tapeoutai/` package with FEC + dialect + sv2v +
   validation + cost only.
4. Stand up `tapeoutai check` CLI.
5. Fix the mutation seeder so it actually produces verified pairs.
6. Rewrite the public-facing pitch around K.

### What would make me change my mind

- If the mutation-eval shows the healer reaches ≥ 60 %
  FEC-equivalence at < $0.10 / fix on the 200-pair set within 3 weeks
  → expand toward J (trust-bounded full-stack) rather than narrow to
  a single CLI.
- If ChipAgents or Visibl announce a formal-equivalence product first
  and we don't see daylight in pricing / usability → pivot toward H
  (timing closure) where they are not yet positioned.
- If you can get a real ASIC team in your network to commit to an LOI
  on Direction H today, that's worth more than K's clean technical
  fit — Direction H has higher willingness-to-pay.
- If `shared/formal_equivalence.py` turns out to fail on real CPU
  modules > 50 k cells without partitioning → K's wedge is too narrow
  and you must combine with hierarchical partitioning (a real research
  problem) or pick something else.

---

The FEC is your gold. Everything else is either supporting cast or
anchor weight. Cut hard, ship the gate.
