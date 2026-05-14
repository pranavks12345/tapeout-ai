# Claim boundaries — B9 depth/budget tuning

Per [docs/TESTING_RULES.md §"explicit claim boundary"](../../../docs/TESTING_RULES.md).
Scope: 4 controlled configurations × 12 picorv32 cases × 2 reps =
96 FEC invocations against the engine in
[shared/formal_equivalence.py](../../../shared/formal_equivalence.py)
with the new `bmc_depth`, `equiv_induct_depth`, and `equiv_simple_seq`
parameters.

## What is proven

1. **The B9 soundness contract holds at every tested configuration.**
   `false_equivalent_count == 0` across all 4 configs × all 96
   invocations. No real behavioural mutation was ever endorsed as
   `EQUIVALENT`, including at `bmc_depth=150` / `equiv_induct_depth=30`
   / `equiv_simple_seq=10`. The contract is enforced statically by the
   auto-mode demotion rule, which depends on engine *control flow* (a
   bare miter BMC pass demotes to UNDETERMINED) and not on the depth
   numbers — the sweep confirms this empirically.
2. **`picorv32_pcpi_mul__C` (the original B9 trigger, MUL ↔ MULH
   `funct3` swap) safely converts from `UNDETERMINED` to
   `NOT_EQUIVALENT` at `bmc_depth >= 75`.** Both reps at d75, d100, and
   d150 returned `NOT_EQUIVALENT` with an extracted counterexample.
   The d=75 wall-clock for this case is 27.7 s (rep 1) / 50.9 s (rep 2)
   — well inside any reasonable CI budget.
3. **Counterexample extraction rate is 100 %** on every `NOT_EQUIVALENT`
   verdict across every configuration. The `has_evidence` flag is true
   for all of them; the SAT trace is preserved in `result.counterexample.raw_text`
   even when the parser cannot localise specific differing output bits.
4. **`bmc_depth=75` is a strict improvement on the headline metric
   without becoming unsafe.** Compared to the baseline:
   - false-EQUIVALENT rate: 0 → 0 (preserved)
   - undetermined rate: 16.7 % → 12.5 %
   - the B9 trigger gets its counterexample (the user-facing
     deliverable hardware reviewers need).

## What is NOT proven

1. **`picorv32_regs__B` (the rename + assign-reorder refactor) is NOT
   closed by any tested configuration.** All four configs return
   `UNDETERMINED` in both reps. Higher `equiv_induct_depth` (10 → 20 →
   30) did not help, nor did the larger SAT budget. The bottleneck is
   the equiv flow's handling of memory-style storage arrays (`reg
   [31:0] regs [0:30]`) under rename — not BMC depth.
2. **Verdict-level reproducibility at `bmc_depth=75` and `bmc_depth=100`
   is `0.917`, not `1.0`.** One case (`picorv32_regs__C`) drifted
   between `NOT_EQUIVALENT` and `UNDETERMINED` across reps at both
   depths. The drift is sound (the verdict never became `EQUIVALENT`)
   but it means a CI gate at these depths cannot promise verdict
   determinism without further work. d150 happens to be verdict-stable
   (1.0) by stably running into the timeout on `regs__C` in *both*
   reps, which is not actually a "better" outcome — it just trades
   determinism for utility.
3. **Engine wall-clock is NOT bounded by the wrapper timeout.** Multiple
   cases ran 2–3× over the configured `timeout_seconds`:
   - `regs__B` at d75 / to120: 370 s and 430 s (3× over budget)
   - `regs__C` at d75 / to120 rep 2: 138 s (1.15× over budget)
   - `regs__B` at d100 / to180: 204 s (1.13× over budget)
   - `regs__B` at d150 / to300: 346 s (1.16× over budget)
   The verdict in every overshoot case was `UNDETERMINED` — sound — but
   the wrapper budget is not honoured strictly. Sweep cannot claim
   "CI runtime ≤ to300" until this is fixed.
4. **The 4-config ladder does NOT span all reasonable settings.** We
   chose an ordered escalation (50 → 75 → 100 → 150 with corresponding
   induction and timeout bumps) and stopped there. Configurations not
   evaluated by this sweep include: `bmc_depth=200+`,
   `equiv_induct_depth=50+`, decoupled timeouts, and equiv-only or
   miter-only single-engine method overrides. No claim is made about
   those.

## What remains unknown

1. **Whether the d75 verdict-stability drop on `regs__C` reflects a
   real solver-state sensitivity or a wall-clock-versus-timeout
   race.** The drift is between rep 1 NOT_EQUIVALENT at 45.7 s and rep
   2 UNDETERMINED at 138 s. Same input, same config, sibling run. The
   second rep crossed the 120 s wrapper budget; the first didn't. This
   *looks* like a runtime race, but we did not isolate it.
2. **Why higher BMC depth makes the engine *slower* on cases whose cex
   it does NOT find.** `regs__B` at d75 took 370–430 s wall-clock vs
   134–137 s at baseline. The set of SAT clauses grows with depth, so
   slower is expected when SAT is unsuccessful — but a 3× blow-up is
   surprising and was not investigated.
3. **What would close `regs__B`.** Candidates not tested by this
   sweep: hierarchical equiv (treating the storage array as a
   black-box), per-storage-array memory abstraction, alternative
   `memory_share` / `memory_collect` passes in the equiv script.
4. **Whether the same conclusions hold on RTL outside the picorv32
   audit matrix.** The B9-followup audit and this sweep are both
   scoped to those 4 modules. ibex and other OSS designs are not
   re-evaluated here.

## What would still block production usage

1. **Wall-clock-versus-`timeout_seconds` race.** Until the engine
   strictly bounds its actual wall-clock to the user-supplied
   `timeout_seconds`, an OSS GitHub Action that promises "your check
   completes in T seconds" cannot honour the contract for sequential
   designs at `bmc_depth ≥ 75`. This is the single most actionable
   followup before the engine ships to OSS users.
2. **One drift case at the recommended config.** At `bmc_depth=75`,
   `regs__C` drifts NOT_EQ ↔ UNDETERMINED. The CI gate must therefore
   spec what to do with drifters before going public — block on the
   worse verdict, retry, or treat as "needs human review".
3. **`regs__B` remains UNDETERMINED at every depth.** This is sound
   but it is a behaviour-preserving refactor — telling a hardware
   reviewer "we cannot decide" on a 1056-cell register file is a
   credibility cost. Closing this case is a Phase 1 / B7 problem
   (memory abstraction) rather than a depth-tuning problem.
4. **The 4-module picorv32 audit is a *regression* matrix, not a
   *coverage* claim.** No conclusion in this sweep can be presented as
   "the engine is sound on real RTL" without an explicit reminder that
   "real RTL" means "the 4 picorv32 sub-modules in this audit". The
   wider OSS readiness claim depends on the eval harness (Phase 5),
   not on this sweep.

## Product-readiness verdict

The sweep itself: **product-ready as a B9 contract regression check.**
It is now a single-command repeatable measurement that fails loudly
(`unsafe_configs` non-empty or `halted_on_false_equivalent == True`)
if any later engine change introduces a false-EQUIVALENT.

The recommended engine change (default `bmc_depth=50 → 75`):
**ready to land in the engine, but not yet ready to ship as the OSS
Action default.** Soundness is preserved, the headline B9-trigger case
is unblocked, the false-NOT_EQUIVALENT (Case A) rate stays 0. The
remaining gaps — timeout enforcement, one drift case, and `regs__B`
non-closure — should be closed in dedicated follow-ups before the
public release. None of them are soundness defects.
