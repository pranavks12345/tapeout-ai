# api_mcp_followup_prompt.md

Follow-up Claude Code session focused specifically on hardening and
publishing the `tapeout-verify` MCP server.

## Pre-conditions

- MCP server prototype landed via [mvp_build_prompt.md](mvp_build_prompt.md).
- Validation sprint signaled MCP demand (per
  [../artifacts/validation_sprint.md](../artifacts/validation_sprint.md)
  question 5).
- B9 contract still enforced.

## Prompt

```
We have a working MCP server prototype at tapeoutai/mcp_server.py
exposing a single tool fec_check. Validation showed real demand.

Goal: harden + publish to the Anthropic MCP catalog and Cursor MCP
catalog. Make it the canonical proof-grade MCP server.

Tasks:

1. Schema review.
   - Lock the v1 tool signature exactly as documented in
     runs/billion_dollar_wedge_discovery/artifacts/api_mcp_strategy.md
     §"What the MCP server does".
   - Document the JSON schema for both input and output.
   - Add schema validation tests.

2. Soundness hardening.
   - Ensure every code path through the MCP server respects the B9
     contract. Add invariant tests that assert "bounded BMC pass via
     MCP path never returns EQUIVALENT" — symmetric to the existing
     TestB9MiterBmcDoesNotImplyForeverEquivalence.
   - Add a test for the case where a caller passes bmc_depth=2 on a
     known-divergent design; verdict must be UNDETERMINED (not
     EQUIVALENT).

3. Reproducibility.
   - The MCP server must emit a per-call results.json artifact
     under the user-configurable output dir.
   - Two back-to-back calls on the same input produce verdict-
     identical results.json (modulo timestamps).
   - Add a reproducibility test.

4. Documentation.
   - docs/MCP_SERVER_SETUP.md: install + Claude Code config + Cursor
     config + verifying first call.
   - docs/MCP_TOOL_SPEC.md: tool signature, input/output JSON
     schema, error cases.
   - README.md (the public one) gets a "MCP server" section.

5. Catalog submission prep.
   - Draft the Anthropic MCP catalog listing copy.
   - Draft the Cursor MCP catalog listing copy.
   - Identify any catalog policy that affects what we can claim.

6. Test pass.
   - All existing unit tests still pass (205 + new MCP tests).
   - All existing integration tests still pass.
   - B3D digest 3de14b25fcd835ee still reproducible.

Files allowed:
  - tapeoutai/mcp_server.py
  - tests/unit/test_mcp_server.py
  - docs/MCP_SERVER_SETUP.md
  - docs/MCP_TOOL_SPEC.md
  - README.md (only if MVP build hasn't already written it)
  - runs/mcp_server_v1/ (new task dir)

Files FORBIDDEN:
  - shared/formal_equivalence.py
  - tests/unit/test_formal_equivalence.py
  - any agents/, kg/, core/, orchestrator/, foundation/ file
    (other than imports the engine already uses)

Critical constraints:
  - The MCP server NEVER bypasses the B9 demote-to-UNDETERMINED rule.
  - Callers can pass bmc_depth / equiv_induct_depth / timeout_seconds
    but cannot disable the B9 contract.
  - The MCP server NEVER returns EQUIVALENT from a path that didn't
    go through formal_equivalence_check's auto-mode equiv_flow.
  - results.json schema MUST match eval-harness skill spec.

Produce:
  - runs/mcp_server_v1/RESULTS.md with product-readiness verdict.
  - runs/mcp_server_v1/results/results.json.
  - All 8 metrics from TESTING_RULES.md §3.

Stop if:
  - Any existing FEC test fails.
  - You find yourself wanting to add a second MCP tool. v1 is one
    tool only. Open a follow-up issue instead.
  - The MCP framework you're using requires changes to the engine.
```

## What this prompt does NOT include

- AI repair integration via MCP — Phase 6, not now.
- Leaderboard integration via MCP — Phase 3, separate prompt.
- Property verification via MCP — Phase 7, not now.
- A second / third / fourth tool — v1 is one tool only.

## Why this matters

The MCP server is the **non-obvious lift** that takes the company from
"GitHub Action tool" to "AI Hardware Trust Layer infrastructure." Per
[../artifacts/api_mcp_strategy.md](../artifacts/api_mcp_strategy.md):

> No commercial proof-grade MCP server exists today. We can be the
> first. The marginal effort is small; the strategic differentiation
> is large.

Treating this with the same TESTING_RULES.md discipline as engine work
is what makes it credible. The B9 contract holds on every surface.
