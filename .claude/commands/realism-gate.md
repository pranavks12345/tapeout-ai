---
description: Inject the standard REALISM GATE block into any implementation / eval / benchmark prompt before starting a task.
---

# /realism-gate

Injects the standard **REALISM GATE** block into the current session's
working prompt for an implementation, eval, or benchmark task.

Anchored in [docs/TEST_REALISM_STANDARD.md](../../docs/TEST_REALISM_STANDARD.md)
and [docs/PROMPT_PATTERNS.md](../../docs/PROMPT_PATTERNS.md). This is a
no-op for `audit`, `docs`, and `planning` tasks — those are exempt from
the F-class checks.

**Inputs you need from the user:**

- the task name (e.g. `<task_name>`)
- the task surface (`fec | fv | sim | repair | optimization |
  synthesis | verification | physical | cli | gha | docs | dashboard |
  other`)
- whether the surface is behavior-changing (yes / no — defaults to
  inferred from surface)
- whether the surface is a proof / FEC / FV / repair surface (yes / no
  — defaults to inferred)

---

## Steps

1. Confirm the task name and surface.
2. Output the REALISM GATE block (verbatim) into the prompt context:

   ```
   REALISM GATE — REQUIRED:

   - Classify every test as exactly one of:
     toy_unit, synthetic, real_inspired, real_subset, real, negative,
     mutation, regression, artifact_inspection, reproducibility.
   - Include at least one `real` or `real_subset` case unless real
     fixtures are genuinely impossible for this surface.
   - Include at least one `negative` case for behavior-changing
     systems.
   - Include at least one `mutation` case for proof / FEC / FV /
     repair tasks. The mutation MUST change behavior and the engine
     MUST NOT return EQUIVALENT.
   - Inspect artifacts (logs, proofs, counterexamples, netlists, GDS,
     DRC / LVS reports, JSON metrics) — do not rely solely on exit
     codes.
   - Run at least one reproducibility pass.
   - Write artifacts/test_realism_summary.json and .md per
     docs/TEST_REALISM_SUMMARY_TEMPLATE.md.
   - If evidence is weak, set product_ready_claimed = false AND state
     "not product-ready" in RESULTS.md.
   - Synthetic-only evidence cannot justify readiness.
   - Compile-clean is not "works."

   After the task, run:
   - python scripts/validate_test_realism.py runs/<task_name>
   - python scripts/validate_task_artifacts.py runs/<task_name>  (PASS)
   ```

3. Pre-populate `runs/<task_name>/artifacts/test_realism_summary.json`
   with the user-confirmed surface and `behavior_changing_surface` /
   `proof_or_fec_surface` flags. The session is then responsible for
   filling in the per-category counts as tests are written.

4. Remind the session that the realism gate is enforced at packaging
   time via `validate_task_artifacts.py` (see
   [docs/HOOKS_PLAN.md](../../docs/HOOKS_PLAN.md) H8).

---

## What this command does NOT do

- It does not run tests.
- It does not write to source code.
- It does not override the task author's category choices — it only
  injects the rule and pre-populates the surface metadata.

---

## Hard constraints

- The block above is **verbatim**. Do not paraphrase. Diffing across
  tasks depends on the exact phrasing.
- Do not skip the gate for any task whose surface appears in
  BEHAVIOR_CHANGING_SURFACES or PROOF_LIKE_SURFACES (see
  `scripts/validate_test_realism.py`). Skipping is allowed only for
  `docs` / `audit` / `planning` task kinds.
