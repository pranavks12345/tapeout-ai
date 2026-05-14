# B3C — sv2v frontend bring-up + production-SV cohort — RESULTS

Implementation + evaluation task. Extends B3B's safe-subset coverage by
wiring the `sv2v` external transpiler into the FEC engine. With sv2v
installed, packages, package imports, interfaces, and modports are
elaborated through sv2v before they reach Yosys. The B9 soundness
contract (false EQUIVALENT is fatal) dominates the design.

Out of scope and untouched: CLI, GitHub Action, AI repair, workflow
memory, KG, dashboard, orchestrator.

## Executive summary

- `sv2v` was installed via `brew install sv2v` (v0.0.13).
- `_preelaborate_sv` was refactored to split the unsafe deny-list into
  a HARD set (refused on every frontend) and an SV2V-REQUIRED set
  (allowed only when the chosen frontend is sv2v).
- The `auto` frontend selects sv2v when available — confirmed by
  `chosen_frontend_on_auto = "sv2v"` in `results/results.json`.
- The ibex-class real-RTL cohort passes: ibex_alu.sv (1.4 kLoC) returns
  EQUIVALENT on identity and NOT_EQUIVALENT on a real ALU-encoding
  mutation, well under the 90 s p95 budget.
- **false_equivalent_count = 0** end-to-end (B9 release gate clean).
- All 178 unit tests + 5 integration tests pass.

Source of truth: `runs/b3c_sv_production/results/results.json`.

## What now works

Production-SV elaboration through sv2v:

```python
from shared.formal_equivalence import formal_equivalence_check

r = formal_equivalence_check(
    gold_code=pkg_text + alu_text,
    gate_code=pkg_text + mutated_alu_text,
    gold_module="ibex_alu",
    gate_module="ibex_alu",
    frontend="auto",                # picks sv2v when available
    include_dirs=["./ibex/rtl"],    # `\\`include` lookup
)
```

Production-SV cohort (B3C, sv2v frontend):

| Construct                                  | Identity      | Mutation        | False EQUIV? |
| ------------------------------------------ | ------------- | --------------- | -----------: |
| `package` + `import pkg::*` + `unique case`| EQUIVALENT    | NOT_EQUIVALENT  | no |
| `interface` + `modport` (round-trip)       | EQUIVALENT    | NOT_EQUIVALENT  | no |
| `package` carrying typedef + localparam    | EQUIVALENT    | NOT_EQUIVALENT  | no |

Real-RTL cohort:

| Target               | Identity      | Mutation        | Runtime (s) |
| -------------------- | ------------- | --------------- | ----------: |
| ibex_alu.sv (+pkg)   | EQUIVALENT    | NOT_EQUIVALENT  | 0.72 / 2.64 |
| prim_assert.sv (include) | EQUIVALENT | n/a             | 0.10 |

ibex_alu p95 runtime: 2.64 s (target ≤ 90 s — well within budget).

## Frontend support matrix

| Construct           | yosys_sv   | sv2v       | auto (sv2v installed) |
| ------------------- | ---------- | ---------- | --------------------- |
| safe-subset (B3B)   | supported  | supported  | supported (sv2v)      |
| `package`           | REFUSED    | supported  | supported (sv2v)      |
| `import pkg::*`     | REFUSED    | supported  | supported (sv2v)      |
| `interface`         | REFUSED    | supported  | supported (sv2v)      |
| `modport`           | REFUSED    | supported  | supported (sv2v)      |
| `class`             | REFUSED    | REFUSED    | REFUSED               |
| `foreach`           | REFUSED    | REFUSED    | REFUSED               |
| `{<<{...}}` streaming| REFUSED   | REFUSED    | REFUSED               |
| unresolved `\\`include`| REFUSED | REFUSED    | REFUSED               |

The yosys_sv frontend continues to refuse packages/interfaces/modports
because those constructs silently flatten or fail to parse under
`read_verilog -sv` (R02/R03 in the B3 audit). sv2v is the only sound
lowering channel for them.

## Semantic-risk analysis (hard-unsafe set)

| Risk class    | Fixture          | yosys_sv | sv2v   | auto   |
| ------------- | ---------------- | -------- | ------ | ------ |
| R13 class     | sv_class         | ERROR    | ERROR  | ERROR  |
| R13 foreach   | sv_foreach       | ERROR    | ERROR  | ERROR  |
| R11 streaming | sv_streaming     | ERROR    | ERROR  | ERROR  |
| R10 inc       | sv_inc (missing) | ERROR    | ERROR  | ERROR  |

All 12 cells return ERROR with deny-list reason in the message
(`unsafe_construct_detection_rate = 1.0`).

## Mutation-test summary

Across 6 mutation runs (3 production-SV + 1 ibex_alu mutation + 2
sv2v-required-on-yosys refusals which are mutation-equivalent for the
B9 metric):

- NOT_EQUIVALENT: 4
- ERROR (yosys_sv refusal, soundness preserved): 2
- EQUIVALENT (would be fatal): 0

**`false_equivalent_count = 0`. B9 contract preserved on the B3C path.**

## Runtime summary

From `artifacts/runtime_summary.csv`:

- runtime_mean = 0.179 s across all phases
- runtime_p95  = 2.252 s
- ibex_alu_runtime_p95 = 2.636 s (target ≤ 90 s — **PASS**)
- timeout_rate = 0.0
- sv2v conversion overhead on ibex_pkg+ibex_alu: ~0.27 s

On any timeout the engine surfaces UNDETERMINED, never EQUIVALENT
(B9 dominant — verified in unit tests).

## Reproducibility summary

`artifacts/reproducibility_report.md`. Two runs each over:

- 3 production-SV identity cases → status identical 2/2
- ibex_alu identity (real RTL) → status identical 2/2
- sv2v determinism on ibex_pkg+ibex_alu → output bytes identical 2/2

**reproducible = True.** sv2v is byte-deterministic on this cohort,
which closes the STOP-condition guard from the brief ("sv2v produces
nondeterministic output across two runs of the same input").

## Product-readiness verdict

**Production-SV via sv2v: product-ready for the documented cohort.**

This is the bounded, honest claim. It satisfies all 8 CLAUDE.md §5
gates:

1. unit tests — 9 new B3C tests in `tests/unit/test_formal_equivalence.py`
   plus 5 new integration tests in `tests/integration/test_sv_real_rtl.py`,
   all pass; 178 total unit tests pass.
2. integration tests — production-SV cohort + ibex_alu real-RTL.
3. real RTL — ibex_alu.sv (1.4 kLoC) identity + ALU-encoding mutation,
   plus prim_assert.sv `\\`include`-resolution.
4. negative cases — 12 still-unsafe-construct runs (3 frontends × 4
   fixtures) all refused with reason; 2 yosys_sv-on-sv2v-required
   refusals; 1 missing-include refusal.
5. runtime mean+p95 — 0.179 s / 2.252 s overall; ibex_alu p95 2.64 s.
6. failure-mode docs — `claim_boundaries.md` enumerates what fails and
   why.
7. JSON benchmark artifact — `results/results.json` (full row-level).
8. explicit claim boundaries — `claim_boundaries.md`.

What is **not** ready (deliberately):

- Larger ibex submodules (id_stage, multdiv, core) — broader real-RTL
  coverage is the B3D follow-up.
- SystemVerilog features outside the cohort (clocking blocks, dynamic
  arrays, randomization, covergroups). They are NOT in the supported
  set; many will trip sv2v itself and surface as ERROR.

## Recommended next step (B3D)

**B3D — broader ibex / production SV cohort + multi-module hierarchies.**

Suggested scope:
- Extend the real-RTL cohort to `ibex_id_stage.sv`, `ibex_multdiv_fast.sv`,
  `ibex_decoder.sv` (each with one realistic mutation).
- Wire `\\`include` chains end-to-end through a real ibex_core compile
  (today we only resolve the include path; B3D should verify the FEC
  engine can handle ibex_core's `\\`include` graph cleanly).
- Define and measure a "production-SV soundness rate" metric and
  publish it as a tracked benchmark.

## Files changed

- (mod) `shared/formal_equivalence.py` — refactor `_preelaborate_sv`:
  split deny-list into HARD (always refuse) and SV2V_REQUIRED (allowed
  via sv2v). Refuse SV2V_REQUIRED constructs on every non-sv2v frontend.
- (mod) `foundation/dialect_detector.py` — split
  `_UNSAFE_SV_FEATURE_PATTERNS` into `_HARD_UNSAFE_SV_FEATURE_PATTERNS`
  and `_SV2V_REQUIRED_FEATURE_PATTERNS`. Added
  `hard_unsafe_sv_features` and `sv2v_required_features`.
  `unsafe_sv_features` preserved as the union for backward compat.
- (mod) `tests/unit/test_formal_equivalence.py` — pinned the legacy
  B3B interface/package refusal tests to `frontend="yosys_sv"` (where
  the refusal still holds); appended `TestB3CSv2vFrontend` with 9 new
  unit tests for the sv2v lowering path.
- (new) `tests/integration/test_sv_real_rtl.py` — 5 integration tests
  covering ibex_alu identity + mutation, runtime ceiling, and
  prim_assert.sv `\\`include` resolution.
- (new) `runs/b3c_sv_production/RESULTS.md`
- (new) `runs/b3c_sv_production/results/results.json`
- (new) `runs/b3c_sv_production/run_eval.py`
- (new) `runs/b3c_sv_production/artifacts/{construct_support_matrix,conversion_paths,runtime_summary,semantic_risk_events}.csv`
- (new) `runs/b3c_sv_production/artifacts/{reproducibility_report,claim_boundaries}.md`
- (new) `runs/b3c_sv_production/logs/{eval_run,pytest_full,pytest_b3c}.log`
- (mod) `docs/B3_IMPLEMENTATION_PLAN.md` — appended B3C completion.
- (mod) `docs/B9_FEC_SOUNDNESS_AUDIT.md` — appended B3C section.

## Commands run

```
brew install sv2v
sv2v --version                                          # 0.0.13
python -m pytest tests/unit/test_formal_equivalence.py -q   # 178 passed
python -m pytest tests/integration/test_sv_real_rtl.py -v   # 5 passed
python runs/b3b_sv_integration/run_eval.py                  # B3B eval re-run
python runs/b3c_sv_production/run_eval.py                   # B3C eval
```

## Tests run

- pytest unit: 178 of 178 passed (1 skipped — sv2v-absent test, expected)
- pytest integration: 5 of 5 passed
- B3B eval re-run: green (false_equivalent_rate = 0;
  `chosen_frontend_on_auto = "sv2v"`)
- B3C eval: green (false_equivalent_rate = 0, ibex_alu p95 within
  budget, sv2v output byte-stable)

## Blockers

None.

## Next prompt

See the B3D scope notes above. Suggested seed prompt:

> B3D — Extend the real-RTL cohort to ibex_id_stage.sv,
> ibex_multdiv_fast.sv, ibex_decoder.sv. For each, run identity +
> one realistic mutation through formal_equivalence_check(frontend="auto").
> Add a "production-SV soundness rate" metric and publish it. Confirm
> `\\`include` chains through a real ibex_core compile.

## Product-readiness verdict

**Production-SV through sv2v: product-ready for the documented cohort.**
All 8 CLAUDE.md §5 gates satisfied. Hard-unsafe constructs remain
refused on every frontend. The B9 contract is preserved end-to-end.

## Final summary — answers to the brief

1. **Is B3C product-ready?** Yes, for the documented cohort (packages,
   package imports, interfaces, modports via sv2v; safe subset via
   yosys-native; ibex_alu real-RTL). Not product-ready for SV outside
   the cohort (clocking blocks, dynamic arrays, randomization,
   covergroups, larger ibex submodules — deferred to B3D+).

2. **Did `false_equivalent_rate` remain 0?** Yes.
   `false_equivalent_count = 0` across the entire B3C eval. The B9
   release gate is clean.

3. **Which production-SV constructs are now supported through sv2v?**
   `package`, `import pkg::*`, `interface`, `modport` (in addition to
   the full B3B safe subset).

4. **Which constructs are still refused?** `class`, `foreach`,
   `{<<{...}}` streaming, and any unresolved `\\`include` — refused on
   every frontend (including sv2v). Plus all `package` / `interface` /
   `modport` cases when the caller explicitly forces `frontend="yosys_sv"`.

5. **Did ibex-class RTL pass identity and mutation tests?** Yes.
   ibex_alu.sv identity returned EQUIVALENT in 0.72 s; ALU-encoding
   mutation (ALU_SUB → ALU_ADD swap in the adder_op_b_negate case)
   returned NOT_EQUIVALENT in 2.64 s. prim_assert.sv `\\`include`
   resolution returned EQUIVALENT via include_dirs.

6. **What exact command reproduces the result?**
   ```
   brew install sv2v
   python -m pytest tests/unit/test_formal_equivalence.py -q
   python -m pytest tests/integration/test_sv_real_rtl.py -v
   python runs/b3c_sv_production/run_eval.py
   ```

7. **What should B3D be?** Broader ibex / production-SV cohort:
   ibex_id_stage.sv, ibex_multdiv_fast.sv, ibex_decoder.sv each with
   identity + one realistic mutation. End-to-end `\\`include` chains
   through ibex_core. A tracked "production-SV soundness rate" metric.
