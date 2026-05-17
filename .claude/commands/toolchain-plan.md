---
description: Research / decide a tool (e.g. OpenLane2 vs raw OpenROAD, LangGraph vs in-house orchestrator). Planning-only.
---

# /toolchain-plan <tool>

## What this does
Produces a decision doc for one tool. Uses `.claude/skills/toolchain-research/SKILL.md`.

## Read first
- `.claude/skills/toolchain-research/SKILL.md`
- `docs/TOOLCHAIN_PLAN.md`
- The current solution (existing analog in the repo).

## Output required
- `runs/<task>/artifacts/toolchain_<tool>.md`:
  - Problem statement.
  - Current solution.
  - Candidate (version, license, maintainer).
  - Cost (install + ops + reproducibility + lock-in).
  - Mapping to our primitives (`RunState`, `Budget`, `MemoryLayer`).
  - Decision criteria.
  - Recommendation: adopt / defer / reject + the metric that would change it.
  - Removal plan.
- `runs/<task>/RESULTS.md` with claim boundaries.

## Forbidden
- Adopting the tool.
- Skipping cost analysis.
- "Adopt because popular".
