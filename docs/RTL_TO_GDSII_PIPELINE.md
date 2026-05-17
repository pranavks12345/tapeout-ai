# RTL_TO_GDSII_PIPELINE.md

The canonical RTL → GDSII pipeline for RTL-AUTOPILOT, derived from the repo's actual structure. Mirror at [runs/original_rtl_to_gdsii_operating_system/artifacts/rtl_to_gdsii_pipeline.md](../runs/original_rtl_to_gdsii_operating_system/artifacts/rtl_to_gdsii_pipeline.md).

Six stages + two cross-cutting gates. Every stage has a typed contract, a failure-mode table, and a "done criteria" that must hold before the next stage starts.

```
Stage 0  Foundation        — design ingestion
Stage 1  Healing            — RTL repair (FEC-gated against intent)
Stage 2  Verification       — CDC + testbench + simulation + coverage
Stage 3  Optimization       — power/area transforms (FEC-gated)
Gate T   Timing analysis    — synth + STA (gate to Stage 4)
Stage 4  Physical Design    — synth → P&R → DRC/LVS → GDSII
Gate F   Pipeline-cumulative FEC — RTL_in vs RTL_out_each_stage (cross-cutting)
```

---

## Stage 0 — Foundation

**Goal.** Build one queryable `UnifiedDatabase` from RTL + SDC + VCD + user intent. Detect Verilog vs SV; run `sv2v` if needed. Extract structural facts (modules, ports, signals, clocks, FSMs, dataflow, controlflow).

**Inputs.**
- RTL: file or project directory of `.v` / `.sv` / `.vh` / `.svh`.
- Optional SDC files (one or more).
- Optional VCD files (one or more).
- User intent: `target_freq_mhz`, `priority ∈ {power, area, balanced, speed}`, NL constraints, target PDK.

**Outputs.**
- `UnifiedDatabase` with: `modules`, `signals`, `ports`, `clock_domains`, `fsms`, `dataflow`, `controlflow`, `health_check`.
- `ConstraintManager` carrying user goals.
- Foundation report: dialect, parse method (Pyverilog vs regex fallback), per-file status.

**Agents / tools.**
- `foundation/foundation_orchestrator.py:build_foundation()` (entry).
- `foundation/design_database.py` (AST + dataflow + controlflow).
- `foundation/dialect_detector.py` + `foundation/sv_converter.py` (SV handling via `sv2v`).
- `foundation/{sdc,vcd}_parser.py`.
- `foundation/fsm_extractor.py`.
- `foundation/design_enricher.py` + `foundation/design_metrics.py`.
- `foundation/query_interface.py` (downstream API).
- `foundation/tool_integration.py` (iverilog / Verilator / Yosys availability checks).

**Old files that map here.** Every file under `foundation/`. `core/project_context.py`. `cli.py` intake path. `shared/constraints.py`.

**New files needed (later).** `foundation/types.py` with typed `UnifiedDatabase` schema (dataclass). `foundation/serialize.py` for save/load. `foundation/sv_preelab.py` for hardened SV pre-elaboration.

**Artifacts produced.** `artifacts/foundation/{db.json, db.pkl, parse_report.md, dialect.json, fsm_extracted.json, sdc_parsed.json, vcd_summary.json}`.

**Tests / evals needed.**
- Unit: typed contract round-trip; per-file parse fallback; dialect classification.
- Integration: full Foundation on the FSM cohort (100), picorv32 (1), ibex (1).
- Real RTL: picorv32 + ibex must produce non-empty `modules`, `clocks`, `fsms`.
- Negative: malformed Verilog → graceful regex fallback or `UNDETERMINED` report (not a crash).
- Reproducibility: same input → byte-identical `db.json` (modulo timestamps).
- Coverage of the eight metrics is **N/A** here (Foundation is not a verdict-producing stage).

**Failure modes.**
- `sv2v` not on `$PATH` → SV path fails; surface as `FoundationError(reason="sv2v_missing")`.
- Pyverilog LALR fails → regex fallback kicks in; surface in `parse_report.md`.
- ibex (deep SV) → some files fail pre-elab → record failed-file list in `parse_report.md` and continue with what parsed.
- Multi-top ambiguous → record top candidates, do not pick silently.

**Done criteria.** All input files have a parse status (success / fallback / failed). `UnifiedDatabase.health_check()` returns non-empty. At least one top-module candidate found.

**Do not claim yet.** "Foundation handles arbitrary SV" — it handles the SV subset that `sv2v` converts plus the Verilog-2001 subset Pyverilog parses. Quantify on the ibex run.

---

## Stage 1 — Healing

**Goal.** Repair broken RTL so all three reference tools (iverilog, Verilator, Yosys) agree it is clean, **without changing the design intent**.

**Inputs.**
- RTL path (or `UnifiedDatabase` + healed-file map from a prior iteration).
- `UnifiedDatabase` from Stage 0.
- Optional user-supplied testbench.
- Memory advisory (Tier 0 + Tier 1; optional Tier 2 KG).

**Outputs.**
- Healed RTL (same set of files, modified in-place semantically; original preserved).
- `Stage1Result` with: per-iteration log, errors-fixed list, errors-remaining list, KG writeback events, FEC verdict (when applicable).

**Agents / tools.**
- `agents/stage1_healing/stage1_orchestrator.py` — loop driver.
- `agents/stage1_healing/ultimate_designer_agent.py` — intent inference.
- `agents/stage1_healing/ultimate_verifier_agent.py` — iverilog + Verilator + Yosys.
- `agents/stage1_healing/ultimate_reasoner_agent.py` — error → signal → root cause.
- `agents/stage1_healing/ultimate_healer_agent.py` — 5 strategies.
- `shared/validation.py` — compile-check gate on output.
- `shared/formal_equivalence.py` — **FEC gate against original** (NEW work for this stage).
- `kg/auto_updater.py` — KG writeback.

**Old files that map here.** All `agents/stage1_healing/`. Legacy duplicates `{designer,verifier,reasoner,healer}_agent.py` slated for `DELETE_LATER` once `ultimate_*` ownership is sole.

**New files needed.** `shared/fec_gate.py` — wraps `formal_equivalence` with the policy "if original existed and intent does not allow behavior change, require `EQUIVALENT`; otherwise advisory". `agents/stage1_healing/cex_feedback.py` — formats a FEC counterexample as the next healer prompt.

**Artifacts produced.** `artifacts/stage1/{iterations/<i>.json, healed_rtl/*.v, fec_verdicts.json, cost.json}`.

**Tests / evals needed.**
- Unit: each of 5 strategies on a minimal fixture.
- Integration: golden_tests/test_01..18 (target ≥ 14/18).
- Real RTL: mutation_seeder × FSM cohort with a **fixed seeder** (today bug).
- Negative: an unrecoverable design — Stage 1 must surface `UNDETERMINED` (not loop forever).
- Eight metrics: false-safe rate (healed RTL that is not equivalent to original); false-unsafe; undetermined; timeout; CEX-extraction-on-revert; reproducibility; mean + p95 runtime.

**Failure modes.**
- LLM API down → fall back to rule-based fixer.
- Healer enters loop (same fix proposed twice) → break via `PREVIOUS_ATTEMPTS_WINDOW`.
- Verilator lint mis-counted as remaining errors (current bug).
- FEC times out → return `UNDETERMINED`, do not collapse to `EQUIVALENT`.

**Done criteria.** All three tools report no errors AND (when intent and an original both exist) FEC reports `EQUIVALENT`.

**Do not claim yet.** "Stage 1 heals any RTL" — measure on real cohorts before claiming.

---

## Stage 2 — Verification

**Goal.** Detect clock-domain crossings (and auto-fix the trivial cases), generate a coverage-targeted testbench from intent, simulate, and iterate until coverage target or budget reached.

**Inputs.**
- Healed RTL from Stage 1.
- `UnifiedDatabase`.
- `target_coverage` (default 85 %).
- Optional user testbench.

**Outputs.**
- `Stage2Result` with: CDC violations + auto-fixes, testbench code, simulation result, coverage data (per `case` transition for FSM designs; statement coverage otherwise).
- Generated testbench.

**Agents / tools.**
- `agents/stage2_verification/stage2_orchestrator.py`.
- `agents/stage2_verification/cdc_agent.py` — multi-clock detection + 2-FF sync insertion.
- `agents/stage2_verification/testbench_agent.py` — AI-generated testbench from intent.
- `agents/stage2_verification/simulation_agent.py` — iverilog runner.
- `agents/stage2_verification/coverage_agent.py` + `verilator_coverage.py`.

**Old files that map here.** All `agents/stage2_verification/`.

**New files needed.** `agents/stage2_verification/coverage_fix.py` — diagnose the "coverage = 0.0 universally" bug. Likely a Verilator flag propagation issue.

**Artifacts produced.** `artifacts/stage2/{cdc.json, testbench.v, sim.log, coverage.json}`.

**Tests / evals needed.**
- Unit: CDC detection on synthetic multi-clock fixture; testbench gen on a simple counter.
- Integration: full Stage 2 on FSM4 / FSM83 / FSM88 (designs that pass Stage 4) — expect non-zero coverage.
- Real RTL: picorv32 testbench gen + sim.
- Negative: testbench that triggers an assertion → simulation result records the failure.
- Eight metrics: as above, with CEX = "uncovered transition list".

**Failure modes.**
- Verilator coverage flag mismatch → 0.0 coverage (current bug).
- AI testbench compiles but fails to drive design → flagged as `testbench_invalid`.
- CDC auto-fix changes intent → FEC rejects.

**Done criteria.** Compile-clean testbench, sim runs to completion or hits an assertion (which is logged), coverage ≥ target OR budget exhausted (in which case `partial_coverage` is recorded).

**Do not claim yet.** Coverage numbers. They are zero today.

---

## Stage 3 — Optimization

**Goal.** Reduce power and area while preserving behavior. Each transform passes through a **FEC hard gate**; failures revert. Counterexamples feed the next attempt (NEW work — not wired today).

**Inputs.**
- Verified RTL from Stage 2.
- `UnifiedDatabase`.
- `target_freq_mhz`, `optimize_power`, `optimize_area`, `priority`.

**Outputs.**
- `Stage3Result` with: optimized RTL, baseline + optimized Yosys metrics (cells / DFF / combinational / area), FEC verdict per technique, per-technique reductions, project_files map (for multi-file).

**Agents / tools.**
- `agents/stage3_optimization/stage3_orchestrator.py`.
- `agents/stage3_optimization/power_optimizer.py` (5 techniques).
- `agents/stage3_optimization/area_optimizer.py` (6 techniques).
- `agents/stage3_optimization/ast_analyzer.py` (CSE candidates).
- `agents/stage3_optimization/synthesis.py` (Yosys wrapper).
- `agents/stage3_optimization/tech_library.py` (FreePDK45 cells).
- `shared/formal_equivalence.py` — gate after every technique.

**Old files that map here.** All `agents/stage3_optimization/`.

**New files needed.** `agents/stage3_optimization/module_splice.py` — replace `_split_modules()` (off-by-one). `agents/stage3_optimization/cex_replay.py` — CEX → re-prompt for the next attempt.

**Artifacts produced.** `artifacts/stage3/{baseline_synth.json, technique_<n>_attempt_<m>.json, optimized_rtl/*.v, fec_verdicts.json, cost.json}`.

**Tests / evals needed.**
- Unit: each technique on a minimal fixture.
- Integration: FSM cohort with measured before/after deltas.
- Real RTL: picorv32 with `_split_modules()` fixed — measure real before/after.
- Negative: a transform that drops a register — must be caught by FEC.
- Eight metrics: false-safe rate on the FEC gate (target 0); reduction-per-technique; cost.

**Failure modes.**
- Module splice off-by-one (current bug).
- AI proposes a transform that compiles but is not equivalent → FEC reverts.
- FEC times out → revert.

**Done criteria.** Compile-clean optimized RTL with FEC `EQUIVALENT` against verified-in. Measured before/after metrics.

**Do not claim yet.** Per-technique % reduction targets. Today reductions are ~0 on picorv32. Quantify after the splice fix.

---

## Gate T — Timing analysis

**Goal.** Synthesize at the target PDK + run OpenSTA. Produce a netlist and SDC that Stage 4 reuses. Surface WNS / TNS / freq / critical-path.

**Inputs.** Optimized RTL, target frequency, PDK, clock name (auto-detected if not given), optional user SDC.

**Outputs.** `TimingResult` with `wns_ns`, `tns_ns`, `achieved_freq_mhz`, `num_cells`, `clock_name`, `netlist_path`, `sdc_path`, `timing_passed`.

**Agents / tools.** `agents/timing/timing_agent.py`.

**Old files that map here.** `agents/timing/timing_agent.py`. Clock-name detection in `orchestrator/pipeline_orchestrator.py:_detect_clock_name`.

**New files needed.** `agents/timing/multi_corner.py` (later — slow / fast corners). `agents/timing/cleanup.py` for stale `WNS=0` reports.

**Artifacts produced.** `artifacts/timing/{synth.v, constraints.sdc, sta.log, timing.json}`.

**Tests / evals needed.**
- Integration: FSM cohort + picorv32 + ibex. Compare to baseline OpenROAD without our pipeline.
- Negative: an SDC with an unreachable target → `TimingResult.timing_passed=False` with a clear reason.

**Failure modes.** Docker not available; PDK liberty file missing; clock name wrong.

**Done criteria.** STA ran to completion; `wns_ns` is meaningful (or surfaced as `unmeasured` for sub-cell designs).

**Do not claim yet.** WNS / freq for designs not in the cohort.

---

## Stage 4 — Physical design

**Goal.** Take the synth netlist + SDC and drive OpenROAD through floorplan → place → CTS → route → GDS. Magic DRC. Netgen LVS. Heal on failures (up to 3 iterations).

**Inputs.** Synthesized netlist, SDC, top-module, PDK, target frequency.

**Outputs.** `Stage4Result` with `gds_file`, `def_file`, `synthesis_passed`, `timing_passed`, `drc_clean`, `lvs_clean`, `num_cells`, healing-loop log, `user_decisions_needed` (when escalating).

**Agents / tools.**
- `agents/stage4_physical/stage4_orchestrator.py`.
- `agents/stage4_physical/openroad_client.py` (Docker driver).
- `agents/stage4_physical/{physical_reasoner_agent,physical_healer_agent}.py`.
- `agents/stage4_physical/drc_agent.py` (Magic).
- `agents/stage4_physical/lvs_agent.py` (netgen).
- `core/pdk_config.py` (per-PDK paths + cells + flow).

**Old files that map here.** All `agents/stage4_physical/`. `core/pdk_config.py`.

**New files needed.** `agents/stage4_physical/linux_real_drc_lvs.py` — Linux path that does NOT skip on timeout. `core/pdk_install.py` — reproducible PDK install script for gf180mcu / asap7.

**Artifacts produced.** `artifacts/stage4/{synth.v, post_route_sta.log, floorplan.def, place.def, cts.def, route.def, design.gds, drc.rpt, lvs.rpt, healing_log.json}`.

**Tests / evals needed.**
- Integration: FSM cohort tape-out (today: 8 attempted, 3 succeed). Increase pass rate.
- Real RTL: picorv32 attempt with explicit failure boundary (we expect this to surface real issues; that's fine).
- Negative: an unsynthesizable RTL → `synthesis_passed=False` with a reason.
- Multi-PDK: same FSM tape-out under sky130hd + gf180mcu.

**Failure modes.** Docker not running; PDK not installed; routing congestion → healer reduces target freq; DRC fails → healer adjusts spacing rules; LVS fails → flagged as design bug not PD bug.

**Done criteria.** `success=True` requires: synthesis_passed ∧ timing_passed ∧ drc_clean ∧ lvs_clean ∧ `gds_file` exists.

**Do not claim yet.** "Tape-out-ready on any design." Quantify per-design.

---

## Gate F — Pipeline-cumulative FEC

**Goal.** Cross-cutting end-to-end check: `RTL_in` vs `RTL_out_after_S3` (post-optimization) must be `EQUIVALENT` (under intent-allows-behavior-change policy). Recorded once per run.

**Inputs.** Original RTL, final-optimized RTL, intent policy ("allow_behavior_change=False" by default).

**Outputs.** `PipelineFECResult` recorded in the artifact bundle. If `UNDETERMINED`, the bundle marks the run as "not product-ready".

**Agents / tools.** `shared/formal_equivalence.py`.

**New files needed.** `shared/pipeline_fec.py` — orchestrates the end-to-end check.

**Failure modes.** `UNDETERMINED` is acceptable. False `EQUIVALENT` is fatal.

**Done criteria.** The bundle has a pipeline FEC verdict line.

---

## Stage contracts (typed)

The orchestrator passes typed dataclasses between stages. Today these are loose (`PipelineResult.stage1: Stage1Result`); the reset proposes:

```python
# pseudo-types, not implementation
@dataclass
class StageInputs:
    project: Project
    db: UnifiedDatabase
    constraints: ConstraintManager
    memory: MemoryLayer
    budget: Budget                 # wall-clock + tokens

@dataclass
class StageOutputs:
    rtl: dict[str, str]            # name → code
    verdict: Verdict               # OK | NOT_OK | UNDETERMINED | TIMEOUT
    fec_against_input: FECVerdict  # gate result
    metrics: dict[str, Any]
    artifacts: ArtifactRefs        # paths under runs/<task>/artifacts/<stage>/
    cost: CostReport
    cex: Optional[Counterexample]
```

Lock these contracts as the **first implementation task** after this reset. Then every stage rewrite, every memory rewrite, and every output-bundle rewrite slots into them without breaking the pipeline.

---

## Cross-cutting carries

These flow through every stage:

- **`shared/constraints.ConstraintManager`** — user intent + SDC + VCD + NL + targets.
- **`shared/cost_tracker.CostTracker`** — per-stage token + USD.
- **`shared/formal_equivalence`** — FEC primitive callable from every stage.
- **`MemoryLayer`** — Tier 0 (per-run JSON) + Tier 1 (per-repo SQLite) + Tier 2 (optional Neo4j).
- **`artifact bundle`** — under `runs/<task>/artifacts/<stage>/`.
- **`Budget`** — wall-clock + token cap per stage; honored by every agent.

---

## Pipeline-level failure modes

| Failure | Where | Surfaced as | Recovery |
|---|---|---|---|
| Foundation crash | Stage 0 | `result.errors += "Foundation: <e>"` | Hard fail; no retry. |
| Stage 1 stuck | S1 outer loop | `s1.remaining_errors > 0` after budget | Continue to S2 with warning OR abort if critical/high severity. |
| Stage 3 breaks compile | quick-reverify | `recheck.compile_ok=False` | Outer healing loop: re-enter Stage 1 (≤ 3 times). |
| Optimization no gain | Stage 3 | `reduction=0` | Accept (compile-clean is the floor). |
| Timing fails | Gate T | `timing_passed=False` | Stage 4 healer reduces target freq. |
| Stage 4 routing congestion | S4 | `routing_failed` | Healer adjusts floorplan / target freq. |
| DRC fails | S4 | `drc_clean=False` | Healer adjusts spacing constraints. |
| LVS fails | S4 | `lvs_clean=False` | Design bug — escalate to user. |
| Docker not available | S4 / timing | `Stage4 skipped` | Pipeline returns partial result. |
| Pipeline FEC `UNDETERMINED` | Gate F | bundle marks "not product-ready" | Continue to writeout; user decides. |
| Pipeline FEC `NOT_EQUIVALENT` | Gate F | bundle marks "FAIL"; CEX attached | Hard fail. |

---

## Pipeline done criteria (full success)

A run is **product-ready** iff:

1. `foundation_ok=True`.
2. `s1.remaining_errors=0` AND (when applicable) `s1.fec_against_original=EQUIVALENT`.
3. `s2.compile_ok=True` AND `s2.coverage ≥ target` (or budget-exhausted with `partial_coverage` flag).
4. `s3.compile_ok=True` AND every `s3.fec_verdict=EQUIVALENT`.
5. `timing.timing_passed=True`.
6. `s4.synthesis_passed ∧ s4.timing_passed ∧ s4.drc_clean ∧ s4.lvs_clean ∧ exists(s4.gds_file)`.
7. `gate_f_fec.verdict=EQUIVALENT`.
8. `bundle/claim_boundaries.md` exists and is consistent with the metrics.
9. `bundle/reproducer.sh` reproduces the same `results.json` byte-for-byte (modulo timestamps).

Anything short of all 9 → **not product-ready**, surfaced in `RESULTS.md`'s verdict line.
