# next_prompt.md

The next Claude Code session should run the **validation sprint** —
not more strategy work, not more code, not more analysis. The
recommendation has been made; what's missing is contact with reality.

## Exact prompt

```
We just completed the billion-dollar-wedge audit:

  - docs/BILLION_DOLLAR_WEDGE_DISCOVERY.md
  - docs/PIVOT_DECISION.md
  - docs/REPO_REUSE_STRATEGY.md
  - docs/COMPETITIVE_POSITIONING.md
  - docs/CATEGORY_CREATION_STRATEGY.md
  - runs/billion_dollar_wedge_discovery/

The recommendation: continue the proof-backed PR review wedge AND
bundle an MCP server + a public leaderboard with it from Day 0;
position as "AI Hardware Trust Layer."

Next step is NOT to write code. Next step is the validation sprint
in runs/billion_dollar_wedge_discovery/artifacts/validation_sprint.md.

Help me run the validation sprint. Specifically:

1. Draft the personalized outreach for the first 5 of the 20 targets
   (Profile A — chip startup engineer). For each:
   - Name (placeholder OK if you don't know — flag with <NAME>).
   - LinkedIn / GitHub handle suggestion.
   - One-line "why this person".
   - First-message text (the master template, personalized in
     one specific way for this person).

2. Draft the calendar slot template for the 30-minute discovery
   calls — Calendly link prompt + agenda.

3. Build a single Notion-style markdown tracking template
   (`runs/billion_dollar_wedge_discovery/artifacts/validation_tracker.md`)
   with one row per target, columns:
     - Target | Profile | Outreach sent? | Replied? | Call scheduled? |
       Call held? | Q1–Q10 answers | Install attempted? | Pilot
       feedback | Status.

4. Pre-draft the synthesis template
   (`runs/billion_dollar_wedge_discovery/artifacts/validation_results.md`)
   matching the metric definitions in validation_sprint.md.

Allowed-files for this task:
  - runs/billion_dollar_wedge_discovery/artifacts/validation_tracker.md (new)
  - runs/billion_dollar_wedge_discovery/artifacts/validation_results.md (new template)
  - runs/billion_dollar_wedge_discovery/artifacts/personalized_outreach_*.md (new)

Forbidden:
  - shared/formal_equivalence.py (engine stays stable)
  - any agents/ or kg/ file
  - any new directory outside runs/billion_dollar_wedge_discovery/

Critical:
  - Do not invent target names. Use placeholders.
  - Do not promise pricing in outreach copy.
  - Do not commit to leaderboard-by-date claims in outreach.
  - Respect CLAIM_BOUNDARY_STANDARD.md (no unsupported claims).
```

## Why this is the right next prompt

- The audit recommended a direction; the direction relies on five
  validation hypotheses; the sprint is designed to test them.
- Writing more code before validation risks building the wrong thing.
- Writing more analysis at this point is sentiment, not signal.

## What follows after this prompt

If validation passes per [validation_sprint.md](../artifacts/validation_sprint.md) thresholds:

→ [mvp_build_prompt.md](mvp_build_prompt.md) for the 14-day build window.

If validation fails:

→ [pivot_prompt_if_needed.md](pivot_prompt_if_needed.md).

If MCP-only signal is strong:

→ [api_mcp_followup_prompt.md](api_mcp_followup_prompt.md).
