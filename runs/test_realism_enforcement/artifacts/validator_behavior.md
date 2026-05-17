# Validator behavior — scripts/validate_test_realism.py

## Inputs

- `runs/<task>/artifacts/test_realism_summary.json` — the
  machine-readable summary (schema in
  [docs/TEST_REALISM_SUMMARY_TEMPLATE.md](../../../docs/TEST_REALISM_SUMMARY_TEMPLATE.md)).
- `runs/<task>/RESULTS.md` — scanned for product-ready language to
  cross-check against `summary.product_ready_claimed`.
- `runs/<task>/artifacts/claim_boundaries.md` (or `*claim_boundar*.md`
  variants) — existence check for F4.

## Exit codes

| Exit | Status | Meaning |
|---|---|---|
| 0 | PASS or WARN | Structurally acceptable. WARN items are advisory. |
| 1 | FAIL | At least one F-class rule violated. |
| 2 | USAGE error | Run dir not found. |

## Surfaces flagged as behavior-changing

`fec`, `fv`, `sim`, `repair`, `optimization`, `synthesis`,
`verification`, `physical`, `cli`, `gha`, `healer`, `agent`.

## Surfaces flagged as proof-like

`fec`, `fv`, `repair`.

## Task kinds exempt from F-class checks

`audit`, `docs`, `planning`.

## Behavior on missing summary

- **Summary missing AND RESULTS.md claims product-ready** → F5 (FAIL).
- **Summary missing AND RESULTS.md does NOT claim product-ready** → W2
  (WARN). Backward compatible with existing pre-realism-gate runs.

## Behavior on RESULTS.md / summary reconciliation

- `summary.product_ready_claimed = true` AND RESULTS.md says
  "not product-ready" → W5 (advisory).
- `summary.product_ready_claimed = false` AND RESULTS.md says
  "product-ready" → W6 (advisory) and the strict gate treats the task
  AS IF product_ready_claimed is true. Conservative bias: when in
  doubt, gate harder.

## Integration with structural validator

`scripts/validate_task_artifacts.py` imports `validate_test_realism`
and calls `validate(run_dir)`. The translation:

- realism `FAIL` ⇒ structural FAIL (each FAIL finding becomes a
  structural check line).
- realism `WARN` ⇒ structural PASS with `(WARN)` detail.
- realism `PASS` ⇒ single structural PASS row.
- realism module unimportable ⇒ single advisory PASS row (we never
  block on a tooling import failure).

## Idempotence / determinism

- The validator is pure over its inputs: no time, no random, no
  network. Two back-to-back runs over the same fixture produce
  byte-identical output (counts as one reproducibility pass for the
  validator's own readiness).
- The exit code is a deterministic function of the input JSON and the
  RESULTS.md text — modulo the regex for product-ready detection,
  which the team can tighten in a future task if a false PASS is
  observed.
