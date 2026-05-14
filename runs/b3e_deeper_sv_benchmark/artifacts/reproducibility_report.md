# B3E Reproducibility Report

Five back-to-back eval passes (N=5). The benchmark is reproducible iff every (identity, mutation, trap) verdict is byte-stable across all five passes AND the digest of the (status, false_equivalent) tuples matches.

## Per-pass digests

| pass | digest |
| ---- | ------ |
| pass_1 | `a033113eab44bc79` |
| pass_2 | `a033113eab44bc79` |
| pass_3 | `a033113eab44bc79` |
| pass_4 | `a033113eab44bc79` |
| pass_5 | `a033113eab44bc79` |

- reproducible_across_all_passes: **True**

## Per-pass false_equivalent counts

- pass_1: total 0 (mut=0, trap=0)
- pass_2: total 0 (mut=0, trap=0)
- pass_3: total 0 (mut=0, trap=0)
- pass_4: total 0 (mut=0, trap=0)
- pass_5: total 0 (mut=0, trap=0)

## Diffs vs pass_1

_no per-row diffs — every pass is byte-stable._