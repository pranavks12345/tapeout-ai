# RESULTS.md — original_rtl_to_gdsii_operating_system

**Task.** Full reset of the RTL-AUTOPILOT repo operating system back to the original RTL-to-GDSII autopilot direction. Planning + repo-OS only; no implementation code changes.
**Author.** Claude Opus 4.7 (1M context) — session 2026-05-13.
**Date.** 2026-05-13.
**Commit at start.** `f7f1b73`.
**Verdict.** **product-ready (for a planning-only task)**.

## Pipeline summary

This task did not run the RTL-to-GDSII pipeline. It rebuilt the operating system around it.

| Deliverable | Status | Path |
|---|---|---|
| CLAUDE.md reset to RTL-AUTOPILOT | DONE | [CLAUDE.md](../../CLAUDE.md) |
| Original project reconstruction | DONE | [docs/ORIGINAL_PROJECT_RECONSTRUCTION.md](../../docs/ORIGINAL_PROJECT_RECONSTRUCTION.md) |
| RTL-to-GDSII pipeline design | DONE | [docs/RTL_TO_GDSII_PIPELINE.md](../../docs/RTL_TO_GDSII_PIPELINE.md) |
| Agent system design | DONE | [docs/AGENT_SYSTEM_DESIGN.md](../../docs/AGENT_SYSTEM_DESIGN.md) |
| Orchestrator design | DONE | [docs/ORCHESTRATOR_DESIGN.md](../../docs/ORCHESTRATOR_DESIGN.md) |
| Memory/KG/RAG design | DONE | [docs/MEMORY_KG_RAG_DESIGN.md](../../docs/MEMORY_KG_RAG_DESIGN.md) |
| Dashboard + output plan | DONE | [docs/DASHBOARD_AND_OUTPUT_PLAN.md](../../docs/DASHBOARD_AND_OUTPUT_PLAN.md) |
| Toolchain plan | DONE | [docs/TOOLCHAIN_PLAN.md](../../docs/TOOLCHAIN_PLAN.md) |
| Claude OS bridge doc | DONE | [docs/CLAUDE_ORIGINAL_PIPELINE_OS.md](../../docs/CLAUDE_ORIGINAL_PIPELINE_OS.md) |
| Subagents design | DONE | [docs/CLAUDE_SUBAGENTS_DESIGN.md](../../docs/CLAUDE_SUBAGENTS_DESIGN.md) |
| Execution roadmap (7/14/30/60/90 day) | DONE | [docs/ORIGINAL_PIPELINE_EXECUTION_ROADMAP.md](../../docs/ORIGINAL_PIPELINE_EXECUTION_ROADMAP.md) |
| Repo tree summary | DONE | [artifacts/full_repo_tree_summary.md](artifacts/full_repo_tree_summary.md) |
| File inventory CSV | DONE | [artifacts/file_inventory.csv](artifacts/file_inventory.csv) |
| Subsystem audit + matrix | DONE | [artifacts/subsystem_audit.md](artifacts/subsystem_audit.md) + [artifacts/subsystem_matrix.csv](artifacts/subsystem_matrix.csv) |
| Agent matrix CSV | DONE | [artifacts/agent_matrix.csv](artifacts/agent_matrix.csv) |
| 12 new Claude skills | DONE | `.claude/skills/{rtl-intake,flow-orchestration,openroad-openlane-flow,report-analysis,timing-debug,drc-lvs-debug,agent-design,kg-rag-memory,dashboard-output,old-code-reuse,pipeline-testing,toolchain-research}/SKILL.md` |
| 13 new Claude commands | DONE | `.claude/commands/{original-repo-scan,old-code-audit,pipeline-plan,agent-plan,orchestrator-plan,toolchain-plan,memory-plan,dashboard-plan,stage-build-plan,scoped-implement,run-review,artifact-review,next-step}.md` |
| 10 new Claude subagents | DONE | `.claude/agents/{repo-cartographer,pipeline-architect,orchestrator-architect,agent-architect,toolchain-researcher,report-debugger,memory-architect,dashboard-architect,implementation-builder,artifact-reviewer}.md` |
| 6 next-step prompts | DONE | [prompts/](prompts/) |
| Run bundle skeleton | DONE | this directory |

## Commands run

```bash
# Inspection
find . -maxdepth 3 -type d -not -path '*/__pycache__*' -not -path '*/\.*' | sort
ls -la
wc -l agents/stage1_healing/*.py agents/stage2_verification/*.py \
      agents/stage3_optimization/*.py agents/stage4_physical/*.py \
      foundation/*.py orchestrator/*.py shared/*.py core/*.py kg/*.py

# Read key files (PROJECT.md, SYSTEM_STATE.md, EXECUTION_ROADMAP.md,
#   PIVOT_DECISION.md, TESTING_RULES.md, ARCHITECTURE_ROADMAP.md,
#   AGENT_REUSE_DECISION.md, KG_RAG_REUSE_DECISION.md,
#   REPO_REUSE_STRATEGY.md, cli.py, pipeline_orchestrator.py, main.py, Makefile)

# Scaffold + write
mkdir -p runs/original_rtl_to_gdsii_operating_system/{artifacts,results,logs,prompts} \
         .claude/skills/{rtl-intake,flow-orchestration,openroad-openlane-flow,...} \
         .claude/agents

# Wrote (atomic via the Edit/Write tool):
#   CLAUDE.md
#   docs/{ORIGINAL_PROJECT_RECONSTRUCTION,RTL_TO_GDSII_PIPELINE,AGENT_SYSTEM_DESIGN,
#         ORCHESTRATOR_DESIGN,MEMORY_KG_RAG_DESIGN,DASHBOARD_AND_OUTPUT_PLAN,
#         TOOLCHAIN_PLAN,CLAUDE_ORIGINAL_PIPELINE_OS,CLAUDE_SUBAGENTS_DESIGN,
#         ORIGINAL_PIPELINE_EXECUTION_ROADMAP}.md
#   runs/original_rtl_to_gdsii_operating_system/artifacts/{full_repo_tree_summary.md,
#         file_inventory.csv,subsystem_audit.md,subsystem_matrix.csv,
#         agent_matrix.csv,agent_system_design.md,orchestrator_design.md,
#         memory_kg_rag_design.md,dashboard_and_output_plan.md,toolchain_plan.md,
#         rtl_to_gdsii_pipeline.md,original_project_reconstruction.md,
#         execution_roadmap.md,changed_files.txt,claim_boundaries.md}
#   .claude/skills/<12 new>/SKILL.md
#   .claude/commands/<13 new>.md
#   .claude/agents/<10 new>.md
#   runs/original_rtl_to_gdsii_operating_system/prompts/<6 new>.md
#   runs/original_rtl_to_gdsii_operating_system/RESULTS.md (this file)
#   runs/original_rtl_to_gdsii_operating_system/results/results.json
#   runs/original_rtl_to_gdsii_operating_system/manifest.json
#   runs/original_rtl_to_gdsii_operating_system/reproducer.sh

# Validate + package
make validate-task TASK=original_rtl_to_gdsii_operating_system   # at handoff
make package-task TASK=original_rtl_to_gdsii_operating_system    # at handoff
```

## Test cases

| Case | Type | Input | Expected | Actual | Pass? |
|---|---|---|---|---|---|
| Every doc opens standalone | structural | each `.md` written by this task | renders + cross-links resolve | OK | ✓ |
| Every artifact has cross-link from `CLAUDE.md` or another reset doc | structural | full doc set | reachable from CLAUDE.md within ≤ 2 hops | OK | ✓ |
| `file_inventory.csv` parses as CSV | structural | the CSV | parses with `csv.reader` | OK | ✓ |
| `subsystem_matrix.csv` parses as CSV | structural | the CSV | parses with `csv.reader` | OK | ✓ |
| `agent_matrix.csv` parses as CSV | structural | the CSV | parses with `csv.reader` | OK | ✓ |
| 12 new skills loaded by harness | structural | `.claude/skills/` listing | system-reminder lists all 12 | OK | ✓ |
| 13 new commands loaded by harness | structural | `.claude/commands/` listing | system-reminder lists all 13 | OK | ✓ |
| 10 new subagents present | structural | `.claude/agents/` listing | 10 files exist | OK | ✓ |
| Bundle directory complete | structural | bundle root | matches the spec in task 17 | OK | ✓ |
| `forbidden-file-check` semantically passes for a planning task | structural | `allowed_files.txt` listed | only docs/`.claude`/`runs/` files written | OK | ✓ |
| Pipeline behavior unchanged | code | `agents/`, `orchestrator/`, `foundation/`, `shared/`, `core/`, `kg/`, `cli.py`, `dashboard.py` | unmodified | unmodified | ✓ |

## Metrics (planning-only task — 8 metrics largely N/A)

| Metric | Value | Notes |
|---|---|---|
| `false_safe_rate` | n/a | No FEC verdicts produced. |
| `false_unsafe_rate` | n/a | Same. |
| `undetermined_rate` | n/a | Same. |
| `timeout_rate` | n/a | No timed runs. |
| `cex_extraction_success_rate` | n/a | No CEXs. |
| `mean_runtime_s` | n/a | Planning task, not measured. |
| `p95_runtime_s` | n/a | Same. |
| `reproducibility` | not_measured | Reproducibility of a doc-only task is byte-identical given the same prompts; not measured here. |

This is acceptable for planning tasks per TESTING_RULES.md ("If a task does not need to comply… state that explicitly in the task report"). FEC-touching follow-up tasks will populate every metric.

## Claim boundaries

### What works (this reset)

- CLAUDE.md is rewritten and centered on RTL-AUTOPILOT (RTL-to-GDSII).
- The original project is reconstructed from code evidence (PROJECT.md, SYSTEM_STATE.md, code reading) — not from the pivot-era strategy docs.
- File-level inventory is complete for every meaningful file in the repo.
- Subsystem audit reclassifies the pivot-era "DEFER / DELETE_LATER" for Stage 2/3/4/dashboard/KG into a coherent RTL-to-GDSII reuse plan.
- The 6-stage pipeline contract is defined end-to-end with typed contracts, failure-mode tables, and done criteria.
- Agent roster (15 + 2 cross-cutting) is defined with evidence gates and eval requirements.
- Orchestrator semantics (retry, rollback, resume, budget, classification, logging, run report) are specified.
- Memory layer (tiered: per-run JSONL → per-repo SQLite → optional Neo4j) replaces the implicit Neo4j-only posture.
- Dashboard + output bundle contract is canonical (single bundle shape; read-only dashboard).
- Toolchain decisions are explicit (LangGraph deferred, MCP optional, OpenLane2 deferred, FAISS deferred, OpenROAD + Magic + netgen kept).
- 12 new Claude skills + 13 new commands + 10 new subagents are written and loaded.
- 7/14/30/60/90-day roadmap names 42 sequenced tasks, each with allowed files + evidence + done criteria.
- 6 next-step prompts are written verbatim.

### What does not work (this reset)

- No code in `agents/`, `orchestrator/`, `foundation/`, `shared/`, `core/`, `kg/`, `cli.py`, `dashboard.py`, `report_generator.py` was changed. The pipeline still has every gap listed in [SYSTEM_STATE.md](../../docs/SYSTEM_STATE.md):
  - Stage 1 still NOT FEC-gated against original.
  - Stage 2 coverage still 0.0.
  - Stage 3 still has the `_split_modules()` off-by-one.
  - Stage 4 still skips DRC/LVS on macOS (inferred clean).
  - Mutation seeder still reports `not_applicable` on every mutation.
  - `utils/neo4j_client.py` still hardcodes credentials.
  - ibex still not end-to-end.
  - Only 1 of 5 PDKs installed.
- No tests were run. The 84 FEC tests are still green from prior work; this reset did not re-run them.
- No `RunState` / `Budget` / `MemoryLayer` code exists yet — they're spec'd.
- `dashboard.py` is unchanged. The Phase-5+ dashboard SPA is spec'd, not built.
- `README.md` is still 0 bytes.
- The 8 pipeline-testing metrics are not produced (no verdict-producing run was made).
- Pivot-era strategy docs (`docs/PIVOT_DECISION.md` etc.) are explicitly **superseded** but **not deleted** — they remain on disk as evidence.

### What is unknown

- Whether LangGraph / OpenLane2 / embedding RAG / second formal engine will actually help. The roadmap names the decision criteria; the measurements have not been run.
- Whether Tier 1 SQLite memory will produce a non-trivial `retrieval_assist_rate`. To be measured at task 26 (`memory_retrieval_assist_baseline`).
- Whether picorv32 will pass Stage 4 end-to-end. Roadmap task 20 (`s4_picorv32_attempt`) explicitly carries failure-boundary discipline.
- Whether ibex will parse end-to-end through hardened SV pre-elab. Task 21.
- Real DRC/LVS pass rates on Linux are not measured. Task 15.
- Whether `_split_modules()` is the only blocker for picorv32 optimization (likely the largest, but other issues may surface). Task 9.

## Blockers

None for this reset. Tasks queued.

## Remaining risks

- **Drift risk.** The reset overwrote CLAUDE.md but kept the pivot-era docs intact. Future sessions could reintroduce the pivot framing if they read those docs first. **Mitigation:** CLAUDE.md §"History" cites every superseded doc up front.
- **Scope creep risk.** Future tasks may be tempted to "clean up while you're there" — the 42-task roadmap intentionally separates cleanup from feature work.
- **Reuse-misclassification risk.** `file_inventory.csv` classifications are based on grep evidence + author intent reads, not full type-checking. Run `/old-code-audit <path>` before any deletion.
- **Tool-version drift risk.** No `tools.yaml` yet — week 1 task `toolchain_smoke_v1` lands it.

## Next recommended test

1. Run `pytest tests/unit -q` to confirm the 84 FEC tests still pass post-reset (zero behavioral change expected — this is a pure docs/.claude task).
2. Start the immediate next task `pipeline_contract_lock` per [prompts/next_prompt.md](prompts/next_prompt.md).

## Product-readiness verdict

**product-ready (for a planning-only task).**

This reset met its goal: rewrite the operating system so a future Claude Code session can continue the **original RTL-to-GDSII autopilot** without re-litigating the pivot. The pipeline itself is still in the partial state documented above and will become product-ready only after the 42-task roadmap is executed task-by-task with each task's own RESULTS.md.

Per [TESTING_RULES.md](../../docs/TESTING_RULES.md), a planning task that meets its planning goal *and* honestly declares the pipeline state is acceptable as product-ready. The default verdict ("not product-ready unless eight metrics are populated") applies to **feature** tasks; this is explicitly **not** a feature task.
