# REPO_REUSE_STRATEGY.md

**Date.** 2026-05-13.
**Status.** Single source of truth on what we keep, salvage, replace,
defer, and delete from the existing repository to support the
recommended A + K + H + L bundled wedge.

Anchored in
[runs/billion_dollar_wedge_discovery/artifacts/repo_capability_inventory.csv](../runs/billion_dollar_wedge_discovery/artifacts/repo_capability_inventory.csv).
Refines and stays compatible with
[docs/KG_RAG_REUSE_DECISION.md](KG_RAG_REUSE_DECISION.md) and
[docs/AGENT_REUSE_DECISION.md](AGENT_REUSE_DECISION.md).

---

## Five categories

| Category | Meaning |
|---|---|
| **KEEP_NOW** | Inside the wedge blast radius today. Edits via the normal task lifecycle. |
| **BUILD_NEXT** | Not built yet; on the Phase 2–4 critical path. |
| **SALVAGE** | Old code whose *shape* (not direct import) feeds Phase 5–8 work. ~700 LoC total after rewrite. |
| **DEFER** | Pre-pivot pipeline scaffolding. Untouched until a clear reuse signal. |
| **DELETE_LATER** | Pure dead weight or out-of-scope. Retired in the Phase 2 GA + 1 cleanup PR. |

The cleanup PR (Phase 2 GA + 1) retires every DELETE_LATER item in
**one explicit commit per cohesive group**, each green on the full test
suite, with grep evidence of zero use. **Per CLAUDE.md §6, no side-
effect cleanup.**

---

## KEEP_NOW — the wedge surface

These are load-bearing today. Edits follow CLAUDE.md and TESTING_RULES.md.

| Surface | Why |
|---|---|
| [shared/formal_equivalence.py](../shared/formal_equivalence.py) | The engine. B9-sound. 205 unit tests + 22 integration tests passing. |
| [tests/unit/test_formal_equivalence.py](../tests/unit/test_formal_equivalence.py) | Regression suite enforcing the B9 contract + B3/B4/B6 + B9-followup-2. |
| [tests/integration/test_sv_real_rtl.py](../tests/integration/test_sv_real_rtl.py) + [test_sv_real_rtl_benchmark.py](../tests/integration/test_sv_real_rtl_benchmark.py) | Real-RTL integration; backs the B3C/B3D claims. |
| [tests/fixtures/sv_real_rtl_benchmark/](../tests/fixtures/sv_real_rtl_benchmark/) | 5 SV fixtures (FSM/FIFO/regfile/UART/arbiter). Digest `3de14b25fcd835ee` depends on byte-stability. |
| [foundation/sv_converter.py](../foundation/sv_converter.py) + [foundation/dialect_detector.py](../foundation/dialect_detector.py) | SV frontend (sv2v wrapper + dialect router). Inside the FEC blast radius. |
| [benchmarks/designs/{fsms,picorv32,ibex}](../benchmarks/designs/) | FSM cohort (100 designs) + picorv32 RV32IMC + ibex SV submodules. Eval cohorts. |
| [benchmarks/run_*.py + run_benchmark.py](../benchmarks/) | Benchmark harnesses. |
| [runs/b9_*](../runs/) + [runs/b3*](../runs/) + [runs/b4_macro_support/](../runs/b4_macro_support/) + [runs/b6_module_selection/](../runs/b6_module_selection/) | Audit-chain evidence. Reproducibility witnesses. |
| [.claude/skills/](../.claude/skills/) + [.claude/commands/](../.claude/commands/) | Process discipline (fec-soundness, eval-harness, formal-review, github-native-distribution, b9-diagnose, fec-fix, build-check-flow, etc.). Compounds contributor productivity. |
| [scripts/](../scripts/) | Task lifecycle (create_task_skeleton, validate_task_artifacts, package_task_artifacts, task_status, check_forbidden_files, extract_changed_files, bootstrap_worktree). |
| [docs/](../docs/) | Strategy + audit + scaling + claim-boundary discipline. |
| [.gitmodules](../.gitmodules) | Submodule pointers (ibex, picorv32). Required for benchmark cloning. |
| [Pipfile](../Pipfile) + [requirements.txt](../requirements.txt) | Python env definitions. Will get a `pyproject.toml` overlay once the package layout is finalized. |

---

## BUILD_NEXT — Phase 2–4 critical path

Order is the Phase 2 → 4 sequence in
[EXECUTION_ROADMAP.md](EXECUTION_ROADMAP.md) as amended by
[PIVOT_DECISION.md](PIVOT_DECISION.md).

| Surface | Layer | When |
|---|---|---|
| `action/` (new directory) — `action.yml` + Python runner that calls the engine, posts PR comment, uploads artifacts | GitHub Action | Phase 2, T4 |
| `tapeoutai/` Python package (new) — replaces legacy `cli.py` + `main.py`; provides `tapeoutai.eval`, `tapeoutai.cli`, `tapeoutai.action_runner`, `tapeoutai.mcp_server` | CLI + library + Action runner + MCP server | Phase 2–3, T4 / T4-B / T6 |
| `tapeoutai/mcp_server.py` — single MCP tool `fec_check` over the engine | MCP server | Phase 2, T4-B (NEW per PIVOT_DECISION.md) |
| `tapeoutai/eval.py` — `make eval` entry point; emits combined `results.json` from FSM + picorv32 + B3D cohorts | Eval harness MVP | Phase 2–3, T3 |
| `tapeoutai/cli.py` — `tapeoutai check` CLI | CLI | Phase 3, T6 |
| `runs/eval_baseline/` (new) — first combined-cohort results.json | Eval baseline | Phase 3 |
| `tapeoutai/leaderboard/` — scripts that run named AI-RTL tool outputs through the engine and publish to `tapeoutai.dev/leaderboard` | Leaderboard | Phase 3, T6-B (NEW) |
| `tapeoutai/audit/` — Ed25519 signer + audit-ledger entry spec | Audit ledger | Phase 4, T-Audit (NEW) |
| `pyproject.toml` — package config; replaces ad-hoc `Pipfile` install | Build | Phase 3 |
| New `README.md` (replacing the current empty one) | Public README | Phase 3 |

The package layout choice (`tapeoutai/`) is recommended in
[recommended_company_direction.md §"14-day plan"](../runs/billion_dollar_wedge_discovery/artifacts/recommended_company_direction.md).

---

## SALVAGE — old code whose shape feeds Phase 5–8

These are not direct imports. They are *prompts*, *control loops*, or
*data-walk scripts* worth re-implementing in a clean substrate.

| Old surface | Shape salvaged | When | Total LoC after rewrite |
|---|---|---|---|
| [agents/stage1_healing/healer_agent.py](../agents/stage1_healing/healer_agent.py) + [verifier_agent.py](../agents/stage1_healing/verifier_agent.py) | Healer prompt template + verifier-loop shape | Phase 6 (AI repair) | ~200 LoC of prompts |
| [agents/stage2_verification/simulation_agent.py](../agents/stage2_verification/simulation_agent.py) + [testbench_agent.py](../agents/stage2_verification/testbench_agent.py) | iverilog/Verilator subprocess plumbing for CEX replay | Phase 5 (eval harness) | ~100 LoC after rewrite |
| [kg/opensource_miner.py](../kg/opensource_miner.py) | Commit-walk + iverilog/Verilator classification (NOT the Neo4j store) | Phase 5 (labeled-corpus assembly) | ~300 LoC after rewrite |
| [kg/auto_updater.py](../kg/auto_updater.py) | Proof-verified-pair write-back shape (NOT the Neo4j store) | Phase 8 (workflow memory) | ~200 LoC after rewrite, content-addressed JSON/SQLite store |

Total salvage budget: **~800 LoC of patterns** at most. Everything else
under `agents/`, `kg/`, `core/`, `orchestrator/`, `foundation/` (other
than `sv_converter` + `dialect_detector`) is parked.

No direct imports of `agents/*`, `kg/*`, `core/*`, `orchestrator/*` into
the new `tapeoutai/` package. Salvage means *re-implement using the
pattern*, not *re-import*.

---

## DEFER — pre-pivot pipeline scaffolding

These stay intact (CLAUDE.md §6 forbids side-effect cleanup) but no new
code imports them.

| Surface | Why deferred |
|---|---|
| [cli.py](../cli.py) (pre-pivot pipeline CLI) | DEFER_AND_REPLACE by `tapeoutai/cli.py`. |
| [main.py](../main.py) | Trivial pipeline entry; replaced by new CLI. |
| [dashboard.py](../dashboard.py) + [dashboard_preview.html](../dashboard_preview.html) | Hosted dashboard deferred per DEFERRED_WORK.md. Not extended. |
| [report_generator.py](../report_generator.py) | Pipeline-only HTML report; replaced by formal-review PR comment template. |
| [run_tests.py](../run_tests.py) + [verify_pipeline.py](../verify_pipeline.py) | Pipeline-only test runners; replaced by pytest + per-task `run_eval.py`. |
| [core/](../core/) | Pipeline glue (ProjectManager / PerfectOrchestrator / metrics / pdk_config). Not on the wedge critical path. |
| [orchestrator/pipeline_orchestrator.py](../orchestrator/pipeline_orchestrator.py) (1259 LoC) | Stage 1–4 pipeline coupling; not a wedge surface. |
| [orchestrator/interactive_controller.py](../orchestrator/interactive_controller.py) (559 LoC) | Wrong UX for PR-native. |
| [foundation/foundation_orchestrator.py](../foundation/foundation_orchestrator.py) + [project_bundle.py](../foundation/project_bundle.py) + [design_database.py](../foundation/design_database.py) + [design_enricher.py](../foundation/design_enricher.py) + [design_metrics.py](../foundation/design_metrics.py) + [constraint_validator.py](../foundation/constraint_validator.py) + [query_interface.py](../foundation/query_interface.py) + [fsm_extractor.py](../foundation/fsm_extractor.py) + [sdc_parser.py](../foundation/sdc_parser.py) + [tool_integration.py](../foundation/tool_integration.py) + [vcd_parser.py](../foundation/vcd_parser.py) | Pipeline-internal. `vcd_parser.py` could later improve CEX rendering. `project_bundle.py` is a template for Action multi-file discovery. Salvage individually if needed. |
| [agents/stage1_healing/](../agents/stage1_healing/) (other than healer/verifier salvage) | Pipeline. DEFER_AND_DOWNSIZE. |
| [agents/stage2_verification/](../agents/stage2_verification/) (other than simulation/testbench salvage) | DEFER. CDC + coverage are not wedge-relevant. |
| [agents/stage3_optimization/](../agents/stage3_optimization/) | DEFER. The wedge proves what AI ships; optimization is downstream. |
| [shared/constraints.py](../shared/constraints.py) + [shared/validation.py](../shared/validation.py) + [shared/config.py](../shared/config.py) + [shared/cost_tracker.py](../shared/cost_tracker.py) + [shared/context_injection.py](../shared/context_injection.py) | Pipeline-internal. `cost_tracker` may be useful for AI-repair cost telemetry (Phase 6); `config` for the Anthropic client. Salvage individually. |
| [shared/temp_manager.py](../shared/temp_manager.py) | UNKNOWN_NEEDS_AUDIT. Grep before any cleanup: `grep -r 'temp_manager' shared/ tests/`. Likely safe to keep. |
| [src/](../src/) — error/lint/verilog/yosys parsers | Could improve CEX rendering. DEFER. |
| [AUDIT.md](../AUDIT.md) + [PROJECT.md](../PROJECT.md) | Pre-pivot strategy notes; provenance only. |

---

## DELETE_LATER — Phase 2 GA + 1 cleanup PR

Bundle into a single explicit cleanup PR after Phase 2 GA. Each cohesive
group is one commit. Each commit is green on the full test suite. Each
commit cites grep evidence of zero use.

| Group | Files |
|---|---|
| Stage 4 / physical / timing / empty support | `agents/stage4_physical/` (~3000 LoC), `agents/timing/` (~800 LoC), `agents/support/` (empty) |
| Neo4j stack | `kg/deterministic_seeder.py` (2789 LoC), `kg/knowledge_scraper.py` (1568 LoC), `kg/neo4j_loader.py` (769 LoC), `utils/neo4j_client.py`, `test_neo4j.py` |
| Physical-design KG data | `pd_kg_data.py` (367 LoC), `load_pd_knowledge_graph.py` (217 LoC) |
| Build cache / junk | `parser.out` (2.4 MB), `parsetab.py` (217 KB), `_762_:` + `_771_:` + `_812_:` + `_816_:`, empty `README.md` |
| Stale outputs / backups | `backups/stage1_originals/`, `golden_tests/`, `test_suite/`, `test_output/`, `outputs/`, `output/`, `Extra/` |
| Scraped knowledge | `data/knowledge/scraped_knowledge_golden/` (move off-repo first if anyone wants to keep it for research) |

The new `README.md` lands as part of the Phase 3 public README task,
not the cleanup PR. The current empty `README.md` is replaced, not
removed.

---

## What CANNOT be deleted by side effect

Per CLAUDE.md §6, side-effect cleanup is forbidden. Specifically:

- No PR that does anything other than retirement may remove any of
  the DELETE_LATER items.
- The cleanup PR after Phase 2 GA is the *only* path to retirement.
- The cleanup PR must cite grep evidence of zero use for each file
  removed.
- A failed grep (i.e., the file *is* used by a wedge surface) blocks
  retirement of that file.

---

## Enforcement

| Anti-pattern | What to do |
|---|---|
| New import from `kg/*` into a wedge surface | Reject PR; redirect author to this doc + [KG_RAG_REUSE_DECISION.md](KG_RAG_REUSE_DECISION.md). |
| New import from `agents/*` into a wedge surface | Reject PR; redirect to this doc + [AGENT_REUSE_DECISION.md](AGENT_REUSE_DECISION.md). |
| New import from `orchestrator/*`, `core/*` | Same. |
| Reviving `dashboard.py` | Reject PR per DEFERRED_WORK.md. |
| Adding a Neo4j dependency | Reject PR per KG_RAG_REUSE_DECISION.md §"What this means right now". |
| Re-implementing `cli.py`'s pipeline-CLI behavior in `tapeoutai/cli.py` | Reject PR; `tapeoutai/cli.py` is the FEC CLI, not the pipeline CLI. |
| Stage 4 / physical-design surface anywhere | Reject PR per CLAUDE.md §4. |

---

## See also

- [repo_capability_inventory.csv](../runs/billion_dollar_wedge_discovery/artifacts/repo_capability_inventory.csv) — full machine-readable matrix.
- [KG_RAG_REUSE_DECISION.md](KG_RAG_REUSE_DECISION.md) — KG/RAG specifics.
- [AGENT_REUSE_DECISION.md](AGENT_REUSE_DECISION.md) — agent specifics.
- [DEFERRED_WORK.md](DEFERRED_WORK.md) — standing non-goals.
- [SCALING_OPERATING_MODEL.md](SCALING_OPERATING_MODEL.md) — what is automated at which stage.
- [OSS_RELEASE_GATES.md](OSS_RELEASE_GATES.md) — what gates apply at each release tier.
