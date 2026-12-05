# RTL-AUTOPILOT

**An agentic pipeline that takes Verilog / SystemVerilog plus design intent and drives it toward verified GDSII, with a formal-equivalence check at every gate.**

A hardware engineer brings RTL, a target frequency, a PDK and optional constraints (SDC, VCD, plain-English goals). LLM agents heal, verify and optimize the design. Deterministic open-source EDA tools (Yosys, iverilog, Verilator, sv2v, OpenSTA, OpenROAD, Magic, netgen) do the real work, and every AI-made transformation must be proven equivalent to the original before it moves on. When the design can't get to GDSII, the goal is a precise, reproducible answer to *why*.

> **Status: research prototype.** The pipeline is wired end-to-end and runs on real RTL, but several stages are still partial. See [Current status](#current-status) for what is measured and what is not.

---

## Why this is interesting

- **AI proposes, formal methods dispose.** LLM agents rewrite RTL to fix bugs and save power or area. A Yosys-based formal-equivalence (FEC) engine ([`shared/formal_equivalence.py`](shared/formal_equivalence.py)) is a hard gate after each rewrite. The engine is biased toward `UNDETERMINED` over a wrong `EQUIVALENT`, because a false "equivalent" ships a silicon bug.
- **A soundness bug, found and fixed.** The FEC engine once returned `EQUIVALENT` for a picorv32 multiplier mutation that swaps the `MUL`/`MULH` opcodes. The root cause: a 50-cycle bounded model check passed and was treated as a proof, while the first divergence came after cycle 50. The [B9 audit](docs/B9_FEC_SOUNDNESS_AUDIT.md) covers diagnosis and fix. The re-audit found [0 false `EQUIVALENT` in 24 runs](runs/b9_followup_picorv32/RESULTS.md), and bounded success can no longer be reported as equivalence.
- **Typed contracts between stages.** Every stage reports a typed `StageResult` with a `Verdict` and attached evidence ([`shared/types.py`](shared/types.py), [docs/PIPELINE_CONTRACTS.md](docs/PIPELINE_CONTRACTS.md)). The contract rejects `EQUIVALENT` without FEC evidence, and it rejects a clean DRC/LVS claim when the sign-off tools never ran.
- **Evidence over claims.** Each change is a scoped task under [`runs/`](runs/) with a declared file blast radius, the exact commands run, machine-readable metrics, and an explicit "what works / what doesn't / what's unknown" section. Tests must use real RTL (picorv32, ibex, a 100-design FSM corpus), not only toy examples.

## Pipeline

```mermaid
flowchart TD
    IN["RTL + SDC / VCD + intent<br/>(freq, PDK, power/area goals)"] --> S0
    S0["<b>Stage 0 · Foundation</b><br/>Pyverilog AST, sv2v, SDC/VCD parsing,<br/>FSM extraction → UnifiedDatabase"] --> S1
    S1["<b>Stage 1 · Healing</b><br/>lint/compile → root-cause → LLM + rule-based fixes"] --> G1{FEC vs<br/>original}
    G1 -- equivalent --> S2
    G1 -- "not proven" --> S1
    S2["<b>Stage 2 · Verification</b><br/>CDC, generated testbenches,<br/>iverilog sim, Verilator coverage"] --> S3
    S3["<b>Stage 3 · Optimization</b><br/>power & area transforms + Yosys synthesis"] --> G3{FEC after<br/>each transform}
    G3 -- equivalent --> T
    G3 -- "counterexample" --> S3
    T["<b>Timing</b><br/>Yosys (target PDK) + OpenSTA: WNS/TNS"] --> S4
    S4["<b>Stage 4 · Physical design</b><br/>OpenROAD floorplan → place → CTS → route<br/>Magic DRC · netgen LVS"] --> OUT["GDSII + per-run evidence bundle"]
```

Cross-cutting: a **ConstraintManager** ([`shared/constraints.py`](shared/constraints.py)) carries user intent through every stage, a **cost tracker** records LLM tokens and dollars per call, and an optional **knowledge graph** of verified fixes advises the agents but never decides a verdict. Detailed stage contracts: [docs/RTL_TO_GDSII_PIPELINE.md](docs/RTL_TO_GDSII_PIPELINE.md).

## Current status

Each row links to the run log that backs it. Last full test run: 2026-12-04, macOS arm64.

| Stage | Works today | Not yet / known gaps |
|---|---|---|
| **0 · Foundation** | Parses 99 of 100 designs in the FSM corpus ([`fsm_baseline/`](benchmarks/results/fsm_baseline/)) and parses picorv32 | SystemVerilog pre-elaboration is fragile; ibex not yet end-to-end |
| **1 · Healing** | Healed RTL must prove FEC-equivalent to the user's original before it counts as success ([run](runs/s1_fec_gate_against_original/RESULTS.md)); enforced in the orchestrator's re-heal loop too | Two parallel legacy agent families still on disk |
| **2 · Verification** | Testbench generation fixed; real FSMs now advance past Stage 2 ([run](runs/stage2_testbench_gen_fix/RESULTS.md)) | Coverage measurement not yet producing real numbers; CDC auto-fix not shown end-to-end |
| **3 · Optimization** | FEC hard gate after every transform; typed results ([run](runs/stage3_typed_contract_migration/RESULTS.md)) | Module-splice bug yields ~0% gain on picorv32; counterexample → re-prompt loop not wired |
| **Timing** | OpenSTA via Docker; typed results; inconclusive timing surfaces as `UNDETERMINED` ([run](runs/timing_typed_contract_migration/RESULTS.md)) | Inconsistent on very small designs |
| **4 · Physical** | OpenROAD on Sky130 produced GDS for 5 of 10 FSMs in a full-pipeline benchmark ([summary](benchmarks/results/fsm_full_pipeline/summary_1778545889.json)) | Magic DRC / netgen LVS don't run on macOS, so sign-off is **not verified** ([preflight for Linux](runs/linux_signoff_preflight_pack/RESULTS.md)) |
| **FEC engine** | 0 false `EQUIVALENT` across the B3–B9 soundness benchmarks ([SystemVerilog](runs/b3e_deeper_sv_benchmark/RESULTS.md), [picorv32](runs/b9_followup_picorv32/RESULTS.md)); strict per-call time budget | Deep sequential designs often end `UNDETERMINED` (by design) |

**Latest end-to-end check** ([run](runs/end_to_end_real_corpus_validation/RESULTS.md)): 13 real modules were sampled, 10 were synthesis-clean, and the run's own verdict is `product_ready = False`, because sign-off tools were missing on the host. The Stage 2 bug that run surfaced was [fixed in the next task](runs/stage2_testbench_gen_fix/RESULTS.md).

**Tests:** `pytest tests/unit`: 328 passed, 1 skipped (~15 s). `pytest tests/integration`: 120 passed, 1 skipped (~3 min; needs the EDA tools below). 182 of these tests cover the FEC engine.

## Quickstart

**Requirements.** Python 3.12. `yosys`, `iverilog`, `verilator`, `sv2v` on `PATH`. Docker for timing and physical design, which use the OpenLane image and a Sky130 PDK under `PDK_ROOT`. Real DRC/LVS needs Linux ([setup](docs/LINUX_SIGNOFF_SETUP.md)).

```bash
git clone --recurse-submodules https://github.com/pranavks12345/rtl-autopilot.git
cd rtl-autopilot
pip install -r requirements.txt
cp .env.example .env            # add ANTHROPIC_API_KEY; everything else is optional

# Tests
pytest tests/unit               # fast, no Docker needed
pytest tests/integration        # slower, exercises the real EDA tools

# Run the pipeline on one design (skip physical design for a quick run)
python cli.py run benchmarks/designs/fsms/FSM1/2012_q2b.v --freq 100 --no-stage4 -o ./output

# Full run with constraints
python cli.py run path/to/project/ --sdc timing.sdc --constraints "active-low reset, low power" --priority power

# Local dashboard (upload RTL, watch stages, approve checkpoints)
python dashboard.py --port 8080
```

Without an API key, Stage 1 falls back to its rule-based fixer, and LLM-only features are skipped.

## Repository map

```
cli.py                  Command-line entry point (python cli.py run …)
dashboard.py            Single-process web dashboard (+ dashboard_preview.html)
report_generator.py     HTML run report used by the CLI and dashboard

foundation/             Stage 0: parsing, SV conversion, SDC/VCD, FSM extraction, UnifiedDatabase
agents/
  stage1_healing/         Verifier → reasoner → healer agents, rule-based fixer, FEC gate
  stage2_verification/    CDC, testbench generation, simulation, Verilator coverage
  stage3_optimization/    Power and area optimizers, Yosys synthesis, FEC gate
  timing/                 Yosys + OpenSTA timing agent
  stage4_physical/        OpenROAD flow, DRC/LVS, physical reasoner/healer
orchestrator/           Chains the stages; retries, outer re-heal loop, checkpoints
shared/                 FEC engine, typed contracts, constraints, cost tracking
core/                   Project model and PDK configuration (Sky130 + 4 others)
kg/                     Optional knowledge-graph seeding and mining (Neo4j)
src/  utils/  tools/    Tool-output parsers, Neo4j client, helpers

tests/                  unit/ and integration/ suites (see pytest.ini)
golden_tests/           18 buggy/fixed Verilog pairs for Stage 1
benchmarks/             picorv32 + ibex (submodules), 100-design FSM corpus, runners, results/
runs/                   One folder per engineering task: scope, commands, metrics, verdict → runs/README.md
bundles/                Zipped snapshots of runs/<task>/ for offline review
docs/                   Design docs, standards, audits → docs/README.md
scripts/                Task-lifecycle tooling behind the Makefile
legacy/                 Pre-reset scripts and demo output, kept for reference → legacy/README.md
.claude/                Skills, commands and sub-agents for AI-assisted development
CLAUDE.md               Operating manual: priorities, hard rules, subsystem reality check
```

## How the work is done

Development happens in small scoped tasks, mostly with Claude Code as a pair programmer, under rules in [CLAUDE.md](CLAUDE.md):

1. `make new-task TASK=<name>` scaffolds `runs/<name>/`, and the task declares which files it may touch.
2. The change ships with the test that would have caught its absence. Tests run on real RTL ([test realism standard](docs/TEST_REALISM_STANDARD.md)).
3. `RESULTS.md` records the commands, test results and metrics. `claim_boundaries.md` states what is *not* proven ([claim standard](docs/CLAIM_BOUNDARY_STANDARD.md)).
4. `make forbidden-file-check` confirms the diff stayed inside the declared scope. `make package-task` snapshots the task to `bundles/`.

Browse the history in [runs/README.md](runs/README.md), and the design docs in [docs/README.md](docs/README.md).

## Roadmap

From [docs/ORIGINAL_PIPELINE_EXECUTION_ROADMAP.md](docs/ORIGINAL_PIPELINE_EXECUTION_ROADMAP.md), in order: real DRC/LVS sign-off on Linux and a second PDK → Stage 3 splice fix plus counterexample-driven re-prompting → real Stage 2 coverage → ibex end-to-end → tiered memory (JSON → SQLite → optional Neo4j) → whole-pipeline eval harness → a single per-run artifact bundle.

> "TapeOut AI" in some docs and CLI output is the project's earlier working name.
