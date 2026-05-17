---
name: toolchain-research
description: When to research a new tool (LangGraph, MCP, OpenLane2, FAISS, etc.) instead of building. Decision discipline.
---

# Skill: toolchain-research

## When to use
- A task is tempted to adopt a new framework (LangGraph, Temporal, AutoGen, CrewAI, MCP, FAISS, Chroma, OpenLane2).
- A task is tempted to write a new tool wrapper instead of using an existing one.
- A user asks "should we use X?".

## What to read first
- `docs/TOOLCHAIN_PLAN.md` (the binding decisions today).
- The existing analog in the repo (e.g. before adopting LangGraph, read `orchestrator/pipeline_orchestrator.py`).
- Per-tool research queries listed in `TOOLCHAIN_PLAN.md` §"Research queries".

## What to produce
- A `runs/<task>/` doc that answers, in order:
  1. **Problem statement.** What pain are we solving?
  2. **Current solution.** What exists in the repo today.
  3. **Candidate.** The tool/framework. Version. License. Maintainer activity.
  4. **Cost.** Install + ops cost (does it need a server?). Reproducibility cost (does it pin?). Lock-in cost (how easy is removal?).
  5. **Mapping.** How the candidate's primitives map to ours (`RunState`, `Budget`, `StageRecord`, `MemoryLayer`).
  6. **Decision criteria.** What measured property would justify adoption?
  7. **Recommendation.** Adopt / defer / reject, with the metric that would change it.
- If online research is available, cite sources.
- If not, write the research queries to run later.

## What not to do
- Do not adopt a framework "because it's popular".
- Do not introduce a tool that requires a server unless local-first is explicitly waived.
- Do not adopt a tool whose state model conflicts with `RunState` without writing the conflict down.
- Do not adopt a non-deterministic tool into the verdict path.

## Default postures (current as of 2026-05-13)

- **LangGraph / Temporal / Airflow / AutoGen / CrewAI:** **Defer.** Our pipeline is sequential with a bounded outer loop; we don't need a graph runtime.
- **MCP:** **Optional Phase 6+ surface.** Expose a thin `rtl-autopilot-verify` server over the existing engine.
- **OpenLane2:** **Defer.** Stay raw OpenROAD until Stage 4 stable on two PDKs + one real CPU.
- **FAISS / Chroma / pgvector:** **Defer (Tier 3).** Tier 1 BM25 first.
- **Pinecone / Weaviate / commercial vector:** **Reject.** Local-first.
- **Synopsys / Cadence / Mentor:** **Reject.** Closed-source EDA is out of scope.

## Evidence expected
- A side-by-side mapping table (current primitive ↔ candidate primitive).
- A measured number when claiming "this would help" (or an explicit "expect to measure X via Y").
- A removal plan: if we adopt and want to remove, what's the cost?
