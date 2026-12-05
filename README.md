# RTL-AUTOPILOT

**AI agents that heal, verify, optimize and lay out chip designs, where every decision an agent makes has to survive a formal proof.**

A hardware engineer brings Verilog / SystemVerilog, a target frequency, a PDK and optional constraints (SDC timing, VCD activity, plain-English goals). A team of specialised LLM agents carries the design from broken RTL toward GDSII. The agents never grade their own work. Real EDA tools and a formal-equivalence engine decide what is true, and an agent's output moves forward only when the evidence says it should. When a design can't reach GDSII, the system returns a precise, reproducible answer to *why*.

> **Status: research prototype.** The pipeline is wired end-to-end and runs on real RTL (picorv32, ibex, a 100-design FSM corpus), but several stages are still partial. See [Current status](#current-status) for what is measured and what is not.

**New here?** [Navigating this repo](#navigating-this-repo) has guided reading paths (5 minutes, 30 minutes, or by topic) and a "where is X" lookup.

---

## How the agents are built

Chip design punishes confident mistakes: a plausible-looking RTL edit that changes behaviour becomes a silicon bug. So the hard problem here isn't getting an LLM to write Verilog. It's building the system *around* the LLM, so that its output is useful when right and harmless when wrong. Each stage follows the same principles.

### 1. Small agents with one job each

Each stage splits its work into narrow roles instead of one prompt that "fixes the chip". In Stage 1 that's four agents:

| Role | Job | LLM or deterministic |
|---|---|---|
| **Designer** | Infers what the design is *meant* to do (intent, interfaces, FSMs) | LLM |
| **Verifier** | Runs iverilog, Verilator and Yosys, and normalises their errors | Deterministic tools |
| **Reasoner** | Traces each error to a signal and a root cause | LLM, with knowledge-graph context |
| **Healer** | Proposes the smallest fix that addresses that root cause | LLM, plus a rule-based fixer |

Stages 2–4 follow the same pattern: testbench, simulation, coverage and CDC agents; separate power and area optimizers; physical-design reasoner and healer agents that read OpenROAD, DRC and LVS reports. Code: [`agents/`](agents/).

### 2. Tools and proofs are the judge; the LLM only proposes

No agent output is accepted on the model's say-so. Compile-clean comes from iverilog / Verilator, not from the model saying "fixed". Behavioural equivalence comes from a Yosys-based formal-equivalence (FEC) engine ([`shared/formal_equivalence.py`](shared/formal_equivalence.py)). Timing comes from OpenSTA, and layout from OpenROAD, Magic and netgen. The LLM is the creative step in a loop whose pass/fail signal is always external and deterministic.

### 3. Every AI edit is gated by a proof

A healed or optimized design moves on only if FEC proves it equivalent to the user's original RTL. Stage 1 gates healing ([run](runs/s1_fec_gate_against_original/RESULTS.md)), Stage 3 gates every power or area transform, and the orchestrator enforces the same gate inside its outer re-heal loop ([run](runs/orchestrator_reheal_loop_typed_binding/RESULTS.md)). A counterexample from FEC is concrete feedback the agent can act on. Wiring that feedback into automatic re-prompting is on the roadmap.

### 4. Escalation instead of blind retries

When a fix fails, the healer escalates rather than repeating the same prompt. It moves through five strategies: apply the reasoner's exact steps → reuse a proven pattern from memory → target the failing line or signal → rewrite the affected block → as a last resort, rewrite the module while keeping its interface. Simple, well-understood errors go to a deterministic rule-based fixer first, so the LLM is spent only where judgment is needed.

### 5. Bounded everything

Agent loops are where cost and nondeterminism blow up, so every loop has a ceiling:
- The healer's prompt carries a **sliding window** of past failed attempts, so the prompt stays a fixed size however long the loop runs ([test](tests/unit/test_healer_window.py)).
- The orchestrator's outer re-heal loop is capped.
- Every FEC call has a **strict time budget**, and running out yields `UNDETERMINED`, never a guess ([run](runs/b9_followup_2_strict_timeout/RESULTS.md)).
- Every LLM call is metered for tokens and dollars ([`shared/cost_tracker.py`](shared/cost_tracker.py)).

### 6. The user's intent goes everywhere the design goes

Target frequency, power/area priority, SDC, VCD switching activity and plain-English requirements ("active-low reset, low power") are merged into one **ConstraintManager** ([`shared/constraints.py`](shared/constraints.py)). Each agent gets the slice relevant to its stage, injected into its prompt ([`shared/context_injection.py`](shared/context_injection.py)). Agents parse the design once into a shared **UnifiedDatabase** ([`foundation/`](foundation/)) and query it, instead of re-reading files into their context.

### 7. Typed evidence instead of prose

Every stage reports a typed `StageResult`: a status (`PASS`, `FAIL`, `UNDETERMINED`, `ERROR`, `SKIPPED`), a proof verdict where one applies (`EQUIVALENT`, `NOT_EQUIVALENT`, `UNDETERMINED`), and the kind of evidence behind it ([`shared/types.py`](shared/types.py), [docs/PIPELINE_CONTRACTS.md](docs/PIPELINE_CONTRACTS.md)). The contract enforces the rules: no `EQUIVALENT` without FEC evidence, and no "DRC/LVS clean" when the sign-off tools didn't actually run. Downstream agents and humans act on structured verdicts, not on an LLM's summary of what it thinks happened.

### 8. Memory that learns only what was proven

Agents can draw on a knowledge graph of fix patterns: 40 hand-seeded patterns plus about 1,900 fixes mined from 19 open-source RTL repos ([`kg/`](kg/)). The rule is that memory is **advisory**: it can suggest a fix, but a remembered pattern never decides a verdict; the tools and the proof still do. Every fix written back is tagged with its FEC result, so proven fixes can be told apart from merely plausible ones. The roadmap makes that a hard requirement for writeback and replaces the Neo4j-only store with tiered memory (per-run JSON → SQLite → optional graph) ([design](docs/MEMORY_KG_RAG_DESIGN.md)).

### 9. Humans at the checkpoints, graceful without the model

The orchestrator pauses at checkpoints after healing, verification and optimization, so an engineer can approve or stop the run. The dashboard exposes this. Without an API key the pipeline still runs, falling back to the rule-based fixer and deterministic paths.

## Why this is hard to copy

- **Proof-gated AI.** Plenty of tools can get an LLM to emit RTL. What matters is a gate that stops a wrong edit from moving forward. The FEC engine runs on every transformation and covers multi-module designs, macros, and a safe subset of SystemVerilog via sv2v, with 182 dedicated tests.
- **Sound verdicts, earned the hard way.** The FEC engine once returned `EQUIVALENT` for a picorv32 multiplier mutation that swaps the `MUL`/`MULH` opcodes. A 50-cycle bounded model check had passed and was treated as a proof, while the first divergence came after cycle 50. After the [B9 audit](docs/B9_FEC_SOUNDNESS_AUDIT.md), bounded success can never be reported as equivalence. The soundness benchmarks since then have found 0 false `EQUIVALENT` results ([SystemVerilog cohort](runs/b3e_deeper_sv_benchmark/RESULTS.md), [picorv32 re-audit](runs/b9_followup_picorv32/RESULTS.md)). When in doubt, the system says `UNDETERMINED`.
- **One evidence contract across the whole flow.** The same typed verdict and evidence model runs from the RTL parser to GDS. "Did this design actually pass?" therefore has one machine-checkable answer, not six tool logs.
- **A real-RTL evaluation corpus.** Tests and benchmarks run against picorv32, ibex, a 100-design FSM corpus and mutation suites, not toy examples. A validator rejects toy-only evidence ([standard](docs/TEST_REALISM_STANDARD.md)).
- **Memory built to compound on proven fixes.** Every stored fix carries its formal-equivalence result. As usage grows, the fix library can favour patches that were *proven* safe over ones that only compiled, which a model-only competitor can't replicate.

## Pipeline

```mermaid
flowchart TD
    IN["RTL + SDC / VCD + intent<br/>(freq, PDK, power/area goals)"] --> S0
    S0["<b>Stage 0 · Foundation</b><br/>parse once → UnifiedDatabase<br/>+ ConstraintManager"] --> S1
    S1["<b>Stage 1 · Healing agents</b><br/>designer · verifier · reasoner · healer"] --> G1{FEC vs<br/>original}
    G1 -- equivalent --> S2
    G1 -- "not proven → escalate strategy" --> S1
    S2["<b>Stage 2 · Verification agents</b><br/>testbench gen · simulation · coverage · CDC"] --> S3
    S3["<b>Stage 3 · Optimization agents</b><br/>power · area · Yosys synthesis"] --> G3{FEC after<br/>each transform}
    G3 -- equivalent --> T
    G3 -- "counterexample → reject" --> S3
    T["<b>Timing</b><br/>Yosys (target PDK) + OpenSTA"] --> S4
    S4["<b>Stage 4 · Physical-design agents</b><br/>OpenROAD place & route · DRC · LVS<br/>reasoner · healer"] --> OUT["GDSII + typed evidence bundle"]
    MEM[("Verified-fix memory<br/>(advisory)")] -. suggests .-> S1
    MEM -. suggests .-> S4
    HUM(["Engineer checkpoints"]) -. approve / stop .-> S2
    HUM -. approve / stop .-> S3
```

Detailed per-stage contracts: [docs/RTL_TO_GDSII_PIPELINE.md](docs/RTL_TO_GDSII_PIPELINE.md). Agent-by-agent design: [docs/AGENT_SYSTEM_DESIGN.md](docs/AGENT_SYSTEM_DESIGN.md). Orchestration (retries, rollback, budgets, checkpoints): [docs/ORCHESTRATOR_DESIGN.md](docs/ORCHESTRATOR_DESIGN.md).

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
| **FEC engine** | 0 false `EQUIVALENT` across the B3–B9 soundness benchmarks; strict per-call time budget | Deep sequential designs often end `UNDETERMINED` (by design) |
| **Memory** | KG seeded and mined (~1,900 fixes); writeback tags each fix with its FEC result | Fixes learned automatically by the pipeline itself: ~1 so far; tiered memory not built |

**Latest end-to-end check** ([run](runs/end_to_end_real_corpus_validation/RESULTS.md)): 13 real modules were sampled, 10 were synthesis-clean, and the run's own verdict is `product_ready = False`, because sign-off tools were missing on the host. The Stage 2 bug that run surfaced was [fixed in the next task](runs/stage2_testbench_gen_fix/RESULTS.md).

**Tests:** `pytest tests/unit`: 328 passed, 1 skipped (~15 s). `pytest tests/integration`: 120 passed, 1 skipped (~3 min; needs the EDA tools below). 182 of these tests cover the FEC engine.

## Built AI-first, end to end

The same philosophy that governs the product governs how it was built. Development runs with Claude Code as a pair engineer, under explicit guardrails in [CLAUDE.md](CLAUDE.md):

- **Scoped tasks with a declared blast radius.** Each change gets a `runs/<task>/` folder listing the files it may touch. `make forbidden-file-check` fails the task if the diff strays outside that list.
- **Evidence before claims.** A task isn't done until it records the exact commands, test results, metrics, and a [claim-boundary](docs/CLAIM_BOUNDARY_STANDARD.md) file saying what is *not* proven. A [realism validator](scripts/validate_test_realism.py) rejects toy-only test evidence.
- **Reusable know-how instead of re-explaining.** Domain skills (timing debug, DRC/LVS debug, FEC soundness, report parsing), slash commands and specialised planning/review sub-agents live in [`.claude/`](.claude/).
- **Clean handoffs between sessions.** Every task ends with the exact prompt for the next one, so work resumes without lost context.

The full history (29 tasks so far) is in [runs/README.md](runs/README.md). Design docs and standards are in [docs/README.md](docs/README.md).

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

# Local dashboard (upload RTL, watch the agents work, approve checkpoints)
python dashboard.py --port 8080
```

## Navigating this repo

### If you have 5 minutes

1. This README: [how the agents are built](#how-the-agents-are-built), then [current status](#current-status).
2. [docs/B9_FEC_SOUNDNESS_AUDIT.md](docs/B9_FEC_SOUNDNESS_AUDIT.md), §10 "Root-cause diagnosis": the clearest example of how this project treats correctness.
3. One complete task record, e.g. [runs/stage2_testbench_gen_fix/RESULTS.md](runs/stage2_testbench_gen_fix/RESULTS.md): bug → fix → before/after evidence → what's still unproven.

### If you have 30 minutes, follow one design through the code

| Step | Read | What to look for |
|---|---|---|
| Entry | [`cli.py`](cli.py) → [`PipelineOrchestrator.run`](orchestrator/pipeline_orchestrator.py#L260) | How stages are chained, checkpointed ([`_checkpoint`](orchestrator/pipeline_orchestrator.py#L1662)) and gated ([`_gate_and_record`](orchestrator/pipeline_orchestrator.py#L1754)) |
| Stage 0 | [`build_foundation`](foundation/foundation_orchestrator.py#L632) | Parse once into the shared UnifiedDatabase |
| Intent | [`ConstraintManager`](shared/constraints.py#L455), [`safe_call_with_context`](shared/context_injection.py#L16) | How user goals reach every agent's prompt |
| Stage 1 | [`stage1_orchestrator.py`](agents/stage1_healing/stage1_orchestrator.py) → [`ultimate_healer_agent.py`](agents/stage1_healing/ultimate_healer_agent.py#L60) | Agent roles, the [rule-based fixer](agents/stage1_healing/stage1_orchestrator.py#L111), the 5 escalating strategies, the [attempt window](agents/stage1_healing/ultimate_healer_agent.py#L53) |
| Proof gate | [`apply_fec_gate_against_original`](agents/stage1_healing/stage1_orchestrator.py#L1056) → [`formal_equivalence_check`](shared/formal_equivalence.py#L1252) | How an AI fix is accepted or rejected |
| Stage 3 | [`stage3_orchestrator.py` `_run_fec`](agents/stage3_optimization/stage3_orchestrator.py#L760) | FEC after every optimization; failed proofs are recorded to memory |
| Contracts | [`StageResult`](shared/types.py#L324), [`Verdict`](shared/types.py#L57), [`FECGateResult`](shared/types.py#L390) | The typed evidence every stage reports |
| Tests | [`TestB9MiterBmcDoesNotImplyForeverEquivalence`](tests/unit/test_formal_equivalence.py#L1392) | The regression test that keeps the B9 bug from returning |

### By topic

| I want to see… | Go to |
|---|---|
| Agent design, one agent at a time | [docs/AGENT_SYSTEM_DESIGN.md](docs/AGENT_SYSTEM_DESIGN.md), [`agents/`](agents/) |
| Orchestration: retries, rollback, budgets, checkpoints | [docs/ORCHESTRATOR_DESIGN.md](docs/ORCHESTRATOR_DESIGN.md), [`orchestrator/`](orchestrator/) |
| The formal-equivalence engine and its soundness work | [`shared/formal_equivalence.py`](shared/formal_equivalence.py), [docs/B9_FEC_SOUNDNESS_AUDIT.md](docs/B9_FEC_SOUNDNESS_AUDIT.md), the B3/B9 rows in [runs/README.md](runs/README.md) |
| Typed contracts between stages | [docs/PIPELINE_CONTRACTS.md](docs/PIPELINE_CONTRACTS.md), [`shared/types.py`](shared/types.py) |
| Memory / knowledge graph | [docs/MEMORY_KG_RAG_DESIGN.md](docs/MEMORY_KG_RAG_DESIGN.md), [`kg/`](kg/) |
| Physical design (OpenROAD, DRC, LVS) | [`agents/stage4_physical/`](agents/stage4_physical/), [docs/LINUX_SIGNOFF_SETUP.md](docs/LINUX_SIGNOFF_SETUP.md) |
| Real test designs | [`golden_tests/`](golden_tests/) (buggy/fixed pairs), [`benchmarks/designs/`](benchmarks/designs/) (picorv32, ibex, FSM corpus), [`runs/b9_fec_soundness_audit/rtl/`](runs/b9_fec_soundness_audit/rtl/) (the B9 gold/mutant pair) |
| Benchmark numbers | [`benchmarks/results/`](benchmarks/results/), and each task's `runs/<task>/results/results.json` |
| How the AI-assisted workflow is set up | [CLAUDE.md](CLAUDE.md), [`.claude/`](.claude/), [docs/TASK_LIFECYCLE.md](docs/TASK_LIFECYCLE.md) |
| Every design doc, grouped | [docs/README.md](docs/README.md) |
| Every engineering task, with verdicts | [runs/README.md](runs/README.md) |

### Conventions worth knowing

- **Current vs. old.** Live code is in the top-level packages below. [`legacy/`](legacy/README.md) holds pre-reset scripts kept for reference, and nothing imports from it. In `agents/stage1_healing/`, the `ultimate_*_agent.py` files are the ones in use; the plain `*_agent.py` files are older duplicates awaiting cleanup.
- **Where numbers come from.** A number in any doc should trace to a `results.json` under [`runs/`](runs/) or a file in [`benchmarks/results/`](benchmarks/results/). If it doesn't, treat it as unverified.
- **Superseded docs.** The May 2026 strategy pivot was reversed. Its docs are labelled "Historical" in [docs/README.md](docs/README.md).
- **Two names.** "TapeOut AI" in older docs and CLI output is the earlier working name of this project.

### Directory map

```
cli.py                  Command-line entry point (python cli.py run …)
dashboard.py            Single-process web dashboard (+ dashboard_preview.html)
report_generator.py     HTML run report used by the CLI and dashboard

foundation/             Stage 0: parse once → UnifiedDatabase; SV conversion, SDC/VCD, FSM extraction
agents/
  stage1_healing/         Designer, verifier, reasoner, healer agents; rule-based fixer; FEC gate
  stage2_verification/    Testbench, simulation, coverage and CDC agents
  stage3_optimization/    Power and area optimizer agents, Yosys synthesis, FEC gate
  timing/                 Yosys + OpenSTA timing agent
  stage4_physical/        OpenROAD client, DRC/LVS agents, physical reasoner and healer
orchestrator/           Chains the agents: bounded retries, re-heal loop, checkpoints
shared/                 FEC engine, typed contracts, ConstraintManager, context injection, cost tracking
core/                   Project model and PDK configuration (Sky130 + 4 others)
kg/                     Fix-pattern memory: seeding, open-source mining, Neo4j loader
src/  utils/  tools/    Tool-output parsers, Neo4j client, helpers

tests/                  unit/ and integration/ suites (see pytest.ini)
golden_tests/           18 buggy/fixed Verilog pairs for the healing agents
benchmarks/             picorv32 + ibex (submodules), 100-design FSM corpus, runners, results/
runs/                   One folder per engineering task: scope, commands, metrics, verdict → runs/README.md
bundles/                Zipped snapshots of runs/<task>/ for offline review
docs/                   Design docs, standards, audits → docs/README.md
scripts/                Task-lifecycle tooling behind the Makefile
legacy/                 Pre-reset scripts and demo output, kept for reference → legacy/README.md
.claude/                Skills, commands and sub-agents used to build this repo
CLAUDE.md               Operating manual: priorities, hard rules, subsystem reality check
```

## Roadmap

From [docs/ORIGINAL_PIPELINE_EXECUTION_ROADMAP.md](docs/ORIGINAL_PIPELINE_EXECUTION_ROADMAP.md), in order:
1. Real DRC/LVS sign-off on Linux, plus a second PDK.
2. Counterexample-driven re-prompting in Stage 3 (FEC counterexample → agent feedback).
3. Real Stage 2 coverage with gap-targeted test generation.
4. ibex end-to-end.
5. Tiered verified-fix memory (JSON → SQLite → optional graph).
6. A whole-pipeline evaluation suite.
7. A single per-run evidence bundle.
