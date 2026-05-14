# Next prompt — strict wall-clock budget enforcement (B9-followup-2)

This is the immediate next task surfaced by the strategy audit. It is the
highest-priority unblocker for the 30/60/90 plan and operates strictly
inside the FEC blast radius — no new agents, no new surfaces.

---

```
We are continuing from the strategy_full_repo_audit (runs/strategy_full_repo_audit/RESULTS.md).
The audit identified strict timeout enforcement (B9-followup-2) as the highest-
priority unblocker for the Phase 2 GitHub Action GA work that follows. Without
this, picorv32_regs__B and similar memory-rename refactors silently overrun
their advertised budget by 2-3x — soundness is preserved (UNDETERMINED is
sound) but the budget contract is broken, which would burn user trust the
first time the Action runs on a real PR.

Scope:
  - Fix B9-followup-2 only.
  - Files allowed to edit: shared/formal_equivalence.py;
    tests/unit/test_formal_equivalence.py.
  - No agents, orchestrator, kg, dashboard, foundation/* (except
    sv_converter.py / dialect_detector.py which are already inside the FEC
    blast radius), CLI, or Action work in this task.

Tasks:
  1. Audit timeout_seconds plumbing through formal_equivalence_check ->
     _run_equiv_flow / _run_miter_flow / _run_yosys_script. Identify every
     place where the wrapper budget is currently soft (i.e. the inner
     Yosys subprocess can overrun).

  2. Make the budget hard: subprocess.run with the inner `timeout_seconds`
     value MINUS a small safety margin (say 5 s) so that the engine
     surfaces an UNDETERMINED-with-budget message strictly inside the
     advertised wall-clock budget.

  3. Confirm soundness: on a budget violation, the engine MUST return
     UNDETERMINED (never EQUIVALENT, never NOT_EQUIVALENT without a
     verified CEX). The existing B9 contract (`equiv_flow` is the only
     path to EQUIVALENT) is untouched by this change.

  4. Add a regression test that fails without the fix:
     TestB9FollowupStrictTimeoutBudget with two assertions:
       a. a synthetic "deep induction" pair where Yosys would naturally
          run > 60 s; assert formal_equivalence_check(..., timeout_seconds=10)
          returns UNDETERMINED inside ~10 s wall-clock (with a small
          tolerance, e.g. +5 s).
       b. a verdict-stability assertion: same input, same timeout_seconds,
          two back-to-back invocations both return UNDETERMINED.

  5. Re-run runs/b9_followup_picorv32/scripts/run_followup.py and confirm:
       - false_equivalent_count remains 0
       - picorv32_regs__B and picorv32_pcpi_mul__C still UNDETERMINED
       - wall-clock for those cases is now <= timeout_seconds + 5 s
     Write results to runs/b9_strict_timeout/.

  6. Produce runs/b9_strict_timeout/RESULTS.md with the standard template
     (TESTING_RULES.md). Required fields:
       - commands run
       - test cases (unit / integration / real RTL / negative)
       - eight metrics from .claude/skills/eval-harness/SKILL.md
       - claim boundaries (what works / does not work / unknown)
       - product-readiness verdict line (default: not product-ready unless
         all eight CLAUDE.md §5 items pass)
       - prompts/next_prompt.md for B3E or the GitHub Action MVP (T4)

  7. Append a B9-followup-2 section to docs/B9_FEC_SOUNDNESS_AUDIT.md
     summarising the fix, the eight metrics, and the post-fix wall-clock
     numbers.

Do NOT:
  - Build a CLI or GitHub Action yet (those are T4/T6 in the strategy
    audit's roadmap).
  - Touch agents/, orchestrator/, kg/, core/, dashboard.py, cli.py,
    main.py, foundation/{everything except sv_converter.py and
    dialect_detector.py}.
  - Lower the B9 soundness bar — UNDETERMINED is still the safe answer
    for any case the engine cannot prove inside the budget.
  - Cherry-pick benchmark numbers; quote only what is in the freshly-
    written results.json.

If at any step the false_equivalent_rate becomes non-zero on any case in
runs/b9_followup_picorv32/scripts/run_followup.py or in the unit test
suite, stop work immediately, revert the change, and escalate to the user.
This is the B9 release gate; non-zero is a release blocker.
```
