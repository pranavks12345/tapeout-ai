# ORIGINAL_PIPELINE_EXECUTION_ROADMAP.md

Concrete, sequenced plan for rebuilding the original RTL-AUTOPILOT pipeline. Mirror at [runs/original_rtl_to_gdsii_operating_system/artifacts/execution_roadmap.md](../runs/original_rtl_to_gdsii_operating_system/artifacts/execution_roadmap.md).

Every entry is a `runs/<task>/` task with:
- **Goal** (one sentence).
- **Subsystem** + **allowed files** (declared in `allowed_files.txt`).
- **Tests / evals** (the 8 metrics where applicable).
- **Expected artifacts** (paths under `runs/<task>/artifacts/`).
- **Risks**.
- **Done criteria**.
- **Next prompt name**.

Tasks are sequenced so each clears a precondition for the next. **Do not jump ahead** without explicit user direction.

---

## Immediate next task — `pipeline_contract_lock`

**Goal.** Lock the typed `StageInputs` / `StageOutputs` / `StageRecord` / `RunState` / `Budget` / `MemoryLayer` dataclasses as the cross-stage contract. No behavior change; types only.

**Subsystem.** Orchestration (cross-stage).

**Allowed files.**
- new `shared/types.py` (or `shared/contracts/`)
- `orchestrator/pipeline_orchestrator.py` (only to import + return the typed objects alongside today's `PipelineResult`)
- `agents/stage<N>_*/stage<N>_orchestrator.py` (only to import + return typed `StageOutputs` alongside today's `Stage<N>Result`)
- `tests/unit/test_pipeline_contracts.py` (NEW)

**Tests / evals.**
- Unit: every dataclass round-trips JSON (save/load).
- Integration: existing pipeline run produces both the legacy `PipelineResult` and the new `RunState`; structural diff = 0.
- Reproducibility: re-run, both objects byte-identical.

**Expected artifacts.**
- `runs/pipeline_contract_lock/artifacts/contracts.md` (the schema doc).
- `runs/pipeline_contract_lock/artifacts/typecheck.log`.
- `runs/pipeline_contract_lock/RESULTS.md`.
- `runs/pipeline_contract_lock/results/results.json`.

**Risks.** Drift between `Stage<N>Result` and `StageOutputs` if mapping is sloppy. Mitigate with round-trip tests.

**Done criteria.** Both objects produced + structural diff = 0 + unit tests pass + lifecycle steps done.

**Next prompt.** `runs/original_rtl_to_gdsii_operating_system/prompts/stage1_build_prompt.md` (Stage 1 FEC gate against original).

---

## Next 7 days (week 1)

Goal: lock contracts + start Foundation hardening.

| # | Task | Subsystem | Allowed files | Done criterion |
|---|---|---|---|---|
| 1 | `pipeline_contract_lock` | cross-stage | (above) | typed objects round-trip; diff = 0 |
| 2 | `foundation_unified_db_typed_schema` | foundation | `foundation/types.py` (NEW); `foundation/foundation_orchestrator.py` (signature only); `tests/unit/test_unified_db_contract.py` (NEW) | typed `UnifiedDatabase` schema doc + contract tests pass |
| 3 | `foundation_db_save_load` | foundation | `foundation/serialize.py` (NEW); test fixture | `db.json` / `db.pkl` round-trip on picorv32 |
| 4 | `s1_legacy_duplicate_cleanup` | stage1 cleanup | `agents/stage1_healing/{designer,verifier,reasoner,healer}_agent.py` (DELETE); imports grep | `make forbidden-file-check` PASS; tests still green |
| 5 | `s1_verifier_lint_miscount_fix` | stage1 | `agents/stage1_healing/ultimate_verifier_agent.py`; `tests/fixtures/reports/picorv32_lint.log` (NEW) | clean picorv32 → `remaining_errors=0`; regression test |
| 6 | `orchestrator_runstate_persist` | orchestration | `orchestrator/run_state.py` (NEW); `orchestrator/pipeline_orchestrator.py` (state.json write per stage); `tests/integration/test_resume.py` (NEW) | state.json present after every stage boundary; smoke resume passes |
| 7 | `memory_tier0_jsonl` | memory | `shared/memory/__init__.py` (NEW); `shared/memory/tier0.py` (NEW); orchestrator hook | every agent invocation produces a Tier-0 JSONL line |

Each is its own `runs/<task>/` task with the 18-step lifecycle.

---

## Next 14 days (week 2 builds on week 1)

Goal: Stage 1 FEC gate + Stage 3 splice fix (the picorv32 unblocker) + Memory Tier 1.

| # | Task | Subsystem | Allowed files | Done criterion |
|---|---|---|---|---|
| 8 | `s1_fec_gate_against_original` | stage1 + FEC | `shared/fec_gate.py` (NEW); `agents/stage1_healing/ultimate_healer_agent.py` (call FEC after heal); `tests/integration/test_s1_fec_gate.py` (NEW) | golden_tests + mutation cohort: healed RTL FEC-equivalent vs original |
| 9 | `s3_module_splice_fix` | stage3 | `agents/stage3_optimization/module_splice.py` (NEW); `stage3_orchestrator.py` (call new splice); `tests/unit/test_module_splice.py` (NEW) | picorv32 yields non-zero power+area reduction with FEC EQUIVALENT |
| 10 | `s3_cex_replay_loop` | stage3 + FEC | `agents/stage3_optimization/cex_replay.py` (NEW); `stage3_orchestrator.py` (re-prompt on NOT_EQUIVALENT); 8 metrics | per-technique attempt count up; verdict-flip rate measured |
| 11 | `memory_tier1_sqlite` | memory | `shared/memory/tier1.py` (NEW); SQLite schema; `Mem-Curator` agent skeleton; `tests/integration/test_memory_tier1.py` (NEW) | Tier-1 promotion smoke; dedup by fingerprint |
| 12 | `mutation_seeder_fix` | benchmark | `benchmarks/fsm_mutation_seeder.py` (debug the "not_applicable" bug); 8 metrics | non-zero verified mutations across the cohort |
| 13 | `s2_coverage_real_numbers` | stage2 | `agents/stage2_verification/{coverage_agent,verilator_coverage}.py`; FSM cohort fixture | FSM4/83/88: non-zero coverage with gap-targeted re-gen |
| 14 | `output_canonical_bundle` | output | new `shared/bundle/`; `cli.py` (`--output` → `runs/<run>/`); `report_generator.py` (read `results.json`) | every CLI run writes a canonical bundle |

---

## Next 30 days (weeks 3-4 build on weeks 1-2)

Goal: Stage 4 robustness on Linux + 2nd PDK + end-to-end picorv32 attempt + pipeline-cumulative FEC + budget/resume contract.

| # | Task | Subsystem | Allowed files | Done criterion |
|---|---|---|---|---|
| 15 | `stage4_linux_real_drc_lvs` | stage4 | `agents/stage4_physical/{drc_agent,lvs_agent}.py`; `core/pdk_config.py` (rules paths) | Linux real-DRC/LVS default; macOS surfaces `null` cleanly |
| 16 | `pdk_install_gf180mcu` | stage4 + PDK | `scripts/install_pdk.sh` (NEW); `core/pdk_config.py` | gf180mcu installed + FSM tape-out under it |
| 17 | `pipeline_cumulative_fec` | FEC + orchestration | `shared/pipeline_fec.py` (NEW); `orchestrator/pipeline_orchestrator.py` (Gate F); 8 metrics | every full run produces `pipeline_fec.verdict` line |
| 18 | `orchestrator_budget_plumbing` | orchestration | `orchestrator/run_state.py` (Budget); `cli.py` flag surface; tests | per-stage wall-clock + token cap honored |
| 19 | `orchestrator_resume_subcommand` | orchestration | `cli.py resume`; `orchestrator/pipeline_orchestrator.py` (resume entry); tests | kill at any stage; resume produces byte-identical `results.json` |
| 20 | `s4_picorv32_attempt` | stage4 | `runs/s4_picorv32_attempt/` only (no source code changes); benchmark harness | explicit failure boundary captured; not claimed to succeed without GDS + DRC clean + LVS clean |
| 21 | `s4_ibex_foundation_first` | foundation + stage4 | `foundation/sv_preelab.py` (NEW); ibex submodule | ibex parses end-to-end (or per-file status documented) |
| 22 | `timing_sanity_tiny_designs` | timing | `agents/timing/cleanup.py` (NEW); `tests/integration/test_timing_sanity.py` (NEW) | tiny designs surface `WNS=unmeasurable` not `0` |
| 23 | `eval_harness_e2e_v1` | benchmark + eval | `benchmarks/run_e2e_eval.py` (NEW); FSM cohort + picorv32 | 8 metrics per stage; reproducibility byte-identical |
| 24 | `repo_cleanup_orphans_v1` | cleanup | top-level orphans + `Extra/` + `backups/` + `_762_:` etc. | one explicit commit; `runs/repo_cleanup_orphans_v1/` lists every removal |

---

## Next 60 days (month 2)

Goal: memory layer payoff (Tier 1 populated and helping) + Stage 4 on a second design + dashboard MVP.

| # | Task | Subsystem | Allowed files | Done criterion |
|---|---|---|---|---|
| 25 | `memory_tier1_seed_from_miner` | memory | `kg/opensource_miner.py` → SQLite seed; `shared/memory/tier1.py` | Tier 1 ≥ 500 evidence-verified entries on demo repos |
| 26 | `memory_retrieval_assist_baseline` | memory + eval | benchmark + harness | `retrieval_assist_rate` measured; baseline doc |
| 27 | `dashboard_mvp_run_list_and_detail` | dashboard | new `tools/dashboard/` (FastAPI); reads `runs/` + SQLite; **do not** extend `dashboard.py` | local dashboard at `localhost:8080` reads bundles; no in-process state |
| 28 | `dashboard_avs_b_compare` | dashboard | same | A vs B `results.json` diff side-by-side |
| 29 | `s4_motor_controller_full` | stage4 | end-to-end test on a small but non-FSM design (UART / fifo / regfile) | clean GDS + DRC + LVS on both PDKs |
| 30 | `s2_cdc_multiclock_real_design` | stage2 | dual-clock fixture | CDC auto-fix + FEC `EQUIVALENT` |
| 31 | `kg_neo4j_credential_rotation` | security | `.env`; `utils/neo4j_client.py` | hardcoded creds removed; Tier 2 reads from `.env` |
| 32 | `claude_prompt_caching_pass` | LLM cost | every agent's system prompt | per-stage USD cost down (measured); cache-hit rate logged in `results.json` |

---

## Next 90 days (month 3)

Goal: pipeline reproducible on a Linux box from scratch + ibex attempt + LangGraph/MCP decisions + first public demo.

| # | Task | Subsystem | Allowed files | Done criterion |
|---|---|---|---|---|
| 33 | `devcontainer_reproducibility` | infra | `Dockerfile.dev` (NEW); `devcontainer.json` (NEW); `tools.yaml` (NEW); `scripts/install_pdk.sh` | fresh Linux box + `docker build` → full pipeline runs FSM cohort |
| 34 | `ibex_end_to_end_attempt` | foundation + S1-S4 | full pipeline | explicit failure boundary; not claimed to succeed without all 9 done-criteria in [RTL_TO_GDSII_PIPELINE.md](RTL_TO_GDSII_PIPELINE.md) §"Pipeline done criteria" |
| 35 | `langgraph_decision_v1` | toolchain | `/toolchain-plan langgraph` task | decision doc + measurable criterion for revisit |
| 36 | `mcp_server_optional_v1` | distribution | new `tools/mcp_server/` (only if decision is adopt) | `rtl-autopilot-verify` MCP server exposes `fec_check` |
| 37 | `cli_resume_and_partial_pipeline_flags` | CLI | `cli.py` | `--from-stage`, `--only-stage`, `--no-stage4`, `--verify-only` all wired |
| 38 | `eval_harness_e2e_v2_with_cost_regression` | benchmark + eval | `benchmarks/run_e2e_eval.py` | per-commit cost regression in CI |
| 39 | `public_readme_v1` | docs | `README.md` (REWRITE from empty) | install + first-run instructions + reproducible commands |
| 40 | `golden_tests_full_run` | stage1 | `golden_tests/` (all 18) | document the 12 timing/structural cases' Stage-1 verdicts |
| 41 | `pdk_install_asap7_v1` | stage4 + PDK | `scripts/install_pdk.sh` (asap7) | third installed PDK + multi-PDK regression |
| 42 | `repo_cleanup_orphans_v2` | cleanup | top-level zip bundles → moved into `runs/<task>/`; `output/`/`outputs/`/`test_output/` retired | one explicit cleanup commit |

---

## Beyond 90 days (qualitative)

- **Memory Tier 3 (embeddings)** — only after Tier 1 retrieval-assist-rate measured < 0.6 on a labeled cohort.
- **OpenLane2 evaluation** — when Stage 4 stable on 3 PDKs + 3 real designs.
- **Second formal engine (ABC cec)** — when Yosys equiv `UNDETERMINED` rate is the dominant bottleneck.
- **Multi-corner timing** — when single-corner timing analysis is no longer the long pole.
- **Property verification (SVA)** — when end-to-end FEC is reliable.
- **AI repair beyond Stage 1** — when Stage 1 FEC-gating is proven.
- **Workflow memory (cross-repo trends)** — when Tier 1 is populated on ≥ 3 repos.
- **Hosted dashboard** — only when local SPA is being used and there's demand.
- **MCP catalog listings** — when MCP server demonstrates non-trivial usage.
- **GitHub Action for partial pipelines (`verify-only`)** — optional surface; pairs with [build-check-flow](../.claude/commands/build-check-flow.md) (which already plans this).

---

## Per-task standard format

For every task above, the `runs/<task>/` bundle contains:

```
RESULTS.md                  # human report with the 9 lifecycle fields
state.json                   # orchestrator RunState (for runtime tasks)
manifest.json                # bundle file list + SHA256s
claim_boundaries.md          # what works / what doesn't / what is unknown
reproducer.sh                # one command regenerates results.json
results/
  results.json               # canonical schema (DASHBOARD_AND_OUTPUT_PLAN.md)
artifacts/
  <stage>/manifest.json + outputs
  changed_files.txt
  allowed_files.txt
prompts/
  next_prompt.md             # the exact prompt for the next task
logs/
  <stage>.log (gzipped if large)
```

Tasks that skip a section must document why in `RESULTS.md` under "Blockers".

---

## Done = the 9 product-readiness checks

A run is product-ready iff:

1. `foundation_ok=True`.
2. `s1.remaining_errors=0` AND (when applicable) `s1.fec_against_original=EQUIVALENT`.
3. `s2.compile_ok=True` AND `s2.coverage ≥ target` (or `partial_coverage` flag).
4. `s3.compile_ok=True` AND every `s3.fec_verdict=EQUIVALENT`.
5. `timing.timing_passed=True`.
6. `s4.synthesis_passed ∧ s4.timing_passed ∧ s4.drc_clean ∧ s4.lvs_clean ∧ exists(s4.gds_file)`.
7. `pipeline_fec.verdict=EQUIVALENT`.
8. `claim_boundaries.md` is consistent with the metrics.
9. `reproducer.sh` regenerates `results.json` byte-identically.

Default for any task lacking all 9 → **not product-ready**, surfaced in `RESULTS.md`'s verdict line.

---

## What this roadmap is NOT

- Not a feature wishlist.
- Not a marketing claim.
- Not a fixed sequence — re-evaluate after each task lands. Use `/next-step` to pick the next.
- Not the FEC/PR-review wedge plan from `docs/EXECUTION_ROADMAP.md` (which is **superseded** by this doc inside the reset direction).
