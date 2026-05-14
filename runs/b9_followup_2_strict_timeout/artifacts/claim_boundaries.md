# Claim boundaries — b9_followup_2_strict_timeout

Anchored in [docs/CLAIM_BOUNDARY_STANDARD.md](../../../docs/CLAIM_BOUNDARY_STANDARD.md)
and [docs/TESTING_RULES.md](../../../docs/TESTING_RULES.md).

## What this task *claims*

- **Measured `false_equivalent_rate = 0.0`** across this task's full
  evidence set: 24 real-RTL FEC invocations (picorv32_regs__B rep ×2;
  FSM mini cohort: 7 cases; B3D real-RTL benchmark: 8 modules × 12
  mutations × 2 passes). Evidence:
  [results/results.json](../results/results.json),
  [results/03_picorv32_regs_b.json](../results/03_picorv32_regs_b.json),
  [results/04_fsm_mini_cohort.json](../results/04_fsm_mini_cohort.json),
  [../b3d_real_rtl_benchmark/results/results.json](../../b3d_real_rtl_benchmark/results/results.json).
- **The wall-clock budget is strict.** `formal_equivalence_check` in
  `method="auto"` returns within `timeout_seconds + ~5 s` overhead on
  every case in this task's evidence set. Pre-fix the same picorv32_regs__B
  case took 370-430 s against the same 120 s budget (documented in
  [../b9_depth_budget_tuning/RESULTS.md](../../b9_depth_budget_tuning/RESULTS.md)).
  Post-fix wall-clock: 119.11 s and 119.34 s across two reps.
- **Budget exhaustion fails closed to UNDETERMINED with the budget value
  in the reason.** The post-fix message head reads
  *"Wall-clock budget timeout_seconds=<N>s exhausted after equiv_flow
  (<E>s elapsed); skipped miter+SAT cross-check to honour the budget.
  Treating as UNDETERMINED — bounded BMC success alone is never a
  forever-equivalence proof (B9). Original equiv verdict: <V>."*
  Evidence: [logs/02_postfix_overshoot.console.log](../logs/02_postfix_overshoot.console.log)
  and [results/03_picorv32_regs_b.json](../results/03_picorv32_regs_b.json)
  (field `all_have_budget_in_message: true`).
- **The B9 contract is preserved verbatim.** Bounded BMC success alone
  is still demoted to UNDETERMINED at every depth tested; the new code
  path adds an *earlier* demote (skip miter when no budget remains),
  never a new path to EQUIVALENT. Evidence: full FEC unit suite
  (181 / 1 skipped / 0 fail, including
  `TestB9MiterBmcDoesNotImplyForeverEquivalence` and
  `TestB9DepthBudgetSoundnessInvariant`).
- **Reproducibility is verdict-stable.** picorv32_regs__B
  rep1 and rep2 agree (both UNDETERMINED, wall-clock within 0.3 s
  of each other). B3D digest is byte-identical across two passes
  (`3de14b25fcd835ee` in [../b3d_real_rtl_benchmark/results/results.json](../../b3d_real_rtl_benchmark/results/results.json)).

## What this task does **not** claim

- It does NOT claim picorv32_regs__B is now `EQUIVALENT`. The refactor is
  behavior-preserving, but `equiv_induct` does not close it at any depth
  in the prior tuning sweep. That is a B7-class memory-abstraction
  problem, not a budget bug, and is out of scope here.
- It does NOT claim `false_equivalent_rate = 0` on production RTL or
  on any cohort outside the labeled sets enumerated above. A soundness
  floor on labeled cohorts is not a rate over production.
- It does NOT claim wall-clock determinism across machines or kernels.
  The strict-budget contract is "≤ `timeout_seconds + overhead`", with
  overhead empirically ≤ 5 s on the test machine. Slower hardware or
  loaded systems may widen that overhead; the contract holds as long
  as Yosys honours its own `subprocess.timeout`.
- It does NOT claim the full picorv32 follow-up cohort was re-run
  (4 modules × 3 cases × 2 reps ≈ 30 minutes). The targeted
  `picorv32_regs__B` case — explicitly named in
  [../b9_depth_budget_tuning/RESULTS.md](../../b9_depth_budget_tuning/RESULTS.md)
  as the headline overshoot — was re-run. See
  [RESULTS.md](../RESULTS.md#blockers) for the rationale.
- It does NOT claim the strict-budget guard applies to `method="equiv"`
  or `method="miter"` invoked directly. Those paths always had a single
  Yosys subprocess call with its own `timeout=` parameter and were never
  the source of the 2x overshoot.
- It does NOT claim `cex_extraction_success_rate` for this task; the
  task's own runs do not depend on cex re-simulation. That metric is
  owned by the B3D / FSM cohort runs that are referenced here.

## What is unknown

- Behaviour at very small budgets (`timeout_seconds < 2`). The miter
  cross-check is given `max(1, remaining)` so it always gets at least
  1 s, but Yosys's own startup is in that range. Not exercised here.
- Behaviour when `_preelaborate_sv` consumes a non-trivial fraction of
  the budget (e.g., a pathological sv2v conversion). The current B3B
  / B3C test set runs pre-elaboration in milliseconds, so the budget
  guard has never been the binding constraint upstream of equiv_flow.
- Whether a future third FEC flow added under `method="auto"` will
  inherit the budget split. Today there are exactly two flows; if a
  third (hierarchical, property, BMC++) is added the same `remaining`
  computation must be applied. Flagged in the next-prompt.

## Evidence trail

| Claim | Evidence path |
|---|---|
| `false_equivalent_rate = 0.0` on this task's evidence set | [results/results.json](../results/results.json) |
| picorv32_regs__B wall-clock ≤ 120 s + 5 s overhead | [results/03_picorv32_regs_b.json](../results/03_picorv32_regs_b.json) |
| FSM mini cohort `false_equivalent_rate = 0.0` | [results/04_fsm_mini_cohort.json](../results/04_fsm_mini_cohort.json) |
| Mock reproducer pre/post (wall-clock 4.19 → 2.17 s at budget=2 s) | [logs/01_reproduce_overshoot.json](../logs/01_reproduce_overshoot.json), [logs/02_postfix_overshoot.console.log](../logs/02_postfix_overshoot.console.log) |
| B3D 8-module / 12-mutation cohort reproducible, false_eq=0 | [../b3d_real_rtl_benchmark/results/results.json](../../b3d_real_rtl_benchmark/results/results.json) |
| Regression test class fails before, passes after the fix | [results/results.json](../results/results.json) under `regression_test` + `pytest_summary` |
| B9 unit-test suite still green | [results/results.json](../results/results.json) under `pytest_summary.after_fix` |

## Allowed external claims after this task

The following phrasings are licensed by this task's evidence and may be
used in commit messages, docs, PR bodies, and the next FEC-touching
prompt:

- *"TapeOut's FEC engine enforces a strict wall-clock budget. A case
  that exceeds `timeout_seconds` surfaces as `UNDETERMINED` with the
  budget value in the reason field, never `EQUIVALENT`."*
  → [results/results.json](../results/results.json), `contract_under_test`.
- *"Bounded BMC success alone never implies forever-equivalence (B9
  contract); the strict-budget guard restates this in the
  UNDETERMINED reason."*
  → message head logged in
  [logs/02_postfix_overshoot.console.log](../logs/02_postfix_overshoot.console.log).
- *"Across the b9_followup_2_strict_timeout cohort (mock reproducer +
  picorv32_regs__B rep ×2 + FSM mini cohort + B3D 8-module post-fix
  rerun), `false_equivalent_rate = 0.0`."* — scope-bounded.
- *"picorv32_regs__B (the headline overshoot from the depth-budget
  sweep) now stays within its `timeout_seconds` budget on every rep."*

## Forbidden external claims after this task

- "TapeOut's FEC always finishes within the budget on any RTL." — not
  measured.
- "The fix resolves picorv32_regs__B to EQUIVALENT." — false; it stays
  UNDETERMINED. The contract is wall-clock, not verdict.
- "TapeOut FEC has zero timeout overhead." — empirically the overhead
  is small (< 0.3 s at T=120 s; < 0.2 s on the mock harness), not zero.
- "TapeOut FEC supports production picorv32 verification." — out of
  scope for this task; the B9 follow-up cohort already documents the
  scope of supported per-module verification.
- "Strict-budget enforcement is sufficient for shipping FEC into a
  GitHub Action." — that is a Phase 2 claim and depends on the OSS
  check-flow work, not on this fix alone.
