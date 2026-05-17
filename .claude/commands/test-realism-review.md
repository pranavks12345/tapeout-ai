---
description: Review a completed task for toy-test risk and realism gaps. Reads runs/<task>/ and reports PASS/WARN/FAIL against docs/TEST_REALISM_STANDARD.md.
---

# /test-realism-review

Reviews a finished `runs/<task>/` bundle for **realism gaps** — places
where the task's evidence might be too toy / synthetic / happy-path to
support its readiness claim.

Anchored in [docs/TEST_REALISM_STANDARD.md](../../docs/TEST_REALISM_STANDARD.md)
and [docs/TESTING_RULES.md](../../docs/TESTING_RULES.md).

**Inputs you need from the user:**

- the run directory (e.g. `runs/<task_name>`)

---

## Steps

1. Confirm the run dir exists.
2. Open `runs/<task_name>/RESULTS.md` and identify:
   - the readiness verdict
   - the listed test cases (table or bullets)
   - the cited evidence paths
3. Open `runs/<task_name>/artifacts/test_realism_summary.json` and
   `test_realism_summary.md` (if present). Compare claims to evidence.
4. Run:

   ```bash
   python scripts/validate_test_realism.py runs/<task_name>
   ```

5. For each PASS / WARN / FAIL row, restate it in plain English and
   propose a concrete action:

   - **F1** (no real / real_subset on a product-ready claim) → list the
     real fixtures available in `benchmarks/designs/` or
     `tests/fixtures/` that the task could have used.
   - **F2** (no negative on a behavior-changing surface) → propose one
     negative case (malformed input, unsupported construct, intentionally
     broken module). Cite where in the codebase this would live.
   - **F3** (no mutation on a proof/FEC/FV/repair surface) → propose one
     behavior-changing mutation. The mutation must change the observable
     output on at least one input.
   - **F4** (no claim_boundaries.md) → point at the template
     `runs/<task>/artifacts/claim_boundaries.md`.
   - **F5** (RESULTS.md says product-ready but summary missing) → either
     produce the summary or downgrade the verdict to "not product-ready".
   - **W1** (synthetic dominance) → propose at least one real fixture.
   - **W3** (no reproducibility runs) → propose `make eval` rerun pattern.
   - **W4** (no artifact_inspection) → name one artifact to open and
     what to assert.

6. Cross-reference the test cases listed in `RESULTS.md` with the
   realism summary's category counts. If the table claims a "real RTL"
   row but the realism summary has `real_count = 0`, surface the
   inconsistency.
7. Produce a final verdict line:

   - `realism-review: PASS` — no FAIL items, WARNs (if any) are
     acknowledged in summary `notes`.
   - `realism-review: WARN` — no FAILs, but WARNs unacknowledged.
   - `realism-review: FAIL` — at least one FAIL.

---

## What this command does NOT do

- It does not run the actual tests. It reads what was claimed and what
  was recorded.
- It does not write to the task folder. It is read-only.
- It does not override the task author's classification — if a test is
  miscategorized, surface the discrepancy; do not silently relabel.

---

## Hard constraints

- A product-ready claim with `realism-review: FAIL` must be downgraded.
  Do not propose "ignore the FAIL"; the right action is "fix the
  evidence or change the claim."
- Do not bias the review toward PASS to keep the report tidy. A failed
  realism check is exactly the moment when honest review is most
  valuable.
