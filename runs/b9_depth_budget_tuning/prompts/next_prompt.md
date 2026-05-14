# Next Claude Code prompt — strict wall-clock budget + d75 default

Copy-paste this block into a new Claude Code session at the repo root.

```
We are continuing from the B9 depth/budget tuning sweep
(runs/b9_depth_budget_tuning/RESULTS.md). The sweep proved that:

  - bmc_depth=75 safely converts picorv32_pcpi_mul__C from UNDETERMINED
    to NOT_EQUIVALENT with an extracted counterexample.
  - The B9 soundness contract (bounded BMC NEVER implies forever-
    equivalence) is preserved at every tested depth (50, 75, 100, 150).
    false_equivalent_count == 0 in all 96 invocations.
  - Two follow-up problems surfaced that are NOT depth problems:
      1. Wall-clock vs `timeout_seconds` is not strictly enforced. At
         d75, picorv32_regs__B ran 370 s and 430 s under a 120 s budget
         (up to 3.6× over). Verdicts stayed sound (UNDETERMINED) but
         the budget is honoured per Yosys subprocess, not per FEC call.
      2. picorv32_regs__C drifts NOT_EQUIVALENT ↔ UNDETERMINED across
         reps at d75 and d100 (sound, but a 91.7% verdict-stability
         rate). Likely the same wall-clock race.

Next blocker is: land bmc_depth=75 as the new engine default AND
strictly bound the FEC wall-clock to `timeout_seconds`, as one atomic
change. Without strict bounding, raising the public default is a
"your CI now takes 3× longer" regression on cases the engine can't
close. With it, the default upgrade is purely positive.

Hard rule: the B9 contract is non-negotiable. The static demotion rule
in shared/formal_equivalence.py auto branch (miter BMC pass alone →
UNDETERMINED) must NOT be relaxed by the timeout / default work. The
unit tests TestB9MiterBmcDoesNotImplyForeverEquivalence and
TestB9DepthBudgetSoundnessInvariant must remain green, AND the
runs/b9_depth_budget_tuning/ harness must continue to report
false_equivalent_count == 0 on both reps at every config.

Allowed files:
  - shared/formal_equivalence.py
  - tests/unit/test_formal_equivalence.py
  - runs/b9_strict_budget/*
  - docs/B9_FEC_SOUNDNESS_AUDIT.md (append a short follow-up only if
    useful — the tuning section is already there)

Tasks:

  1. Define and enforce a *single* end-to-end wall-clock budget for the
     auto-mode flow. Proposal (please measure and challenge before
     implementing):
       - Add a `total_budget_seconds: Optional[int] = None` parameter
         to formal_equivalence_check that, when set, hard-bounds the
         FEC call's total wall clock (equiv_flow + miter_flow combined,
         including subprocess startup). Default None preserves current
         behaviour.
       - When set, the equiv_flow gets `min(timeout_seconds,
         total_budget_seconds)` and the miter_flow gets
         `max(1, total_budget_seconds - elapsed_so_far)`. If the
         remaining budget is below a small floor (say 5 s), skip
         miter and return whatever equiv_flow produced (UNDETERMINED
         if it errored / timed out).
       - On SIGTERM not honoured within a small grace window (say 3 s),
         escalate to SIGKILL to bound the wall clock strictly.
     If the data shows this proposal won't actually bound runtime
     strictly on the regs__B / regs__C cases, design and document a
     working alternative before implementing.

  2. Change the engine default `bmc_depth` from 50 to 75. Justification
     is in runs/b9_depth_budget_tuning/RESULTS.md §11.

  3. Add the following B9-strict-budget unit tests (pattern:
     TestB9StrictBudgetEnforcement):
       a. test_total_budget_strictly_bounds_wall_clock — load a
          synthetic large sequential design that the equiv flow can't
          close and assert the FEC call returns within
          total_budget_seconds + small_grace_window. Use a small grace
          window like 3 s to allow SIGTERM → SIGKILL escalation.
       b. test_total_budget_returns_undetermined_not_error — same
          design; assert the verdict is UNDETERMINED (not ERROR), and
          the message explicitly states the budget was exhausted.
       c. test_total_budget_zero_remaining_skips_miter — exercise the
          short-remaining path; equiv_flow alone runs.
       d. test_default_bmc_depth_is_75 (regression pin on the new
          default).
       e. test_b9_contract_still_holds_at_default_75 — re-runs the
          existing late-divergence design (LATE_DIVERGENCE_GATE
          diverges at cycle ≥ 70) and asserts the verdict is NEVER
          EQUIVALENT at the new default. The acceptable verdicts are
          NOT_EQUIVALENT (preferred, depth 75 reaches the cex) or
          UNDETERMINED (acceptable). Same shape as
          test_late_divergence_must_not_be_called_equivalent but at
          the new default depth.

  4. Re-run runs/b9_depth_budget_tuning/scripts/run_tuning.py once with
     the new strict-budget engine. Acceptable outcomes:
       - regs__B and regs__C wall-clock at d75 / to=120 must now be
         ≤ 125 s in both reps. Verdict stays UNDETERMINED (sound).
       - false_equivalent_count remains 0.
       - pcpi_mul__C remains NOT_EQUIVALENT at d75 in both reps.
       - The verdict_stability_rate at d75 may rise back to 1.0 if the
         drift was a wall-clock race. Document either outcome.

  5. Build runs/b9_strict_budget/ following the same artifact contract
     as runs/b9_depth_budget_tuning/ (RESULTS.md, results.json,
     tuning_matrix.csv [renamed budget_enforcement.csv ok],
     runtime_tradeoffs.csv, claim_boundaries.md, prompts/
     next_prompt.md). Headline metrics to surface:
       - wall_clock_overshoot_count (must be 0 for any case under the
         new strict budget)
       - false_equivalent_count (must remain 0)
       - regs__B / regs__C verdict stability before vs after
       - pcpi_mul__C verdict stability before vs after (must stay
         NOT_EQUIVALENT in both reps)

  6. Append a short "B9 strict-budget follow-up" section to
     docs/B9_FEC_SOUNDNESS_AUDIT.md (≤ 80 lines), mirroring the
     existing B4 / B6 / depth-budget follow-up sections: what changed,
     soundness contract preserved (with two evidence points), the
     numbers table, boundary, and the updated blocker status table.

Do NOT:

  - Touch the equiv flow's positive-EQUIVALENT path. equiv_simple +
    equiv_induct is the only sound path to EQUIVALENT and it must
    stay that way.
  - Lower or relax the B9 contract for any reason. UNDETERMINED is the
    safe answer; a "promote miter BMC pass to EQUIVALENT" path is
    exactly the bug B9 fixed.
  - Add a CLI, GitHub Action, dashboard, or AI-repair work. The
    priority order in CLAUDE.md §3 still says FEC soundness first;
    this task is item #1's continuation.
  - Touch picorv32_regs__B's underlying problem (memory-array
    abstraction). That is a B7 / Phase 1 follow-up, not this one.
  - Reorder, refactor, or restyle existing test classes or skill /
    command files beyond the additions specified above.

Acceptance criteria:

  - All existing unit tests pass (≥ 140 green per the post-depth-
    tuning state).
  - The five new TestB9StrictBudget tests pass.
  - Re-running runs/b9_depth_budget_tuning/scripts/run_tuning.py at
    the new defaults reports false_equivalent_count == 0 in every
    config × every rep.
  - runs/b9_strict_budget/results/results.json shows
    wall_clock_overshoot_count == 0 and false_equivalent_count == 0
    on the tested cases.
  - docs/B9_FEC_SOUNDNESS_AUDIT.md gains a short B9-strict-budget
    follow-up section with the numbers above and the blocker-status
    table updated.
```
