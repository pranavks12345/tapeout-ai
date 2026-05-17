# full_repo_tree_summary.md

Snapshot of every top-level directory + load-bearing top-level file in `rtl-autopilot/` as of 2026-05-13. Marks each entry with **origin** (original RTL-to-GDSII vision vs. later FEC/PR-review pivot vs. legacy/orphan) and a deeper-inspection flag.

Legend:
- **Origin:** `original` (part of the RTL-to-GDSII vision) · `pivot` (added during the FEC/PR-review pivot) · `legacy` (pre-pipeline scratch) · `mixed` · `unknown`
- **Status:** `working` · `partial` · `scaffold` · `stale` · `unknown`
- **Decision:** `KEEP_NOW` · `KEEP_LATER` · `REWRITE` · `REFERENCE_ONLY` · `DELETE_LATER` · `UNKNOWN`
- **Inspect?:** `yes` = needs a dedicated read pass before any change · `no` = covered by this audit

---

## Top-level directories

| Dir | Origin | Status | Role | Decision | Inspect? |
|---|---|---|---|---|---|
| `foundation/` | original | working | **Stage 0 of the pipeline.** Pyverilog AST + regex fallback, sv2v wrapper, dialect detector, FSM extractor, SDC/VCD parsers, design enricher/metrics, unified query interface, constraint validator, tool integration (iverilog/Verilator/Yosys). Single source of truth for downstream stages. | KEEP_NOW | yes — contracts to harden (SV pre-elab, FSM consistency) |
| `agents/` | original | mixed | Stage 1–4 agent families. `stage1_healing/` (10 files, 2 parallel "ultimate_*" families — duplicates exist), `stage2_verification/` (CDC, testbench, sim, coverage), `stage3_optimization/` (power/area + Yosys + FEC gate), `stage4_physical/` (OpenROAD/DRC/LVS + pd_knowledge_graph/), `timing/` (OpenSTA via Docker), `support/` (empty). | KEEP_NOW (active stages) / REWRITE (`ultimate_*` collapse) / DELETE_LATER (empty `support/`) | yes — collapse duplicates, FEC-gate Stage 1, fix Stage 3 splice |
| `orchestrator/` | original | working | `pipeline_orchestrator.py` (chains Foundation → S1 → S2 → S3 → Timing → S4 with outer healing loop) + `interactive_controller.py` (dashboard-callback wizard). Wired end-to-end. | KEEP_NOW | yes — retry/rollback/resume semantics need spec |
| `shared/` | mixed | working | FEC engine, ConstraintManager, context injection, cost tracker, temp manager, validation, config. `formal_equivalence.py` is the single strongest asset (84+ unit tests). | KEEP_NOW | yes — FEC gating semantics for non-FEC stages |
| `core/` | original | partial | Project state (`project_context`, `project_manager`, `design_state`), QoR rollup (`metrics`), **PDK config (5 PDKs)**. PDK abstraction is real and used by Stage 4. `main.py` ref to nonexistent `PerfectOrchestrator`. | KEEP_NOW (`pdk_config`, state) / REFERENCE_ONLY (`PerfectOrchestrator` mentions) | yes — formalize cross-stage state object |
| `kg/` | original (intent) / pivot (downgrade) | partial | Deterministic seeder (40 patterns), open-source miner (1,898 fixes from 19 repos), auto-updater, scraper, Neo4j loader. 7,309 nodes / 33,712 rels. Zero pipeline-learned fixes in practice. | REWRITE (substrate) — keep miner/seeder shape, replace Neo4j with tiered memory (JSON → SQLite → optional Neo4j). | yes — re-plan in [memory_kg_rag_design.md](memory_kg_rag_design.md). |
| `utils/` | original | partial | `neo4j_client.py` only. Hardcoded credentials. Used by Stage 1 healer for KG lookups. | REWRITE (credentials + extract to memory layer) | yes |
| `data/` | original | working data | `data/knowledge/scraped_knowledge_golden/` — corpus that feeds the KG seeder. | KEEP_LATER (move off-repo) | no for this reset |
| `tools/` | original | scaffold | Empty placeholder. | DELETE_LATER | no |
| `src/` | legacy | stale | Legacy parsers (`verilog_parser.py`, `lint_parser.py`, `yosys_parser.py`, `error_parser.py`). Only `yosys_parser.py` is referenced today. | REFERENCE_ONLY / DELETE_LATER (most) | yes |
| `benchmarks/` | original | working | 100-FSM NYU GUIDE cohort (`designs/fsms`), picorv32 + ibex submodules, `fsm_baseline.py`, `fsm_mutation_seeder.py`, `run_benchmark.py`, `run_10_fsms_full.py`. | KEEP_NOW | no |
| `benchmarks/results/` | original | working | Per-run JSON (FSM baseline / full pipeline / mutation / picorv32 timestamps). | KEEP_NOW | no |
| `benchmarks/designs/` | original | working | RTL cohorts. `fsms/FSM1..FSM100/`. `ibex/`, `picorv32/` are submodules. | KEEP_NOW | no |
| `golden_tests/` | original | working | 18 buggy/fixed Verilog pairs (syntax / semantic / structural / timing). 6/9 pass on Stage 1. | KEEP_NOW | no |
| `tests/` | original | partial | `tests/unit/test_formal_equivalence.py` (84) + smaller CDC / sim / testbench / healer-window suites. `tests/integration/` is **empty**. `tests/fixtures 2/` is a macOS dup. | KEEP_NOW (unit) / DELETE_LATER (`fixtures 2`) / REWRITE (build integration suite) | yes |
| `test_suite/` | legacy | unknown | Pre-pipeline test scratch (date 2026-02-18). Not referenced. | REFERENCE_ONLY | yes |
| `test_output/` | legacy | stale | `demo_motor_ctrl/` + `report.json`. Old dashboard run output. | DELETE_LATER | no |
| `output/`, `outputs/` | mixed | working | Default pipeline output dirs. `output/` has demo runs with GDS files + duplicates (`*_2.v`). `outputs/` has one `counter.gds`. | REWRITE (consolidate into one canonical run-output convention) | yes |
| `backups/` | legacy | stale | `stage1_originals/` — Stage 1 healer's original-file backups. | DELETE_LATER (or move into `runs/`) | no |
| `Extra/` | legacy | stale | Pre-pipeline god-tier test scratch. | REFERENCE_ONLY | no |
| `runs/` | mixed | working | Per-task run bundles (audit/benchmark/strategy). Includes both original-pipeline runs (`smoke_test_task`) and pivot runs (`b3_*`, `b4_*`, `b6_*`, `b9_*`, `billion_dollar_wedge_discovery`, `strategy_full_repo_audit`, `tapeout_operating_system_v2`). | KEEP_NOW | no |
| `docs/` | mixed | working | Strategy + audits + lifecycle docs. Many docs are pivot-era and **superseded** by this reset (see notes in [original_project_reconstruction.md](original_project_reconstruction.md)). | KEEP_NOW (lifecycle/testing/claim-boundary) / REFERENCE_ONLY (pivot strategy docs) | yes |
| `scripts/` | pivot | working | Task lifecycle helpers (`create_task_skeleton`, `validate_task_artifacts`, `package_task_artifacts`, `task_status`, `check_forbidden_files`, `extract_changed_files`, `bootstrap_worktree`). | KEEP_NOW | no |
| `.claude/` | pivot | working | `skills/`, `commands/`, `settings.local.json`. Currently FEC-pivot-flavored — this reset adds RTL-to-GDSII skills/commands/agents alongside. | KEEP_NOW (expand for original pipeline) | yes |
| `.git/`, `.gitmodules`, `.gitignore` | infra | working | Git state. Submodules: ibex, picorv32. | KEEP_NOW | no |
| `.pytest_cache/` | infra | working | pytest cache. | n/a | no |
| `__pycache__/` | infra | working | Python bytecode. | n/a | no |
| `.env` | infra | working | `ANTHROPIC_API_KEY`, `NEO4J_*`, `PDK_ROOT`. **`utils/neo4j_client.py` hardcodes credentials elsewhere** — rotation task pending. | KEEP_NOW | no |

---

## Top-level files

| File | Origin | Status | Role | Decision | Inspect? |
|---|---|---|---|---|---|
| `CLAUDE.md` | pivot → reset | working | Operating manual. **Rewritten by this reset** to point at RTL-AUTOPILOT instead of the FEC/PR-review wedge. | KEEP_NOW | no — just edited |
| `PROJECT.md` | original | working | The most accurate file-by-file repo map. Pre-dates the pivot. | KEEP_NOW (canonical reference) | no |
| `README.md` | original | stale | **0 bytes.** | REWRITE (Phase 3+ task) | no |
| `Makefile` | pivot | working | Task lifecycle wrappers. | KEEP_NOW | no |
| `Pipefile`, `requirements.txt` | original | working | Python env. | KEEP_NOW (overlay `pyproject.toml` later) | no |
| `cli.py` | original | working | Top-level CLI (`python cli.py run …`). Wraps `PipelineOrchestrator.run()`. | KEEP_NOW | yes — clean up flag surface for output bundle |
| `dashboard.py` + `dashboard_preview.html` | original | partial | Single-process HTTP demo dashboard + UI. Works for demos; not multi-user. | KEEP_LATER (replace) | yes — see [dashboard_and_output_plan.md](dashboard_and_output_plan.md) |
| `main.py` | legacy | stale | Imports `PerfectOrchestrator` that does not exist. | REFERENCE_ONLY / DELETE_LATER | no |
| `verify_pipeline.py` | legacy | stale | Superseded by `orchestrator/pipeline_orchestrator.py`. | DELETE_LATER | no |
| `report_generator.py` | original | partial | HTML report writer called from `cli.py`. | KEEP_NOW (until artifact bundle replaces) / REWRITE | yes |
| `run_tests.py` | legacy | stale | Superseded by `pytest`. | DELETE_LATER | no |
| `load_pd_knowledge_graph.py` | legacy | stale | Orphan KG loader. | DELETE_LATER | no |
| `pd_kg_data.py` | legacy | stale | Orphan PD KG static data (43 KB). | DELETE_LATER | no |
| `test_neo4j.py` | legacy | stale | Neo4j smoke test. | DELETE_LATER | no |
| `parser.out` (2.2 MB) | infra leak | stale | Pyverilog/PLY generated artifact. | DELETE_LATER | no |
| `parsetab.py` (217 KB) | infra leak | stale | PLY parser table. | DELETE_LATER | no |
| `temp.vvp` | infra leak | stale | iverilog scratch binary. | DELETE_LATER | no |
| `_762_:`, `_771_:`, `_812_:`, `_816_:` | infra leak | stale | Zero-byte sentinel files. | DELETE_LATER | no |
| `AUDIT.md` (48 KB) | pivot | working | Older repo audit. | REFERENCE_ONLY | yes — mine for facts |
| `b3_*_bundle.zip`, `b9_*_bundle.zip`, etc. | pivot | working | Run bundles produced by past audits. | KEEP_LATER (move to `runs/.../`) | no |
| `billion_dollar_wedge_discovery_bundle.zip` (135 KB) | pivot | working | Strategy run bundle. | KEEP_LATER (already mirrored in `runs/`) | no |
| `*_2.v`, `*_2.gds`, `*_2.sdc` under `output/` | infra leak | stale | macOS Finder dup files. | DELETE_LATER | no |

---

## Where the original RTL-to-GDSII vision lives

Listed in the order data flows through it (also reflected in [rtl_to_gdsii_pipeline.md](rtl_to_gdsii_pipeline.md)):

1. **`cli.py`** + `core/project_context.py` + `core/project_manager.py` — intake of user goals + RTL path.
2. **`foundation/`** — design ingestion.
3. **`agents/stage1_healing/`** — RTL repair.
4. **`agents/stage2_verification/`** — CDC + testbench + sim + coverage.
5. **`agents/stage3_optimization/`** — power/area + FEC gate.
6. **`agents/timing/`** — OpenSTA timing.
7. **`agents/stage4_physical/`** — OpenROAD P&R + DRC/LVS + healing.
8. **`core/pdk_config.py`** — PDK abstraction across Stages 3, timing, 4.
9. **`orchestrator/pipeline_orchestrator.py`** — chain + outer healing loop.
10. **`shared/formal_equivalence.py`** — FEC primitive callable everywhere.
11. **`shared/constraints.py`** — user intent passed through every stage.
12. **`output/`** + `report_generator.py` + `dashboard.py` — current output surface (to be replaced by an artifact bundle).
13. **`kg/`** + `utils/neo4j_client.py` — memory layer (substrate to be replaced).
14. **`benchmarks/`** + `golden_tests/` + `tests/` — evidence.

---

## Where the FEC/PR-review pivot lives (now downgraded to "useful subroutine")

The pivot left **substrate**, not a separate codebase. The same FEC engine, benchmark cohort, and run-bundle workflow continue to be useful inside the original pipeline; the pivot's wedge framing (GitHub Action only, no Stage 4) is what is reversed.

Pivot-era artifacts still on disk (kept for evidence, **classification downgraded**):

- `docs/PIVOT_DECISION.md`, `docs/BILLION_DOLLAR_WEDGE_DISCOVERY.md`, `docs/CATEGORY_CREATION_STRATEGY.md`, `docs/COMPETITIVE_POSITIONING.md`, `docs/STARTUP_STRATEGY.md`, `docs/AGENT_REUSE_DECISION.md`, `docs/KG_RAG_REUSE_DECISION.md`, `docs/REPO_REUSE_STRATEGY.md`, `docs/OSS_RELEASE_GATES.md`, `docs/SCALING_OPERATING_MODEL.md`, `docs/CONTRIBUTOR_OPERATING_MODEL.md`, `docs/HOOKS_PLAN.md`, `docs/PARALLEL_WORKFLOW.md`, `docs/WORKTREE_PLAYBOOK.md`, `docs/EXECUTION_ROADMAP.md` (Phase 2–8 wedge framing), `docs/TapeOutAI_ONE_PAGER.md`.
- `runs/b3_*`, `runs/b4_*`, `runs/b6_*`, `runs/b9_*`, `runs/billion_dollar_wedge_discovery/`, `runs/strategy_full_repo_audit/`, `runs/tapeout_operating_system_v2/`.
- `.claude/skills/{fec-soundness, formal-review, eval-harness, github-native-distribution}` — kept; useful in the original pipeline too.
- `.claude/commands/{b9-diagnose, fec-fix, build-check-flow, soundness-review, bundle-review, claim-boundary-check, forbidden-file-check, validate-task, package-task, task-status, new-task, next-prompt}` — kept; original-pipeline commands listed in section 13 are added alongside.

---

## What needs a deeper inspection before any change

Marked `Inspect? = yes` above; aggregating here so the next session can fan out:

1. `foundation/sv_converter.py`, `foundation/dialect_detector.py`, `foundation/foundation_orchestrator.py`, `foundation/design_database.py`, `foundation/fsm_extractor.py`, `foundation/design_enricher.py`, `foundation/design_metrics.py` — Stage 0 contracts + SV path.
2. `agents/stage1_healing/{stage1_orchestrator, ultimate_*}.py` — pick the one healing agent family; FEC-gate it.
3. `agents/stage2_verification/{coverage_agent, verilator_coverage, simulation_agent}.py` — find why coverage = 0.
4. `agents/stage3_optimization/stage3_orchestrator.py` — splice bug.
5. `agents/timing/timing_agent.py` — WNS-always-zero behavior.
6. `agents/stage4_physical/{stage4_orchestrator, openroad_client, drc_agent, lvs_agent, physical_*}.py` — Linux DRC/LVS, second PDK.
7. `orchestrator/pipeline_orchestrator.py` + `orchestrator/interactive_controller.py` — retry/rollback/resume + checkpoint UX.
8. `shared/constraints.py`, `shared/context_injection.py` — what flows where.
9. `kg/{auto_updater, opensource_miner, deterministic_seeder, knowledge_scraper, neo4j_loader}.py`, `utils/neo4j_client.py` — memory layer rebuild.
10. `core/pdk_config.py`, `core/project_context.py`, `core/project_manager.py`, `core/design_state.py`, `core/metrics.py` — cross-stage state.
11. `cli.py`, `dashboard.py`, `dashboard_preview.html`, `report_generator.py` — output surface.
12. `docs/{TASK_LIFECYCLE,TESTING_RULES,CLAIM_BOUNDARY_STANDARD,PROMPT_PATTERNS,PARALLEL_WORKFLOW}.md` — lifecycle still binding; just re-pointed at the original direction.
13. `tests/` — design contract tests; integration suite; mutation seeder fix.
14. `src/yosys_parser.py` — single referenced legacy parser.

Anything not listed above is **safe to ignore for this reset** but still subject to "no silent deletes" until a dedicated cleanup task.
