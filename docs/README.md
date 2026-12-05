# Documentation index

Every design doc, standard, and audit in this folder, grouped by what you'd
read it for. If you only read three, read the first three rows of **Start here**.

> **Naming note.** "TapeOut AI" in older docs is a working name for this same
> project. **RTL-AUTOPILOT** is the repo and current name.

## Start here

| Doc | What it answers |
|---|---|
| [RTL_TO_GDSII_PIPELINE.md](RTL_TO_GDSII_PIPELINE.md) | What each pipeline stage takes in, produces, and guarantees |
| [ORIGINAL_PIPELINE_EXECUTION_ROADMAP.md](ORIGINAL_PIPELINE_EXECUTION_ROADMAP.md) | The current multi-horizon plan, in priority order |
| [PIPELINE_CONTRACTS.md](PIPELINE_CONTRACTS.md) | The typed `StageResult` / `Verdict` / evidence contract every stage reports through ([shared/types.py](../shared/types.py)) |
| [B9_FEC_SOUNDNESS_AUDIT.md](B9_FEC_SOUNDNESS_AUDIT.md) | How a false `EQUIVALENT` from the formal-equivalence engine was found, root-caused, and fixed |
| [SYSTEM_STATE.md](SYSTEM_STATE.md) | Component-by-component status snapshot (**April 2026**; [CLAUDE.md §2](../CLAUDE.md) is more current) |

## Architecture and design

| Doc | Topic |
|---|---|
| [AGENT_SYSTEM_DESIGN.md](AGENT_SYSTEM_DESIGN.md) | Agent-by-agent design: purpose, inputs/outputs, tools, evidence gates |
| [ORCHESTRATOR_DESIGN.md](ORCHESTRATOR_DESIGN.md) | Retries, rollback, resume, budgets, checkpoints |
| [PIPELINE_CONTRACTS_PLAN.md](PIPELINE_CONTRACTS_PLAN.md) | How the typed contracts were rolled out stage by stage |
| [FOUNDATION_HARDENING_PLAN.md](FOUNDATION_HARDENING_PLAN.md) | Stage 0 parser / design-database hardening plan |
| [STAGE_FIX_ROADMAP.md](STAGE_FIX_ROADMAP.md) | Prioritised per-stage fix list from the deep technical audit |
| [TOOLCHAIN_PLAN.md](TOOLCHAIN_PLAN.md) | Yosys / OpenROAD / OpenSTA / Magic / netgen choices; OpenLane2 trade-offs |
| [MEMORY_KG_RAG_DESIGN.md](MEMORY_KG_RAG_DESIGN.md) | Tiered memory: per-run JSON → SQLite → optional Neo4j (advisory only) |
| [MEMORY_REBOOT_PLAN.md](MEMORY_REBOOT_PLAN.md) | Migration plan from the old "Neo4j-or-bust" KG to tiered memory |
| [DASHBOARD_AND_OUTPUT_PLAN.md](DASHBOARD_AND_OUTPUT_PLAN.md) | Per-run artifact bundle shape and dashboard views |
| [EVAL_HARNESS_PLAN.md](EVAL_HARNESS_PLAN.md) | End-to-end eval harness: per-stage metrics, reproducibility, cost |
| [ARCHITECTURE_ROADMAP.md](ARCHITECTURE_ROADMAP.md) | Layered architecture and sequencing |
| [EXECUTION_ROADMAP.md](EXECUTION_ROADMAP.md) | Phase plan with exit criteria |
| [DEFERRED_WORK.md](DEFERRED_WORK.md) | Explicit non-goals, so scope doesn't silently expand |

## Formal equivalence and SystemVerilog

| Doc | Topic |
|---|---|
| [B9_FEC_SOUNDNESS_AUDIT.md](B9_FEC_SOUNDNESS_AUDIT.md) | Bounded model checking ≠ equivalence: the B9 soundness contract |
| [FEC_FEASIBILITY_AUDIT.md](FEC_FEASIBILITY_AUDIT.md) | How far the Yosys-based FEC gets on real RTL modules |
| [FEC_INTEGRATION_PLAN.md](FEC_INTEGRATION_PLAN.md) | Wiring FEC as a hard gate into healing and optimization |
| [SYSTEMVERILOG_SUPPORT.md](SYSTEMVERILOG_SUPPORT.md) | Which SystemVerilog constructs the FEC path accepts, and how (sv2v / Yosys) |
| [B3_SYSTEMVERILOG_AUDIT.md](B3_SYSTEMVERILOG_AUDIT.md) | SystemVerilog / sv2v capability audit |
| [B3_IMPLEMENTATION_PLAN.md](B3_IMPLEMENTATION_PLAN.md) | Safe-subset SystemVerilog implementation plan |

## Engineering standards (how results are trusted)

| Doc | Topic |
|---|---|
| [TESTING_RULES.md](TESTING_RULES.md) | Non-negotiable testing rules; when a task may call itself done |
| [TEST_REALISM_STANDARD.md](TEST_REALISM_STANDARD.md) | What counts as "real enough" RTL for a test (no toy-only evidence) |
| [TEST_REALISM_SUMMARY_TEMPLATE.md](TEST_REALISM_SUMMARY_TEMPLATE.md) | Required realism artifact per task |
| [CLAIM_BOUNDARY_STANDARD.md](CLAIM_BOUNDARY_STANDARD.md) | What the project may and may not claim, and the evidence each claim needs |
| [TASK_LIFECYCLE.md](TASK_LIFECYCLE.md) | The `runs/<task>/` lifecycle: scope → evidence → RESULTS.md → bundle |
| [OSS_RELEASE_GATES.md](OSS_RELEASE_GATES.md) | Evidence required per release tier |
| [LINUX_SIGNOFF_SETUP.md](LINUX_SIGNOFF_SETUP.md) | Setting up a Linux host with Magic + netgen for real DRC/LVS sign-off |
| [CONTRIBUTOR_OPERATING_MODEL.md](CONTRIBUTOR_OPERATING_MODEL.md) | How external contributors work in this repo |

## AI-assisted development workflow

This repo is developed with Claude Code under explicit guardrails (scoped
tasks, allowed-file lists, evidence-before-claims). These docs describe that
setup; the live config is in [`.claude/`](../.claude/) and [CLAUDE.md](../CLAUDE.md).

| Doc | Topic |
|---|---|
| [CLAUDE_ORIGINAL_PIPELINE_OS.md](CLAUDE_ORIGINAL_PIPELINE_OS.md) | How a coding-agent session operates inside this repo |
| [CLAUDE_WORKFLOW_AUTOMATION.md](CLAUDE_WORKFLOW_AUTOMATION.md) | What's automated by `scripts/` + `Makefile`, and what isn't |
| [CLAUDE_SUBAGENTS_DESIGN.md](CLAUDE_SUBAGENTS_DESIGN.md) | Specialised planning/review sub-agents |
| [PROMPT_PATTERNS.md](PROMPT_PATTERNS.md) | Reusable prompt templates per task type |
| [HOOKS_PLAN.md](HOOKS_PLAN.md) | Which rules to enforce as hooks (deferred) |
| [PARALLEL_WORKFLOW.md](PARALLEL_WORKFLOW.md), [WORKTREE_PLAYBOOK.md](WORKTREE_PLAYBOOK.md) | Running parallel sessions safely with git worktrees |
| [SCALING_OPERATING_MODEL.md](SCALING_OPERATING_MODEL.md) | How the working model changes as the team grows |

## Audits and reconstructions

| Doc | Topic |
|---|---|
| [DEEP_STAGE_TECHNICAL_AUDIT.md](DEEP_STAGE_TECHNICAL_AUDIT.md) | Stage-by-stage audit: what works, what's partial, what's broken |
| [ORIGINAL_PROJECT_RECONSTRUCTION.md](ORIGINAL_PROJECT_RECONSTRUCTION.md) | What the repo was originally built to do, reconstructed from code |
| [../AUDIT.md](../AUDIT.md) | Full strategic + code audit (May 2026) |
| [../PROJECT.md](../PROJECT.md) | File-by-file project description |
| [rtl_autopilot_audit.pdf](rtl_autopilot_audit.pdf) | PDF export of an earlier audit |

## Historical: superseded strategy (kept for the record)

In May 2026 the project briefly narrowed to a formal-equivalence / GitHub
PR-review product. **That pivot was reversed on 2026-05-13.** These docs
explain the reasoning on both sides; their priorities no longer apply.

| Doc | Topic |
|---|---|
| [PIVOT_DECISION.md](PIVOT_DECISION.md) | The pivot that was later reversed |
| [BILLION_DOLLAR_WEDGE_DISCOVERY.md](BILLION_DOLLAR_WEDGE_DISCOVERY.md) | Market-wedge analysis |
| [AGENT_REUSE_DECISION.md](AGENT_REUSE_DECISION.md), [KG_RAG_REUSE_DECISION.md](KG_RAG_REUSE_DECISION.md), [REPO_REUSE_STRATEGY.md](REPO_REUSE_STRATEGY.md) | Pivot-era keep/defer classifications (re-classified in [subsystem_audit.md](../runs/original_rtl_to_gdsii_operating_system/artifacts/subsystem_audit.md)) |
| [STARTUP_STRATEGY.md](STARTUP_STRATEGY.md), [CATEGORY_CREATION_STRATEGY.md](CATEGORY_CREATION_STRATEGY.md), [COMPETITIVE_POSITIONING.md](COMPETITIVE_POSITIONING.md), [TapeOutAI_ONE_PAGER.md](TapeOutAI_ONE_PAGER.md) | Business strategy and positioning drafts |
