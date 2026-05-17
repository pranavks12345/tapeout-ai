---
description: Review a packaged bundle (.zip) as if you'd received it from a stranger. Standalone validation.
---

# /artifact-review <bundle.zip>

## What this does
Unzips the bundle into a temp dir and validates it as if you have no other context.

## Read first
- `.claude/commands/bundle-review.md` (legacy, still valid).
- `.claude/skills/dashboard-output/SKILL.md`.

## Method
1. Unzip into temp dir.
2. Does `RESULTS.md` open standalone?
3. Does `results/results.json` parse + match the schema?
4. Does every `artifacts/<stage>/manifest.json` exist + SHA256-check?
5. Does `claim_boundaries.md` exist + read as honest?
6. Does `reproducer.sh` exist + parse?
7. Are there leak files (`__pycache__`, `.DS_Store`, `*.tmp`)?

## Output required
- `runs/<review-task>/artifacts/artifact_review_<bundle-stem>.md` with per-check verdict.
- Recommendation: accept / reject.

## Forbidden
- Editing the unzipped contents.
- Accepting if `reproducer.sh` is missing.
