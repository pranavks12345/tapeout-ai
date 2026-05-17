---
description: Run scripts/validate_test_realism.py on a runs/<task>/ folder and report PASS/WARN/FAIL.
---

# /validate-realism

Runs the realism validator against a `runs/<task>/` directory.

Wraps [scripts/validate_test_realism.py](../../scripts/validate_test_realism.py).

Anchored in [docs/TEST_REALISM_STANDARD.md](../../docs/TEST_REALISM_STANDARD.md).

**Inputs you need from the user:**

- the run directory (e.g. `runs/<task_name>`)

---

## Steps

1. Confirm the run dir exists.
2. Run:

   ```bash
   python scripts/validate_test_realism.py runs/<task_name>
   ```

3. Report verdict:

   - `PASS` → no further action.
   - `WARN` → list each WARN line; recommend acknowledging in
     `artifacts/test_realism_summary.json` under `notes`.
   - `FAIL` → list each FAIL line; for each, propose the smallest
     concrete action:
     - `F1` → add a `real` or `real_subset` test, or set
       `real_fixtures_impossible = true` with a reason and downgrade the
       readiness verdict.
     - `F2` → add a negative case appropriate to the surface.
     - `F3` → add a behavior-changing mutation that the engine must
       NOT call EQUIVALENT.
     - `F4` → create `artifacts/claim_boundaries.md`.
     - `F5` → either populate `artifacts/test_realism_summary.json` or
       remove product-ready language from `RESULTS.md`.

4. Re-run the validator after fixes until it returns `PASS` (or `WARN`
   with all WARNs acknowledged in `notes`).

5. Then run the structural validator (which also incorporates the
   realism check):

   ```bash
   python scripts/validate_task_artifacts.py runs/<task_name>
   ```

   Both must return PASS before the task is "done."

---

## What this command does NOT do

- It does not change the test classification on the session's behalf.
  If a test is mis-labeled, the session must fix the label.
- It does not weaken the rules to make a task pass. If a `mutation` case
  is impractical, the readiness claim must be downgraded.

---

## Hard constraints

- Treat a FAIL from this validator as a real failure, not a warning.
- Do not delete sections from `test_realism_summary.json` to make the
  validator pass. The fix is to add evidence or downgrade the claim.
- Do not flip `product_ready_claimed` to `false` purely to dodge the
  gate while keeping product-ready language in `RESULTS.md` — the
  validator cross-checks the two and surfaces the inconsistency (W6).
