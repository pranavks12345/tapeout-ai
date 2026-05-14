# Prompt — GitHub Action MVP (Phase 2)

T4 in the 30/60/90 roadmap. Builds the first user-visible surface that
wraps the FEC engine into a one-PR-to-install check. Gated on T1 (strict
timeout) and T3 (eval harness MVP) being green.

---

```
We are continuing from the strategy_full_repo_audit and from the
[build-check-flow](../../../.claude/commands/build-check-flow.md) skill.
Engine state: B1+B4+B5+B6+B9+B3B+B3C+B3D landed; B9-followup-2 strict
timeout enforcement landed; T3 eval harness MVP landed and emitting an
eight-metric results.json on the canonical FSM + picorv32 + B3E cohorts.

We are now building the first GitHub Action MVP.

Scope:
  - Implement the Action MVP only.
  - Files allowed to add:
      action.yml (at repo root or under action/)
      tapeoutai/__init__.py + tapeoutai/action.py (the runner entry; OR
        a shared/action_entry.py shim — pick one structure in step 1)
      tapeoutai/cli.py (the local entry point that the Action calls)
      .github/workflows/tapeoutai-self-check.yml (run the Action on this
        repo's own PRs as a smoke test)
      runs/check_flow_mvp/ (RESULTS.md + fixture PR transcripts)
      docs/CHECK_FLOW_PLAN.md (the design doc that this prompt
        implements)
  - Engine source files: untouched.
  - cli.py at repo root: leave alone (it is the legacy pipeline CLI;
    deletion is a separate cleanup PR).

North-star install block (verbatim, no longer):

  name: tapeoutai
  on: pull_request
  jobs:
    formal-review:
      runs-on: ubuntu-latest
      steps:
        - uses: actions/checkout@v4
          with: { fetch-depth: 0 }
        - uses: tapeoutai/check@v1

The Action must produce a useful result with that block alone — no
tokens, no config file, no per-repo setup.

Behavior:
  1. Read PR base SHA and head SHA from
     ${{ github.event.pull_request }}.
  2. Compute the set of changed Verilog / SystemVerilog files.
  3. For each changed file, identify the gold (base) and gate (head)
     versions and the modules that intersect the diff hunks.
  4. Call shared.formal_equivalence.formal_equivalence_check on each
     pair with frontend="auto", timeout_seconds=120 (default; honors
     T1 strict enforcement).
  5. Aggregate the per-module FECResult into an eval-harness-schema
     results.json (per .claude/skills/eval-harness/SKILL.md).
  6. Render the PR summary comment using the
     [formal-review skill](../../../.claude/skills/formal-review/SKILL.md)
     template. Replace the prior comment on each push (idempotent).
  7. Upload results.json + per-module Yosys logs + cex/* via
     actions/upload-artifact@v4 so the comment links to receipts.

Failure modes (must surface unsurprisingly):
  - ERROR from a missing define_macro (B4) -> comment lists ERROR with
    the missing macro name and a one-line "what to do" pointer.
  - ERROR from a deny-list SV construct (B3C) -> comment lists the
    construct + the docs/SYSTEMVERILOG_SUPPORT.md anchor.
  - Ambiguous module resolution (B6) -> comment lists the candidates +
    the explicit `gold_module=...` recovery hint.
  - Yosys crash or OOM -> Action exits non-zero with the Yosys log
    surfaced.
  - Timeout -> UNDETERMINED with the budget noted; never EQUIVALENT.

Validation set (TESTING_RULES.md §2):
  - One real OSS RTL repo (picorv32 fork) with three synthetic PRs:
    EQUIVALENT, NOT_EQUIVALENT, UNDETERMINED — must classify
    correctly.
  - Unit tests for the diff-detection + module-pair extraction code
    (new shim, not the engine).
  - Integration test that drives the runner against a fixture repo
    snapshot under tests/fixtures/action_fixtures/.
  - Runtime measurement on the validation set (mean and p95).
  - JSON results artifact attached to each fixture-PR result.

Trust boundary in the README:
  - "Only proves equivalence of changed modules at the module level."
  - "Does not prove system-level behavior, timing, area, or power."
  - "Does not yet check formal properties beyond accepted
    `\\`assert`-style shims (Phase 7)."
  - Use the exact allowed-claims list in
    runs/strategy_full_repo_audit/artifacts/claim_boundaries.md.

Do NOT:
  - Add a hosted backend, account flow, or API key requirement.
  - Add a config file with 40 options. Sane defaults; one or two
    opt-ins maximum.
  - Touch agents/, orchestrator/, kg/, dashboard.py.
  - Quote a soundness number that isn't in the freshly-emitted
    results.json.
  - Skip the negative / UNDETERMINED fixture PR. The yellow path is
    the most likely real-world experience.

If at any point the Action would emit EQUIVALENT on a fixture that the
ground-truth simulation declares behavior-changing, stop and run
/b9-diagnose. The Action must NEVER round UNDETERMINED up to
EQUIVALENT for table aesthetics — this is exactly the B9 failure mode.
```
