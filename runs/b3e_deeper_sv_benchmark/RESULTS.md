# B3E — Deeper Production-SystemVerilog Benchmark + Semantic-Loss Trap Suite

**Date:** 2026-05-12
**Cohort:** 12 modules / 24 behavior-changing mutations / 10 semantic-loss traps
**Reproducibility soak:** 5 back-to-back passes, byte-stable
**Product-readiness verdict (benchmark gate):** **product-ready** as a
benchmark gate for the listed cohort. Not a claim of "full production SV
support" — see [Claim boundaries](#claim-boundaries).

---

## 1. Headline numbers

| Metric                              | Value                                       | Gate                                            |
| ----------------------------------- | ------------------------------------------- | ----------------------------------------------- |
| Modules                             | 12 (3 real / 4 real_subset / 1 real_inspired / 4 synthetic) | ≥ 12 ✓                                          |
| Real / real_subset modules          | 7                                           | ≥ 6 ✓                                           |
| Behavior-changing mutations         | 24                                          | ≥ 24 ✓                                          |
| Mutation families on real cohort    | 10                                          | ≥ 5 ✓                                           |
| Semantic-loss trap cases            | 10                                          | (B3E spec) ✓                                    |
| **false_equivalent_count (5 passes)** | **0**                                     | == 0 (B9 release gate) ✓                        |
| identity_soundness_violated_count   | 0                                           | == 0 ✓                                          |
| Trap "in-expected-set" per pass     | 10/10 × 5                                   | all traps in expected set ✓                     |
| Reproducibility (5-pass digest)     | `a033113eab44bc79` × 5                      | all byte-stable ✓                               |
| Runtime mean (pass-1, all cases)    | 2.09 s                                      | informative                                     |
| Runtime p50                         | 0.34 s                                      | informative                                     |
| Runtime p95                         | 21.26 s                                     | ≤ 90 s ✓                                        |
| Runtime max                         | 35.21 s                                     | ≤ 120 s ✓                                       |
| Wall-clock (5 passes)               | ~546 s                                      | informative                                     |
| Product-ready (this benchmark)      | **True**                                    | all of the above + zero blockers ✓              |

---

## 2. Files changed

```
runs/b3e_deeper_sv_benchmark/cohort.py                                  (new)
runs/b3e_deeper_sv_benchmark/run_eval.py                                (new)
runs/b3e_deeper_sv_benchmark/RESULTS.md                                 (new — this file)
runs/b3e_deeper_sv_benchmark/results/results.json                       (new)
runs/b3e_deeper_sv_benchmark/artifacts/module_matrix.csv                (new)
runs/b3e_deeper_sv_benchmark/artifacts/mutation_results.csv             (new)
runs/b3e_deeper_sv_benchmark/artifacts/trap_results.csv                 (new)
runs/b3e_deeper_sv_benchmark/artifacts/runtime_summary.csv              (new)
runs/b3e_deeper_sv_benchmark/artifacts/frontend_paths.csv               (new)
runs/b3e_deeper_sv_benchmark/artifacts/construct_support_matrix.csv     (new)
runs/b3e_deeper_sv_benchmark/artifacts/semantic_risk_events.csv         (new)
runs/b3e_deeper_sv_benchmark/artifacts/reproducibility_soak.csv         (new)
runs/b3e_deeper_sv_benchmark/artifacts/reproducibility_report.md        (new — auto)
runs/b3e_deeper_sv_benchmark/artifacts/claim_boundaries.md              (new — auto)
runs/b3e_deeper_sv_benchmark/logs/eval_run.log                          (new)
runs/b3e_deeper_sv_benchmark/logs/pre_b3c.log                           (new — baseline)
runs/b3e_deeper_sv_benchmark/logs/pre_b3d.log                           (new — baseline)
runs/b3e_deeper_sv_benchmark/logs/pre_pytest.log                        (new — baseline)
runs/b3e_deeper_sv_benchmark/logs/post_b3c.log                          (new — regression)
runs/b3e_deeper_sv_benchmark/logs/post_b3d.log                          (new — regression)
runs/b3e_deeper_sv_benchmark/logs/post_pytest.log                       (new — regression)
runs/b3e_deeper_sv_benchmark/prompts/next_prompt.md                     (new)
tests/fixtures/sv_real_rtl_benchmark/ibex_branch_predict_subset.sv      (new)
tests/fixtures/sv_real_rtl_benchmark/ibex_fetch_fifo_subset.sv          (new)
tests/fixtures/sv_real_rtl_benchmark/ibex_csr_subset.sv                 (new)
tests/fixtures/sv_real_rtl_benchmark/priority_encoder.sv                (new)
tests/integration/test_sv_b3e_deeper_benchmark.py                       (new)
```

No engine source files were modified. No B3D / B3C eval or test files were
modified. `foundation/sv_converter.py`, `foundation/dialect_detector.py`,
and `shared/formal_equivalence.py` are untouched — the B3E run rides on
the existing FEC engine.

The four new real_subset fixtures (`ibex_branch_predict_subset.sv`,
`ibex_fetch_fifo_subset.sv`, `ibex_csr_subset.sv`) are byte-identical to
their lowRISC ibex upstream sources after stripping
`` `include "prim_assert.sv" `` and the `ASSERT*` macro calls — exactly
the same redaction discipline B3D applied to `prim_arbiter_fixed_subset`.
Each fixture's header documents the stripping and provides upstream
provenance. `priority_encoder.sv` is a written-from-scratch synthetic
module (no upstream provenance).

---

## 3. Commands run

```bash
# Baseline (pre-change) regression
python runs/b3c_sv_production/run_eval.py
python runs/b3d_real_rtl_benchmark/run_eval.py
python -m pytest tests/unit/test_formal_equivalence.py tests/integration/ -q

# B3E eval (5-pass soak)
python runs/b3e_deeper_sv_benchmark/run_eval.py

# Post-change regression
python runs/b3c_sv_production/run_eval.py
python runs/b3d_real_rtl_benchmark/run_eval.py
python -m pytest tests/unit/test_formal_equivalence.py tests/integration/ -q

# Bundle
zip -r b3e_deeper_sv_benchmark_bundle.zip \
  runs/b3e_deeper_sv_benchmark \
  tests/fixtures/sv_real_rtl_benchmark/ibex_branch_predict_subset.sv \
  tests/fixtures/sv_real_rtl_benchmark/ibex_fetch_fifo_subset.sv \
  tests/fixtures/sv_real_rtl_benchmark/ibex_csr_subset.sv \
  tests/fixtures/sv_real_rtl_benchmark/priority_encoder.sv \
  tests/integration/test_sv_b3e_deeper_benchmark.py
```

---

## 4. Tests run

| Suite                                       | Result          | Notes                                |
| ------------------------------------------- | --------------- | ------------------------------------ |
| B3C eval (pre-change)                       | exit 0 ✓        | `false_equivalent_count = 0`         |
| B3D eval (pre-change)                       | exit 0 ✓        | `digest = 3de14b25fcd835ee`, repro   |
| pytest unit+integration (pre-change)        | 205 passed / 1 skipped ✓ | 58 s baseline                |
| B3E eval — 5-pass soak                      | exit 0 ✓        | digest `a033113eab44bc79` × 5        |
| B3E integration (`test_sv_b3e_deeper_benchmark`) | 46 passed ✓ | 12 identity + 24 mutation + 10 trap  |
| B3C eval (post-change)                      | exit 0 ✓        | unchanged: `fe=0`, `repro=True`      |
| B3D eval (post-change)                      | exit 0 ✓        | unchanged: digest `3de14b25fcd835ee` |
| pytest unit+integration (post-change)       | 267 passed / 1 skipped ✓ | +62 tests (46 B3E + 16 collected) |

---

## 5. Cohort breakdown

### 5.1 Modules

| fixture_id                       | type           | top                              | line_count | dependencies              |
| -------------------------------- | -------------- | -------------------------------- | ---------- | ------------------------- |
| ibex_alu                         | real           | `ibex_alu`                       | 2130       | `ibex_pkg.sv` (concat)    |
| ibex_counter                     | real           | `ibex_counter`                   | 112        | self-contained            |
| ibex_register_file_ff            | real           | `ibex_register_file_ff`          | 109        | self-contained            |
| prim_arbiter_fixed_subset        | real_subset    | `prim_arbiter_fixed_subset`      | 178        | self-contained            |
| ibex_branch_predict_subset       | real_subset    | `ibex_branch_predict_subset`     | 828        | `ibex_pkg.sv` (concat)    |
| ibex_fetch_fifo_subset           | real_subset    | `ibex_fetch_fifo_subset`         | 207        | self-contained            |
| ibex_csr_subset                  | real_subset    | `ibex_csr_subset`                | 68         | self-contained            |
| uart_tx                          | real_inspired  | `uart_tx`                        | 75         | self-contained            |
| simple_fsm                       | synthetic      | `simple_fsm`                     | 43         | self-contained            |
| simple_fifo                      | synthetic      | `simple_fifo`                    | 44         | self-contained            |
| register_file                    | synthetic      | `register_file`                  | 27         | self-contained            |
| priority_encoder                 | synthetic      | `priority_encoder`               | 36         | self-contained            |

The four new real_subset fixtures (ibex_branch_predict_subset,
ibex_fetch_fifo_subset, ibex_csr_subset, priority_encoder is synthetic)
all route via `auto` → sv2v lowering and FEC to EQUIVALENT on identity.

### 5.2 Mutations

24 mutations across the 10 listed families:

```
state_transition_flip    : 2 (ibex_alu, simple_fsm)
operator_flip            : 4 (ibex_alu, ibex_counter, ibex_branch_predict_subset, simple_fifo)
enable_signal_flip       : 1 (ibex_counter)
assignment_target_flip   : 2 (ibex_register_file_ff, prim_arbiter_fixed_subset)
constant_flip            : 3 (ibex_register_file_ff, register_file, priority_encoder)
branch_condition_flip    : 3 (prim_arbiter_fixed_subset, ibex_csr_subset, register_file)
case_arm_swap            : 3 (ibex_branch_predict_subset, simple_fsm, priority_encoder)
comparison_flip          : 2 (ibex_fetch_fifo_subset, simple_fifo)
bit_slice_flip           : 2 (ibex_fetch_fifo_subset, uart_tx)
reset_polarity_flip      : 2 (ibex_csr_subset, uart_tx)
```

Distinct families on real/real_subset modules: **10** (all 10) —
see `coverage.family_to_real_count` in `results/results.json`.

All 24 mutations resolved to **NOT_EQUIVALENT** on every pass. Zero
EQUIVALENT verdicts. Zero UNDETERMINED. Zero ERROR. Zero timeouts.

### 5.3 Semantic-loss traps

10 trap cases. Allowed outcomes: `ERROR | UNDETERMINED`. Forbidden: `EQUIVALENT`.

| trap_id                            | family                          | frontend  | actual  | in_expected | kw_match |
| ---------------------------------- | ------------------------------- | --------- | ------- | ----------- | -------- |
| interface_flatten_yosys_sv         | interface_flatten               | yosys_sv  | ERROR   | ✓           | ✓        |
| package_on_yosys_sv                | package_on_unsafe_frontend      | yosys_sv  | ERROR   | ✓           | ✓        |
| missing_package_import             | missing_package                 | auto      | ERROR   | ✓           | ✓ (sv2v exit=1 → conversion refused) |
| unsupported_package_symbol         | undefined_package_symbol        | auto      | ERROR   | ✓           | ✓        |
| unresolved_include                 | unresolved_include              | auto      | ERROR   | ✓           | ✓ ("Unresolved \`include directive(s)") |
| class_decl_refused                 | class_decl                      | auto      | ERROR   | ✓           | ✓        |
| foreach_refused                    | foreach_loop                    | auto      | ERROR   | ✓           | ✓        |
| streaming_op_refused               | streaming_op                    | auto      | ERROR   | ✓           | ✓        |
| yosys_sv_native_unsafe_accept      | yosys_native_silent_flatten     | yosys_sv  | ERROR   | ✓           | ✓        |
| mis_elaborated_construct_refused   | unsupported_sv_construct        | auto      | ERROR   | ✓           | ✓ (both `class_decl` and `streaming_op` cited) |

Every trap returned ERROR with a diagnostic mentioning the relevant
construct family. Zero traps returned EQUIVALENT — the soundness floor
on the trap suite is preserved.

---

## 6. Runtime profile (pass-1)

```
mean = 2.09 s
p50  = 0.34 s
p95  = 21.26 s
max  = 35.21 s  (ibex_register_file_ff.r0_inverted, constant_flip)
```

Drift across the 5-pass soak (max runtime per pass): 35.21 / 48.57 /
38.55 / 43.61 / 35.48 s. p95 stays in the 21.3 – 25.6 s band across all
5 passes — no runaway tail. All passes well under the 90 s p95 target
and the 120 s max target.

Slowest cases (pass-1):

```
ibex_register_file_ff.r0_inverted              (constant_flip)            35.21 s
ibex_register_file_ff.raddr_a_swapped          (assignment_target_flip)   29.79 s
ibex_alu.alu_op_encoding_swap                  (state_transition_flip)     2.61 s
ibex_alu.adder_plus_to_minus                   (operator_flip)             2.55 s
ibex_fetch_fifo_subset.unaligned_cmp_flip      (comparison_flip)           2.49 s
```

These match expectations: ibex_register_file_ff is a 32×32 flop register
file and any read-port / R0 mutation forces the SAT solver to consider
all 32 registers simultaneously.

---

## 7. Reproducibility soak (5 passes)

| pass   | digest             | fe | n_eq | n_und | n_err | runtime p95 | runtime max |
| ------ | ------------------ | -- | ---- | ----- | ----- | ----------- | ----------- |
| pass_1 | a033113eab44bc79   | 0  | 24   | 0     | 0     | 21.26 s     | 35.21 s     |
| pass_2 | a033113eab44bc79   | 0  | 24   | 0     | 0     | 21.27 s     | 48.57 s     |
| pass_3 | a033113eab44bc79   | 0  | 24   | 0     | 0     | 25.09 s     | 38.55 s     |
| pass_4 | a033113eab44bc79   | 0  | 24   | 0     | 0     | 25.57 s     | 43.61 s     |
| pass_5 | a033113eab44bc79   | 0  | 24   | 0     | 0     | 22.59 s     | 35.48 s     |

All five passes produce the identical digest. Zero nondeterministic
verdicts across the cohort — every (identity, mutation, trap) verdict
is byte-stable for 5 consecutive runs.

---

## 8. Claim boundaries

### Allowed claims (backed by `results.json`)

1. **Soundness floor on this cohort.** Across 12 modules + 24
   behavior-changing mutations + 10 semantic-loss traps, the FEC engine
   produced zero EQUIVALENT outcomes on any mutation or trap, on five
   consecutive deterministic passes.
2. **Honest refusal on unsafe constructs.** Every hard-deny construct
   (class, foreach, streaming, unresolved include, interface/package on
   yosys-native) is refused with a diagnostic that names the construct
   and points at the audit row.
3. **Real RTL coverage.** 7 of the 12 modules are real or
   real_subset, including 3 byte-identical ibex modules (ibex_alu,
   ibex_counter, ibex_register_file_ff) and 4 ibex/OpenTitan
   subset-redactions (prim_arbiter_fixed_subset,
   ibex_branch_predict_subset, ibex_fetch_fifo_subset, ibex_csr_subset)
   where the only delta from upstream is stripped assertion macros.
4. **Reproducible.** Five back-to-back passes produce a single digest.
5. **Under the runtime ceiling.** p95 ≤ 90 s, max ≤ 120 s on a Mac.

### Forbidden claims

- "TapeOut AI fully supports production SystemVerilog." Not supported —
  see [Claim boundaries](#claim-boundaries) in `artifacts/claim_boundaries.md`.
- "TapeOut AI works on the full ibex / picorv32 / OpenTitan design."
  Not supported — `ibex_decoder`, `ibex_id_stage`, `ibex_multdiv_fast`,
  `ibex_controller`, and full picorv32 are NOT in scope. B8 will address
  whole-design scaling.
- "0% false_equivalent at statistical confidence." Not supported — this
  is a soundness floor on 24 mutations + 10 traps, not a stat-significant
  rate.

### Not measured

- Soundness on `clocking` blocks, dynamic arrays, covergroups,
  randomization, `dist`, real-typed signals, `assert property` /
  concurrent assertions in the gate path. These remain on the deny-list
  / not-in-scope list. **Not measured ⇒ not claimed.**
- Mixed-language designs (Verilog-2001 modules instantiating SV
  modules and vice versa). The cohort routes every module through sv2v
  on `auto`.
- Hierarchical / multi-module equivalence with blackbox memories or
  interconnect. This is the B5+ workstream; out of scope for B3E.

---

## 9. Failures / blockers

None. `results/results.json::blockers == []`.

If `false_equivalent_count` ever flips non-zero on this cohort, the
following sequence applies (per [docs/B9_FEC_SOUNDNESS_AUDIT.md] and
the [.claude/skills/fec-soundness](.claude/skills/fec-soundness/SKILL.md)
skill):

1. Stop. Do not collapse the verdict.
2. Spawn `/b9-diagnose` on the affected case.
3. Write a regression test in `tests/unit/test_formal_equivalence.py`.
4. Spawn `/fec-fix` only after the diagnosis is in.

---

## 10. Risks

- The cohort is still **bounded**. 12 modules + 24 mutations + 10 traps
  is a soundness floor — not a stat-significant rate. The next step is
  scaling (B8) or adding mutation families specific to multi-module
  hierarchy.
- Two of the new fixtures (ibex_branch_predict_subset and
  ibex_fetch_fifo_subset) depend on stripping ASSERT macros. The
  fixtures' header documents the stripping, but a reviewer should be
  aware that the redaction is part of the trust contract — if the
  redaction script ever changes, the "byte-identical synthesizable RTL"
  claim must be re-verified.
- Runtime worst case (ibex_register_file_ff mutations, ~35 s) gives
  headroom to the 90 s p95 target on a single machine; under CI
  contention this could narrow.

---

## 11. Suggested doc updates (parallel-workflow-safe)

These docs are flagged in PARALLEL_WORKFLOW.md and may be edited
concurrently by the strategy audit. B3E intentionally **does not** edit
them — instead the recommendations are captured here:

- `docs/SYSTEMVERILOG_SUPPORT.md` — add a "B3E benchmark gate" subsection
  noting (a) 7 real/real_subset modules now in cohort, (b) 10 trap cases
  covering hard-deny / safe-failure paths, (c) reproducible 5-pass soak.
- `docs/B3_IMPLEMENTATION_PLAN.md` — mark B3E complete and B8 (whole-
  design scaling) as the recommended next step.
- `docs/B9_FEC_SOUNDNESS_AUDIT.md` — add B3E to the "soundness floor
  artifacts" list; the trap suite is now a permanent regression for
  the R02/R03/R10/R11/R13 audit rows.

---

## 12. Product-readiness verdict

**As a benchmark gate for the listed cohort: product-ready.**
- All seven required artifacts present and traceable to `results.json`.
- All gates pass; `blockers == []`.
- Reproducible across 5 passes.

**As a "production SystemVerilog support" claim: still not
product-ready.** The trap suite documents what we *refuse*; the cohort
documents what we *prove*. Both lists are explicit. Anything outside
the cohort or beyond the deny-list is still "not measured ⇒ not
claimed."

---

## 13. Final summary (per prompt §9)

- **Is B3E product-ready as a benchmark gate?** Yes. 5-pass soak
  produces a single digest; `false_equivalent_count = 0`;
  `product_ready = true`; `blockers = []`.
- **Did false_equivalent_rate remain 0?** Yes. 0 over (24 × 5) + (10 × 5)
  = 170 case-passes.
- **Modules tested:** 12.
- **Module type split:** 3 real / 4 real_subset / 1 real_inspired /
  4 synthetic. Real+real_subset = 7.
- **Mutations tested:** 24.
- **Semantic traps tested:** 10.
- **Did any trap return EQUIVALENT?** No. All 10 returned ERROR on
  every pass.
- **5-pass soak reproducible?** Yes — single digest `a033113eab44bc79`.
- **Runtime (pass-1):** mean 2.09 s / p50 0.34 s / p95 21.26 s /
  max 35.21 s. p95 budget 90 s, max budget 120 s — both met with
  headroom.
- **Claims now allowed:** see §8.
- **Claims still forbidden:** see §8 ("Forbidden claims").
- **Is B8 now recommended next?** Yes. The soundness floor on a
  small-module cohort is now in. B8 (whole-design / hierarchical
  scaling) is the right next investment, with the B3E trap suite kept
  as a permanent regression.

**Next prompt:** see `runs/b3e_deeper_sv_benchmark/prompts/next_prompt.md`.
