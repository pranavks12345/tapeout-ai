# B3D — Real RTL Benchmark Expansion + Soundness Gate — RESULTS

## Verdict

**product-ready** (the B3D gate, not "production-ready SystemVerilog").

- `false_equivalent_count = 0` across both reproducibility passes
- `identity_soundness_violated_count = 0` (no identity returned NOT_EQUIVALENT)
- `reproducible = True` (digest `3de14b25fcd835ee` on both runs)
- coverage minima all met (≥ 8 modules, ≥ 3 real/real_subset, ≥ 3 SV
  constructs, ≥ 3 control, ≥ 3 datapath)
- runtime `p95 = 37.58 s` (target ≤ 90 s)
- B3C regression preserved: `runs/b3c_sv_production/run_eval.py` still
  reports `false_equivalent_rate = 0.0` and `ibex_alu_runtime_p95_ok =
  True` after the B3D changes

## Cohort summary

8 benchmark modules, 12 behavior-changing mutations, 10 distinct mutation
families.

| # | module | type | top | line_count | control | datapath | identity | runtime (s) |
|---|--------|------|-----|------------|---------|----------|----------|-------------|
| 1 | ibex_alu.sv                | real          | ibex_alu                   | 2130 | ✓ | ✓ | EQUIVALENT | 0.88 |
| 2 | ibex_counter.sv            | real          | ibex_counter               | 112  |   | ✓ | EQUIVALENT | 0.16 |
| 3 | ibex_register_file_ff.sv   | real          | ibex_register_file_ff      | 109  | ✓ | ✓ | EQUIVALENT | 1.99 |
| 4 | prim_arbiter_fixed_subset.sv | real_subset | prim_arbiter_fixed_subset  | 178  | ✓ |   | EQUIVALENT | 0.29 |
| 5 | simple_fsm.sv              | synthetic     | simple_fsm                 | 43   | ✓ |   | EQUIVALENT | 0.09 |
| 6 | simple_fifo.sv             | synthetic     | simple_fifo                | 44   | ✓ | ✓ | EQUIVALENT | 0.15 |
| 7 | register_file.sv           | synthetic     | register_file              | 27   |   | ✓ | EQUIVALENT | 0.19 |
| 8 | uart_tx.sv                 | real_inspired | uart_tx                    | 75   | ✓ | ✓ | EQUIVALENT | 0.13 |

Module types: `real = 3, real_subset = 1, real_inspired = 1, synthetic = 3`.

## Mutation summary

| # | fixture.mutation | family | expected | actual | runtime (s) |
|---|---|---|---|---|---|
| 1  | ibex_alu.alu_op_encoding_swap                   | state_transition_flip   | NOT_EQUIVALENT/UNDETERMINED/ERROR | NOT_EQUIVALENT | 2.94 |
| 2  | ibex_counter.incr_minus                         | operator_flip           | "                                  | NOT_EQUIVALENT | 1.25 |
| 3  | ibex_counter.we_or_to_and                       | enable_signal_flip      | "                                  | NOT_EQUIVALENT | 0.99 |
| 4  | ibex_register_file_ff.raddr_a_swapped           | assignment_target_flip  | "                                  | NOT_EQUIVALENT | 39.40 |
| 5  | prim_arbiter_fixed_subset.sel_invert            | branch_condition_flip   | "                                  | NOT_EQUIVALENT | 1.16 |
| 6  | simple_fsm.run_skips_wait                       | state_transition_flip   | "                                  | NOT_EQUIVALENT | 0.18 |
| 7  | simple_fsm.swap_idle_wait_bodies                | case_arm_swap           | "                                  | NOT_EQUIVALENT | 0.19 |
| 8  | simple_fifo.empty_inverted                      | comparison_flip         | "                                  | NOT_EQUIVALENT | 0.71 |
| 9  | register_file.r0_writable                       | branch_condition_flip   | "                                  | NOT_EQUIVALENT | 1.80 |
| 10 | register_file.r0_reads_ones                     | constant_flip           | "                                  | NOT_EQUIVALENT | 1.78 |
| 11 | uart_tx.msb_first                               | bit_slice_flip          | "                                  | NOT_EQUIVALENT | 0.80 |
| 12 | uart_tx.active_high_reset                       | reset_polarity_flip     | "                                  | NOT_EQUIVALENT | 0.89 |

`false_equivalent_count = 0`. No mutation collapsed to EQUIVALENT.

Mutation families covered (10): `assignment_target_flip,
bit_slice_flip, branch_condition_flip, case_arm_swap, comparison_flip,
constant_flip, enable_signal_flip, operator_flip, reset_polarity_flip,
state_transition_flip`.

## Frontend paths

Every module routes through **sv2v → yosys** under `frontend="auto"`
(the B3C-chosen lowering). No yosys-native `-sv` path is exercised for
these modules because the cohort uses constructs that B3C deny-lists on
that frontend (packages, interfaces, typedef enum + unique case, etc.)
or because the auto path always prefers sv2v when available.

See `artifacts/frontend_paths.csv` for the per-case breakdown.

## Runtime

| statistic | value (s) |
|-----------|-----------|
| mean | 2.80 |
| p50  | 0.84 |
| p95  | 37.58 |
| max  | 39.40 |

The single slow case (`ibex_register_file_ff.raddr_a_swapped`,
~30–40 s) dominates the p95. All others finish in seconds. p95 still
beats the 90 s target by a wide margin.

## Reproducibility

`runs/b3d_real_rtl_benchmark/artifacts/reproducibility_report.md`:

- result_hash_run_1: `3de14b25fcd835ee`
- result_hash_run_2: `3de14b25fcd835ee`
- diff_summary: _empty_

Every (identity, mutation) status matches across the two back-to-back
passes. The eval is therefore reproducible by the B3D definition.

## Commands run

```bash
# B3C regression — preserved after B3D changes:
python runs/b3c_sv_production/run_eval.py
pytest tests/unit/test_formal_equivalence.py -q
pytest tests/integration/test_sv_real_rtl.py -q

# B3D eval (two passes back-to-back, full artifact write):
python runs/b3d_real_rtl_benchmark/run_eval.py

# B3D integration tests (a second, independent check via pytest):
pytest tests/integration/test_sv_real_rtl_benchmark.py -v

# Full suite to verify nothing regressed:
pytest tests/unit/test_formal_equivalence.py tests/integration/ -v
```

## Test results

- `pytest tests/integration/test_sv_real_rtl_benchmark.py` — **22 passed**
  (8 identity + 12 mutation + 2 cohort coverage gates)
- `pytest tests/unit/test_formal_equivalence.py tests/integration/` —
  **205 passed, 1 skipped** (the skipped test is the pre-existing
  "sv2v absent" expected-skip from B3C)

## Files changed in B3D

added (new):

- `tests/fixtures/sv_real_rtl_benchmark/simple_fsm.sv`
- `tests/fixtures/sv_real_rtl_benchmark/simple_fifo.sv`
- `tests/fixtures/sv_real_rtl_benchmark/register_file.sv`
- `tests/fixtures/sv_real_rtl_benchmark/uart_tx.sv`
- `tests/fixtures/sv_real_rtl_benchmark/prim_arbiter_fixed_subset.sv`
- `tests/integration/test_sv_real_rtl_benchmark.py`
- `runs/b3d_real_rtl_benchmark/cohort.py`
- `runs/b3d_real_rtl_benchmark/run_eval.py`
- `runs/b3d_real_rtl_benchmark/RESULTS.md`
- `runs/b3d_real_rtl_benchmark/results/results.json`
- `runs/b3d_real_rtl_benchmark/artifacts/module_matrix.csv`
- `runs/b3d_real_rtl_benchmark/artifacts/mutation_results.csv`
- `runs/b3d_real_rtl_benchmark/artifacts/runtime_summary.csv`
- `runs/b3d_real_rtl_benchmark/artifacts/frontend_paths.csv`
- `runs/b3d_real_rtl_benchmark/artifacts/construct_support_matrix.csv`
- `runs/b3d_real_rtl_benchmark/artifacts/semantic_risk_events.csv`
- `runs/b3d_real_rtl_benchmark/artifacts/reproducibility_report.md`
- `runs/b3d_real_rtl_benchmark/artifacts/claim_boundaries.md`
- `runs/b3d_real_rtl_benchmark/logs/eval_run.log`
- `runs/b3d_real_rtl_benchmark/logs/pytest_b3d.log`
- `runs/b3d_real_rtl_benchmark/logs/pytest_full.log`
- `docs/SYSTEMVERILOG_SUPPORT.md`

modified (doc-only):

- `docs/B3_IMPLEMENTATION_PLAN.md` (B3D section appended)
- `docs/B9_FEC_SOUNDNESS_AUDIT.md` (B3D section appended)

No engine source files (`shared/formal_equivalence.py`,
`foundation/sv_converter.py`, `foundation/dialect_detector.py`,
`tests/unit/test_formal_equivalence.py`,
`tests/integration/test_sv_real_rtl.py`) needed changes for B3D — the
B3C engine is sufficient.

## Blockers

None. `product_ready = true`.

## Claim boundaries

### What B3D claims

- Across 8 benchmark modules and 12 behavior-changing mutations spanning
  10 mutation families, the FEC engine preserved a 0.0
  false-equivalent rate on every run.
- The cohort spans real ibex production RTL (ibex_alu, ibex_counter,
  ibex_register_file_ff), one redacted real subset of an OpenTitan
  primitive (prim_arbiter_fixed_subset), one real-inspired canonical
  pattern (uart_tx), and three synthetic SV designs (simple_fsm,
  simple_fifo, register_file).
- Where a mutated design is unsynthesizable (e.g. an async-reset block
  whose else branch is not constant), the engine returns ERROR rather
  than EQUIVALENT — fail closed under the B9 contract.

### What B3D does NOT claim

- Full SystemVerilog production support. The cohort does not exercise
  clocking blocks, dynamic arrays, covergroups, randomization, user-
  defined classes, foreach loops, streaming concatenation, or
  interface arrays — all of which remain on the deny-list (refused on
  every frontend).
- Whole-system equivalence. Every module is checked in isolation;
  hierarchical equivalence with blackboxes, memories, and interconnect
  is a separate workstream (B5+).
- Soundness on real RTL beyond the listed cohort. ibex_decoder,
  ibex_id_stage, ibex_multdiv_fast, full picorv32, and similar designs
  are NOT in scope; any claim about them needs its own run log.
- A 0-false-equivalent rate at scale. With 12 mutations across 8
  modules, this is a soundness floor, not a statistical guarantee.

## Disallowed claim

> "TapeOut AI fully supports production SystemVerilog."

Not supported by the B3D evidence; must not be made.

## Allowed claim

> TapeOut AI has a reproducible real-RTL benchmark harness for the
> formal equivalence engine across a bounded set of RTL/SystemVerilog
> modules. Across the tested identity and mutation cohort, the system
> preserved a 0.0 false-equivalent rate and fails closed to
> UNDETERMINED or ERROR when confidence is insufficient.

## Remaining risks

- The slow case (`ibex_register_file_ff.raddr_a_swapped`,
  ~40 s) is the closest to the 90 s p95 budget. A small change in
  Yosys SAT runtime could push it over. Mitigations are listed under
  "B3E next prompt".
- Determinism is observed but not proven: the eval enforces it as a
  contract via a digest comparison across two passes. Adding a third
  pass on a colder machine would strengthen the claim.
- The cohort is small. The B3D claim is explicitly a soundness floor,
  not a statistical statement. The next benchmark should expand at
  least 5×.

## Next recommended test (B3E)

- Add deeper ibex modules (`ibex_decoder`, `ibex_id_stage`,
  `ibex_multdiv_fast`) with explicit package + include resolution.
- Per-module multi-mutation families (5+ each) to push the floor up.
- Add a "false-EQUIVALENT trap" probe: a known semantic-loss SV pattern
  the engine should still refuse via the deny-list or fall through to
  UNDETERMINED. Confirm zero false-EQUIVALENT survival at 5× scale.
- Soak runs (10–20 passes) to confirm runtime stability at the slow
  end (currently ~40 s on `ibex_register_file_ff`).
