# B3 SystemVerilog — Claim Boundaries

Per docs/TESTING_RULES.md and CLAUDE.md §5: every audit must declare what
works, what does not work, and what is unknown. Numbers below are
traceable to runs/b3_sv_audit/results/*.json and artifacts/*.csv.

## What works (proof-backed)

- `foundation/dialect_detector.py` classifies SV vs V2001 by content, not
  extension. Verified by classifying 5 ibex `.sv` files and 5 FSM `.sv`
  files; all 10 reported `dialect=systemverilog` with sensible feature
  lists (artifacts/real_rtl_targets.csv).
- Yosys 0.62 `read_verilog -sv` parses 10/12 of the audit's individual SV
  constructs (artifacts/construct_matrix.csv).
- Yosys 0.62 `read_verilog -sv -formal` accepts `assert (...)` statements
  in 1/1 tested module.
- Yosys-native conversion path (read_verilog -sv ; write_verilog) handles
  10/12 audit constructs end-to-end into FEC EQUIVALENT under identical
  gold==gate input (runs/b3_sv_audit/results/yosys_converter_results.json).
- **Soundness verified on the lossy conversion path**: 0/9 false EQUIVALENT
  across mutation pairs run through Yosys-as-converter
  (runs/b3_sv_audit/results/yosys_converter_mutation_results.json). All 9
  mutations were either correctly identified as NOT_EQUIVALENT (7) or
  honestly returned UNDETERMINED (2). The B9 contract held.

## What does not work (proof-backed)

- **The product FEC engine itself does not handle SV**. 12/12 SV snippets
  passed to `formal_equivalence_check()` return FECStatus.ERROR at the
  `read_verilog` step (runs/b3_sv_audit/results/fec_sv_results.json).
- **`sv2v` binary is not installed.** `which sv2v` returns "not found".
  `foundation/sv_converter.py:sv2v_available()` returns False.
- **Yosys-native `-sv` cannot parse SV packages or imports.** c11 PARSE_FAIL
  on both `-sv` and `-sv -formal`; ibex_alu.sv FAIL on `TOK_PACKAGESEP`
  (artifacts/construct_matrix.csv, real_rtl_targets.csv).
- **Yosys-native `-sv` silently mis-elaborates interfaces.** c12_interface
  "PASS" emits a warning that `b.valid`/`b.data` are implicitly declared;
  the written-back V file (inspected) shows `bus_if` as an empty module
  and producer/consumer with floating, disconnected wires. This is the
  shape of a false-EQUIVALENT bug — though under the B9 contract our run
  yielded UNDETERMINED instead.
- **No `+incdir` API.** 3/5 ibex modules fail with `Can't open include
  file 'prim_assert.sv'`; FEC has no way to accept include directories.
- **Zero SV coverage in unit tests.** `tests/unit/test_formal_equivalence.py`
  has 140 tests and none exercise `logic`, `always_ff`, `typedef`, etc.
- **`always_ff` with async reset can fail Yosys-as-converter pipeline.**
  c03 (`if (!rst_n) q <= 8'h00`) failed conversion when mutated under
  the `proc/opt_clean` path. Symptom is conversion-stage, not soundness.

## What is unknown (out of scope for B3A)

- Whether sv2v, when installed, would correctly elaborate ibex (packages,
  modports, `prim_assert`) end-to-end. Not tested — sv2v not installed.
- Whether `yosys-slang` plugin would close the package/import gap. Not
  tested — plugin not installed.
- Quantitative false-EQUIVALENT rate on real production SV
  (ibex/cv32e40p/sv_picorv32). Sample size in this audit is 5 ibex modules
  and 12 hand-written constructs — too small to publish a rate.
- Runtime characteristics at production scale. Audit constructs are
  ≤220 LoC; ibex modules range to 1.4kLoC and were not exercised through
  FEC.

## Out-of-scope (per task brief, do not measure here)

- CLI / GitHub Action / AI repair / workflow memory / KG / dashboard /
  orchestration / UX work. B3A is audit + plan only.

## Product-readiness verdict

**NOT product-ready.** Justification:

1. No SV path through `formal_equivalence_check` works on any tested SV
   input.
2. sv2v hard dependency is unenforced and unavailable on this machine.
3. The closest fallback (Yosys-native -sv) silently mis-elaborates
   interfaces — a shape that, while the audit run produced UNDETERMINED,
   would in principle yield false EQUIVALENT under structural matching.
4. Zero SV regression tests guard the engine.

## What would flip this to "product-ready"

Per CLAUDE.md §5, all 8 of: unit tests, integration tests, real RTL,
negative case, mean+p95 runtime, failure-mode docs, JSON artifact,
explicit claim boundaries. B3A delivers items 3-8 partially; B3B must
deliver the engine-level wiring, plus unit and integration tests, plus
mutation soundness on real RTL.
