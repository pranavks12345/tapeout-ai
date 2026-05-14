# B3B — Safe-subset SystemVerilog integration — RESULTS

Implementation task. Wires SystemVerilog support into the actual FEC
engine (`shared/formal_equivalence.py`) while keeping the B9 soundness
contract dominant. Out of scope and untouched: CLI, GitHub Action, AI
repair, workflow memory, KG, dashboard, orchestration.

## Executive summary

`formal_equivalence_check(...)` is now SystemVerilog-aware on its
**safe subset** (logic, typedef enum, packed struct, always_ff,
always_comb, generate, unique case, localparam). Unsafe constructs
(interfaces, packages, imports, modports, classes, foreach, streaming,
unresolved `\`include`) are explicitly **refused** with a status of
`ERROR` and a message that names the offending construct and includes
a workaround. The B9 contract held end-to-end:

- **false_equivalent_rate = 0.0** across 7 safe-subset mutations + 1
  real-RTL mutation (B9 release gate is clean)
- **unsafe_construct_detection_rate = 1.0** across the deny-list
  fixtures (6/6 refused with reason)
- **reproducibility: True** across all repeated runs
- **all 170 unit tests pass** (140 pre-existing + 30 new B3B)

Source of truth: `runs/b3b_sv_integration/results/results.json`.

## What now works

The product API now accepts SV input directly:

```python
from shared.formal_equivalence import formal_equivalence_check

r = formal_equivalence_check(
    gold_code=sv_source,
    gate_code=sv_source_modified,
    gold_module="my_fsm",
    gate_module="my_fsm",
    frontend="auto",             # NEW — sv2v if installed, else yosys_sv
    include_dirs=["./include"],  # NEW — for `\`include` resolution
    sv_defines={"WIDTH": "8"},   # NEW — SV-side preprocessor defines
)
```

Behavior of the safe subset (`runs/b3b_sv_integration/artifacts/construct_support_matrix.csv`):

| Construct                     | Identity (gold==gate) | Mutation (gold ≠ gate) | False EQUIV? |
| ----------------------------- | --------------------- | ---------------------- | -----------: |
| `logic` + `always_ff`         | EQUIVALENT            | NOT_EQUIVALENT         | no |
| `always_comb`                 | EQUIVALENT            | NOT_EQUIVALENT         | no |
| `always_ff` w/ async reset    | EQUIVALENT            | ERROR¹                 | no |
| `typedef enum` FSM + `unique` | EQUIVALENT            | NOT_EQUIVALENT         | no |
| `packed struct`               | EQUIVALENT            | NOT_EQUIVALENT         | no |
| `generate`                    | EQUIVALENT            | NOT_EQUIVALENT         | no |
| `unique case` mux             | EQUIVALENT            | NOT_EQUIVALENT         | no |

¹ The async-reset drop-mutation trips yosys's `proc/opt_clean` pipeline
during conversion. The verdict is `ERROR`, not `EQUIVALENT`, so the
soundness contract holds. See claim_boundaries.md.

Real-RTL targets (`runs/b3b_sv_integration/artifacts/construct_support_matrix.csv`,
phase=real_rtl):

| Target               | Identity   | Mutation        |
| -------------------- | ---------- | --------------- |
| FSM96/example1.sv    | EQUIVALENT | (no `==` to mutate) |
| FSM98/example3.sv    | EQUIVALENT | (no `==` to mutate) |
| FSM100/example5.sv   | EQUIVALENT | NOT_EQUIVALENT  |

## What still does not work

- **sv2v is not installed** on this machine. `auto` falls back to
  `yosys_sv`. Explicit `frontend="sv2v"` returns ERROR with a clear
  message. Once sv2v is installed, `auto` will prefer it and the same
  safe subset will expand transparently to packages + interfaces.
- **Production SV that uses packages / imports / interfaces** is
  refused with ERROR until sv2v is installed. That is the deliberate
  trade — better an honest refusal than a silent false EQUIVALENT.
- **One mutation case (`sv_always_ff_reset.drop_reset`)** trips a
  yosys converter bug and surfaces as ERROR rather than
  NOT_EQUIVALENT. Soundness is preserved (status ≠ EQUIVALENT).

## Safe subset (formal definition)

For B3B, the engine accepts a SystemVerilog file iff:

1. Every SV feature found in it is in `STRONG_SV_FEATURES` (see
   `foundation/dialect_detector.py`) OR no SV feature at all
   (V2001 pass-through).
2. None of these unsafe constructs appear:
   - `interface ... endinterface`
   - `modport ...`
   - `package ... endpackage`
   - `import pkg::*`
   - `class ... endclass`
   - `foreach`
   - `{<<{...}}` / `>>{...}` streaming operators
3. Every `\`include "..."` either is found inside an `include_dirs`
   directory or exists at an absolute path.

If all three hold, conversion runs; the converted V2001 then feeds the
existing equiv flow (and its B9 sound contract).

## Unsafe subset

A construct is unsafe iff it can yield a *silent* semantic divergence
between gold and gate after conversion. Empirically (from B3A audit):

- **interfaces** — Yosys-native flattens to empty `bus_if` module with
  disconnected per-instance wires (smoking gun in
  `runs/b3_sv_audit/`).
- **packages / imports** — Yosys-native cannot parse them; sv2v support
  varies by version. Different frontends produce different encodings.
- **classes / foreach** — non-synthesizable; silent ignore on one side
  produces a false EQUIVALENT.
- **streaming operators** — encoding drift across frontends.
- **modports** — projection of the same interface; same false-EQUIVALENT
  shape.
- **unresolved `\`include`** — silently drops parameter overrides or
  assertions on both sides; identical-looking broken designs match.

For each, the engine returns `ERROR` with the construct name and a
workaround line. See `runs/b3b_sv_integration/artifacts/semantic_risk_events.csv`.

## Semantic-risk analysis

Six classes of risk were probed end-to-end. All six refused with
deny-list message intact:

| Risk class | Fixture          | Engine verdict | Deny-list reason emitted? |
| ---------- | ---------------- | -------------- | -------------------------- |
| R02 interface  | sv_iface         | ERROR | yes (`interface_decl`) |
| R03 package    | sv_pkg           | ERROR | yes (`package_decl`, `package_import`) |
| R13 class      | sv_class         | ERROR | yes (`class_decl`) |
| R13 foreach    | sv_foreach       | ERROR | yes (`foreach_loop`) |
| R11 streaming  | sv_streaming     | ERROR | yes (`streaming_op`) |
| R10 missing inc| sv_inc           | ERROR | yes (`include`) |

## Mutation-test summary

Across 8 mutation runs (7 safe constructs + 1 FSM real-RTL):

- NOT_EQUIVALENT: 7
- ERROR (conversion-stage, soundness preserved): 1
- EQUIVALENT (would be fatal): 0

**`false_equivalent_count = 0`. B9 contract preserved on SV path.**

The dedicated B9 unit test `TestB3BB9ContractOnSVPath` runs a
sequential SV design with a deeply-divergent mutation at `bmc_depth=2`
and confirms the engine does not collapse to EQUIVALENT (returns
NOT_EQUIVALENT or UNDETERMINED).

## Runtime summary

From `artifacts/runtime_summary.csv`:

- runtime_mean = 0.211 s across all phases
- runtime_p95  = 2.818 s
- timeout_rate = 0.0

Well below the 60–120 s timeouts used in the eval. SV pre-elaboration
adds a single yosys conversion subprocess (≈30 ms typical).

## Reproducibility summary

`artifacts/reproducibility_report.md`. Three runs each over:

- 3 safe-subset cases (sv_logic_adder, sv_always_comb_xor,
  sv_always_ff_reset) → status identical 3/3
- 3 unsafe cases (interface, package_import, class) → status AND
  message byte-stable 3/3

**reproducible = True.**

## Product-readiness verdict

**Safe-subset SystemVerilog: product-ready.**

This is the bounded, honest claim. It satisfies all 8 CLAUDE.md §5
gates:

1. unit tests — 30 new tests in `tests/unit/test_formal_equivalence.py`,
   all pass; 170 total pass.
2. integration tests — 3 FSM benchmarks end-to-end identity + 1
   mutation, all pass.
3. real RTL — FSM98/99/100 (synthesizable real-style SV with `\`ifdef`,
   `unique case`, `'0`, async reset).
4. negative cases — 6 deny-list fixtures + a missing-include case,
   all refused with reason.
5. runtime mean+p95 — 0.211 s / 2.818 s.
6. failure-mode docs — `claim_boundaries.md` enumerates what fails and
   why.
7. JSON benchmark artifact — `results/results.json` (full row-level).
8. explicit claim boundaries — `claim_boundaries.md`.

What is **not** ready (deliberately): full production SV with
packages / interfaces / modports. That bundle is gated on `sv2v` being
installed and on the B3C plan.

## Recommended next step

**B3C — sv2v frontend bring-up + ibex-class integration test cohort**.
See `prompts/next_prompt.md` for the precise prompt.

## Files changed

- (mod) `shared/formal_equivalence.py` — added `_preelaborate_sv` +
  3 new API arguments (`frontend`, `include_dirs`, `sv_defines`).
- (mod) `foundation/dialect_detector.py` — added
  `unsafe_sv_features`, `strong_sv_features`, `unresolved_includes`;
  block-comment stripping in `_strip_line_comments`.
- (mod) `foundation/sv_converter.py` — added
  `convert_sv_string_sv2v` and `convert_sv_string_yosys_native` (with
  safe `-noassert -noassume -norestrict` defaults).
- (mod) `tests/unit/test_formal_equivalence.py` — appended 7 new
  test classes (30 tests) under `TestB3B*`. Pre-B3B suite untouched.
- (new) `runs/b3b_sv_integration/RESULTS.md`
- (new) `runs/b3b_sv_integration/results/results.json`
- (new) `runs/b3b_sv_integration/artifacts/{construct_support_matrix,unsafe_constructs,conversion_paths,semantic_risk_events,runtime_summary}.csv`
- (new) `runs/b3b_sv_integration/artifacts/{reproducibility_report,claim_boundaries}.md`
- (new) `runs/b3b_sv_integration/run_eval.py`
- (new) `runs/b3b_sv_integration/prompts/next_prompt.md`
- (mod) `docs/B9_FEC_SOUNDNESS_AUDIT.md` — appended B3B section.

## Commands run

```
python -m pytest tests/unit/test_formal_equivalence.py -q   # 170 passed
python runs/b3b_sv_integration/run_eval.py                  # eval suite
```

## Tests run

- pytest, 170 of 170 passed (140 pre-existing + 30 new B3B)
- evaluation suite (`run_eval.py`):
  - 7 identity runs (all EQUIVALENT)
  - 7 mutation runs (6 NOT_EQUIVALENT, 1 ERROR — no false EQUIV)
  - 6 unsafe-construct runs (all ERROR with deny-list reason)
  - 4 real-RTL runs (3 identity EQUIVALENT, 1 mutation NOT_EQUIV)
  - 18 reproducibility runs (3 cases × 3 runs × 2 categories)

## Blockers

- `sv2v` binary not installed on this machine. The auto-path
  fallback (yosys-native -sv) covers the safe subset; sv2v is needed
  for the broader cohort (packages, interfaces, ibex).

## Next prompt

See `prompts/next_prompt.md`. Summary: install sv2v in CI, add the
ibex-class integration suite, expand the safe-subset definition to
cover packages/interfaces (now mediated by sv2v rather than refused),
and measure false-EQUIVALENT rate on the broader cohort.

## Product-readiness verdict

**Safe-subset SystemVerilog: product-ready.** All 8 CLAUDE.md §5 gates
satisfied for the documented safe subset. Full SystemVerilog (packages,
interfaces, modports) remains **not product-ready** and is refused
honestly.
