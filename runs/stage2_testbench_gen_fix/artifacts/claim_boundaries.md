# Claim boundaries — stage2_testbench_gen_fix

Anchored in docs/CLAIM_BOUNDARY_STANDARD.md and docs/TESTING_RULES.md.

## What this task *claims*

- **The kwarg-collision bug is fixed.** Three call sites in
  `agents/stage2_verification/*` no longer raise
  `TypeError: TempFileManager.create_file() got multiple values
  for argument 'suffix'`. Evidence: `tests/unit/test_stage2_testbench_gen_fix.py`
  (7 tests passing post-fix; 4 of those FAIL on the pre-fix code).
- **Pipeline advances past Stage 2 on real FSM RTL.** Post-fix
  end-to-end run on FSM1/2012_q2b.v progressed through Stage 1
  (PASS / EQUIVALENT), Stage 2, Stage 3, and Timing — Stage 4
  OpenROAD synth was reached and started before the 540s
  wall-clock budget expired. Evidence:
  `logs/postfix_stage4_init_reached.log` (`Starting synthesis`
  log line emitted from inside Stage 4).
- **The fix is the smallest possible.** Each call site swaps
  `code` from positional to `content=` kwarg and drops the
  unsupported `prefix=` kwarg. The constructor-time
  `TempFileManager(prefix=...)` already differentiates tempfile
  names. No changes to TempFileManager's signature, no other
  agent code, no orchestrator changes.
- **The fix does NOT silently swallow errors.** Negative test
  `test_negative_genuinely_broken_testbench_gen_still_surfaces_error`
  asserts the Stage 2 typed publisher still surfaces ERROR when
  an inner agent legitimately fails. Negative test
  `test_negative_post_fix_typeerror_should_NOT_resurface`
  enforces the specific kwarg-collision string never returns.
- **Stage 2 typed contract is unchanged.** The publisher's
  PASS/FAIL/UNDETERMINED/ERROR mapping rules from
  `stage2_typed_contract_migration` are untouched — the fix is
  at the call sites, not at the contract layer.
- **Unit + integration suites remain green** (327 unit / 1
  skipped, integration suite re-run captured in
  `logs/pytest_integration.log`).

## What this task does **not** claim

- **TapeOut AI ships product-ready GDSII end-to-end on real
  RTL.** It does NOT — Stage 4's OpenROAD synth-on-macOS is
  slow, AND Magic + netgen are absent (the macOS-shortcut
  regression from `stage4_typed_contract_migration` still
  forces broad_product_ready=False). The follow-up
  `linux_sign_off_validation` task is the explicit scope for
  that broader claim.
- **A full pipeline PASS-to-GDS was achieved on the FSM corpus.**
  Stage 4 reached but did not complete within the test budget.
  This is a Stage 4 / OpenROAD-Docker-on-macOS latency issue,
  separate from the bug fixed here.
- **All Stage 2 issues are fixed.** Only the kwarg-collision is
  fixed. Other Stage 2 behaviours (coverage gap closure quality,
  AI-testbench-gen latency, etc.) are unchanged.
- **The fix improves Stage 2's coverage / accuracy on real RTL.**
  It does not — it merely unblocks the call sites so the rest of
  Stage 2 (which was previously unreachable on real RTL) can
  execute. Whether that execution produces high-quality
  testbenches is a separate question.

## What is unknown

- How Stage 2's typed verdict behaves on the full FSM cohort
  post-fix. Two anchor modules drove the pipeline far enough
  that Stage 4 was reached on at least one; a broader sweep
  would tell us whether Stage 2 typically surfaces PASS,
  UNDETERMINED, or ERROR on real RTL.
- Whether downstream stages (Stage 3, Timing) surface their own
  honest UNDETERMINED / ERROR on real RTL given Stage 2 now
  advances. The log evidence shows they ran; their typed
  verdicts on each module are a separate measurement.
- Whether picorv32 / ibex full files also exercise this bug
  (they likely did pre-fix; they should now advance).

## Evidence trail

| Claim | Evidence path |
|---|---|
| Bug located + minimal fix applied | `agents/stage2_verification/{testbench_agent.py, stage2_orchestrator.py}` diffs |
| Pre-fix tests fail | `tests/unit/test_stage2_testbench_gen_fix.py` (4 fail without the fix) |
| Post-fix tests pass | `logs/pytest_unit.log` (327/1/0) |
| Pipeline advances past Stage 2 on real RTL | `logs/postfix_stage4_init_reached.log` (Stage 4 init + "Starting synthesis") |
| Negative invariant holds (no silent swallow) | `tests/unit/test_stage2_testbench_gen_fix.py::test_negative_genuinely_broken_testbench_gen_still_surfaces_error` |
| Full unit + integration suites green | `logs/pytest_unit.log`, `logs/pytest_integration.log` |
| Realism gate PASS | `logs/validation.log` |

## Allowed external claims after this task

- "The Stage 2 testbench-gen kwarg-collision bug is fixed at
  three call sites; the pipeline now advances past Stage 2 on
  real FSM RTL."
- "Stage 2's typed contract (from
  `stage2_typed_contract_migration`) is unchanged — only the
  call-site invocations of TempFileManager were updated."
- "The fix does not silently swallow errors: genuinely-broken
  testbench-gen paths still surface typed ERROR."
- "On real FSM RTL (FSM1/2012_q2b.v), post-fix the pipeline
  reaches Stage 4 OpenROAD synthesis. Pre-fix, the pipeline
  halted at Stage 2 ERROR."

## Forbidden external claims after this task

- "TapeOut AI ships product-ready GDSII end-to-end on real RTL."
  (Stage 4 OpenROAD did not complete; Magic + netgen still
  absent on macOS.)
- "Stage 2 produces high-quality testbenches on real RTL."
  (Out of scope — only the kwarg collision is fixed.)
- "The fix changes the Stage 2 typed-contract semantics."
  (It does not.)
- "All Stage 2 issues are resolved." (Only the kwarg collision
  is. Other Stage 2 quality issues remain.)
