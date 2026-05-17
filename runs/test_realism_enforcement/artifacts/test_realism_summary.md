# Test realism summary — test_realism_enforcement

Anchored in [docs/TEST_REALISM_STANDARD.md](../../../docs/TEST_REALISM_STANDARD.md)
and [docs/TEST_REALISM_SUMMARY_TEMPLATE.md](../../../docs/TEST_REALISM_SUMMARY_TEMPLATE.md).

## What this task tested

The realism validator itself. The "tests" are three smoke fixtures
(case_a / case_b / case_c) that exercise the FAIL, honest-WARN, and
strong-PASS paths of `scripts/validate_test_realism.py`. There is no
RTL / FEC / pipeline behavior to test because the task is workflow
infrastructure.

## Surface and gate

- **Surface.** docs (workflow / scripts / commands).
- **Task kind.** audit (exempt from F-class checks per
  docs/TEST_REALISM_STANDARD.md §6 worked example D).
- **Behavior-changing.** No (production code untouched).
- **Proof / FEC surface.** No.

## Toy unit tests

- (none — no isolated logic to unit-test in this task)

## Synthetic tests

- (none — the three smoke fixtures are real-inspired skeletons, not
  generated)

## Real-inspired tests

- (none — the smoke fixtures mirror the RESULTS.md / summary shape but
  are not real run bundles)

## Real / real-subset tests

- (none possible — there is no real-RTL surface here; flag
  `real_fixtures_impossible = true` with reason)

## Negative tests

- **smoke A** — `/tmp/realism_smoke/case_a/` declares
  `product_ready_claimed = true` while having zero real / mutation /
  negative tests. The validator must FAIL with codes F1, F2, F3, F4
  (and surface W1, W3, W4 as advisories). This is the failure mode the
  whole system exists to prevent.

## Mutation tests

- (none — no proof / FEC engine in this task; the validator does not
  prove equivalence of anything)

## Regression tests

- (none — first build of the system)

## Artifact inspection

- **smoke A** — open the FAIL output and verify F1 / F2 / F3 / F4 are
  named exactly. Verify exit code 1.
- **smoke B** — open the PASS output and verify no FAIL lines. Verify
  exit code 0.
- **smoke C** — open the PASS output and verify no FAIL lines, real /
  mutation / negative counts ≥ 1 each. Verify exit code 0.

## Reproducibility runs

- 1 — the validator's output is deterministic over fixed JSON input.
  Two back-to-back invocations of
  `scripts/validate_test_realism.py /tmp/realism_smoke/case_c` produced
  byte-identical stdout. Logged in
  [logs/validation.log](../logs/validation.log).

## What was NOT tested

- The validator was not run against the corpus of existing
  `runs/*/` folders. It will emit W2 (missing summary) on each — that
  is the next-task surface.
- Behavior under truly adversarial input (e.g. a `test_realism_summary.json`
  with `mutation_count = 1` but no actual mutation test in
  `tests/`) was not tested. That is the cross-checking job of
  `/test-realism-review`, not the validator.
- The Stop-hook (H7) was not enabled. The plan exists; the wiring does
  not.

## Allowed claims after this task

- "The realism validator correctly classified all three smoke cases."
- "The structural validator now propagates realism FAILs."
- "Every new task scaffolded by `create_task_skeleton.py` is pre-loaded
  with a realism summary."

## Forbidden claims after this task

- "The realism gate prevents toy tests." (It prevents *claiming
  product-readiness* on toy tests.)
- "All existing runs are realism-validated." (They are not.)
- "Stop-hook enforcement is active." (It is not — H7 is planned only.)

## Realism gate verdict

- **Self-assessed.** PASS (by audit-task exemption).
- **Validator output.** See [logs/validation.log](../logs/validation.log):
  `STATUS: PASS` from `python3 scripts/validate_test_realism.py
  runs/test_realism_enforcement`.
