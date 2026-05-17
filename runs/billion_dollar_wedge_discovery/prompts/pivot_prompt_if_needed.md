# pivot_prompt_if_needed.md

Only use this prompt if the validation sprint produced a **pivot
trigger** per
[../artifacts/validation_sprint.md §"Pivot triggers"](../artifacts/validation_sprint.md#pivot-triggers)
or a **hard kill** per
[../artifacts/kill_criteria.md](../artifacts/kill_criteria.md).

## Decision tree

| Sprint signal | Pivot direction |
|---|---|
| **Compliance signal strong; OSS install weak** | Pivot 1 in [../artifacts/non_obvious_pivots.md](../artifacts/non_obvious_pivots.md) — compliance / audit-first |
| **AI-EDA vendor publish-rate strong; chip-engineer interest weak** | Wedge B (firewall) framing per [../artifacts/wedge_candidates.md §B](../artifacts/wedge_candidates.md) |
| **MCP demand strong; install demand weak** | MCP-first framing; reorder to Wedge K-first |
| **All signals weak (hard kill)** | Re-run sprint with FPGA / regulated focus; then re-evaluate |

## Prompt (use the variant matching the trigger)

### Variant A — Compliance-first pivot

```
The validation sprint showed compliance signal (≥1 of 2 buyers
positive) but OSS install signal was weak (<3 of 20).

Pivot direction: lead with the audit-ledger spec + signed-artifact
tier; deprioritize the GitHub Action push; keep the engine + MCP as
substrate.

Task:
  1. Read runs/billion_dollar_wedge_discovery/artifacts/non_obvious_pivots.md
     §"Pivot 1 — Compliance / audit for AI-touched IP".
  2. Draft docs/AUDIT_LEDGER_SPEC_v1.md — the signed-results.json schema
     + commit-SHA + verdict + primitive + AI-tool attribution fields +
     Ed25519 signing process.
  3. Identify a regulated-vertical pilot buyer to target next (one of
     the 2 from the sprint who gave positive signal, or a new target
     in the same vertical).
  4. Update docs/PIVOT_DECISION.md with the new direction.
  5. Adjust docs/EXECUTION_ROADMAP.md to bring T-Audit forward into
     Phase 2.

Allowed files: docs/ + runs/.
Forbidden: shared/formal_equivalence.py, agents/, kg/.
```

### Variant B — Firewall (Wedge B) pivot

```
The validation sprint showed AI-EDA vendor publish-rate is strong
(≥2 of 3 vendors agree to be benchmarked) but chip-engineer install
demand is weak (<3 of 20).

Pivot direction: lead with the API endpoint at verify.tapeoutai.dev
+ leaderboard; sell directly to AI-EDA tool vendors as the third-
party oracle they call.

Task:
  1. Read runs/billion_dollar_wedge_discovery/artifacts/wedge_candidates.md §B
     and the leaderboard-related sections of
     api_mcp_strategy.md and non_obvious_pivots.md.
  2. Update docs/STARTUP_STRATEGY.md to position as the
     "Independent verification firewall" framing.
  3. Build the hosted endpoint scope doc:
     docs/HOSTED_VERIFY_ENDPOINT.md.
  4. Reach out to the 2-3 vendors who signaled interest in being
     benchmarked; draft a co-launch plan.
  5. Update docs/PIVOT_DECISION.md.

Allowed files: docs/ + runs/.
Forbidden: shared/formal_equivalence.py, agents/, kg/.
```

### Variant C — MCP-first pivot

```
The validation sprint showed MCP demand was strong (≥4 of 20 want
agent-callable verification) but GitHub Action install was weak.

Pivot direction: lead with the MCP server published to Anthropic /
Cursor catalogs; demote the Action to "also available."

Task:
  1. Read runs/billion_dollar_wedge_discovery/artifacts/api_mcp_strategy.md.
  2. Build the MCP server v1 (not just prototype) per
     mvp_build_prompt.md, but with extended functionality:
     additional optional MCP tools (replay_cex, list_supported_sv).
  3. Update docs/STARTUP_STRATEGY.md to reposition: MCP-first.
  4. Plan the Anthropic + Cursor catalog submission timeline.

Allowed files: docs/ + tapeoutai/ + tests/unit/ + runs/.
Forbidden: shared/formal_equivalence.py engine logic edits.
```

### Variant D — Hard kill (all signals weak)

```
The validation sprint hard-failed: interest_rate < 0.10 AND
compliance_signal_count = 0 AND AI-EDA vendor publish-score-rate = 0.

Do NOT immediately wind down. Run a second sprint with a different
target list focused on:
  - regulated verticals (10 of 15 targets in automotive / aerospace /
    defense / industrial functional safety)
  - FPGA / OSS chip projects (5 of 15)

Drop the Profile A and Profile C targets that gave null signal.

After the second sprint:
  - If still hard-fail: write docs/WINDDOWN_NOTE.md and pause.
  - If signal emerges in regulated verticals: pivot per Variant A.
  - If signal emerges in OSS / FPGA: pivot to Wedge C (Vercel for
    chips) per wedge_candidates.md.
```

## What never gets pivoted

Same invariants from
[../artifacts/kill_criteria.md §"What never gets killed"](../artifacts/kill_criteria.md#what-never-gets-killed-by-anything):

- B9 contract.
- `false_equivalent_rate = 0`.
- `UNDETERMINED` acceptability.
- No unsupported public claims.
- No side-effect cleanup.
- No Stage 4 / physical design.

These hold regardless of pivot direction.
