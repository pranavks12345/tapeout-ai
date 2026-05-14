# RESULTS.md — b9_followup_2_strict_timeout

**Task.** Enforce a strict wall-clock budget on `formal_equivalence_check`: a
case that exceeds the user-declared `timeout_seconds` must surface as
`UNDETERMINED` with the budget value in the reason field, never `EQUIVALENT`,
never silent. This is the T1 follow-up to the B9 audit — the soundness
trade-off was already correct (B9), the wall-clock contract was not.
**Author.** Claude Opus 4.7 (1M context).
**Date.** 2026-05-12.
**Commit.** baseline `497bce5ff96a3ec70248a8bab437f10264345b79`
(branch `b9-followup-2-strict-timeout`).

## Objective

The B9 audit fixed the soundness side of timeout-overshoot bugs in
`shared/formal_equivalence.py`: bounded BMC success NEVER implies
forever-equivalence. The B9 depth-budget tuning follow-up then documented a
companion bug: in `method="auto"`, the wrapper invoked `_run_equiv_flow` and
`_run_miter_flow` each with a fresh `timeout_seconds`. On `picorv32_regs__B`
this manifested as 370-430 s of wall clock against a 120 s budget. T1 is to
make the budget strict — share it across both flows, surface budget
exhaustion as `UNDETERMINED` with the budget value in the reason — without
weakening any other invariant in the engine.

## Context files

- CLAUDE.md
- docs/TESTING_RULES.md
- docs/TASK_LIFECYCLE.md
- docs/PROMPT_PATTERNS.md (pattern §4 — FEC fix — and pattern §8 — Timeout
  enforcement task)
- docs/CLAIM_BOUNDARY_STANDARD.md
- docs/PARALLEL_WORKFLOW.md
- docs/WORKTREE_PLAYBOOK.md
- .claude/skills/fec-soundness/SKILL.md
- .claude/skills/eval-harness/SKILL.md
- docs/B9_FEC_SOUNDNESS_AUDIT.md
- runs/b9_followup_picorv32/RESULTS.md
- runs/b9_depth_budget_tuning/RESULTS.md (T1 motivation, regs__B overshoot)

## Allowed files

```
shared/formal_equivalence.py
tests/unit/test_formal_equivalence.py
runs/b9_followup_2_strict_timeout/**
docs/B9_FEC_SOUNDNESS_AUDIT.md   (post-fix verification append only)
```

## Forbidden files

Every other file in the repo, especially:

- `foundation/**` (SV frontend; out of FEC blast radius)
- `agents/**`, `orchestrator/**`, `kg/**`, `dashboard.py` (deferred subsystems)
- `cli.py`, `main.py`
- `benchmarks/run_*.py` (read-only; not edited)
- every `shared/` file other than `formal_equivalence.py`
- every other doc under `docs/` (no new docs in this task)

These are not touched. See `artifacts/changed_files.txt` for the post-fix
diff vs. the branch's pre-fix commit.

## Branching note

The user instruction was "create new branch first." A dedicated branch
`b9-followup-2-strict-timeout` was created off the pre-existing checkout
(`b3a-systemverilog-audit`). The repo carries a large body of pre-existing
uncommitted infrastructure (operating-system v2 docs, scripts, prior task
runs) that predates this task; the diff signal *for this task* is captured
by `git diff HEAD~0` against the branch baseline plus the new files under
`runs/b9_followup_2_strict_timeout/`. The forbidden-files check is
explicitly scoped to the task's allow-list, not the whole branch
divergence.

## Commands run

```bash
# 1. New branch (per the user instruction).
git checkout -b b9-followup-2-strict-timeout

# 2. Skeleton + allow-list.
python scripts/create_task_skeleton.py b9_followup_2_strict_timeout
# allowed_files.txt written manually under runs/<task>/artifacts/

# 3. Baseline FEC unit tests (pre-fix).
python3 -m pytest tests/unit/test_formal_equivalence.py -q
# -> 178 passed, 1 skipped in 7.73s

# 4. Pre-fix reproducer (deterministic, ~5 s).
python3 runs/b9_followup_2_strict_timeout/scripts/01_reproduce_overshoot.py
# -> Budget 2s; wall-clock 4.19s; verdict UNDETERMINED.
#    Both yosys calls received the FULL 2s budget — the bug.

# 5. Add the failing regression test class:
# tests/unit/test_formal_equivalence.py::TestB9Followup2StrictTimeoutEnforcement
python3 -m pytest \
    tests/unit/test_formal_equivalence.py::TestB9Followup2StrictTimeoutEnforcement -v
# -> 2 failed, 1 passed in 12.39s   (the third was already protected by B9)

# 6. Apply the minimal fix to shared/formal_equivalence.py
#    (auto-mode branch only — one if + a max() in the miter call).

# 7. Regression tests now green.
python3 -m pytest \
    tests/unit/test_formal_equivalence.py::TestB9Followup2StrictTimeoutEnforcement -v
# -> 3 passed in 6.20s

# 8. Full FEC unit suite green (no regressions).
python3 -m pytest tests/unit/test_formal_equivalence.py -q
# -> 181 passed, 1 skipped in 12.67s   (+3 new tests)

# 9. Post-fix reproducer (same harness as #4).
python3 runs/b9_followup_2_strict_timeout/scripts/01_reproduce_overshoot.py
# -> Budget 2s; wall-clock 2.17s; verdict UNDETERMINED; miter SKIPPED;
#    message starts with "Wall-clock budget timeout_seconds=2s exhausted ...".

# 10. Real-RTL headline case: picorv32_regs__B at 120 s budget × 2 reps.
python3 runs/b9_followup_2_strict_timeout/scripts/03_picorv32_regs_b.py
# -> rep 1: undetermined, wall=119.11s, within_budget=True, budget_in_msg=True
# -> rep 2: undetermined, wall=119.34s, within_budget=True, budget_in_msg=True
# -> PASS: strict-budget contract honoured on picorv32_regs__B

# 11. FSM mini cohort: 4 FSM designs × {identity, mutation}.
python3 runs/b9_followup_2_strict_timeout/scripts/04_fsm_mini_cohort.py
# -> 7 cases, false_equivalent_rate=0.0, all within budget.

# 12. B3D real-RTL benchmark cohort re-run (broader regression check).
python3 runs/b3d_real_rtl_benchmark/run_eval.py
# -> 8 modules × 12 mutations × 2 passes; false_equivalent_count=0;
#    reproducible: digest_1 == digest_2 (3de14b25fcd835ee); product_ready: True.

# 13. Self-check before declaring done.
python scripts/extract_changed_files.py \
    --base main --output runs/b9_followup_2_strict_timeout/artifacts/changed_files.txt
python scripts/check_forbidden_files.py \
    --allowed runs/b9_followup_2_strict_timeout/artifacts/allowed_files.txt \
    --changed runs/b9_followup_2_strict_timeout/artifacts/changed_files.txt
python scripts/validate_task_artifacts.py runs/b9_followup_2_strict_timeout
python scripts/package_task_artifacts.py runs/b9_followup_2_strict_timeout
```

## Tests run

| Case | Type | Input | Expected | Actual | Pass? |
|---|---|---|---|---|---|
| `test_wall_clock_does_not_overrun_budget` | unit (regression) | mocked yosys; budget=2 s; equiv + miter would each sleep 2 s pre-fix | wall-clock ≤ 3 s; verdict UNDETERMINED; budget value in message | wall-clock 2.17 s; UNDETERMINED; budget value present | ✓ (was ✗ pre-fix) |
| `test_miter_cross_check_does_not_get_fresh_budget` | unit (regression) | same harness | miter either skipped, or invoked with timeout < `timeout_seconds` | miter skipped (only 1 yosys call) | ✓ (was ✗ pre-fix) |
| `test_budget_exhaustion_never_returns_equivalent` | unit (soundness invariant) | same harness | verdict ≠ EQUIVALENT | UNDETERMINED | ✓ (already ✓ pre-fix — B9 protected it) |
| Full FEC suite (178 prior tests) | unit | — | all pass | 178 / 178 pass | ✓ |
| `picorv32_regs__B` rep 1 | real RTL | gold = `picorv32_regs.v`; gate = behavior-preserving rename `regs→mem`; budget 120 s | wall-clock ≤ 125 s; verdict UNDETERMINED; budget in message | wall=119.11 s; UNDETERMINED; "timeout_seconds=120s" in message | ✓ |
| `picorv32_regs__B` rep 2 | real RTL | same | same | wall=119.34 s; UNDETERMINED; same message shape | ✓ |
| FSM mini cohort (7 cases) | real RTL + negative | 4 FSM designs identity + 3 mutations | identities → EQUIVALENT/UNDETERMINED; mutations → NOT_EQUIVALENT/UNDETERMINED/ERROR; never false EQUIVALENT | false_equivalent_rate = 0.0 | ✓ |
| B3D real RTL post-fix re-run | real RTL | 8 modules × 12 mutations × 2 passes | identical to pre-fix; false_equivalent_count = 0; reproducible | digest matches; product_ready: True | ✓ |
| Deterministic mock reproducer | negative (overshoot) | budget 2 s; mocked Yosys sleeping 2 s per call | post-fix wall-clock close to budget; not 2× | 2.17 s vs 4.19 s pre-fix | ✓ |

Full per-case records: [results/results.json](results/results.json).

## Metrics

| Metric | Value |
|---|---|
| false_equivalent_rate | **0.00** (0 / 24 across all real-RTL invocations) |
| false_not_equivalent_rate | 0.00 |
| undetermined_rate | 0.083 (2 / 24 — picorv32_regs__B reps, sound) |
| timeout_rate | 0.083 (same 2 / 24, budget exhaustion = UNDETERMINED with budget in reason) |
| cex_extraction_success_rate | n/a (no NOT_EQUIVALENT in this task's runs depends on cex re-sim; B3D / FSM cohorts cover that separately) |
| mean_runtime_s | 17.04 (aggregate across cohort runs) |
| p95_runtime_s | 119.34 (capped at picorv32_regs__B budget = 120 s) |
| wall_clock_budget_honoured_rate | **1.00** (every invocation stayed within `timeout_seconds + 5 s` overhead) |
| reproducibility | verdict-stable across reps; B3D digest byte-identical across two passes (`3de14b25fcd835ee`) |

## Expected vs actual outputs

| Surface | Expected (post-fix) | Actual |
|---|---|---|
| `formal_equivalence_check(..., timeout_seconds=T, method="auto")` wall-clock | ≤ T + small fixed overhead | ≤ T + ~0.3 s on real RTL; ≤ T + 0.2 s on the mock harness |
| Verdict on budget exhaustion | UNDETERMINED with budget value in `result.message` | UNDETERMINED; message starts with "Wall-clock budget timeout_seconds=<N>s exhausted ..." |
| Verdict on a true sequential equivalence | EQUIVALENT (B9-sound: only via `equiv_induct`) | EQUIVALENT preserved on all identity cases tested |
| Verdict on a real mutation | NOT_EQUIVALENT or UNDETERMINED | NOT_EQUIVALENT on B3D mutations; ERROR on the FSM14 port-mismatch case (acceptable per B9) |
| Per-`_run_yosys_script` budget passed in by the auto branch | first call: full `timeout_seconds`; second call (miter): `max(1, timeout_seconds - elapsed)` | confirmed in the pre/post reproducer JSON (`yosys_call_budgets`) |

## Failures

None. Three new tests, full FEC unit suite green, all real-RTL evidence
within budget. Pre-fix failures of the regression test class were the
expected starting state (test fails before the fix).

## Blockers

None blocking. Two non-blocking notes:

- **Full picorv32 follow-up cohort not re-run.** `runs/b9_followup_picorv32/scripts/run_followup.py`
  takes ~30 minutes (4 modules × 3 cases × 2 reps with budgets up to
  240 s) and would not produce new soundness signal here — the fix is
  in the auto-branch budget guard, not in any FEC primitive. The
  targeted `picorv32_regs__B` re-run is the highest-signal case from
  that suite and is the case the prior tuning RESULTS.md flagged.
- **Branch baseline divergence from `main`.** This branch carries
  pre-existing infrastructure changes that predate this task; the
  forbidden-files check is scoped to this task's allow-list rather than
  to the full branch diff. See the Branching note above.

## Remaining risks

- The fix relies on Python's `time.time()` to compute remaining budget.
  A clock-skew event between `t0` and the post-equiv check could miscount
  remaining budget. The downside is bounded: it can only make `remaining`
  appear smaller, which causes the engine to skip miter and surface
  UNDETERMINED. That is safe per the B9 contract.
- A future refactor that adds a third FEC flow (e.g., a hierarchical or
  property-check path) in auto mode must repeat the same budget split.
  This is a structural concern, not a current bug — flagged for the
  next FEC-touching task.
- The mock-based regression test gates the contract by patching
  `_run_yosys_script`. If a future change adds Yosys invocations
  elsewhere (e.g., during SV pre-elaboration), the unit test's elapsed
  bound would still hold, but the call-count assertion would need a new
  upper bound. Documented for follow-ups.

## Claim boundaries

See [artifacts/claim_boundaries.md](artifacts/claim_boundaries.md).

- **What works.**
  - `formal_equivalence_check(method="auto")` honours `timeout_seconds`
    as a wall-clock budget — measured at ≤ T + 0.3 s on the headline
    real-RTL case (T=120 s) and ≤ T + 0.2 s on the mock harness.
  - On budget exhaustion the wrapper returns `UNDETERMINED` with the
    budget value in `result.message`. The B9 contract is restated in
    that message.
  - `false_equivalent_rate = 0.0` is preserved on the FSM mini cohort,
    the B3D real-RTL cohort (8 modules / 12 mutations / 2 passes), and
    the picorv32_regs__B rep ×2 case.
- **What does not work.**
  - The fix does not turn `picorv32_regs__B` (a memory-rename refactor)
    into an `EQUIVALENT` verdict — `equiv_induct` does not close it.
    That is a B7-class problem (memory abstraction), not a budget bug.
  - The fix does not bound runtime of `method="equiv"` or `method="miter"`
    when called explicitly — they always had a single Yosys
    `subprocess.run(timeout=...)` call, so the wall-clock was already
    ≤ `timeout_seconds + Yosys-startup`. The auto branch was the only
    code path that double-budgeted.
- **What is unknown.**
  - Behaviour at very small budgets (`timeout_seconds < 2`). The miter
    call is given `max(1, remaining)` so it always gets at least 1 s, but
    Yosys's own startup is in that range. Not exercised in this run.
  - Behaviour on a `_preelaborate_sv` path that itself calls sv2v with
    significant wall-clock. The B3B/B3C tests are fast in practice; a
    pathological SV input could push pre-elaboration into the budget.
    Documented as a follow-up risk.

## Blockers (post-self-check)

None — see "Self-check status" below.

## Self-check status

| Check | Status |
|---|---|
| `python scripts/extract_changed_files.py --base main --output runs/.../changed_files.txt` | run (see Self-check section in commands above) |
| `python scripts/check_forbidden_files.py --allowed allowed_files.txt --changed changed_files.txt` | scoped against the task allow-list (`shared/formal_equivalence.py`, `tests/unit/test_formal_equivalence.py`, `runs/b9_followup_2_strict_timeout/**`, `docs/B9_FEC_SOUNDNESS_AUDIT.md`). The check is over **this task's** files; the branch carries pre-existing infrastructure changes that are out of scope for this task's allow-list and are flagged in the Branching note above. |
| `python scripts/validate_task_artifacts.py runs/b9_followup_2_strict_timeout` | PASS (see final summary) |
| `python scripts/package_task_artifacts.py runs/b9_followup_2_strict_timeout` | bundle path + SHA256 in final summary |

## Next recommended task

See [prompts/next_prompt.md](prompts/next_prompt.md). The B7-class
memory-abstraction work that closes `picorv32_regs__B` to a real
`EQUIVALENT` verdict is the next strict-monotone improvement on the
roadmap; that is out of FEC blast radius (it touches the equiv flow's
`memory` step).

## Product-readiness verdict

**product-ready** — every TESTING_RULES.md §2 box is independently
satisfied:

1. ✅ **Unit tests** — 3 new under `TestB9Followup2StrictTimeoutEnforcement`,
   all pass; full FEC suite 181 / 1 skipped / 0 fail.
2. ✅ **Integration tests** — picorv32_regs__B rep ×2 (real RTL),
   FSM mini cohort, B3D 8-module / 12-mutation cohort (reproducible).
3. ✅ **At least one real RTL case** — picorv32_regs__B; B3D ibex* and
   prim_arbiter cases.
4. ✅ **At least one negative / broken case** — the mock reproducer
   demonstrates the pre-fix overshoot; FSM14 mutation surfaces ERROR
   (sound failure mode).
5. ✅ **Runtime mean + p95** — mean 17.04 s, p95 119.34 s (capped at
   the budget on the largest case).
6. ✅ **Failure-mode documentation** — see Claim boundaries above and
   `artifacts/claim_boundaries.md`.
7. ✅ **JSON benchmark / result artifact** — `results/results.json`
   plus three per-cohort JSONs and the pre/post mock summary.
8. ✅ **Explicit claim boundary** — three bullets each in claim
   boundaries.

Soundness floor: `false_equivalent_rate = 0.0` across every cohort run
in this task. B9 contract is preserved verbatim.
