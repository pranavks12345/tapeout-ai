---
description: Review a finished run for claim-boundary discipline + reproducibility + evidence completeness.
---

# /run-review <runs/task-path>

## What this does
Reads a `runs/<task>/` bundle and asks: would I trust this enough to ship?

## Read first
- `.claude/skills/pipeline-testing/SKILL.md`
- `.claude/skills/dashboard-output/SKILL.md`
- `docs/CLAIM_BOUNDARY_STANDARD.md`
- `docs/TESTING_RULES.md`

## Method
1. Structural: `make validate-task TASK=<task>`. PASS or list missing items.
2. Claim boundary: does `claim_boundaries.md` honestly list what does NOT work?
3. Evidence: are the 8 metrics populated (or explicitly `null` with reason)?
4. Reproducibility: does `reproducer.sh` regenerate `results.json` byte-identically?
5. Verdict: is the "product-readiness" line consistent with the evidence?
6. Forbidden files: `make forbidden-file-check TASK=<task>` → PASS.

## Output required
- `runs/<review-task>/artifacts/review_<reviewed-task>.md`:
  - Per-check verdict.
  - Specific lines / files where claim boundaries diverge from evidence.
  - Recommendation: ship / ship-with-amendments / do-not-ship.
- `runs/<review-task>/RESULTS.md`.

## Forbidden
- Modifying the reviewed bundle.
- Recommending "ship" without all 6 checks passing.
