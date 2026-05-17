---
name: agent-design
description: How to spec, add, or modify a pipeline agent. Contracts, eval plans, blast radius, memory wiring.
---

# Skill: agent-design

## When to use
- A task adds a new agent.
- A task modifies an existing agent's contract.
- A task wires memory (Tier 0/1/2) into an agent.

## What to read first
- `docs/AGENT_SYSTEM_DESIGN.md` (15 agents + cross-cutting).
- `runs/original_rtl_to_gdsii_operating_system/artifacts/agent_matrix.csv`.
- The closest analog in `agents/stage<N>_*/`.
- `docs/MEMORY_KG_RAG_DESIGN.md` §"Retrieval contract" if wiring memory.
- `docs/RTL_TO_GDSII_PIPELINE.md` §"Stage contracts (typed)".

## What to produce
- A `runs/<task>/` task whose `RESULTS.md` is the agent's spec PR — purpose, inputs, outputs, tools, blast radius, forbidden, memory use, evidence gate, eval plan, budget.
- Code for the agent under `agents/<stage>/<agent_name>.py`.
- A regression test fixture: known input → expected output (or, for LLM agents, expected verdict class).
- A negative case: pathological input → graceful failure.
- Updated `agent_matrix.csv` in this reset's bundle.
- Updated `.claude/agents/<agent_name>.md` (if the agent is user-invocable).

## What not to do
- Do not ship an agent without an eval plan (hard rule in CLAUDE.md §4).
- Do not have an agent skip its evidence gate.
- Do not have an agent write to memory before its evidence verdict is recorded.
- Do not make an agent rely on Tier 2 (Neo4j) being available.

## Evidence expected
- All 8 pipeline-testing metrics for any agent that touches FEC / sim / repair / optimization.
- Agent invocation logged to Tier 0 JSONL under `artifacts/<stage>/<agent>_<iter>.json`.
- Promotion to Tier 1 (if applicable) only after Bundle-Auditor passes the run.

## Prompt caching
Use Anthropic prompt caching for stable system prompts + intent doc (5-minute TTL). Pin model + temperature + seed; surface them in the log so re-runs are reproducible.
