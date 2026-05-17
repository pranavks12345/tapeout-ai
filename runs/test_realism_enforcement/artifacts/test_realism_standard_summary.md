# Test realism standard — summary

One-page summary of [docs/TEST_REALISM_STANDARD.md](../../../docs/TEST_REALISM_STANDARD.md).

## Ten categories

| Category | Purpose | Can justify product-readiness? |
|---|---|---|
| toy_unit | isolated logic, fast feedback | no |
| synthetic | generated cases, coverage breadth | no (alone) |
| real_inspired | hand-authored realistic patterns | partial — must pair with real_subset |
| real_subset | extracted slice of real RTL | yes (bounded to slice) |
| real | full upstream RTL / pipeline artifact | yes |
| negative | malformed / unsupported input; must fail closed | required for behavior-changing systems |
| mutation | behavior-changing edit; engine must NOT call EQUIVALENT | required for proof / FEC / FV / repair |
| regression | prior-bug pin | required when fixing a previously reported bug |
| artifact_inspection | open logs / proofs / counterexamples and assert content | required for any artifact-producing surface |
| reproducibility | hash / verdict stability across reruns | required at Tier 2+ |

## Eight readiness rules

- **R1** — Product-ready needs at least one `real` or `real_subset`
  test, unless real fixtures are explicitly impossible.
- **R2** — Behavior-changing systems require at least one `negative`
  case.
- **R3** — Proof / FEC / FV / repair tasks require at least one
  `mutation` case that the engine must NOT call EQUIVALENT.
- **R4** — Synthetic-only evidence justifies at most prototype /
  internal readiness, never product-ready.
- **R5** — Happy-path-only evidence cannot justify any readiness.
- **R6** — Weak evidence ⇒ explicit `product_ready = false` in
  RESULTS.md. Silence not allowed.
- **R7** — Fatal false EQUIVALENT for proof tasks: any mutation that
  returns EQUIVALENT blocks the release tier.
- **R8** — Compile-clean is not "works." Exit 0 from a tool is
  necessary but never sufficient.

## Five F-class (FAIL) conditions

- **F1** — product-ready claim with no real / real_subset and
  `real_fixtures_impossible = false`.
- **F2** — product-ready claim on behavior-changing surface, zero
  negatives.
- **F3** — product-ready claim on proof / FEC / FV / repair surface,
  zero mutations.
- **F4** — product-ready claim, no claim_boundaries.md.
- **F5** — RESULTS.md uses product-ready language but
  `test_realism_summary.json` is missing.

## Four W-class (WARN) conditions

- **W1** — synthetic_count > real_or_real_subset_count on a
  product-ready claim.
- **W2** — `test_realism_summary.json` missing entirely.
- **W3** — product-ready claim with zero reproducibility runs.
- **W4** — product-ready claim on artifact-producing surface with zero
  artifact_inspection.

(Additional W5 / W6 surface inconsistencies between the summary's
`product_ready_claimed` flag and RESULTS.md text.)

## Exempt task kinds

- `audit`, `docs`, `planning` are exempt from F-class checks. The
  validator emits an `EXEMPT` PASS row with the task kind in the
  detail.
