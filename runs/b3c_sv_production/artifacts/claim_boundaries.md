# B3C — Claim boundaries

## What B3C claims

1. With `sv2v` installed, the FEC engine accepts the following
   production SystemVerilog constructs via the sv2v lowering path:
   - `package ... endpackage`
   - `import pkg::*` package imports
   - `interface ... endinterface` + `modport`
   - all B3B safe-subset constructs (logic, typedef enum,
     always_ff, always_comb, generate, unique case, packed
     structs, localparam).

2. The B9 soundness contract is preserved end-to-end:
   - false_equivalent_count = 0 (target: 0)
   - false_not_equivalent_count = 0 (target: 0)
   - All identity/mutation tests on the production-SV cohort,
     and the ibex_alu real-RTL identity + ALU-encoding mutation,
     respect the contract.

3. The yosys-native `-sv` frontend still REFUSES the sv2v-required
   constructs (packages, interfaces, modports) — that path was
   the source of the original R02/R03 false-EQUIVALENT shape.
   sv2v is the only safe lowering channel for those constructs.

4. The hard-unsafe constructs (classes, foreach, streaming
   operators) remain refused on EVERY frontend, including sv2v.
   These are non-synthesizable or carry semantic drift across
   frontends.

5. `\`include` resolution is mediated by `include_dirs`. A
   missing include is REFUSED with status=ERROR — never silently
   stripped (R10 protection).

## What B3C does NOT claim

- Soundness for SystemVerilog features outside the documented
  cohort (e.g. clocking blocks, dynamic arrays, randomization,
  covergroups, `default disable iff`). Many will trip sv2v
  itself and surface as ERROR; others may pass through with
  silent semantic loss. They are NOT in the supported set.

- Soundness on larger real-world designs beyond ibex_alu.
  ibex_alu (1.4 kLoC) is one representative; broader
  coverage (ibex_core, ibex_id_stage, multdiv) is deferred
  to B3D.

- Whole-system equivalence (multi-module hierarchies with
  blackboxes, interconnect, memories). The current engine is
  module-scoped; multi-module equiv with blackboxing is a
  separate workstream (B5+).

## Runtime ceiling

- ibex_alu identity p95: 3.13 s (target: ≤ 90 s).
- Overall runtime mean: 0.207 s, p95: 2.669 s.
- On any timeout the contract is: status=UNDETERMINED, never
  EQUIVALENT. This is enforced by the engine's auto-method
  fallback (B9 dominant).