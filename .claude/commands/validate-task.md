---
description: Structural-validate a runs/<task>/ bundle: required files, JSON parses, RESULTS.md has required sections. Exits non-zero on failure.
---

# /validate-task

Run the artifact validator against a `runs/<task>/` directory.

Wraps [scripts/validate_task_artifacts.py](../../scripts/validate_task_artifacts.py).

**Inputs you need from the user:**

- the run directory (e.g. `runs/<task_name>`)

---

## Steps

1. Confirm the run dir exists.
2. Run:

   ```bash
   python scripts/validate_task_artifacts.py runs/<task_name>
   ```

3. If PASS: report `validation: PASS` in the final summary.
4. If FAIL: report each failed check verbatim and propose the smallest
   fix per check:
   - missing file → create / restore (see
     [docs/TASK_LIFECYCLE.md](../../docs/TASK_LIFECYCLE.md))
   - results.json not parseable → repair JSON, do not invent fields
   - RESULTS.md missing a section → edit the section, do not delete
     the requirement
5. Re-run until PASS, then proceed.

---

## What this command does NOT do

- It does not judge content quality.
- It does not check that all eight required metrics are populated in
  `results.json` — only that the JSON parses.
- It does not check that the claim boundaries are *correct* — only
  that the file exists.

Those checks remain on the session and on PR review.

---

## Hard constraints

- The validator exits non-zero on failure. Treat that as a real
  failure, not a warning.
- Do not patch RESULTS.md by removing required sections to make the
  validator pass. The fix is to write the section, not delete the rule.
