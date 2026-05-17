# CLAUDE_SUBAGENTS_DESIGN.md

The Claude Code **subagent** roster for RTL-AUTOPILOT — invocable via the `Agent` tool from a parent session. These are not the pipeline's runtime agents (those live in `agents/stage*/`); they are session-scoped helpers that read the repo + a bundle and produce a focused report.

Each subagent is defined as a markdown file under `.claude/agents/`. Files are loaded automatically when a Claude Code session starts.

> **Distinction.** "Pipeline agent" = part of the RTL-to-GDSII product, runs at user runtime, lives under `agents/stage*/`. "Subagent" = part of the Claude Code session, runs at planning/review time, lives under `.claude/agents/`. Do not conflate.

---

## Roster (10 subagents)

| Subagent | When to use | What it reads | What it outputs | What it must not do |
|---|---|---|---|---|
| **repo-cartographer** | Full-repo scan; "what is in this codebase". | All of `agents/`, `foundation/`, `orchestrator/`, `kg/`, `core/`, `shared/`, `docs/`, `runs/`, `benchmarks/`, `tests/`. | A multi-section report mapping subsystem → status → recommendation. | Write code. Delete files. |
| **pipeline-architect** | Re-plan the pipeline (or a stage). | `docs/RTL_TO_GDSII_PIPELINE.md`, `agents/stage*/`, `orchestrator/`. | Sequenced sub-task list with allowed files + evidence. | Implement. |
| **orchestrator-architect** | Spec orchestrator behavior (retry, resume, budget, rollback). | `orchestrator/`, `docs/ORCHESTRATOR_DESIGN.md`. | One scenario spec with state-transition diagram + recovery test. | Implement. |
| **agent-architect** | Spec a single pipeline agent. | `docs/AGENT_SYSTEM_DESIGN.md`, `agent_matrix.csv`, the closest analog under `agents/`. | One agent spec doc. | Implement. Skip the eval plan. |
| **toolchain-researcher** | Research a tool decision (LangGraph, MCP, OpenLane2, FAISS, etc.). | `docs/TOOLCHAIN_PLAN.md`, the candidate's docs (if WebFetch available), current analog in the repo. | Decision doc with cost / mapping / criterion. | Adopt without measurement. |
| **report-debugger** | Debug a tool's report parse (Yosys / Verilator / OpenSTA / DRC / LVS). | The raw report log + the corresponding parser in `src/yosys_parser.py` / `agents/stage4_physical/*_agent.py` / `agents/stage1_healing/ultimate_verifier_agent.py`. | A structured diff between expected + actual parse, with the parser line at fault. | Modify parser code directly. |
| **memory-architect** | Spec memory wiring for an agent. | `.claude/skills/kg-rag-memory/SKILL.md`, `docs/MEMORY_KG_RAG_DESIGN.md`, the agent's current prompt. | A `MemoryLayer.advise` / `write_pending` plan with topic + evidence threshold + scope. | Promote without evidence. |
| **dashboard-architect** | Spec one dashboard view (read-only over bundles). | `docs/DASHBOARD_AND_OUTPUT_PLAN.md`, sample `runs/<task>/` bundles. | A view spec: data sources + layout + read-only assertion. | Implement. Put state in the dashboard process. |
| **implementation-builder** | Implement a small scoped change under `runs/<task>/`. | The plan doc + the existing code in the change blast radius. | Code changes + the 18-step lifecycle done. | Touch files outside `allowed_files.txt`. |
| **artifact-reviewer** | Review a finished bundle (or .zip). | The bundle dir (or unzipped temp dir). | Per-check verdict (structure / evidence / claim boundary / reproducibility). | Modify the bundle. |

---

## Why subagents (vs everything inline)?

- **Context preservation.** Subagents take the repo-walk pain into their own context; the parent session keeps focus.
- **Parallel exploration.** Independent reviews of two subsystems run side-by-side.
- **Cost discipline.** Subagents can use Haiku for triage / classification; parent uses Opus only for synthesis.
- **Auditability.** Each subagent's output is a discrete doc / report; easy to file under `runs/<task>/artifacts/`.

## Why not LangGraph-style subagent chat?

- These are one-shot helpers, not a runtime.
- Parent decides what to do with the report; no agent-to-agent negotiation.

---

## Default models

| Subagent | Recommended model |
|---|---|
| repo-cartographer | Opus 4.7 (broad reading) |
| pipeline-architect / orchestrator-architect / agent-architect / memory-architect / dashboard-architect | Opus 4.7 |
| toolchain-researcher | Opus 4.7 with WebSearch / WebFetch |
| report-debugger | Sonnet 4.6 (structured) |
| implementation-builder | Opus 4.7 |
| artifact-reviewer | Sonnet 4.6 |

Override by passing `model=` in the parent's `Agent` call when cost or speed dictates.
