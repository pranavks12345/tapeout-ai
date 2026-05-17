---
description: Spec a single agent (purpose, IO, tools, evidence gate, evals). Planning-only.
---

# /agent-plan <agent-name>

## What this does
Produces a complete spec for one agent (new or rewrite). The spec is consumed by a later implementation task.

## Read first
- `.claude/skills/agent-design/SKILL.md`
- `docs/AGENT_SYSTEM_DESIGN.md`
- `runs/original_rtl_to_gdsii_operating_system/artifacts/agent_matrix.csv`
- The closest existing analog under `agents/`.

## Output required
- `runs/<task>/artifacts/agent_spec_<agent-name>.md`:
  - Purpose (one paragraph).
  - Inputs / Outputs / Tools.
  - Blast radius / Forbidden.
  - Evidence gate (the deterministic check that validates output).
  - Memory use (Tier 0 / 1 / 2).
  - Eval plan (metric + fixture + negative case).
  - Budget (wall-clock + tokens).
  - Prompt cache strategy.
  - Logged-to path.
  - Tested-by fixtures.
- `runs/<task>/RESULTS.md` with claim boundaries.
- `runs/<task>/prompts/next_prompt.md` = "implement <agent-name> per <spec>".

## Forbidden
- Writing the agent's code.
- Skipping the eval plan (hard rule).
- Specifying an agent that depends on Tier 2 KG being available.
