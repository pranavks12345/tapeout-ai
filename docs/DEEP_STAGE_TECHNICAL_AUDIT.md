# DEEP_STAGE_TECHNICAL_AUDIT.md

**Date.** 2026-05-13.
**Commit at start.** `f7f1b73` (branch `b9-followup-2-strict-timeout`).
**Direction.** RTL-AUTOPILOT (RTL-to-GDSII autopilot). See [CLAUDE.md](../CLAUDE.md).
**Audit run.** [runs/deep_stage_technical_audit/](../runs/deep_stage_technical_audit/).
**Verdict.** **PARTIAL.** Strong soundness asset (FEC), partial-or-broken stage execution, missing cross-stage contracts. Single highest-leverage next task: lock the typed pipeline contract (`pipeline_contract_lock`).

This doc is the entry point. Per-subsystem deep audits live in the audit run's `artifacts/`. Implementation plans live in dedicated docs (linked below).

---

## Deep audit artifacts (where to read each piece)

| Concern | Doc |
|---|---|
| Top-level subsystem map (18) | [runs/deep_stage_technical_audit/artifacts/subsystem_map.md](../runs/deep_stage_technical_audit/artifacts/subsystem_map.md) |
| Machine-readable matrix | [runs/deep_stage_technical_audit/artifacts/subsystem_matrix.csv](../runs/deep_stage_technical_audit/artifacts/subsystem_matrix.csv) |
| Foundation (Stage 0) | [runs/deep_stage_technical_audit/artifacts/foundation_deep_audit.md](../runs/deep_stage_technical_audit/artifacts/foundation_deep_audit.md) |
| FEC engine (cross-cutting gate) | [runs/deep_stage_technical_audit/artifacts/fec_deep_audit.md](../runs/deep_stage_technical_audit/artifacts/fec_deep_audit.md) |
| Stage 1 Healing | [runs/deep_stage_technical_audit/artifacts/stage1_healing_deep_audit.md](../runs/deep_stage_technical_audit/artifacts/stage1_healing_deep_audit.md) |
| Stage 2 Verification | [runs/deep_stage_technical_audit/artifacts/stage2_verification_deep_audit.md](../runs/deep_stage_technical_audit/artifacts/stage2_verification_deep_audit.md) |
| Stage 3 Optimization | [runs/deep_stage_technical_audit/artifacts/stage3_optimization_deep_audit.md](../runs/deep_stage_technical_audit/artifacts/stage3_optimization_deep_audit.md) |
| Timing (Gate T) | [runs/deep_stage_technical_audit/artifacts/timing_deep_audit.md](../runs/deep_stage_technical_audit/artifacts/timing_deep_audit.md) |
| Stage 4 Physical | [runs/deep_stage_technical_audit/artifacts/stage4_physical_deep_audit.md](../runs/deep_stage_technical_audit/artifacts/stage4_physical_deep_audit.md) |
| Orchestrator | [runs/deep_stage_technical_audit/artifacts/orchestrator_deep_audit.md](../runs/deep_stage_technical_audit/artifacts/orchestrator_deep_audit.md) |
| Memory / KG / RAG | [runs/deep_stage_technical_audit/artifacts/memory_kg_rag_deep_audit.md](../runs/deep_stage_technical_audit/artifacts/memory_kg_rag_deep_audit.md) |
| Dashboard / output | [runs/deep_stage_technical_audit/artifacts/dashboard_output_deep_audit.md](../runs/deep_stage_technical_audit/artifacts/dashboard_output_deep_audit.md) |
| Benchmarks / evals | [runs/deep_stage_technical_audit/artifacts/eval_benchmark_deep_audit.md](../runs/deep_stage_technical_audit/artifacts/eval_benchmark_deep_audit.md) |
| Cross-stage contracts | [runs/deep_stage_technical_audit/artifacts/pipeline_contracts_plan.md](../runs/deep_stage_technical_audit/artifacts/pipeline_contracts_plan.md) |
| Prioritized fix roadmap (15 tasks) | [runs/deep_stage_technical_audit/artifacts/prioritized_fix_roadmap.md](../runs/deep_stage_technical_audit/artifacts/prioritized_fix_roadmap.md) |

Companion implementation plans:

| Plan | Doc |
|---|---|
| Foundation hardening | [docs/FOUNDATION_HARDENING_PLAN.md](FOUNDATION_HARDENING_PLAN.md) |
| FEC integration | [docs/FEC_INTEGRATION_PLAN.md](FEC_INTEGRATION_PLAN.md) |
| Memory reboot | [docs/MEMORY_REBOOT_PLAN.md](MEMORY_REBOOT_PLAN.md) |
| Eval harness | [docs/EVAL_HARNESS_PLAN.md](EVAL_HARNESS_PLAN.md) |
| Cross-stage contracts | [docs/PIPELINE_CONTRACTS_PLAN.md](PIPELINE_CONTRACTS_PLAN.md) |
| Stage fix roadmap | [docs/STAGE_FIX_ROADMAP.md](STAGE_FIX_ROADMAP.md) |

---

## Audit verdict

**PARTIAL.**

- Foundation is **WORKING** for the Verilog-2001 path and Verilog-2001-after-sv2v path.
- FEC engine is **WORKING** and is the strongest single asset in the repo.
- Stage 1 / Stage 2 / Stage 3 / Timing / Stage 4 are **PARTIAL** with known issues.
- Cross-stage contracts are **MISSING** (orchestrator passes `dict` + `PipelineResult`).
- Memory / canonical bundle / dashboard rewrite are **MISSING** but designed.
- Soundness holes (DRC/LVS inferred on macOS, Stage 1 no-FEC-vs-original) are documented and fix-planned.

---

## Top 5 broken / partial areas

1. **Stage 1 — no FEC gate against original** (compile-clean only). Mutation cohort confirms 4/15 attempts ship behaviour-changing code that an external FEC then rejects.
2. **Stage 3 — module splice bug** on picorv32 → ~0 % gain because AI multi-module returns / labelled-`endmodule` not handled.
3. **Stage 4 — DRC/LVS inferred clean on macOS.** `stage4_orchestrator.py:310-326` sets `result.drc_clean = True` unconditionally when routing passes.
4. **Stage 2 — Verilator coverage = 0.0 universally.** Flag or path propagation bug.
5. **Orchestrator — no typed contracts / no resume / no budget.** `result.errors: list[str]`; no `state.json` per stage; an OpenROAD crash at 25 minutes restarts from Foundation.

Plus three high-priority hygiene items: Timing's WNS=0 PASS on sub-cell designs, the mutation seeder's `not_applicable` regression, and the hardcoded Neo4j credentials in `utils/neo4j_client.py`.

---

## Strongest assets

1. **FEC engine.** 1,936 LOC, 84-test unit suite, 3-test integration suite, B9-sound (bounded BMC never promoted to `EQUIVALENT`). Two-method cascade with `clk2fflogic` lowering.
2. **Foundation on Verilog-2001 + sv2v.** picorv32 in 2.03 s, 99/100 FSMs.
3. **Stage 3 FEC hard gate.** Correctly refuses unsound transforms — the picorv32 evidence proves the gate works.
4. **Task lifecycle infrastructure.** `scripts/` + `Makefile` + `.claude/skills` + `.claude/commands` + `.claude/agents` already wired for `runs/<task>/` bundles.
5. **B3 / B6 / B9 audit runs.** Real evidence trail for FEC soundness work.

---

## First implementation task

**`pipeline_contract_lock`** (roadmap task 1).

Lock the typed `StageInputs / StageOutputs / StageRecord / RunState / Budget / MemoryEvent / FECGateResult / DRCResult / ArtifactBundle / ClaimBoundary` in `shared/types.py` (NEW; or `shared/contracts/`). Every stage returns both legacy (`PipelineResult`, `Stage1Result`, …) and typed (`RunState`, `HealingOutput`, …) objects alongside each other. **No behaviour change.**

Allowed files: `shared/types.py` (NEW), `orchestrator/pipeline_orchestrator.py` (signature only), `agents/stage<N>_*/stage<N>_orchestrator.py` (signature only), `agents/timing/timing_agent.py` (signature only), `tests/unit/test_pipeline_contracts.py` (NEW), `runs/pipeline_contract_lock/`.

Done: every dataclass round-trips JSON; structural diff = 0 vs legacy; reproducibility byte-identical on a smoke run.

**Why first.** Every other P0 (FEC gate, splice fix, Stage 4 truth policy, orchestrator resume, canonical bundle, memory Tier 0) reads or writes one of these types. Lock the contracts and the rest land cleanly. The task is type-only, so behaviour risk is minimal — the strongest soundness gain is in task 2 (`s1_fec_gate_against_original`), but it ships cleaner on top of locked contracts.

Next-prompt file: [runs/deep_stage_technical_audit/prompts/pipeline_contracts_implementation_prompt.md](../runs/deep_stage_technical_audit/prompts/pipeline_contracts_implementation_prompt.md).

---

## What this audit is NOT

- Not a refactor in itself — no implementation code changes; planning/audit only.
- Not a fix log — fixes are queued, not done.
- Not a soundness review (covered separately by `/soundness-review` + B9 audit).
- Not a strategy doc — pivot-era strategy docs stay superseded per [CLAUDE.md](../CLAUDE.md) §History.

The audit's job is to make the next implementation task obvious. It is.
