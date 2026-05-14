# Next Claude Code prompt — picorv32 BMC depth + per-design budget

Copy-paste the block below into a new Claude Code session in this repo.

```
We are continuing from the B9 follow-up picorv32 audit
(runs/b9_followup_picorv32/RESULTS.md). The B9 soundness contract is
intact on the picorv32 matrix — 0 false EQUIVALENT, 100% verdict
stability across two reps — but two real cases stay UNDETERMINED:

  - picorv32_regs__B (behaviour-preserving refactor): combined engine
    times out at the 120 s wrapper budget on a 1056-cell register-file
    rename + assign reorder.
  - picorv32_pcpi_mul__C (real behavioural mutation: MUL/MULH funct3
    swap): the miter+SAT BMC at depth 50 from the all-zero state cannot
    find the cex inside 240 s. The B9 audit's own scripts/03 results
    show that BMC depth 75 *does* find the cex in 27.4 s on the same
    case, but at that audit's wrapper that was pre-fix.

Next blocker is the open B9-followup item from
docs/B9_FEC_SOUNDNESS_AUDIT.md §13:
"Many real mutations now show as UNDETERMINED in auto mode rather than
NOT_EQUIVALENT. Likely fixes: (a) raise BMC depth to 75–100 with a
per-design budget; (b) constrain inputs to 'reachable after reset' via a
small reset harness; (c) ship a separate 'transaction-aware' mode for
protocol modules."

Scope this prompt to (a) ONLY. Do (b) and (c) in separate prompts later.

Hard rule: the B9 contract is non-negotiable. Bounded BMC success at the
new larger depth still NEVER implies forever-equivalence. The unit
regression TestB9MiterBmcDoesNotImplyForeverEquivalence must remain
green. The follow-up harness in runs/b9_followup_picorv32/scripts/
run_followup.py must continue to report false_equivalent_count == 0 on
both reps.

Files allowed to edit:
  - shared/formal_equivalence.py
  - tests/unit/test_formal_equivalence.py
  - (new) runs/b9_depth_budget_picorv32/  for the follow-up evidence

Tasks:
  1. Add a `bmc_depth: int = 50` parameter to formal_equivalence_check,
     plumbed through _run_miter_flow and _build_miter_script. Update the
     terminal `sat -prove trigger 0 -seq <N> -set-init-zero ...` line so
     <N> is configurable. Default remains 50 to preserve every existing
     unit test's behaviour. Document the parameter in the docstring,
     including the B9 contract reminder (depth N never implies
     forever-equivalence — UNDETERMINED is still the safe answer when
     the cex lives past N).

  2. Add a `per_design_bmc_budget_seconds: Optional[int] = None`
     parameter that, when set, scales the SAT wrapper timeout per
     design relative to its LOC / cell count. The exact policy is the
     subject of this task — propose, measure, and document it.

  3. Add a new B9-followup-depth regression test class. At minimum it
     must contain:
       - test_b9_contract_still_holds_at_depth_50_on_late_divergence:
         the synthetic late-divergence design from the existing B9 unit
         test must still return UNDETERMINED (never EQUIVALENT) at the
         default depth.
       - test_b9_contract_still_holds_at_depth_100_on_late_divergence:
         the same synthetic design, depth bumped to 100, must still
         return UNDETERMINED if its first divergence is past 100, never
         EQUIVALENT.
       - test_b9_picorv32_mul_swap_at_depth_75_is_not_equivalent_or_undetermined:
         load picorv32_pcpi_mul.v (gold) and the MUL/MULH swap (gate)
         and assert the verdict at depth 75 is NOT_EQUIVALENT (preferred)
         or UNDETERMINED (acceptable). EQUIVALENT must fail the test.

  4. Build runs/b9_depth_budget_picorv32/ following the same artifact
     contract as runs/b9_followup_picorv32/ (RESULTS.md, results.json,
     verdict_matrix.csv, runtime_summary.csv, counterexample_summary.csv,
     reproducibility_report.md, claim_boundaries.md, prompts/
     next_prompt.md). The case matrix is the 12 picorv32 cases swept
     across depths {50, 75, 100, 150}, twice each. Headline metrics to
     surface: false_equivalent_count (must be 0 everywhere),
     undetermined_count per depth, runtime_p95 per depth, and the
     case×depth at which each mutation flips from UNDETERMINED to
     NOT_EQUIVALENT.

  5. After running, re-run runs/b9_followup_picorv32/scripts/
     run_followup.py once at the new defaults and confirm
     false_equivalent_count is still 0 and verdict_stability_rate is
     still 1.0. The original follow-up's verdicts may change for
     picorv32_pcpi_mul__C (expected: UNDETERMINED → NOT_EQUIVALENT) but
     never to EQUIVALENT.

  6. Append a "B9-followup-depth" section to
     docs/B9_FEC_SOUNDNESS_AUDIT.md mirroring the structure of the
     existing B4 / B6 follow-up sections: what changed, soundness
     contract preserved (with two evidence points), the numbers table,
     boundary, and the updated blocker status table.

Do NOT:
  - Touch the equiv flow's positive-EQUIVALENT path. equiv_simple is
    the only sound path to EQUIVALENT and it must stay that way.
  - Lower the B9 contract for any reason — UNDETERMINED is the safe
    answer; an "EQUIVALENT past the BMC bound" path is exactly the bug
    we just fixed.
  - Add input constraints / reset harnesses / transaction-aware modes
    (these are B9-followup (b) and (c), separate prompts).
  - Reformat the unit test file, add coverage tooling, or refactor the
    benchmark harness beyond the additions above.
  - Add a CLI, GitHub Action, or dashboard wiring. CLI is item #6 in
    the CLAUDE.md priority order; this task is item #1's continuation.

Acceptance criteria:
  - All existing unit tests pass (≥ 132 green per the latest CLAUDE.md /
    B6 follow-up section).
  - The three new B9-followup-depth tests pass.
  - runs/b9_followup_picorv32/scripts/run_followup.py re-run at new
    defaults reports false_equivalent_count == 0 in both reps.
  - runs/b9_depth_budget_picorv32/results/results.json exists, is
    machine-readable, and `false_equivalent_count` is 0 at every depth.
  - docs/B9_FEC_SOUNDNESS_AUDIT.md gains a B9-followup-depth section
    with the numbers above and the blocker-status table updated.
```
