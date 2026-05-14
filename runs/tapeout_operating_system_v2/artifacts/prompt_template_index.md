# Prompt template index

15 templates, each in [docs/PROMPT_PATTERNS.md](../../../docs/PROMPT_PATTERNS.md).
This is the quick-pick table. Click a row's link in PROMPT_PATTERNS.md
to see the full template.

| # | Template | Source files allowed | Engine writes? |
|---|---|---|---|
| 1 | Audit-only task | runs/<task>/**, optional new docs | no |
| 2 | Implementation task | scoped allow-list per task | usually no (unless §4 or §5 or §6) |
| 3 | Benchmark expansion task | tests/fixtures/**, tests/integration/test_*.py, runs/<task>/** | no |
| 4 | Soundness regression task (FEC fix) | shared/formal_equivalence.py + tests/unit/test_formal_equivalence.py | **yes (FEC blast radius)** |
| 5 | BMC / proof tuning task | as §4 | **yes (FEC blast radius)** |
| 6 | SystemVerilog frontend task | foundation/sv_converter.py, foundation/dialect_detector.py, tests/** | **yes (frontend blast radius)** |
| 7 | B8 scaling task | tests/fixtures/<full_cpu>/**, new benchmark runners | no |
| 8 | Timeout enforcement task | as §4 (narrow) | **yes (FEC blast radius)** |
| 9 | GitHub Action planning task | docs/<PLAN>.md, runs/<task>/** | no |
| 10 | GitHub Action implementation task | action.yml, .github/**, tapeoutai/** | no |
| 11 | CLI planning task | docs/<CLI_PLAN>.md, runs/<task>/** | no |
| 12 | AI repair-loop planning task | docs/AI_REPAIR_PLAN.md, runs/<task>/** | no |
| 13 | KG / workflow-memory later task | docs/WORKFLOW_MEMORY_PLAN.md, runs/<task>/** | no |
| 14 | Strategy audit task | runs/<task>/**, optional new docs | no |
| 15 | API / MCP expansion architecture task | docs/<API_PLAN>.md, runs/<task>/** | no |

## When to pick which

- Start with §1, §3, §9, §11, §13, §14, §15 — these are all
  **planning / audit / cohort** patterns. They never touch the engine.
- §4, §5, §8 are **soundness-critical** and serialize on
  `shared/formal_equivalence.py`. Only one such task may run in any
  worktree at any time.
- §6 is **frontend-critical** and serializes on
  `foundation/sv_converter.py`. It interacts with §4–§5 via
  `_preelaborate_sv`.
- §10 is **implementation after a §9 plan is approved**.
- §2 is a generic catch-all for any other module; you may need to
  tighten the allow-list further depending on the file scope.

## Standard final-summary block

Every template ends with the same eight-item final summary; see
[docs/PROMPT_PATTERNS.md#standard-final-summary-block-copy-verbatim](../../../docs/PROMPT_PATTERNS.md).
This is what makes RESULTS.md diff-comparable across runs.
