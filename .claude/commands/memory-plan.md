---
description: Decide what an agent reads from / writes to memory. Tiered model (Tier 0 / 1 / 2 / deferred 3).
---

# /memory-plan <agent>

## What this does
Specs memory wiring for one agent: which topics to query, which evidence threshold permits writes, which scope hides cross-repo.

## Read first
- `.claude/skills/kg-rag-memory/SKILL.md`
- `docs/MEMORY_KG_RAG_DESIGN.md`
- The agent's existing prompt (if any).

## Output required
- `runs/<task>/artifacts/memory_<agent>.md`:
  - `MemoryLayer.advise(topic=…, query=…, k=…)` calls the agent makes.
  - Evidence threshold for writes (e.g. "compile_clean ∧ fec_equivalent").
  - Privacy: what stays Tier 1; what may go Tier 2 if `share_to_kg=true`.
  - Eval: `retrieval_assist_rate` baseline + target.
- `runs/<task>/RESULTS.md` with claim boundaries.

## Forbidden
- Letting memory override a verdict.
- Writing raw RTL to Tier 2 by default.
- Shipping memory before Tier 0 + Tier 1 land.
