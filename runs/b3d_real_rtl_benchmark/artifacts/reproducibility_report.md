# B3D Reproducibility Report

Two full eval passes back-to-back. The benchmark is reproducible iff
every (identity, mutation) pair produces the same status on both
passes AND the sha256 digest of the (status, false_equivalent) pairs
matches.

- result_hash_run_1: `3de14b25fcd835ee`
- result_hash_run_2: `3de14b25fcd835ee`
- reproducible:      **True**

## Diff summary

_no per-row diffs — runs are byte-stable on status._

## Per-pass false_equivalent counts

- pass 1 false_equivalent_count: 0
- pass 2 false_equivalent_count: 0