# AGENT_SYSTEM_DESIGN.md

The agent system for RTL-AUTOPILOT. Derived from `agents/stage1..4_*/`, `agents/timing/`, and the cross-cutting infrastructure in `shared/`. Mirror at [runs/original_rtl_to_gdsii_operating_system/artifacts/agent_system_design.md](../runs/original_rtl_to_gdsii_operating_system/artifacts/agent_system_design.md). Machine-readable version at [runs/original_rtl_to_gdsii_operating_system/artifacts/agent_matrix.csv](../runs/original_rtl_to_gdsii_operating_system/artifacts/agent_matrix.csv).

---

## Design principles

- **Single-purpose agents.** Each agent has one job (designer, verifier, reasoner, healer, optimizer, P&R driver). No "do everything" agents.
- **Tools, not chatter.** Agents are LLM calls + deterministic tool wrappers. The deterministic tool decides the verdict; the LLM proposes.
- **Evidence gates every output.** No agent's output ships to the next stage without an evidence check (compile / FEC / sim / coverage / timing / DRC / LVS).
- **Bounded budget.** Every agent runs under a wall-clock + token budget. Exceeding budget = `UNDETERMINED`, not "best effort accepted".
- **Memory advisory, never authoritative.** Memory hints enter the prompt; never override an evidence verdict.
- **Logged + reproducible.** Every agent writes its inputs, outputs, prompt, model, temperature, seed, tool transcript into the run bundle.
- **No new agent without an eval plan.** A new agent must specify the metric that proves it works (and the negative case that proves it can fail).

---

## Agent roster (15 agents + cross-cutting tool wrappers)

The roster maps to the stage roles. Agents are listed in pipeline order.

### Stage 0 — Foundation
There is **no LLM agent in Stage 0.** Foundation is deterministic. It is included for completeness.

### Stage 1 — Healing (4 agents)

#### S1-Designer
- **Purpose.** Infer the original design intent from RTL + (optional) testbench + Foundation FSM/clock summary. Output a structured "intent doc" the reasoner and healer consume.
- **Inputs.** `UnifiedDatabase`, optional testbench, optional user NL constraints.
- **Outputs.** `IntentDoc(top_module, role, fsm_summary, clock_summary, ports, expected_behavior)`.
- **Tools.** Anthropic API (`shared.config.get_anthropic_client`).
- **Old code.** `agents/stage1_healing/ultimate_designer_agent.py`.
- **Evidence gate.** None on the agent itself (intent is advisory). Downstream healer must produce code that compiles + FECs.
- **Allowed.** Read all of `UnifiedDatabase`, read RTL bytes.
- **Forbidden.** Modify RTL. Write to KG.
- **Logged as.** `artifacts/stage1/designer_<iter>.json`.
- **Tested by.** Unit test: given a known FSM design, intent doc names the correct FSM (smoke test).

#### S1-Verifier
- **Purpose.** Run iverilog + Verilator + Yosys lint over current RTL. Return one structured error list per tool, deduplicated, with line numbers and signal names.
- **Inputs.** Current RTL file/dir.
- **Outputs.** `VerifierReport(errors_by_tool, total_errors, severity_summary)`.
- **Tools.** iverilog (subprocess), Verilator (subprocess), Yosys (subprocess via `foundation.tool_integration`).
- **Old code.** `agents/stage1_healing/ultimate_verifier_agent.py`.
- **Evidence gate.** Deterministic — its output **is** the evidence.
- **Allowed.** Run tools. Read RTL.
- **Forbidden.** Anything else.
- **Logged as.** `artifacts/stage1/verifier_<iter>.json`.
- **Tested by.** Unit test on known-broken Verilog → expected error class.
- **Known bug.** Counts Verilator lint warnings as errors on clean RTL. Fix queued.

#### S1-Reasoner
- **Purpose.** Take the verifier report + intent doc + memory hits, and produce a structured root-cause list per error. "Error X at line Y is caused by signal Z being undeclared because module W was renamed."
- **Inputs.** `VerifierReport`, `IntentDoc`, memory advisory.
- **Outputs.** `RootCauseList[(error_id, root_cause, signal, suggested_strategy)]`.
- **Tools.** Anthropic API + memory advisory (`MemoryLayer.advise`).
- **Old code.** `agents/stage1_healing/ultimate_reasoner_agent.py`.
- **Evidence gate.** None on the agent (advisory). Downstream healer must produce code that passes.
- **Allowed.** Read `UnifiedDatabase`, read RTL, read memory.
- **Forbidden.** Modify RTL.
- **Logged as.** `artifacts/stage1/reasoner_<iter>.json`.
- **Tested by.** Given known error + known fix, root cause matches gold.

#### S1-Healer
- **Purpose.** Generate fixed RTL using one of 5 strategies. Strategy chosen by the reasoner; the healer's job is the transform.
- **Inputs.** Current RTL, root cause list, strategy, memory advisory, **previous-attempts window** (last 3 failures) to avoid repeating itself.
- **Outputs.** Healed RTL + strategy used + per-attempt prompt log.
- **Strategies (kept).** `DIRECT` (apply reasoner steps verbatim), `KG_PATTERN` (use a verified fix template), `TARGETED` (rewrite the failing line/block), `REWRITE` (refactor the affected scope), `LAST_RESORT` (full module rewrite preserving ports).
- **Tools.** Anthropic API + rule-based fixer (`shared/validation.py`-adjacent rules: semicolons, blocking/non-blocking, undeclared signals). **NEW.** `shared.fec_gate.gate_against_original` — FEC verdict gate before accepting the change.
- **Old code.** `agents/stage1_healing/ultimate_healer_agent.py`.
- **Evidence gate.** Compile-clean by all three tools **AND** (when an original existed and intent does not allow behavior change) FEC `EQUIVALENT` against original.
- **Allowed.** Modify RTL inside `work_dir`. Write to KG on **verified** fixes.
- **Forbidden.** Write the user's input files. Skip the FEC gate.
- **Logged as.** `artifacts/stage1/healer_<iter>_<strategy>.json` + `healed_rtl/`.
- **Tested by.** Golden tests (target ≥ 14/18). Mutation cohort after seeder fix.

### Stage 2 — Verification (4 agents)

#### S2-CDC
- **Purpose.** Detect multi-clock crossings. Auto-insert 2-FF synchronizers for trivial cases. Surface non-trivial cases for the user.
- **Inputs.** Current RTL, `UnifiedDatabase.clock_domains`.
- **Outputs.** `CDCReport(violations, auto_fixed, requires_review)`.
- **Tools.** `foundation.query_interface`, deterministic detection.
- **Old code.** `agents/stage2_verification/cdc_agent.py`.
- **Evidence gate.** After auto-fix, FEC must pass (auto-sync should not change behavior beyond the metastability domain). **If FEC fails, revert.**
- **Allowed.** Modify RTL to insert sync flops.
- **Forbidden.** Touch logic outside the crossing.
- **Logged as.** `artifacts/stage2/cdc.json`.
- **Tested by.** Synthetic multi-clock fixture; auto-sync verified.

#### S2-Testbench
- **Purpose.** Generate a Verilog testbench from `IntentDoc` + `UnifiedDatabase` (clocks, resets, ports). Targeted coverage of FSM transitions for FSM designs.
- **Inputs.** `IntentDoc`, `UnifiedDatabase`.
- **Outputs.** Testbench Verilog string + scenario list.
- **Tools.** Anthropic API.
- **Old code.** `agents/stage2_verification/testbench_agent.py`.
- **Evidence gate.** Testbench must compile under iverilog and drive at least one cycle without error.
- **Allowed.** Write testbench.
- **Forbidden.** Modify DUT RTL.
- **Logged as.** `artifacts/stage2/testbench.v` + `artifacts/stage2/scenarios.json`.
- **Tested by.** Generated TB compiles on a known fixture.

#### S2-Simulator
- **Purpose.** Run iverilog with DUT + testbench. Surface assertion failures and waveform path. Wrapper, not LLM.
- **Inputs.** DUT, testbench, sim time.
- **Outputs.** `SimResult(passed, failed_assertions, vcd_path, log_path)`.
- **Tools.** iverilog.
- **Old code.** `agents/stage2_verification/simulation_agent.py`.
- **Evidence gate.** Itself.
- **Logged as.** `artifacts/stage2/sim.log` + `vcd.path`.
- **Tested by.** Unit test on known-good + known-failing fixtures.

#### S2-Coverage
- **Purpose.** Measure Verilator coverage. For FSM designs, report `case`-state transition coverage. Identify gaps and pass them back to S2-Testbench for re-generation (up to N iterations).
- **Inputs.** DUT, testbench, coverage target.
- **Outputs.** `CoverageReport(overall, per_module, uncovered_transitions)`.
- **Tools.** Verilator with `--coverage`.
- **Old code.** `agents/stage2_verification/coverage_agent.py` + `verilator_coverage.py`.
- **Evidence gate.** Itself.
- **Logged as.** `artifacts/stage2/coverage.json`.
- **Tested by.** FSM4/83/88 cohort — expect non-zero numbers post-fix.
- **Known bug.** Today returns 0.0 — Verilator flag propagation likely the cause.

### Stage 3 — Optimization (2 agents + deterministic helpers)

#### S3-Power
- **Purpose.** Apply 5 power techniques per-module: clock-gating, operand-isolation, FSM re-encoding, glitch reduction, multi-Vt assignment. Each technique is a guided LLM transform with deterministic Yosys synthesis around it for before/after metrics.
- **Inputs.** Verified RTL, `UnifiedDatabase`, target_freq, memory advisory.
- **Outputs.** Optimized RTL per technique + per-technique FEC verdicts + per-technique reductions.
- **Tools.** Anthropic API + Yosys synthesis (`agents/stage3_optimization/synthesis.py`) + `shared.formal_equivalence` (gate after every technique).
- **Old code.** `agents/stage3_optimization/power_optimizer.py`.
- **Evidence gate.** **FEC `EQUIVALENT` after every transform.** Revert on `NOT_EQUIVALENT` or `UNDETERMINED`.
- **Allowed.** Modify RTL per-module. Read memory.
- **Forbidden.** Modify across module boundaries. Skip FEC gate.
- **Logged as.** `artifacts/stage3/power_<technique>_<attempt>.json`.
- **Tested by.** Per-technique fixture + FEC negative case.

#### S3-Area
- **Purpose.** Apply 6 area techniques per-module: resource sharing, CSE, FSM-min, redundancy removal, expression simplification, retiming.
- **Inputs / Outputs / Tools / Gate.** As S3-Power, with area techniques.
- **Old code.** `agents/stage3_optimization/area_optimizer.py`.
- **NEW.** Wire memory advisory (`MemoryLayer.advise("optimization/area", design_summary)`). Today only power_optimizer reads KG.
- **Logged as.** `artifacts/stage3/area_<technique>_<attempt>.json`.

**Deterministic helpers (not LLM agents):**
- `agents/stage3_optimization/ast_analyzer.py` — CSE candidate / shareable resource detection.
- `agents/stage3_optimization/synthesis.py` — Yosys wrapper.
- `agents/stage3_optimization/tech_library.py` — cell library.
- **NEW.** `agents/stage3_optimization/module_splice.py` — fix `_split_modules()` off-by-one.
- **NEW.** `agents/stage3_optimization/cex_replay.py` — turn a FEC counterexample into the next LLM prompt.

### Gate T — Timing (1 agent / wrapper)

#### Timing-Agent
- **Purpose.** Synthesize at PDK + run OpenSTA. Surface WNS / TNS / freq.
- **Inputs.** Optimized RTL, target_freq, PDK, clock_name (auto-detected if not given), optional user SDC.
- **Outputs.** `TimingResult`.
- **Tools.** Yosys (PDK liberty + synth) + OpenSTA (Docker).
- **Old code.** `agents/timing/timing_agent.py`.
- **Evidence gate.** Itself.
- **Logged as.** `artifacts/timing/{synth.v, constraints.sdc, sta.log, timing.json}`.

### Stage 4 — Physical Design (5 agents + tool driver)

#### S4-PhysicalReasoner
- **Purpose.** Analyse a Stage 4 failure (synthesis / pre-route timing / DRC / routing). Classify root cause: design / constraint / floorplan / PDK.
- **Inputs.** Failure logs, `Stage4Result` so far, `TimingResult`, `UnifiedDatabase`.
- **Outputs.** `PhysicalRootCause(class, action, target_freq_suggestion?, constraint_suggestion?)`.
- **Tools.** Anthropic API.
- **Old code.** `agents/stage4_physical/physical_reasoner_agent.py`.
- **Logged as.** `artifacts/stage4/reasoner_<iter>.json`.

#### S4-PhysicalHealer
- **Purpose.** Propose a fix: reduce target_freq, adjust floorplan, retime, or escalate.
- **Inputs.** `PhysicalRootCause`, current RTL/constraints.
- **Outputs.** Modified RTL / constraints + escalation flag for the user.
- **Tools.** Anthropic API.
- **Old code.** `agents/stage4_physical/physical_healer_agent.py`.
- **Evidence gate.** Any RTL modification must FEC against pre-S4 RTL.
- **Logged as.** `artifacts/stage4/healer_<iter>.json`.

#### S4-DRC
- **Purpose.** Run Magic DRC; surface violations with cell + layer + rule.
- **Inputs.** GDS / DEF, PDK rules.
- **Outputs.** `DRCReport(clean, violations)`.
- **Tools.** Magic (Docker on Linux; **DO NOT** auto-skip on macOS in production — surface "unavailable").
- **Old code.** `agents/stage4_physical/drc_agent.py`.
- **Evidence gate.** Itself.
- **NEW.** Surface raw DRC report into `artifacts/stage4/drc.rpt`.

#### S4-LVS
- **Purpose.** Run netgen LVS; surface mismatches with net + cell.
- **Inputs.** GDS, schematic netlist, PDK.
- **Outputs.** `LVSReport(clean, mismatches)`.
- **Tools.** netgen (Docker).
- **Old code.** `agents/stage4_physical/lvs_agent.py`.
- **Evidence gate.** Itself.
- **NEW.** Surface raw LVS report into `artifacts/stage4/lvs.rpt`.

#### S4-OpenROAD (tool driver, not LLM)
- **Purpose.** Drive Docker OpenROAD through synthesis → floorplan → place → CTS → route → GDS. PDK-aware.
- **Inputs.** Synth netlist, SDC, PDK, target_freq.
- **Outputs.** GDS, DEF, per-phase logs.
- **Tools.** `docker run` against PDK image.
- **Old code.** `agents/stage4_physical/openroad_client.py`.

### Cross-cutting agents

#### Mem-Curator
- **Purpose.** Triage `MemoryLayer.write_queue`: which fixes / optimizations / DRC patterns merit being written to Tier 1 (per-repo SQLite) and Tier 2 (optional KG).
- **Inputs.** Fix candidate (input, output, evidence verdict, repo, design class).
- **Outputs.** Memory write decision + classification.
- **Tools.** Anthropic API + deterministic dedup.
- **NEW agent.** Specified in [MEMORY_KG_RAG_DESIGN.md](MEMORY_KG_RAG_DESIGN.md). Eval: must not write the same fix twice; must reject fixes whose evidence is below threshold.

#### Bundle-Auditor
- **Purpose.** After a run ends, audit `runs/<task>/` for completeness (manifest, claim_boundaries.md, reproducer.sh, FEC verdict line, results.json schema).
- **Inputs.** A `runs/<task>/` directory.
- **Outputs.** `BundleAuditReport(complete, missing_items, recommended_fixes)`.
- **Tools.** Deterministic structural check + LLM-graded claim-boundary review.
- **NEW agent.** Wraps `.claude/skills/dashboard-output/SKILL.md` and `scripts/validate_task_artifacts.py`.

---

## Agent contract (the shared interface every agent honors)

```python
class Agent(Protocol):
    name: str                              # e.g. "S1-Healer"
    stage: Stage                            # one of S0..S4 + cross
    blast_radius: list[str]                 # file glob whitelist
    forbidden: list[str]                    # file glob blacklist

    def run(self, inputs: StageInputs, budget: Budget) -> AgentOutput: ...
    # AgentOutput carries: outputs, verdict, fec_against_input, metrics,
    # artifacts, cost, cex, prompt+model+temperature+seed log.

    def memory_advice(self, query: MemoryQuery) -> list[MemoryHit]: ...
    # Advisory only. Never authoritative.

    def eval_plan(self) -> EvalPlan: ...
    # Required before the agent is allowed in production.
```

This contract is **not implemented today.** Locking it is the second task after this reset (the first being pipeline contracts — see [RTL_TO_GDSII_PIPELINE.md](RTL_TO_GDSII_PIPELINE.md)).

---

## Why this is not "AutoGen / CrewAI / LangGraph-style multi-agent"

The repo's "agents" are LLM-prompted functions with deterministic tool wrappers. They do **not** chat with each other; the orchestrator calls them in sequence. This is intentional:

- **Determinism.** A pipeline that produces GDSII must be reproducible. Agent chat creates non-determinism.
- **Auditability.** A reviewer can read one prompt at a time and reason about it.
- **Cost.** Every agent call is logged + budgeted.
- **Failure isolation.** A bad agent corrupts one stage, not the whole conversation.

If a future need arises for inter-agent negotiation (e.g. floorplan ↔ retiming bargaining), evaluate then. See [TOOLCHAIN_PLAN.md](TOOLCHAIN_PLAN.md) §"Orchestration runtime / LangGraph decision".

---

## Adding a new agent (checklist)

Per the hard rule in `CLAUDE.md` §4: "No new agent without an evaluation plan." A new agent MUST come with:

1. **Purpose statement** (one paragraph).
2. **Contract** (inputs, outputs, tools, blast radius, forbidden).
3. **Evidence gate** (what deterministic check validates its output).
4. **Eval plan** (the metric + the fixture + the negative case).
5. **Budget** (wall-clock + tokens).
6. **`runs/<task>/`** with a real run on a real fixture.
7. **Updated `agent_matrix.csv`**.
8. **Updated `CLAUDE.md` skill table** if user-invocable.

If 1–8 are not all done, the agent is not in production.
