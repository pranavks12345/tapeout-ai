# claim_boundaries.md — deep_stage_technical_audit

Discipline doc per [docs/CLAIM_BOUNDARY_STANDARD.md](../../../docs/CLAIM_BOUNDARY_STANDARD.md). Every claim cites a path, a benchmark JSON, or a doc.

---

## What works (this audit)

- **Audit deliverables exist** under [runs/deep_stage_technical_audit/artifacts/](.) — 15 markdown artifacts + 1 CSV. Source: this directory.
- **18 subsystems mapped** — [subsystem_map.md](subsystem_map.md), [subsystem_matrix.csv](subsystem_matrix.csv).
- **Foundation audit anchored to code + benchmarks** — [foundation_deep_audit.md](foundation_deep_audit.md) cites `foundation/foundation_orchestrator.py:53`, `benchmarks/results/picorv32_20260416_012534.json:stages.foundation.duration_s=2.03`, etc.
- **FEC audit anchored to code + tests** — [fec_deep_audit.md](fec_deep_audit.md) cites `shared/formal_equivalence.py:55, 388, 717, 784`, `tests/unit/test_formal_equivalence.py`, `tests/integration/test_sv_*.py`, `benchmarks/results/picorv32_20260416_012534.json:optimization.errors`.
- **Stage 1 audit names every agent file + states which are imported** — [stage1_healing_deep_audit.md](stage1_healing_deep_audit.md) §1, cites `agents/stage1_healing/stage1_orchestrator.py:254`. Mutation-cohort evidence cited.
- **Stage 2 audit names every coverage failure source** — [stage2_verification_deep_audit.md](stage2_verification_deep_audit.md), cites every FSM in `benchmarks/results/fsm_full_pipeline/` showing `coverage: 0.0`.
- **Stage 3 audit diagnoses the splice bug** — [stage3_optimization_deep_audit.md](stage3_optimization_deep_audit.md) §5 cites `agents/stage3_optimization/power_optimizer.py:136, 160, 460, 474` and explains the labelled-endmodule + multi-module-return failure paths. Confirms FEC gate works via picorv32 evidence.
- **Timing audit identifies the WNS=0 PASS failure** — [timing_deep_audit.md](timing_deep_audit.md), cites `agents/timing/timing_agent.py:113` and `benchmarks/results/fsm_full_pipeline/FSM88/metrics.json`.
- **Stage 4 audit identifies the inferred-clean DRC/LVS** — [stage4_physical_deep_audit.md](stage4_physical_deep_audit.md) §4 cites the unconditional `result.drc_clean = True` and `result.lvs_match = True` at `agents/stage4_physical/stage4_orchestrator.py:310-326`.
- **Orchestrator audit cites the stringly-typed errors + missing state.json** — [orchestrator_deep_audit.md](orchestrator_deep_audit.md) §4, cites `orchestrator/pipeline_orchestrator.py:44, 289, 1080`.
- **Memory audit identifies hardcoded credentials** — [memory_kg_rag_deep_audit.md](memory_kg_rag_deep_audit.md) §4 cites `utils/neo4j_client.py:21-25` verbatim.
- **Dashboard audit identifies the global state + 3 output conventions** — [dashboard_output_deep_audit.md](dashboard_output_deep_audit.md) §3, §4.
- **Eval audit identifies the missing end-to-end harness + mutation seeder bug** — [eval_benchmark_deep_audit.md](eval_benchmark_deep_audit.md), cites `benchmarks/fsm_mutation_seeder.py:387` and the latest mutation run JSON.
- **Cross-stage contracts plan + roadmap exist** — [pipeline_contracts_plan.md](pipeline_contracts_plan.md), [prioritized_fix_roadmap.md](prioritized_fix_roadmap.md).
- **10 next-step prompts** — [../prompts/](../prompts/) with bounded allowed files + required tests + done criteria each.
- **Companion docs in `docs/`** — `DEEP_STAGE_TECHNICAL_AUDIT.md`, `FOUNDATION_HARDENING_PLAN.md`, `FEC_INTEGRATION_PLAN.md`, `PIPELINE_CONTRACTS_PLAN.md`, `MEMORY_REBOOT_PLAN.md`, `EVAL_HARNESS_PLAN.md`, `STAGE_FIX_ROADMAP.md`.

---

## What does not work (this audit)

- **No code in `agents/`, `orchestrator/`, `foundation/`, `shared/`, `core/`, `kg/`, `utils/`, `cli.py`, `dashboard.py`, `benchmarks/`, `tests/`, `report_generator.py` was changed.** The pipeline still has every gap documented in the deep-audit artifacts:
  - Stage 1 still NOT FEC-gated against original.
  - Stage 3 splice bug still present.
  - Stage 4 still infers DRC/LVS clean on macOS.
  - Stage 2 coverage still 0.0 universally.
  - Mutation seeder still has 4/15 `not_applicable` in the latest run.
  - Timing still surfaces `WNS=0 PASS` on sub-cell.
  - Orchestrator still has no `state.json` per stage, no `Budget`, no `StructuredError`.
  - `utils/neo4j_client.py` still hardcodes Neo4j credentials.
  - ibex still not end-to-end.
- **No tests were run.** The 84 FEC tests are presumed green from prior work; this audit did not re-execute them.
- **No `RunState` / `Budget` / `MemoryLayer` / `FECGateResult` code exists yet** — they are spec'd in the audit's artifacts and in `docs/`.
- **`README.md` is still 0 bytes.**
- **The 8 pipeline-testing metrics are not produced** by this audit (no verdict-producing run was made — this is planning only).

---

## What is unknown

- **Will the pipeline-contract lock task land cleanly without behaviour regression?** Type-only is low-risk, but the diff touches many files. The first session must measure structural-diff = 0 against the legacy objects to confirm.
- **Will Stage 1 FEC gate close `false_safe_rate` to 0.0 on the FSM mutation cohort?** Plausible but unmeasured. The mutation seeder's own `not_applicable` regression (task 10) may also need a fix.
- **Whether the `_split_modules` regex + multi-module rejection is sufficient to unblock picorv32 optimization gain** — the splice fix removes the duplicate-module failure mode, but whether picorv32 then yields meaningful gain (vs `0`) is a separate measurement.
- **Whether Linux real DRC/LVS will produce clean verdicts on the existing FSM cohort** — the cohort runs that produced "tape-out tiny FSMs" claims are all macOS-inferred. The first Linux run is unmeasured.
- **Whether ibex parses end-to-end through hardened SV pre-elab** — `sv2v` is installed; pre-elab is fragile. The Foundation hardening task (3) gates this.
- **Whether memory Tier 1 SQLite retrieval (later task) will produce `retrieval_assist_rate ≥ 0.3`** — until Tier 0 + Tier 1 land and a labelled cohort is run, this is unknown.
- **Whether picorv32 will pass Stage 4 end-to-end** — `s4_picorv32_attempt` is roadmap task 20 with explicit failure-boundary discipline.
- **Whether the dashboard rewrite (Phase 5+) is preempted by other surfaces** (CLI hardening, GitHub Action, MCP server) — open per [docs/TOOLCHAIN_PLAN.md](../../../docs/TOOLCHAIN_PLAN.md).

---

## Anti-claims (things this audit deliberately does NOT claim)

- It does NOT claim Stage 1, 2, 3, or 4 work today on real CPUs.
- It does NOT claim Stage 4 produces sign-off-clean GDS on any design today.
- It does NOT claim coverage > 0 on any FSM today.
- It does NOT claim the mutation seeder is fixed today.
- It does NOT claim the FEC engine has measured every edge case — only that the 84-test suite passes and that the engine's contract (B9) is sound by design.
- It does NOT claim picorv32 optimization yields meaningful gain today (the evidence shows `~0 %` with FEC failure).
- It does NOT claim ibex parses end-to-end today.
- It does NOT claim memory retrieval is helping today (no eval has run).
