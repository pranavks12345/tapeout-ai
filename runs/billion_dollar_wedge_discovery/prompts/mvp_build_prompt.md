# mvp_build_prompt.md

The Claude Code session that starts the 14-day MVP build window
**after** the validation sprint passes the thresholds in
[../artifacts/validation_sprint.md](../artifacts/validation_sprint.md).

## Pre-conditions

Do NOT use this prompt if any of the following is true:

- Validation sprint hasn't run yet (use
  [next_prompt.md](next_prompt.md) instead).
- Validation sprint thresholds were not met (use
  [pivot_prompt_if_needed.md](pivot_prompt_if_needed.md) instead).
- A hard kill criterion has fired (see
  [../artifacts/kill_criteria.md](../artifacts/kill_criteria.md)).

## Prompt

```
The validation sprint passed (see
runs/billion_dollar_wedge_discovery/artifacts/validation_results.md).
The recommended direction stands per
docs/BILLION_DOLLAR_WEDGE_DISCOVERY.md +
docs/PIVOT_DECISION.md +
runs/billion_dollar_wedge_discovery/artifacts/recommended_company_direction.md.

We are now in the 14-day MVP build window. The order is:

  1. MCP server prototype  (`tapeout-verify`)
  2. GitHub Action skeleton (action.yml + runner)
  3. Eval-harness MVP scaffolding (`make eval` + combined results.json)

Today, start with task 1 (the MCP server prototype).

Scope:
  - Create a new tapeoutai/ Python package skeleton with pyproject.toml.
  - tapeoutai/mcp_server.py exposes ONE MCP tool: fec_check.
  - The tool signature matches
    runs/billion_dollar_wedge_discovery/artifacts/api_mcp_strategy.md.
  - Internally it calls shared.formal_equivalence.formal_equivalence_check
    UNCHANGED.
  - The server emits a per-call results.json artifact to a configurable
    output dir.
  - Add tests/unit/test_mcp_server.py with at least:
    * MCP protocol shape test
    * 3 happy-path tests (EQUIVALENT, NOT_EQUIVALENT, UNDETERMINED)
    * 1 negative test (ambiguous module resolution → ERROR)
    * 1 B9-invariant test (bounded BMC pass NEVER returns EQUIVALENT
      via the MCP path either)
  - Document the install instructions for Claude Code / Cursor in
    docs/MCP_SERVER_SETUP.md (new file).

Files allowed:
  - tapeoutai/__init__.py (new)
  - tapeoutai/mcp_server.py (new)
  - tests/unit/test_mcp_server.py (new)
  - docs/MCP_SERVER_SETUP.md (new)
  - pyproject.toml (new or amended)
  - runs/mcp_server_v0/RESULTS.md (new — per TESTING_RULES.md)
  - runs/mcp_server_v0/results/results.json (new)

Files FORBIDDEN:
  - shared/formal_equivalence.py
  - tests/unit/test_formal_equivalence.py
  - any agents/, kg/, core/, orchestrator/, foundation/ file other
    than what's already imported by shared/formal_equivalence.py.

Critical:
  - The MCP server is a THIN wrapper. It must not duplicate or
    re-implement engine logic.
  - The B9 contract must be enforced server-side. Per
    runs/billion_dollar_wedge_discovery/artifacts/api_mcp_strategy.md,
    "the bmc-depth knob, etc. are exposed but the demote-to-UNDETERMINED
    rule cannot be overridden by the caller."
  - Every test in test_mcp_server.py must follow TESTING_RULES.md §2.
  - Produce runs/mcp_server_v0/RESULTS.md with the product-readiness
    verdict line.
  - results.json must include the 8 metrics from eval-harness skill.

Stop conditions:
  - Stop if any existing FEC unit test fails.
  - Stop if you find yourself wanting to edit shared/formal_equivalence.py
    (escalate instead).
  - Stop if the MCP server tries to return EQUIVALENT on a path that
    bypasses the engine.
```

## Day 4–7 prompts

After the MCP prototype lands, the next tasks (in order):

- `action_skeleton_prompt.md` (write after MCP lands).
- `eval_harness_mvp_prompt.md` (parallel with Action; different
  worktree per
  [docs/PARALLEL_WORKFLOW.md](../../../docs/PARALLEL_WORKFLOW.md)).

## Day 8–14 prompts

- `cli_v1_prompt.md` (wraps the same engine; pip-installable).
- `public_readme_prompt.md` (replaces empty README.md).
- `marketplace_listing_prompt.md`.

Each of these is a separate session. The MVP build window is one task
per worktree, serialized per CLAUDE.md §3 priority order.

## What we explicitly do NOT do in this window

- Edit `shared/formal_equivalence.py` (engine stays stable during MVP).
- Edit `tests/unit/test_formal_equivalence.py` (regression suite stays
  load-bearing).
- Touch any pre-pivot directory.
- Write the leaderboard (Phase 3, not MVP).
- Write the audit-ledger spec (Phase 4, not MVP).
- Add agents (Phase 6, not MVP).
- Re-revisit the strategy docs (they're current).
