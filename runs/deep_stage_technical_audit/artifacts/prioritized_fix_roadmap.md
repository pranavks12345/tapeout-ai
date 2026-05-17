# prioritized_fix_roadmap.md

15 ranked next implementation tasks for RTL-AUTOPILOT. Companion to [docs/STAGE_FIX_ROADMAP.md](../../../docs/STAGE_FIX_ROADMAP.md), [docs/ORIGINAL_PIPELINE_EXECUTION_ROADMAP.md](../../../docs/ORIGINAL_PIPELINE_EXECUTION_ROADMAP.md).

Each row:
- **Task** — name (matches roadmap).
- **Stage/subsystem.**
- **Why it matters.**
- **Current failure.**
- **Allowed files.**
- **Tests / evals.**
- **Expected artifact bundle.**
- **Difficulty** — LOW / MEDIUM / HIGH.
- **Dependency** — what must land before this can start.
- **Next prompt path.**

Top of list = single highest-leverage implementation task.

---

## 1. `pipeline_contract_lock` — typed cross-stage contracts

- **Subsystem.** Orchestration / cross-stage.
- **Why.** Every other P0 reads/writes these types (`RunState`, `FECGateResult`, `DRCResult`, `MemoryEvent`). Locking now compounds.
- **Current failure.** Every stage hand-rolls `getattr` / `dict.get`; no `state.json`; no resume; `result.errors` is `list[str]`.
- **Allowed files.** `shared/types.py` (NEW); `orchestrator/pipeline_orchestrator.py` (return both legacy and typed); `agents/stage<N>_*/stage<N>_orchestrator.py` (return both); `agents/timing/timing_agent.py` (return both); `tests/unit/test_pipeline_contracts.py` (NEW); `runs/pipeline_contract_lock/`.
- **Tests / evals.** Round-trip JSON for each dataclass; structural diff = 0 between legacy and typed object; reproducibility byte-identical on a smoke run.
- **Expected bundle.** `RESULTS.md` + `results/results.json` + `artifacts/typecheck.log` + `artifacts/changed_files.txt` + `artifacts/claim_boundaries.md`.
- **Difficulty.** MEDIUM (touches many files but type-only).
- **Dependency.** —
- **Next prompt.** [../prompts/pipeline_contracts_implementation_prompt.md](../prompts/pipeline_contracts_implementation_prompt.md).

---

## 2. `s1_fec_gate_against_original` — Stage 1 FEC gate

- **Subsystem.** Stage 1 + FEC.
- **Why.** The single largest soundness hole. Today Stage 1 ships compile-clean code that may have changed behaviour; the mutation cohort confirms 4/15 such ships in [benchmarks/results/fsm_mutation/mutation_run_1777181694.json](../../../benchmarks/results/fsm_mutation/).
- **Current failure.** `Stage1Result.fec_against_original` field does not exist; healer uses `shared.validation.validate_modified_verilog` (compile only).
- **Allowed files.** `shared/fec_gate.py` (NEW); `agents/stage1_healing/ultimate_healer_agent.py` (small edit); `agents/stage1_healing/stage1_orchestrator.py` (small edit — add `fec_against_original` to `Stage1Result`); `tests/integration/test_s1_fec_gate.py` (NEW); `runs/s1_fec_gate_against_original/`.
- **Tests / evals.** FSM mutation cohort with **`false_safe_rate = 0.0`**; golden cohort with `target ≥ 14/18` FEC-equivalent; picorv32 (no-op since clean) FEC `EQUIVALENT`.
- **Expected bundle.** Standard + 8 metrics in `RESULTS.md`.
- **Difficulty.** MEDIUM.
- **Dependency.** Task 1 helpful but **not blocking** (`fec_gate.py` can live without typed `RunState`).
- **Next prompt.** [../prompts/stage1_fec_gating_prompt.md](../prompts/stage1_fec_gating_prompt.md).

---

## 3. `s3_module_splice_fix` — picorv32 unblocker

- **Subsystem.** Stage 3.
- **Why.** picorv32 yields ~0 % gain; Stage 3 cannot ship any real optimization claim.
- **Current failure.** AI multi-module returns are spliced back as-is; `_split_modules` exact-equality on `'endmodule'` misses `endmodule : label` and `endmodule // …`. FEC correctly catches but the run produces no useful output.
- **Allowed files.** `agents/stage3_optimization/module_splice.py` (NEW); `agents/stage3_optimization/power_optimizer.py` (small edit — call new splicer); `agents/stage3_optimization/area_optimizer.py` (same); `tests/unit/test_module_splice.py` (NEW); `runs/s3_module_splice_fix/`.
- **Tests / evals.** 2-module Verilog fixture: splice round-trips; multi-module AI return rejected; labelled-endmodule handled; picorv32 attempt with measurable before/after.
- **Expected bundle.** Standard + before/after Yosys numbers.
- **Difficulty.** MEDIUM.
- **Dependency.** Task 1 helpful but not blocking.
- **Next prompt.** [../prompts/stage3_splice_cex_prompt.md](../prompts/stage3_splice_cex_prompt.md) (includes both splice + CEX-replay).

---

## 4. `foundation_unified_db_typed_schema` — typed DB

- **Subsystem.** Foundation.
- **Why.** Foundation is the only producer of `UnifiedDatabase`; every other stage's tests can't compare against a schema that doesn't exist.
- **Current failure.** No typed dataclass; consumers `getattr` to tolerate drift.
- **Allowed files.** `foundation/types.py` (NEW); `foundation/foundation_orchestrator.py` (signature annotation + `to_typed()`); `tests/unit/test_unified_db_contract.py` (NEW); `runs/foundation_unified_db_typed_schema/`.
- **Tests / evals.** Round-trip JSON; structural diff = 0 between legacy and typed; picorv32 numbers pinned (modules=8 / clocks=2 / fsms=2 / signals=259).
- **Difficulty.** LOW.
- **Dependency.** Task 1 (the typed shapes share a serde layer).
- **Next prompt.** [../prompts/foundation_hardening_prompt.md](../prompts/foundation_hardening_prompt.md).

---

## 5. `orchestrator_runstate_persist` — state.json per stage

- **Subsystem.** Orchestrator.
- **Why.** Without per-stage `state.json` writes, no resume, no audit trail.
- **Current failure.** Orchestrator writes outputs only at end (`_write_outputs`).
- **Allowed files.** `orchestrator/run_state.py` (NEW); `orchestrator/pipeline_orchestrator.py` (atomic write per stage boundary); `tests/integration/test_resume.py` (NEW); `runs/orchestrator_runstate_persist/`.
- **Tests / evals.** Smoke run: `state.json` exists after every stage. Kill mid-run → re-run → resume succeeds; byte-identical `results.json` after resume.
- **Difficulty.** MEDIUM.
- **Dependency.** Task 1.
- **Next prompt.** Derive from task description here.

---

## 6. `memory_tier0_jsonl` — per-run memory layer

- **Subsystem.** Memory.
- **Why.** No agent invocation is currently auditable post-hoc; reproducibility cannot be enforced.
- **Current failure.** No Tier 0 layer.
- **Allowed files.** `shared/memory/__init__.py` (NEW); `shared/memory/tier0.py` (NEW); `orchestrator/pipeline_orchestrator.py` (one-line hook); `tests/unit/test_memory_tier0.py` (NEW); `runs/memory_tier0_jsonl/`.
- **Tests / evals.** Every agent invocation appends 1 JSONL line; structural parse on a smoke run.
- **Difficulty.** LOW.
- **Dependency.** Task 1 (the `MemoryEvent` shape).
- **Next prompt.** [../prompts/memory_reboot_prompt.md](../prompts/memory_reboot_prompt.md).

---

## 7. `s2_coverage_real_numbers` — fix Verilator coverage

- **Subsystem.** Stage 2.
- **Why.** `coverage: 0.0` universally in [benchmarks/results/fsm_full_pipeline/](../../../benchmarks/results/fsm_full_pipeline/). Without real coverage, Stage 2 has no measurable claim.
- **Current failure.** Verilator flag / path bug.
- **Allowed files.** `agents/stage2_verification/coverage_agent.py`, `agents/stage2_verification/verilator_coverage.py`, `agents/stage2_verification/coverage_fix.py` (NEW); `tests/unit/test_verilator_coverage.py` (NEW); `tests/integration/test_stage2_coverage_real.py` (NEW); `runs/s2_coverage_real_numbers/`.
- **Tests / evals.** FSM4/83/88 produce non-zero coverage; gap-targeted regen reduces uncovered transitions.
- **Difficulty.** MEDIUM (root-cause analysis required).
- **Dependency.** —
- **Next prompt.** [../prompts/stage2_coverage_prompt.md](../prompts/stage2_coverage_prompt.md).

---

## 8. `stage4_linux_real_drc_lvs` — Stage 4 truth policy

- **Subsystem.** Stage 4.
- **Why.** `drc_clean=True` is inferred today; a hardware engineer cannot trust the tape-out claim.
- **Current failure.** [stage4_orchestrator.py:310-326](../../../agents/stage4_physical/stage4_orchestrator.py) sets `result.drc_clean = True` unconditionally when routing passes and OpenROAD didn't write "drc" into its error summary.
- **Allowed files.** `agents/stage4_physical/{drc_agent,lvs_agent,stage4_orchestrator}.py` (small edits — surface `Optional[bool]`); `agents/stage4_physical/linux_real_drc_lvs.py` (NEW); `core/pdk_config.py` (rules paths only); `tests/integration/test_stage4_drc_lvs_truth.py` (NEW); `runs/stage4_linux_real_drc_lvs/`.
- **Tests / evals.** macOS without `--require-real-drc-lvs`: `drc.clean=None, success=False`. Linux real Magic: clean GDS → `True`, violating GDS → `False`.
- **Difficulty.** MEDIUM-HIGH (Linux test infra).
- **Dependency.** Task 1 (`DRCResult` shape).
- **Next prompt.** [../prompts/stage4_robustness_prompt.md](../prompts/stage4_robustness_prompt.md).

---

## 9. `s3_cex_replay_loop` — CEX → re-prompt

- **Subsystem.** Stage 3 + FEC.
- **Why.** Today's FEC reject is single-shot; the counterexample is wasted. CEX-replay is the natural follow-up.
- **Current failure.** Stage 3 reverts on `NOT_EQUIVALENT` without re-prompting.
- **Allowed files.** `agents/stage3_optimization/cex_replay.py` (NEW); `agents/stage3_optimization/stage3_orchestrator.py` (small edit — invoke replay before move-on); `tests/integration/test_s3_cex_replay.py` (NEW); `runs/s3_cex_replay_loop/`.
- **Tests / evals.** Per-technique attempt count rises; verdict-flip rate measured; bounded by stage budget.
- **Difficulty.** MEDIUM.
- **Dependency.** Tasks 2 + 3.
- **Next prompt.** [../prompts/stage3_splice_cex_prompt.md](../prompts/stage3_splice_cex_prompt.md) (paired with splice).

---

## 10. `mutation_seeder_fix` — usable Stage 1 cohort

- **Subsystem.** Benchmark.
- **Why.** Mutation seeder still reports 4/15 `not_applicable`; can't measure Stage 1 FEC gate cleanly without it.
- **Current failure.** Site detection uses raw-text regex; misses sites after Foundation rewrites whitespace.
- **Allowed files.** `benchmarks/fsm_mutation_seeder.py` (rewrite the site-detector to use AST positions from `UnifiedDatabase`); `tests/unit/test_mutation_seeder.py` (NEW); `runs/mutation_seeder_fix/`.
- **Tests / evals.** 8 of 9 mutators applicable on ≥ 90 % of FSM cohort; 0 `not_applicable` on FSM4.
- **Difficulty.** MEDIUM.
- **Dependency.** Task 4 (`UnifiedDatabase` typed schema makes AST positions accessible).
- **Next prompt.** Derive.

---

## 11. `output_canonical_bundle` — single bundle shape

- **Subsystem.** Output.
- **Why.** Three live conventions (`output/`, `outputs/`, `test_output/`) + `runs/<task>/`. No canonical bundle.
- **Current failure.** `cli.py --output` writes to ad-hoc `output/` path; `report_generator` consumes in-process `PipelineResult` not a JSON.
- **Allowed files.** `shared/bundle/__init__.py` (NEW); `shared/bundle/writer.py` (NEW); `cli.py` (flag + writer); `report_generator.py` (read `results.json`); `tests/integration/test_canonical_bundle.py` (NEW); `runs/output_canonical_bundle/`.
- **Tests / evals.** Every CLI run writes the canonical bundle; `make validate-task` passes; `reproducer.sh` round-trips.
- **Difficulty.** MEDIUM.
- **Dependency.** Tasks 1 + 5.
- **Next prompt.** [../prompts/dashboard_output_prompt.md](../prompts/dashboard_output_prompt.md).

---

## 12. `eval_harness_e2e_v1` — pipeline metrics

- **Subsystem.** Benchmark + eval.
- **Why.** No way to answer "is the pipeline getting better?". All claims must say "not measured" today.
- **Current failure.** Per-stage benchmarks live in different shapes; no aggregator; no reproducibility check.
- **Allowed files.** `benchmarks/run_e2e_eval.py` (NEW); `benchmarks/eval_cohort.py` (NEW); `tests/integration/test_eval_harness.py` (NEW); `runs/eval_harness_e2e_v1/`.
- **Tests / evals.** 8 metrics × 6 stages × FSM cohort + picorv32; reproducibility byte-identical.
- **Difficulty.** MEDIUM.
- **Dependency.** Tasks 1, 7, 8.
- **Next prompt.** [../prompts/eval_harness_prompt.md](../prompts/eval_harness_prompt.md).

---

## 13. `timing_sanity_tiny_designs` — surface unmeasurable

- **Subsystem.** Timing.
- **Why.** `WNS=0, freq=100, pass=True` masquerades as a passed timing on a sub-cell design.
- **Current failure.** `wns_ns=0.0` + `timing_passed=True` when synth produced 0 cells.
- **Allowed files.** `agents/timing/timing_agent.py` (small edit); `agents/timing/cleanup.py` (NEW); `tests/integration/test_timing_sanity.py` (NEW); `runs/timing_sanity_tiny_designs/`.
- **Tests / evals.** FSM88 surfaces `wns_ns=null, timing_passed=null, reason="sub_cell_design"`; FSM29 still returns sensible numbers.
- **Difficulty.** LOW.
- **Dependency.** Task 1 (`TimingOutput.wns_ns: Optional[float]`).
- **Next prompt.** Folded into [../prompts/stage4_robustness_prompt.md](../prompts/stage4_robustness_prompt.md).

---

## 14. `s1_legacy_duplicate_cleanup` — collapse duplicates

- **Subsystem.** Stage 1 cleanup.
- **Why.** 4 legacy `*_agent.py` files in `agents/stage1_healing/` are not imported but confuse new contributors.
- **Current failure.** —
- **Allowed files.** `agents/stage1_healing/{designer,verifier,reasoner,healer}_agent.py` (DELETE); grep proof; `runs/s1_legacy_duplicate_cleanup/`.
- **Tests / evals.** `pytest` still green; `make forbidden-file-check` passes; grep proves zero imports of the deleted files.
- **Difficulty.** LOW.
- **Dependency.** —
- **Next prompt.** Derive.

---

## 15. `memory_credential_rotation` — Neo4j cred fix

- **Subsystem.** Memory / security.
- **Why.** [utils/neo4j_client.py:21-25](../../../utils/neo4j_client.py) hardcodes Neo4j URI + password. Anyone with repo access has DB write.
- **Current failure.** Hardcoded creds.
- **Allowed files.** `utils/neo4j_client.py` (replace hardcoded with `os.getenv`); `.env.example` (NEW); `tests/unit/test_neo4j_env.py` (NEW); `runs/memory_credential_rotation/`.
- **Tests / evals.** `Neo4jKnowledgeGraph()` fails fast if env not set; documented in `.env.example`.
- **Difficulty.** LOW.
- **Dependency.** —
- **Next prompt.** Derive.

---

## Top-of-list rationale

**Task 1 (`pipeline_contract_lock`) is the single highest-leverage implementation task** because it is type-only (lowest behaviour risk) and every other P0 reads/writes the types it locks. Picking it first means tasks 2, 3, 5, 6, 8 land cleanly on top.

If the user wants a soundness-first ordering instead, swap task 1 ↔ task 2 (`s1_fec_gate_against_original`). The trade-off:
- **Task 1 first** → cleaner shape for everything that follows.
- **Task 2 first** → fixes the largest soundness hole *now*, but the FEC-gate result type will be reshuffled into `StageRecord` once task 1 lands.

Both paths converge in 2 sessions. The audit's recommendation is **task 1 first** — it is the keystone.
