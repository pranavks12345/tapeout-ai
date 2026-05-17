# subsystem_map.md — Deep stage-by-stage technical audit

**Run.** `runs/deep_stage_technical_audit/` (planning/audit only).
**Date.** 2026-05-13.
**Commit at start.** `f7f1b73` (branch `b9-followup-2-strict-timeout`).
**Direction.** RTL-AUTOPILOT (RTL-to-GDSII autopilot). See [CLAUDE.md](../../../CLAUDE.md), [docs/RTL_TO_GDSII_PIPELINE.md](../../../docs/RTL_TO_GDSII_PIPELINE.md).
**Companion CSV.** [subsystem_matrix.csv](subsystem_matrix.csv).

Every claim here is anchored to a path, a benchmark JSON, or a doc that was read end-to-end by this audit. Numbers come from the checked-in run logs (no estimates).

---

## How to read this map

For each subsystem:

- **Code locus.** Real file paths.
- **Main classes / functions.** What the code calls itself.
- **Current purpose.** What it actually does today.
- **Maturity.** `WORKING` (load-bearing, exercised), `PARTIAL` (works on some inputs, broken on others), `SCAFFOLD` (placeholder), `BROKEN` (silently produces wrong answers), `UNKNOWN`.
- **Evidence works.** Pointer to a run / test / benchmark.
- **Evidence fails.** Pointer to a counter-example.
- **Tests covering it.** What is checked in.
- **Missing tests.** What is not.
- **Dependencies.** Other subsystems it touches.
- **Biggest blocker.** The single thing stopping it from being product-ready.
- **Next fix.** The smallest action that moves it forward.
- **Priority.** P0 (load-bearing for next demo), P1 (load-bearing for next week), P2 (later).

Hard rules from [CLAUDE.md](../../../CLAUDE.md) §4 — do not break:
- **No silent deletes.** No file is removed by this audit.
- **No implementation edits** outside `docs/` + `runs/deep_stage_technical_audit/`.
- **False `EQUIVALENT` is fatal.** Where the engine surfaces `EQUIVALENT` cleanly today, we describe it but do not weaken.

---

## 1 — Foundation / RTL intake (Stage 0)

- **Code locus.** [foundation/](../../../foundation/), [cli.py](../../../cli.py), [core/project_context.py](../../../core/project_context.py), [core/project_manager.py](../../../core/project_manager.py).
- **Main symbols.** `FoundationOrchestrator.build_foundation()` ([foundation/foundation_orchestrator.py:53](../../../foundation/foundation_orchestrator.py)), `DesignDatabase`, `UnifiedDatabase` ([foundation/design_database.py](../../../foundation/design_database.py)), `DialectDetector`, `SVConverter`, `SDCParser`, `VCDParser`, `FSMExtractor`, `DesignEnricher`, `DesignMetrics`, `UnifiedQuery`, `ProjectBundle`, `ConstraintValidator`, `tool_integration.run_iverilog/run_verilator/run_yosys`.
- **Current purpose.** Single canonical input layer: ingest RTL files (+ SDC + VCD + user intent) → produce a `UnifiedDatabase` every downstream stage queries.
- **Maturity.** `WORKING` on Verilog-2001 + `sv2v`-able SV. `PARTIAL` on deep SV (ibex).
- **Evidence works.** picorv32 (3,049 LOC, 8 modules, 2 clocks, 2 FSMs) parses in **2.03 s** with all fields populated — see [benchmarks/results/picorv32_20260416_012534.json](../../../benchmarks/results/picorv32_20260416_012534.json) `stages.foundation.duration_s=2.03`. 99/100 NYU FSMs parse without crash ([benchmarks/results/fsm_baseline/](../../../benchmarks/results/fsm_baseline/), 103 subdirs).
- **Evidence fails.** Some `summary_*.json` files show `synth_cells=0` on FSM4 / 2013_q2bfsm.v inside the full-pipeline run ([benchmarks/results/fsm_full_pipeline/summary_1778545889.json](../../../benchmarks/results/fsm_full_pipeline/summary_1778545889.json)) — indicates downstream re-synthesis of the Foundation output can yield zero cells (an interaction with Stage 3 / Yosys per-module mode, not Foundation itself).
- **Tests covering it.** No dedicated unit test suite for `UnifiedDatabase`. [tests/integration/test_sv_real_rtl*.py](../../../tests/integration/) exercise FEC through Foundation indirectly. `tests/unit/` has zero foundation-specific tests.
- **Missing tests.** Typed schema round-trip; per-file parse-fallback regression; FSM extractor on anonymous-state cohort; SV pre-elab cohort; multi-top resolution; ibex per-file pass/fail manifest.
- **Dependencies.** `pyverilog` (LALR + regex), `sv2v` (subprocess), `subprocess` to `iverilog`/`verilator`/`yosys` for tool-availability checks.
- **Biggest blocker.** No typed `UnifiedDatabase` schema; no `save/load` so downstream stages can't reuse the parse on resume / cross-run. SV pre-elab fragile on ibex.
- **Next fix.** Lock the typed `UnifiedDatabase` schema (`foundation/types.py`) + add `serialize.py` round-trip + a contract test on picorv32. This unblocks the orchestrator's `RunState`.
- **Priority.** **P0** — every other stage's contract depends on this.

---

## 2 — UnifiedDatabase (Stage 0 query API)

- **Code locus.** [foundation/design_database.py](../../../foundation/design_database.py) (1,197 LOC), [foundation/query_interface.py](../../../foundation/query_interface.py) (506 LOC).
- **Main symbols.** `UnifiedDatabase` (class held by `FoundationOrchestrator._create_unified_interface()`), `Module`, `Signal`, `Port`, `ClockDomain`, `UnifiedQuery`, `get_all_signals()`, `get_modules()`, `get_clock_domains()`, `get_fsms()`, `get_top_module()`, `health_check()`.
- **Current purpose.** The single read API every downstream stage hits (instead of re-parsing).
- **Maturity.** `WORKING`. `PARTIAL` schema discipline.
- **Evidence works.** Used by Stage 1 verifier (`_ast_design_checks`), Stage 2 CDC, Stage 3 power/area opportunity finders, Stage 3 `_extract_module_containing_signal`. picorv32 returns the expected counts. Stage 3 `find_clock_gating` / `find_operand_isolation` / `find_glitch_reduction` all iterate `db.get_all_signals()` successfully.
- **Evidence fails.** No structural typing — every consumer hand-rolls field access (`getattr(sig, 'drivers', [])`, `sig.switching_activity if sig.switching_activity > 0 else 0.1`). Metrics inconsistencies between `design_enricher.py` and `design_metrics.py` cited in [docs/SYSTEM_STATE.md](../../../docs/SYSTEM_STATE.md).
- **Tests covering it.** None directly.
- **Missing tests.** A `tests/unit/test_unified_db_contract.py` that pins: `top_module`, `modules`, `signals`, `clocks`, `fsms`, `dataflow`, `controlflow`, `health_check` for picorv32 + FSM4 + ibex (where applicable).
- **Dependencies.** `pyverilog` AST, `design_enricher`, `fsm_extractor`, `design_metrics`.
- **Biggest blocker.** No typed contract; impossible to detect schema drift today.
- **Next fix.** Same as Foundation §1 — typed schema + contract tests.
- **Priority.** **P0**.

---

## 3 — ConstraintManager (cross-cutting user intent)

- **Code locus.** [shared/constraints.py](../../../shared/constraints.py) (798 LOC), [shared/context_injection.py](../../../shared/context_injection.py).
- **Main symbols.** `ConstraintManager` (class), `safe_call_with_context()`.
- **Current purpose.** Carry user goals (`target_freq_mhz`, `optimize_power`, `optimize_area`, `priority`, NL constraints, SDC, VCD) through every stage in one object.
- **Maturity.** `WORKING`.
- **Evidence works.** [orchestrator/pipeline_orchestrator.py:514](../../../orchestrator/pipeline_orchestrator.py) `_run_stage1` calls `safe_call_with_context(...)` with the constraint manager. Stage 3 receives `optimize_power=True`, `optimize_area=True`, `priority="power"`.
- **Evidence fails.** —
- **Tests covering it.** None (covered indirectly).
- **Missing tests.** Round-trip CLI flag → ConstraintManager → per-stage observable parameter (≥1 assertion per stage).
- **Dependencies.** SDC parser, VCD parser, `shared/config`.
- **Biggest blocker.** No persistence — a resumed run rebuilds the manager from CLI flags every time.
- **Next fix.** Serialize `ConstraintManager` into `runs/<task>/state.json` so resume is deterministic.
- **Priority.** **P1**.

---

## 4 — SystemVerilog frontend / sv2v / dialect handling

- **Code locus.** [foundation/dialect_detector.py](../../../foundation/dialect_detector.py) (327 LOC), [foundation/sv_converter.py](../../../foundation/sv_converter.py) (379 LOC), `sv_features_used()` (called from `foundation_orchestrator._verify_parse_completeness_paths`).
- **Main symbols.** `DialectDetector`, `SVConverter` (subprocess wrapper for `sv2v`).
- **Current purpose.** Classify Verilog-2001 vs SV; route SV through `sv2v` before Pyverilog / Yosys.
- **Maturity.** `WORKING` on B3 cohort + simple SV. `PARTIAL` on deep SV (ibex). `sv2v` is installed (`/opt/homebrew/bin/sv2v`).
- **Evidence works.** `runs/b3_sv_audit/`, `runs/b3b_sv_integration/`, `runs/b3c_sv_production/`, `runs/b3d_real_rtl_benchmark/`, `runs/b3e_deeper_sv_benchmark/` are the B3-series runs that demoed SV cohort.
- **Evidence fails.** ibex (lowRISC SystemVerilog) not yet end-to-end through Foundation ([CLAUDE.md](../../../CLAUDE.md) §2). `_verify_parse_completeness_paths` checks for residual SV features after sv2v but does not surface them as `FoundationError`.
- **Tests covering it.** [tests/integration/test_sv_real_rtl.py](../../../tests/integration/test_sv_real_rtl.py), [test_sv_real_rtl_benchmark.py](../../../tests/integration/test_sv_real_rtl_benchmark.py), [test_sv_b3e_deeper_benchmark.py](../../../tests/integration/test_sv_b3e_deeper_benchmark.py) — all FEC-flavored.
- **Missing tests.** ibex per-file parse status manifest; sv2v version pin assertion; failed-pre-elab cohort.
- **Dependencies.** `sv2v` binary; `pyverilog`.
- **Biggest blocker.** ibex pre-elab fragility.
- **Next fix.** `foundation/sv_preelab.py` (NEW) that records per-file pre-elab status + surfaces `FoundationError(reason="sv2v_failed", file=…)` without dropping the rest of the bundle.
- **Priority.** **P1** (gates ibex end-to-end attempt — roadmap task 21).

---

## 5 — FEC / formal equivalence (cross-cutting gate)

- **Code locus.** [shared/formal_equivalence.py](../../../shared/formal_equivalence.py) (1,936 LOC).
- **Main symbols.** `formal_equivalence_check()`, `FECStatus.{EQUIVALENT,NOT_EQUIVALENT,UNDETERMINED,ERROR,SKIPPED}`, `FECMethod.{EQUIV_FLOW,MITER_SAT,COMBINED,NONE}`, `CounterExample`, `FECResult`, `_discover_modules`, `_resolve_module`, `_build_equiv_script`, `_build_miter_script`, `_parse_equiv_status`, `_parse_miter_sat`, `yosys_available`. B9 contract encoded throughout (see comments §"B9 follow-up", §"BMC — which is unsound for sequential designs (see B9)").
- **Current purpose.** The pipeline's strongest deterministic gate. Two-method cascade (equiv flow + miter+SAT) with `clk2fflogic` for sequential. Bias toward `UNDETERMINED` over false `EQUIVALENT`.
- **Maturity.** `WORKING`. Strongest single asset in the repo.
- **Evidence works.** 84-test unit suite [tests/unit/test_formal_equivalence.py](../../../tests/unit/test_formal_equivalence.py) (per CLAUDE.md). B3D / B3E / B9 audit runs ([runs/b3d_real_rtl_benchmark/](../../../runs/b3d_real_rtl_benchmark/), [runs/b3e_deeper_sv_benchmark/](../../../runs/b3e_deeper_sv_benchmark/), [runs/b9_fec_soundness_audit/](../../../runs/b9_fec_soundness_audit/), [runs/b9_followup_picorv32/](../../../runs/b9_followup_picorv32/), [runs/b9_followup_2_strict_timeout/](../../../runs/b9_followup_2_strict_timeout/)). Mutation seeder run `mutation_run_1777181694.json` shows 4 of 15 mutations correctly returned `NOT_EQUIVALENT` ([benchmarks/results/fsm_mutation/](../../../benchmarks/results/fsm_mutation/)).
- **Evidence fails.** None known. Honest `UNDETERMINED` is treated as a feature.
- **Tests covering it.** 84 unit tests + 3 integration tests (B3C/D/E SV cohort) — all FEC-flavored.
- **Missing tests.** End-to-end "pipeline-cumulative FEC" (RTL_in vs RTL_out_after_S3) test. CEX-replay regression (the CEX you returned, re-simulate, prove divergence).
- **Dependencies.** `yosys` binary (`/opt/homebrew/bin/yosys` available); `subprocess`; `foundation.sv_converter`; `foundation.dialect_detector`.
- **Biggest blocker.** Integration shape — FEC is invoked from Stage 3 today but **not from Stage 1** (Stage 1 is compile-clean only). Counterexamples are extracted but not piped back into healer prompts.
- **Next fix.** `shared/fec_gate.py` (NEW) that wraps `formal_equivalence_check` with policy "if original RTL existed and intent does not allow behavior change → require `EQUIVALENT`; otherwise advisory". Used by Stage 1 first.
- **Priority.** **P0** for the Stage 1 wiring; the engine itself is already P0-done.

---

## 6 — Stage 1 Healing

- **Code locus.** [agents/stage1_healing/](../../../agents/stage1_healing/) (8 files, ~6,676 LOC including duplicates).
- **Main symbols.**
  - `Stage1Orchestrator.run()` ([stage1_orchestrator.py:300](../../../agents/stage1_healing/stage1_orchestrator.py)) — outer loop, max 5 iterations.
  - `UltimateDesignerAgent` ([ultimate_designer_agent.py](../../../agents/stage1_healing/ultimate_designer_agent.py)) — intent inference.
  - `UltimateVerifierAgent.verify()` ([ultimate_verifier_agent.py:172](../../../agents/stage1_healing/ultimate_verifier_agent.py)) — iverilog + Verilator + Yosys lint.
  - `UltimateReasonerAgent` — error → signal → root cause.
  - `UltimateHealerAgent` + 5 strategies (`DIRECT`, `KG_PATTERN`, `TARGETED`, `REWRITE`, `LAST_RESORT`) + `PREVIOUS_ATTEMPTS_WINDOW`.
  - `RuleBasedFixer` (`_fix_missing_semicolons`, `_fix_undeclared_signal`, `_fix_begin_end`).
  - **Legacy duplicates** (not imported): `designer_agent.py`, `verifier_agent.py`, `reasoner_agent.py`, `healer_agent.py`.
- **Current purpose.** Make all three reference tools (iverilog, Verilator, Yosys) agree the RTL is clean. AI loop + rule-based fallback. KG advisory via `utils/neo4j_client.py`.
- **Maturity.** `PARTIAL`. Works on simple bugs; **not FEC-gated against the original**.
- **Evidence works.** 6/9 golden tests pass per [CLAUDE.md](../../../CLAUDE.md). Healer-window unit test in [tests/unit/test_healer_window.py](../../../tests/unit/test_healer_window.py). Mutation seeder `mutation_run_1777181694.json` shows 7/15 `verified_equivalent` ([benchmarks/results/fsm_mutation/](../../../benchmarks/results/fsm_mutation/)) — Stage 1 healed and FEC confirmed.
- **Evidence fails.** Same run shows 4/15 `fec_not_equivalent` (Stage 1 produced compile-clean code that FEC rejected — **this is exactly the case the missing FEC gate would prevent shipping**) and 4/15 `mutation_not_applicable` (mutation seeder failed to apply, not Stage 1). [benchmarks/results/fsm_full_pipeline/summary_1778545889.json](../../../benchmarks/results/fsm_full_pipeline/summary_1778545889.json) shows `errors_fixed=0, errors_remaining=0` on a clean FSM — i.e. Stage 1 short-circuited when nothing to fix. [CLAUDE.md](../../../CLAUDE.md) §2 documents Verilator-lint-as-error miscount on clean RTL.
- **Tests covering it.** `test_healer_window.py` only.
- **Missing tests.** Golden tests 7–18 (12 of 18 unmeasured). Per-strategy unit fixture. FEC-against-original regression on the mutation cohort. Verifier-lint-miscount regression on clean picorv32.
- **Dependencies.** `shared/config.get_anthropic_client`, `shared/validation`, `kg/auto_updater`, `utils/neo4j_client` (hardcoded creds — security issue), `foundation/tool_integration`.
- **Biggest blocker.** **No FEC gate against original RTL.** A healed file is shipped to Stage 2 even if its behavior changed.
- **Next fix.** `shared/fec_gate.py` + wire it into `UltimateHealerAgent` evidence path. Track `fec_against_original` in `Stage1Result`. Roadmap task 8 (`s1_fec_gate_against_original`).
- **Priority.** **P0** — this is the single highest-leverage soundness fix in the pipeline.

---

## 7 — Stage 2 Verification

- **Code locus.** [agents/stage2_verification/](../../../agents/stage2_verification/) (7 files, ~2,270 LOC).
- **Main symbols.** `Stage2Orchestrator.run()` ([stage2_orchestrator.py](../../../agents/stage2_verification/stage2_orchestrator.py)), `CDCAgent`, `TestbenchAgent`, `SimulationAgent`, `CoverageAgent`, `verilator_coverage.run_verilator_coverage`.
- **Current purpose.** Detect CDC violations + insert 2-FF sync; AI testbench generation from intent; iverilog simulation; Verilator coverage; gap-targeted re-gen up to 5 iterations.
- **Maturity.** `PARTIAL`. Coverage measurement broken; CDC auto-fix not demonstrated on multi-clock real design.
- **Evidence works.** Stage 2 runs end-to-end on FSM cohort (every FSM run in `benchmarks/results/fsm_full_pipeline/` has a Stage 2 entry, `compile_ok` is implied by Stage 3 receiving the RTL).
- **Evidence fails.** [summary_1778545889.json](../../../benchmarks/results/fsm_full_pipeline/summary_1778545889.json) `stage2_verification.coverage: 0.0` and `status: fail`. Every other FSM run in the same dir shows `coverage: 0.0`. This is the Verilator coverage flag bug.
- **Tests covering it.** [tests/unit/test_cdc.py](../../../tests/unit/test_cdc.py), [test_simulation.py](../../../tests/unit/test_simulation.py), [test_testbench.py](../../../tests/unit/test_testbench.py) — small.
- **Missing tests.** Coverage fixture that asserts non-zero numbers on FSM4 / FSM83 / FSM88. CDC auto-fix verified by FEC. Negative case where testbench compiles but fails.
- **Dependencies.** `iverilog`, `verilator` (`--coverage`), `shared/config` (Anthropic), `foundation.query_interface`.
- **Biggest blocker.** Verilator coverage = 0.0 universally.
- **Next fix.** `agents/stage2_verification/coverage_fix.py` (NEW) to diagnose the flag propagation. Roadmap task 13 (`s2_coverage_real_numbers`).
- **Priority.** **P1**.

---

## 8 — Stage 3 Optimization

- **Code locus.** [agents/stage3_optimization/](../../../agents/stage3_optimization/) (6 files, ~2,331 LOC).
- **Main symbols.**
  - `Stage3Orchestrator.run()` ([stage3_orchestrator.py](../../../agents/stage3_optimization/stage3_orchestrator.py)).
  - `PowerOptimizer.optimize()` ([power_optimizer.py:269](../../../agents/stage3_optimization/power_optimizer.py)) — 5 techniques.
  - `AreaOptimizer.optimize()` ([area_optimizer.py](../../../agents/stage3_optimization/area_optimizer.py)) — 6 techniques.
  - `_split_modules()` ([power_optimizer.py:136](../../../agents/stage3_optimization/power_optimizer.py)) + `_extract_module_containing_signal()` ([power_optimizer.py:375](../../../agents/stage3_optimization/power_optimizer.py)) + the splice (`code[:start] + optimized_module + code[end:]` at [power_optimizer.py:474](../../../agents/stage3_optimization/power_optimizer.py)).
  - `ASTAnalyzer`, `run_synthesis`, `TechLibrary`.
  - FEC hard gates at [stage3_orchestrator.py:167, 218, 303](../../../agents/stage3_optimization/stage3_orchestrator.py).
- **Current purpose.** Per-module power + area transforms gated by FEC. Reverts on `NOT_EQUIVALENT` / `UNDETERMINED`.
- **Maturity.** `PARTIAL`. FEC gate works correctly. The module-splice produces ~0 % gain on picorv32 because AI-returned modules are spliced back into the file in a way that can duplicate or mis-index module boundaries.
- **Evidence works.** FEC gate refuses to ship unsound transformations: [benchmarks/results/picorv32_20260416_012534.json](../../../benchmarks/results/picorv32_20260416_012534.json) `optimization.errors: ["Power FEC: FEC FAIL: designs differ on [] (equiv_flow, 27.7s)"]` and `optimization_fec_passed: false`, `optimization_power_reduction_pct: -2.9e-06`. **The gate is doing exactly what it should** — refusing to certify the broken transform.
- **Evidence fails.** Same JSON — net optimization is essentially zero on picorv32. The splice in [power_optimizer.py:474](../../../agents/stage3_optimization/power_optimizer.py) trusts that the AI-returned `optimized_module` contains exactly one `module ... endmodule` block. If the AI returns two blocks (e.g. helper + target) the file ends up with a duplicate `module picorv32` body that Yosys then synthesizes wrong and FEC rejects. `_split_modules` ([power_optimizer.py:136-170](../../../agents/stage3_optimization/power_optimizer.py)) also uses `stripped == 'endmodule'` exact-equality, which mis-handles `endmodule : top_module` (SystemVerilog labelled endmodule) and `endmodule // comment` lines.
- **Tests covering it.** None directly (no `tests/unit/test_stage3_*` or `test_power_optimizer.py`).
- **Missing tests.** Per-technique fixture with before/after metrics. Splice unit test on a multi-module file. Negative case: a transform that drops a register → FEC must catch.
- **Dependencies.** `yosys`, `shared/formal_equivalence`, `shared/config` (Anthropic), `utils/neo4j_client` (advisory only; KG retrieval optional).
- **Biggest blocker.** Splice duplication / labelled-endmodule handling → picorv32 yields ~0 % gain.
- **Next fix.** `agents/stage3_optimization/module_splice.py` (NEW): byte-exact splice tested on a 2-module fixture, with explicit rejection of AI returns containing multiple `module X` definitions. Plus `cex_replay.py` (NEW) for FEC `NOT_EQUIVALENT` → next-attempt prompt.
- **Priority.** **P0** (the picorv32 unblocker).

---

## 9 — Timing / OpenSTA (Gate T)

- **Code locus.** [agents/timing/timing_agent.py](../../../agents/timing/timing_agent.py) (639 LOC). Clock-name detection: [orchestrator/pipeline_orchestrator.py:777](../../../orchestrator/pipeline_orchestrator.py).
- **Main symbols.** `TimingAgent.run()`, `TimingResult` (`wns_ns`, `tns_ns`, `achieved_freq_mhz`, `num_cells`, `clock_name`, `netlist_path`, `sdc_path`, `timing_passed`). Yosys synth at PDK + OpenSTA via Docker.
- **Current purpose.** Synthesise to gate-level + STA between Stage 3 and Stage 4.
- **Maturity.** `PARTIAL`. Sensible on medium designs (FSM29 shows `wns_ns=6.32`, `freq=271.7 MHz` post-synth in [benchmarks/results/fsm_full_pipeline/FSM29/metrics.json](../../../benchmarks/results/fsm_full_pipeline/FSM29/metrics.json)). Returns `wns_ns=0.0, freq=100.0, pass=True` on sub-cell designs (FSM88: 0 synth_cells), which is meaningless not "pass".
- **Evidence works.** FSM29: `timing_wns_ns=6.32`, `timing_achieved_freq_mhz=271.7`, `timing_num_cells=49`.
- **Evidence fails.** FSM88 `synth_cells=0` but `s4_timing_passed=true, s4_wns_ns=0.0, s4_achieved_freq_mhz=100.0` — a sub-cell design surfaced as "passed" timing. [summary_1778545889.json](../../../benchmarks/results/fsm_full_pipeline/summary_1778545889.json) shows `wns_ns: null, tns_ns: null, freq_mhz: 100.0, summary: "Timing: ✅ PASS | WNS=0.00ns | 100/100MHz"` — i.e. `null` WNS rendered as `0.0` in the summary.
- **Tests covering it.** None.
- **Missing tests.** Sub-cell design → `wns_ns=unmeasurable` (not `0.0`). Negative SDC → `timing_passed=False`. Multi-clock SDC.
- **Dependencies.** `yosys`, `docker`, OpenSTA image, PDK liberty file.
- **Biggest blocker.** `wns_ns=0` masquerading as "pass" on designs Yosys couldn't synthesize.
- **Next fix.** Roadmap task 22 (`timing_sanity_tiny_designs`) — surface `wns_ns=null, timing_passed=None, reason="sub_cell_design"` rather than `0.0/True`.
- **Priority.** **P1**.

---

## 10 — Stage 4 Physical Design

- **Code locus.** [agents/stage4_physical/](../../../agents/stage4_physical/) (7 files + `pd_knowledge_graph/`, ~4,198 LOC).
- **Main symbols.** `Stage4Orchestrator.run()` ([stage4_orchestrator.py:188](../../../agents/stage4_physical/stage4_orchestrator.py)), `OpenROADClient` ([openroad_client.py](../../../agents/stage4_physical/openroad_client.py), 1,332 LOC), `PhysicalReasonerAgent`, `PhysicalHealerAgent`, `DRCAgent`, `LVSAgent`. `Stage4Result.{synthesis_passed, timing_passed, drc_clean, lvs_match, gds_file, num_cells, healing_iterations}`. Healing up to 3 iterations. `core/pdk_config.py` parameterises 5 PDKs (sky130hd, gf180mcu, asap7, ihp_sg13g2, freepdk45).
- **Current purpose.** Synth → floorplan → place → CTS → route → GDS via Docker'd OpenROAD; DRC (Magic); LVS (netgen); heal on failure.
- **Maturity.** `PARTIAL`. End-to-end on tiny FSMs; **DRC / LVS inferred-clean on macOS**.
- **Evidence works.** FSM29 `gds_file: …/FSM29/top_module.gds` written. FSM88 `s4_num_cells=111, s4_synth_passed=True, s4_timing_passed=True` ([FSM88/metrics.json](../../../benchmarks/results/fsm_full_pipeline/FSM88/metrics.json)). 10-FSM full-pipeline run: 8 attempted, 3 fully succeed per [CLAUDE.md](../../../CLAUDE.md).
- **Evidence fails.** [stage4_orchestrator.py:310-326](../../../agents/stage4_physical/stage4_orchestrator.py): `result.drc_clean = True` is set when `pnr_had_drc_errors=False`, with the log `"DRC: CLEAN ✅ (OpenROAD built-in, Magic skipped)"`. LVS: `result.lvs_match = True` with `"LVS: MATCH ✅ (inferred from clean DRC)"`. **This is the classic false-positive: DRC/LVS clean is asserted without running Magic / netgen.** Only sky130hd is installed (per [CLAUDE.md](../../../CLAUDE.md)). picorv32 / ibex never attempted end-to-end.
- **Tests covering it.** None directly.
- **Missing tests.** Linux real-DRC fixture (known-clean GDS + known-violating GDS). Multi-PDK FSM tape-out. Negative case (unsynthesizable RTL → `synthesis_passed=False` with reason).
- **Dependencies.** `docker`, OpenROAD/Magic/netgen images, `core/pdk_config.py`, sky130hd installed.
- **Biggest blocker.** Truth policy: inferred-clean DRC/LVS is the same B9 failure mode at the physical layer — engineers will trust `drc_clean=True` without knowing Magic never ran.
- **Next fix.** Roadmap task 15 (`stage4_linux_real_drc_lvs`): default Linux runs real-DRC/LVS; macOS path surfaces `drc_clean=null, drc_reason="magic_unavailable"` rather than `True`. Plus install gf180mcu (task 16).
- **Priority.** **P1** (after Stage 1 FEC gate; same soundness class but harder to weaponise without users running on Linux).

---

## 11 — Orchestrator

- **Code locus.** [orchestrator/pipeline_orchestrator.py](../../../orchestrator/pipeline_orchestrator.py) (1,259 LOC), [orchestrator/interactive_controller.py](../../../orchestrator/interactive_controller.py) (559 LOC).
- **Main symbols.** `PipelineOrchestrator.run()` (line 205), `PipelineResult`, `_run_foundation/_run_stage1/_run_stage2/_run_stage3/_run_timing/_run_stage4`, `_quick_verify`, `_detect_clock_name`, `_checkpoint`, `_write_outputs`, outer healing loop (`for outer in range(1, max_outer_loops + 1)`).
- **Current purpose.** Sequential `Foundation → S1 → S2 → S3 → quick_verify → Timing → S4 → write_outputs` with outer healing loop (≤ 3), per-stage `user_callback`, `safe_call_with_context` wrapper, `KGAutoUpdater` shutdown in `finally`.
- **Maturity.** `WORKING` end-to-end on small designs. `PARTIAL` on retry/resume/budget/typed contracts.
- **Evidence works.** Stage chain executes on FSM cohort and picorv32 ([benchmarks/results/](../../../benchmarks/results/)).
- **Evidence fails.** No `state.json` per-stage write → no resume. No per-stage wall-clock or token budget (only `max_iterations` per stage). Errors are stringly typed (`result.errors.append("Power FEC: ...")`). Outer healing loop is bounded but not measured (no metric on how often it fires or succeeds).
- **Tests covering it.** None (`tests/integration/` is FEC-flavored only).
- **Missing tests.** `tests/integration/test_resume.py` (kill mid-run, resume). End-to-end with budget overage assertion. Outer-healing-loop fire-rate measurement.
- **Dependencies.** All five stages + foundation + shared.
- **Biggest blocker.** No `RunState` / `Budget` / `StructuredError` / `state.json` → no resume; an OpenROAD crash at 25 minutes means restarting from Foundation.
- **Next fix.** Roadmap task 1 (`pipeline_contract_lock`) — typed `StageInputs/Outputs/Record + RunState + Budget` in `shared/contracts/` (or `shared/types.py`), no behaviour change yet. Then task 6 (`orchestrator_runstate_persist`).
- **Priority.** **P0** (after the Stage 1 FEC gate; both are P0 for the next 7 days).

---

## 12 — KG / memory layer

- **Code locus.** [kg/](../../../kg/) (5 files, ~6,920 LOC) + [utils/neo4j_client.py](../../../utils/neo4j_client.py), [pd_kg_data.py](../../../pd_kg_data.py), [load_pd_knowledge_graph.py](../../../load_pd_knowledge_graph.py), [test_neo4j.py](../../../test_neo4j.py), [data/knowledge/scraped_knowledge_golden/](../../../data/knowledge/scraped_knowledge_golden/), [agents/stage4_physical/pd_knowledge_graph/](../../../agents/stage4_physical/pd_knowledge_graph/).
- **Main symbols.** `Neo4jKnowledgeGraph.find_similar_errors()` (used by Stage 1 healer + Stage 3 power optimizer), `KGAutoUpdater.record_fix() / record_fec_failure()`, `DeterministicSeeder` (40 hand-coded fix patterns), `OpenSourceMiner` (mined 1,898 fixes from 19 OSS repos), `KnowledgeScraper`.
- **Current purpose.** Advisory: 7,309 nodes / 33,712 relationships in Neo4j Aura. Healer queries before each Claude call. Auto-updater writes pipeline-verified fixes back.
- **Maturity.** `PARTIAL`. Static prior real; **closed learning loop ~1 fix** ([CLAUDE.md](../../../CLAUDE.md) §2). **Hardcoded credentials** in [utils/neo4j_client.py:21-23](../../../utils/neo4j_client.py).
- **Evidence works.** `Stage 1 healer` invokes `find_similar_errors` (referenced via `utils.neo4j_client.get_comprehensive_fix_context`). `kg.auto_updater.record_fix(fec_verified=True)` is wired post-success.
- **Evidence fails.** Pipeline-learned KG slice has ~1 fix → closed loop not productive ([docs/SYSTEM_STATE.md](../../../docs/SYSTEM_STATE.md)). `Neo4jKnowledgeGraph.__init__` hardcodes `uri="neo4j+s://e2321ce5.databases.neo4j.io"` + password — anyone who clones the repo gets DB write access.
- **Tests covering it.** [test_neo4j.py](../../../test_neo4j.py) (smoke only).
- **Missing tests.** Memory contract round-trip; retrieval-assist-rate measurement; promotion precision (re-validate a Tier 1 row's evidence verdict).
- **Dependencies.** `neo4j` driver; `.env`; `requests/bs4` (scraper); `subprocess` (miner, runs iverilog/verilator).
- **Biggest blocker.** Substrate (Neo4j-only) + hardcoded credentials + zero per-run JSON layer. The tiered model in [docs/MEMORY_KG_RAG_DESIGN.md](../../../docs/MEMORY_KG_RAG_DESIGN.md) (Tier 0 JSON → Tier 1 SQLite → optional Tier 2 Neo4j) is spec'd but not built.
- **Next fix.** Roadmap tasks 7 (`memory_tier0_jsonl`) and 11 (`memory_tier1_sqlite`), and a dedicated `memory_credential_rotation` task to externalise Neo4j creds to `.env` (not done here — `utils/` is forbidden in this audit).
- **Priority.** **P1** (Tier 0 JSON layer first; credentials rotation in a separate dedicated task since it touches `utils/`).

---

## 13 — RAG / retrieval

- **Code locus.** No dedicated RAG code. [agents/stage1_healing/ultimate_healer_agent.py](../../../agents/stage1_healing/ultimate_healer_agent.py) + [agents/stage3_optimization/power_optimizer.py:481](../../../agents/stage3_optimization/power_optimizer.py) `_get_kg_context()` — both wrap `utils.neo4j_client` retrievals into prompts. There is no FAISS / Chroma / pgvector / embedding model loaded anywhere in the repo.
- **Main symbols.** `_get_kg_context` (power_optimizer), `find_similar_errors` (neo4j_client).
- **Current purpose.** What the codebase calls "RAG" is KG-keyword retrieval injected into LLM prompts.
- **Maturity.** `PARTIAL`. Works but is not vector RAG.
- **Evidence works.** `_get_kg_context` returns up-to-2 examples; tested informally via Stage 3 power runs.
- **Evidence fails.** Retrieval-assist-rate never measured. No labelled cohort.
- **Tests covering it.** None.
- **Missing tests.** Retrieval-assist-rate baseline; recall@k.
- **Dependencies.** `utils/neo4j_client.py`.
- **Biggest blocker.** No retrieval contract. Per [docs/MEMORY_KG_RAG_DESIGN.md](../../../docs/MEMORY_KG_RAG_DESIGN.md) §Tier 3, embedding RAG is **deferred** until Tier 1 has ≥ 1,000 evidence-verified entries and retrieval-assist-rate < 0.6.
- **Next fix.** Defer. Build Tier 0/1 first.
- **Priority.** **P3** (deferred).

---

## 14 — Dashboard / output

- **Code locus.** [dashboard.py](../../../dashboard.py) (300 LOC), [dashboard_preview.html](../../../dashboard_preview.html) (38 KB), [report_generator.py](../../../report_generator.py) (281 LOC). Output dirs: `output/`, `outputs/`, `test_output/`, plus per-task `runs/<name>/`.
- **Main symbols.** `dashboard.UploadHandler`, module-level `state = {...}` ([dashboard.py:26](../../../dashboard.py)) guarded by `threading.Lock()` ([line 34](../../../dashboard.py)), `update()` helper, `generate_report()` (jinja-free string template).
- **Current purpose.** Single-process demo UI: file upload + live progress + per-stage checkpoint UX + downloads. Per-run HTML report.
- **Maturity.** `WORKING` for demos. **Unsafe for multi-user**: module-level mutable `state`, single-process `http.server`.
- **Evidence works.** [test_output/demo_motor_ctrl/](../../../test_output/demo_motor_ctrl/) exists; [dashboard_preview.html](../../../dashboard_preview.html) renders the UX shape.
- **Evidence fails.** Three live output conventions (`output/`, `outputs/`, `test_output/`) and per-run `runs/<task>/` → no canonical bundle. `output/optimized_*_2.v` macOS Finder dups exist.
- **Tests covering it.** None.
- **Missing tests.** Bundle-structural validation (`make validate-task TASK=<name>`); per-stage manifest SHA256.
- **Dependencies.** `http.server`, `threading`, `anthropic`.
- **Biggest blocker.** No canonical artifact bundle → dashboard and CI both read different shapes.
- **Next fix.** Roadmap task 14 (`output_canonical_bundle`) — `cli.py --output` writes `runs/<run>/` only; `report_generator` reads `results.json`.
- **Priority.** **P1** (after Stage 1 FEC gate + contracts).

---

## 15 — Benchmarks / evals

- **Code locus.** [benchmarks/](../../../benchmarks/) (5 runners + `designs/` + `results/`), [golden_tests/](../../../golden_tests/) (18 test dirs), [tests/](../../../tests/) (unit + integration + fixtures).
- **Main symbols.** `benchmarks/run_benchmark.py` (generic), `run_10_fsms_full.py` (curated), `fsm_baseline.py` (Foundation × 100 FSMs), `fsm_mutation_seeder.py` (9 mutators × cohort). Designs: `fsms/` (NYU GUIDE 100 FSMs), `ibex/` (submodule), `picorv32/` (submodule). Golden: 18 buggy/fixed Verilog pairs.
- **Current purpose.** Foundation × 100 FSMs (`fsm_baseline.py`); full pipeline × N FSMs (`run_10_fsms_full.py`); mutation seeder (`fsm_mutation_seeder.py`).
- **Maturity.** `PARTIAL`. Foundation benchmark real; full-pipeline cohort mixed; mutation seeder previously fully broken (`not_applicable` on every row in older runs) — the latest run `mutation_run_1777181694.json` shows partial recovery (7 verified / 4 not-applicable / 4 not-equivalent / 0 undetermined out of 15 attempts).
- **Evidence works.** [benchmarks/results/fsm_baseline/](../../../benchmarks/results/fsm_baseline/) has 103 sub-dirs (Foundation passes). [picorv32_20260416_012534.json](../../../benchmarks/results/picorv32_20260416_012534.json) is a complete end-to-end record.
- **Evidence fails.** [mutation_run_1777181030.json](../../../benchmarks/results/fsm_mutation/) (a single-FSM smoke) returns 1/1 verified; later runs show that the seeder applies but Stage 1 sometimes ships behavior-changing healed code (since FEC gate not wired). `tests/integration/` is FEC-flavored only.
- **Tests covering it.** Each runner is itself a test, but no eval harness aggregates per-stage 8-metric numbers.
- **Missing tests.** A `benchmarks/run_e2e_eval.py` that emits the 8 metrics × 6 stages on a labelled cohort (roadmap task 23). Reproducibility byte-identical assertion. Cost regression.
- **Dependencies.** All stages + Foundation + FEC.
- **Biggest blocker.** No end-to-end eval harness; per-stage measurements live in different shapes.
- **Next fix.** Roadmap task 23 (`eval_harness_e2e_v1`).
- **Priority.** **P1**.

---

## 16 — Toolchain / Docker / PDK config

- **Code locus.** [core/pdk_config.py](../../../core/pdk_config.py) (689 LOC), [agents/stage4_physical/openroad_client.py](../../../agents/stage4_physical/openroad_client.py), [.env](../../../.env).
- **Main symbols.** `PDKConfig`, `get_pdk_config()`, 5 PDKs configured (sky130hd installed; gf180mcu, asap7, ihp_sg13g2, freepdk45 not installed).
- **Current purpose.** Per-PDK paths + cells + flow scripts + Docker tag references.
- **Maturity.** `WORKING` on sky130hd. `PARTIAL` overall.
- **Evidence works.** Sky130hd end-to-end on tiny FSMs.
- **Evidence fails.** No `tools.yaml` pinning Yosys / iverilog / Verilator / sv2v / OpenROAD / Magic / netgen versions. No reproducible PDK install script (only sky130hd configured manually). No `Dockerfile.dev` / `devcontainer.json` for cross-platform reproducibility.
- **Tests covering it.** None (pre-flight asserts inside agents only).
- **Missing tests.** `tests/integration/test_toolchain_smoke.py` per [docs/TOOLCHAIN_PLAN.md](../../../docs/TOOLCHAIN_PLAN.md) §"Testing strategy per tool".
- **Dependencies.** `yosys`, `iverilog`, `verilator`, `sv2v`, `docker` (all on $PATH locally).
- **Biggest blocker.** Single-PDK installed → no PDK-portability claim possible.
- **Next fix.** Roadmap task 16 (`pdk_install_gf180mcu`) + pin `tools.yaml`.
- **Priority.** **P2** (after Stage 1 FEC gate + contracts + Stage 3 splice fix).

---

## 17 — Scripts / task lifecycle

- **Code locus.** [scripts/](../../../scripts/) (7 scripts), [Makefile](../../../Makefile), [.claude/](../../../.claude/) (skills + commands + agents).
- **Main symbols.** `create_task_skeleton.py`, `validate_task_artifacts.py`, `package_task_artifacts.py`, `extract_changed_files.py`, `check_forbidden_files.py`, `task_status.py`, `bootstrap_worktree.sh`. Makefile targets `new-task`, `validate-task`, `package-task`, `forbidden-file-check`, `task-status`, `changed-files`, `bootstrap-worktree`.
- **Current purpose.** Task lifecycle binding (per [docs/TASK_LIFECYCLE.md](../../../docs/TASK_LIFECYCLE.md) + [docs/TESTING_RULES.md](../../../docs/TESTING_RULES.md)).
- **Maturity.** `WORKING`.
- **Evidence works.** This audit uses them.
- **Evidence fails.** —
- **Tests covering it.** Implicit (each script returns non-zero on failure).
- **Missing tests.** `make task-status TASK=<name>` doesn't validate that `results/results.json` matches the schema in [docs/DASHBOARD_AND_OUTPUT_PLAN.md](../../../docs/DASHBOARD_AND_OUTPUT_PLAN.md).
- **Dependencies.** Python stdlib.
- **Biggest blocker.** None.
- **Next fix.** Add schema-aware validation for `results.json` (post Phase 3 contract lock).
- **Priority.** **P2**.

---

## 18 — Legacy / orphan files

- **Code locus.** Top-level: [main.py](../../../main.py) (imports nonexistent `PerfectOrchestrator`), [verify_pipeline.py](../../../verify_pipeline.py), [run_tests.py](../../../run_tests.py), [load_pd_knowledge_graph.py](../../../load_pd_knowledge_graph.py), [pd_kg_data.py](../../../pd_kg_data.py), [test_neo4j.py](../../../test_neo4j.py), [parser.out](../../../parser.out) (2.2 MB), [parsetab.py](../../../parsetab.py) (217 KB), [temp.vvp](../../../temp.vvp), `_762_:` / `_771_:` / `_812_:` / `_816_:` zero-byte sentinels. [Extra/](../../../Extra/), [backups/](../../../backups/), [test_output/](../../../test_output/), [test_suite/](../../../test_suite/), `tests/fixtures 2/` (Finder dup). [agents/stage1_healing/{designer,verifier,reasoner,healer}_agent.py](../../../agents/stage1_healing/) — **legacy duplicates of `ultimate_*` not imported by stage1_orchestrator**.
- **Maturity.** `STALE`. All `DELETE_LATER` per [runs/original_rtl_to_gdsii_operating_system/artifacts/file_inventory.csv](../../../runs/original_rtl_to_gdsii_operating_system/artifacts/file_inventory.csv).
- **Evidence stale.** `grep -rn "PerfectOrchestrator"` → only main.py mentions it; class doesn't exist. `from agents.stage1_healing import designer_agent` is not imported by any stage orchestrator. `parser.out`/`parsetab.py` are PLY build artifacts that should be `.gitignore`d.
- **Biggest blocker.** Confusion — new contributors may extend a legacy `_agent.py` and not get loaded.
- **Next fix.** A single cleanup task (`runs/repo_cleanup_orphans_v1/`) per roadmap task 24. **Not in this audit.**
- **Priority.** **P2**.

---

## How the subsystems compose (one diagram)

```
intake (1) ─► foundation (2 + UnifiedDatabase) + ConstraintManager (3)
                │                                        │
                ▼                                        │
           SV / sv2v (4) ─ FEC engine (5) ───────────────┤
                                            advisory     │
                                            from         │
                                            KG / memory  │
                                            (12, 13)     ▼
                                                      Stage 1 Healing (6)
                                                      │   FEC gate ▲ (5) ← NOT WIRED TODAY
                                                      ▼
                                                      Stage 2 Verification (7)
                                                      │   coverage = 0 today
                                                      ▼
                                                      Stage 3 Optimization (8)
                                                      │   FEC gate ▲ (5) ✓ wired
                                                      │   splice ✗ broken on picorv32
                                                      ▼
                                                      Timing / OpenSTA (9)
                                                      │   WNS=0 on sub-cell
                                                      ▼
                                                      Stage 4 Physical (10)
                                                      │   DRC/LVS inferred ✗
                                                      ▼
                                                      Output bundle (14)
                                                      │
                                                      ▼
                                                      Dashboard (14)

   Orchestrator (11) spine     |   Memory (12 → MVP Tier 0/1 not built)
   Benchmarks / evals (15)      |   Toolchain (16)         |   Scripts (17)
   Legacy (18) — DELETE_LATER, not in this audit.
```

The single highest-leverage missing edge is the FEC gate between Stage 1 and Stage 2.

---

## Priority roll-up

| Priority | Subsystems |
|---|---|
| **P0** (this week) | 1 Foundation typed schema · 2 UnifiedDatabase contract · 5 FEC integration into S1 · 6 Stage 1 FEC gate · 8 Stage 3 splice fix + CEX replay · 11 Orchestrator typed RunState |
| **P1** (next 2 weeks) | 3 ConstraintManager persist · 4 SV pre-elab · 7 Stage 2 coverage real numbers · 9 Timing sub-cell sanity · 10 Stage 4 Linux real-DRC/LVS · 12 Memory Tier 0 / 1 · 14 Canonical output bundle · 15 Eval harness e2e |
| **P2** (later) | 16 Toolchain / 2nd PDK · 17 Lifecycle schema validation · 18 Repo cleanup (dedicated task) |
| **P3** (deferred) | 13 Embedding RAG (only after Tier 1 measured) |

The **first implementation task** must be the one that compounds the most: the typed pipeline contract (Foundation `UnifiedDatabase` schema + `StageInputs/Outputs/RunState` in `shared/`). Every other P0 reads or writes those types. See [prioritized_fix_roadmap.md](prioritized_fix_roadmap.md).
