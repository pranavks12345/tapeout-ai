# B3 SystemVerilog Readiness Assessment

## Top-level verdict

**NOT product-ready for formal-first SystemVerilog FEC.**

Two layers of "support" coexist in this repo and they are disconnected:

| Layer | Status |
| ----- | ------ |
| `shared/formal_equivalence.py` (the product FEC engine) | **No SV support.** Accepts raw RTL strings, hands them straight to `read_verilog` without `-sv`, errors on every `logic` keyword. |
| `foundation/sv_converter.py` + `foundation/dialect_detector.py` | SV→V conversion shim and content-based dialect classifier exist but are only invoked by the **legacy** `foundation_orchestrator` (pre-pivot scaffolding per CLAUDE.md §6). |
| `sv2v` binary | **Not installed** on this machine; `sv2v_available()` returns False. `convert_sv_to_v` returns an error result instead of falling back. |
| Yosys `read_verilog -sv` | Present (Yosys 0.62). Handles a useful SV subset; silently mis-elaborates interfaces; cannot parse packages. |

## What parsing/conversion path actually exists for FEC today

```
formal_equivalence_check(gold_code, gate_code)
    -> writes gold.v, gate.v to /tmp
    -> yosys read_verilog (NO -sv, NO sv2v call)
    -> ERROR on every SV file (logic, always_ff, typedef, ...)
```

There is **no** path from a user calling `formal_equivalence_check` with SV
to a successful FEC verdict. Every `runs/b3_sv_audit/results/fec_sv_results.json`
entry confirms this: 12/12 SV snippets → status `ERROR` at the
`read_verilog` step.

The orchestrator-level conversion (`foundation_orchestrator.py:154`) only
runs when callers go through the legacy pipeline path. That path is not
the product surface and CLAUDE.md §6 marks `foundation/` as pre-pivot.

## What works (proof-backed)

- **Yosys-native `-sv` mode on synthetic FSM-style SV**: 5/5 FSM benchmark
  `.sv` files parse cleanly under `read_verilog -sv` (artifacts/real_rtl_targets.csv).
- **Yosys-native `-sv` on 10/12 audit constructs**: `logic`, `always_comb`,
  `always_ff`, `typedef enum`, `packed struct`, `localparam`, `generate`,
  `unique case`, multidim array, `assert` (with `-formal`). Source:
  artifacts/construct_matrix.csv.
- **Soundness is preserved under the lossy Yosys-converter fallback**: across
  9 mutation pairs in run_yosys_converter_mutation.py, FALSE_EQUIVALENT = 0/9.
  Honest UNDETERMINED on c10/c12, NOT_EQUIVALENT on the 7 simpler cases.
  B9 contract holds.
- **Content-based dialect detector** (`foundation/dialect_detector.py`):
  classifies SV vs V2001 by feature usage, not file extension — correct
  approach. Detected SV features on all 5 real ibex files.

## What is incomplete / broken

- **FEC engine has zero SV awareness.** No `-sv`, no sv2v, no `+incdir`.
- **sv2v not installed and no graceful degradation.** `convert_sv_to_v`
  returns `success=False, error="sv2v is not installed"`; the orchestrator
  falls through to handing the original SV file to the parser, which then
  errors. No fallback to Yosys-native `-sv`.
- **Interfaces silently mis-elaborate.** Yosys-native produces empty `bus_if`
  module with disconnected `\b.data`/`\b.valid` wires (smoking gun in
  the temp file inspected during the audit). The producer and consumer
  in c12 do not share interconnect after conversion.
- **Package / import parsing fails entirely.** Yosys-native `-sv` cannot
  parse `package … endpackage` or `import pkg::*`. Blocks 4/5 of the
  sampled ibex production RTL.
- **`+incdir` / `include` handling absent at FEC level.** `prim_assert.sv`
  cannot be resolved for ibex modules; FEC has no API to pass include dirs.
- **No SV unit tests.** `tests/unit/test_formal_equivalence.py` has 140
  test methods, zero of which exercise SV constructs or sv2v.

## Real-RTL bound

Sampled targets (artifacts/real_rtl_targets.csv):

| Category | Total | yosys -sv PASS | WARN | FAIL |
| -------- | -----:| --------------:| ----:| ----:|
| FSM benchmark `.sv` | 5 | 5 | 0 | 0 |
| ibex RTL `.sv`      | 5 | 0 | 1 | 4 |

Production SV (ibex) is **not parseable by Yosys-native -sv** without
package and include support. This bounds the current ceiling at "synthetic
FSM-style SV" until a real SV elaborator is integrated.

## "Parses" vs "safe formal-first support"

The audit deliberately separates these two:

| Construct | Yosys-native parses? | Safe for formal-first FEC? |
| --------- | -------------------- | --------------------------- |
| logic, always_comb/_ff, typedef enum, packed struct, localparam, generate, unique case, multidim array | YES | YES (under B9-contract demotion — UNDETERMINED acceptable) |
| assert/assume property | YES (with -formal) | YES for FEC, NO for property-aware repair until property flow exists |
| interface / modport | YES (but lossy) | **NO** — silent semantic loss is precisely the false-EQUIVALENT shape |
| package / import | NO | N/A — out of scope until sv2v or yosys-slang |
| classes / foreach / OOP | NO | N/A — not synthesizable, never in scope |

The conservative product rule: **only the rows where both columns say
YES are safely covered today**, and even those are only reached via a
path that the FEC engine does not currently take.

## Minimum required for production-grade SV support

1. **A real SV elaborator wired into the FEC engine** (not just the
   legacy orchestrator). Options ranked by deliverability:
   - sv2v as a hard dependency (CI install + brew install + GitHub Action package step). Smallest delta. Loses interfaces it cannot lower without help.
   - Yosys-native `-sv` as a *degraded* fallback when sv2v absent. Honest
     "UNDETERMINED" verdict for unsupported constructs is preferable to error.
   - yosys-slang plugin (slang-backed) — best fidelity, requires Yosys
     rebuild.
2. **Frontend selection logic** that is content-aware and decides:
   sv2v ↔ yosys-native ↔ ERROR. The dialect detector already exists;
   route it.
3. **`+incdir` and `+define+` API surface** on `formal_equivalence_check`.
   Currently `define_macros` accepts only flat macros; `+incdir` is absent.
4. **Hard refusal on interfaces / packages until a real elaborator** is
   present. Either error explicitly or return UNDETERMINED with reason —
   never silently flatten.
5. **At least one ibex-style real RTL benchmark** exercising packages,
   imports, +incdir end to end in a mutation-test eval (see B3B plan).
6. **Mutation/soundness eval on real SV**, with the B9 contract surfacing
   UNDETERMINED for any case where the frontend is degraded.

## Risk that the work is dropped on the floor without B3B

The current scaffolding silently encourages a future contributor to "just
call the orchestrator" and trust that SV is handled. It is not. Without
B3B, the audit recommendation is to either (a) implement B3B, or (b)
delete the foundation-layer SV stubs so the absence of support is honest.
