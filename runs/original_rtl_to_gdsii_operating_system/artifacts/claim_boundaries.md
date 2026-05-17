# claim_boundaries.md — original_rtl_to_gdsii_operating_system

Mirrors the claim boundaries in `RESULTS.md` for the bundle-validator. Per `docs/CLAIM_BOUNDARY_STANDARD.md`, every claim is traceable to a checked-in source.

---

## What works

1. **CLAUDE.md reset to RTL-AUTOPILOT.** Source: [CLAUDE.md](../../../CLAUDE.md). Verifiable: open file and read sections 1–9. Pivot-era priority order (FEC + GitHub Action) is replaced; RTL-to-GDSII is the project thesis.
2. **Original project reconstruction from code evidence.** Source: [docs/ORIGINAL_PROJECT_RECONSTRUCTION.md](../../../docs/ORIGINAL_PROJECT_RECONSTRUCTION.md). Anchors cited per section: `cli.py:42-48`, `orchestrator/pipeline_orchestrator.py:1-13`, `PROJECT.md §18`, `core/pdk_config.py`, `agents/stage4_physical/openroad_client.py`.
3. **File-level inventory.** Source: [file_inventory.csv](file_inventory.csv). 158 rows covering top-level files + meaningful files under every subsystem.
4. **Subsystem audit reclassification.** Source: [subsystem_audit.md](subsystem_audit.md) + [subsystem_matrix.csv](subsystem_matrix.csv). 18 subsystem groupings; per-subsystem keep/rewrite/defer/delete decision.
5. **Pipeline contract spec.** Source: [docs/RTL_TO_GDSII_PIPELINE.md](../../../docs/RTL_TO_GDSII_PIPELINE.md). Six stages + two cross-cutting gates; typed contract sketch; failure-mode table; done criteria.
6. **Agent system spec.** Source: [docs/AGENT_SYSTEM_DESIGN.md](../../../docs/AGENT_SYSTEM_DESIGN.md) + [agent_matrix.csv](agent_matrix.csv). 15 agents + 2 cross-cutting; per-agent contract; eval requirements.
7. **Orchestrator spec.** Source: [docs/ORCHESTRATOR_DESIGN.md](../../../docs/ORCHESTRATOR_DESIGN.md). `RunState` / `Budget` / `StageRecord` types; per-stage retry policy; resume contract.
8. **Memory tiered model.** Source: [docs/MEMORY_KG_RAG_DESIGN.md](../../../docs/MEMORY_KG_RAG_DESIGN.md). Tier 0/1/optional 2/deferred 3; SQLite schema; retrieval contract; eval contract.
9. **Output bundle canonicalization.** Source: [docs/DASHBOARD_AND_OUTPUT_PLAN.md](../../../docs/DASHBOARD_AND_OUTPUT_PLAN.md). `results.json` schema; per-stage manifest; reproducer.sh; dashboard contract.
10. **Toolchain plan.** Source: [docs/TOOLCHAIN_PLAN.md](../../../docs/TOOLCHAIN_PLAN.md). Per-tool spec; LangGraph/MCP/OpenLane2/FAISS decisions.
11. **Claude OS bridge + 12 skills + 13 commands + 10 subagents.** Source: [docs/CLAUDE_ORIGINAL_PIPELINE_OS.md](../../../docs/CLAUDE_ORIGINAL_PIPELINE_OS.md), `.claude/skills/*/SKILL.md`, `.claude/commands/*.md`, `.claude/agents/*.md`. Harness loads them (verified by system reminders).
12. **7/14/30/60/90 day execution roadmap.** Source: [docs/ORIGINAL_PIPELINE_EXECUTION_ROADMAP.md](../../../docs/ORIGINAL_PIPELINE_EXECUTION_ROADMAP.md). 42 sequenced tasks.
13. **6 next-step prompts.** Source: [../prompts/](../prompts/). Each is a paste-ready prompt with allowed files + evidence + done criteria.
14. **Zero implementation code changed.** Source: [changed_files.txt](changed_files.txt). Only `CLAUDE.md`, `docs/*`, `.claude/*`, `runs/original_rtl_to_gdsii_operating_system/*` were written.

---

## What does not work

1. **Stage 1 is still NOT FEC-gated against original.** Source: `docs/SYSTEM_STATE.md §"Stage 1"` + `agents/stage1_healing/ultimate_healer_agent.py` (no `formal_equivalence_check` call against original). Queued as `s1_fec_gate_against_original` in week 2.
2. **Stage 2 coverage still 0.0 universally.** Source: `benchmarks/results/picorv32_*.json` (every recent run shows `coverage_data.overall = 0.0`). Queued as `s2_coverage_real_numbers` in week 2.
3. **Stage 3 `_split_modules()` off-by-one bug.** Source: `docs/SYSTEM_STATE.md §"Stage 3"` + `agents/stage3_optimization/stage3_orchestrator.py`. Queued as `s3_module_splice_fix` in week 2.
4. **Stage 4 inferred-clean DRC/LVS on macOS.** Source: `docs/SYSTEM_STATE.md §"Stage 4"` + `agents/stage4_physical/{drc,lvs}_agent.py`. Queued as `stage4_linux_real_drc_lvs` in week 3-4.
5. **Mutation seeder reports `not_applicable`.** Source: `docs/SYSTEM_STATE.md §"Benchmarks"` + `benchmarks/fsm_mutation_seeder.py`. Queued as `mutation_seeder_fix` in week 2.
6. **`utils/neo4j_client.py` hardcoded credentials.** Source: the file itself (PROJECT.md §17). Queued as `kg_neo4j_credential_rotation` in month 2.
7. **ibex not end-to-end.** Source: `docs/SYSTEM_STATE.md §"Benchmarks"` + `benchmarks/designs/ibex/`. Queued as `s4_ibex_foundation_first` + `ibex_end_to_end_attempt` in weeks 3-4 + month 3.
8. **4 of 5 PDKs not installed.** Source: `core/pdk_config.py` (paths configured but unused; `docs/SYSTEM_STATE.md` confirms only sky130hd). Queued as `pdk_install_gf180mcu` + `pdk_install_asap7_v1` in week 3-4 / month 3.
9. **README.md is 0 bytes.** Source: `ls -la README.md`. Queued as `public_readme_v1` in month 3.
10. **8 pipeline-testing metrics not produced.** Source: this `results.json` shows them all `null` with explicit reason. Acceptable for a planning-only task per TESTING_RULES.md.
11. **Three live output conventions coexist** (`output/`, `outputs/`, `test_output/`). Queued as `output_canonical_bundle` in week 2.

---

## What is unknown

1. **LangGraph / Temporal / external orchestrator value.** Source: `docs/TOOLCHAIN_PLAN.md §"LangGraph / Temporal / Airflow"`. Decision criteria named; measurement deferred.
2. **OpenLane2 vs raw OpenROAD value.** Source: `docs/TOOLCHAIN_PLAN.md §"OpenLane vs OpenLane2 vs raw OpenROAD"`. Defer to month 3.
3. **Embedding RAG (Tier 3) value.** Source: `docs/MEMORY_KG_RAG_DESIGN.md §"Tier 3 (deferred)"`. Gate: Tier 1 retrieval-assist-rate < 0.6 on a labeled cohort.
4. **MCP server usage.** Source: `docs/TOOLCHAIN_PLAN.md §"MCP"`. Optional Phase 6+ surface.
5. **picorv32 / ibex Stage 4 end-to-end.** Source: `docs/SYSTEM_STATE.md §"Benchmarks"`. Failure boundary explicit in roadmap tasks 20 + 21 + 34.
6. **Linux real DRC/LVS pass rates per PDK.** Source: `docs/SYSTEM_STATE.md §"Stage 4"`. Measure during `stage4_linux_real_drc_lvs`.
7. **Whether `_split_modules()` is the only Stage 3 blocker on picorv32.** Source: `docs/SYSTEM_STATE.md §"Stage 3"`. Other Stage 3 issues may surface during `s3_module_splice_fix`.
8. **Tier 1 SQLite retrieval-assist-rate baseline.** Source: `docs/MEMORY_KG_RAG_DESIGN.md §"Evaluation contract"`. Measure during `memory_retrieval_assist_baseline`.
