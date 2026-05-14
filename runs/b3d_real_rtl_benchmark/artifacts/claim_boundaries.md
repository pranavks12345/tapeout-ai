# B3D — Claim boundaries

## What B3D claims

1. Across 8 benchmark modules and 12 behavior-changing mutations spanning 10 mutation families, the FEC engine preserved a 0.0 false-equivalent rate on every run.

2. The cohort spans real ibex production RTL (ibex_alu, ibex_counter, ibex_register_file_ff), one redacted real subset of an OpenTitan primitive (prim_arbiter_fixed_subset), one real-inspired canonical pattern (uart_tx), and three synthetic SV designs (simple_fsm, simple_fifo, register_file).

3. The engine fails closed under the B9 contract:
   - Mutations on production-grade RTL surface as NOT_EQUIVALENT.
   - Where the mutated design fails synthesis (e.g. an async-reset block whose else branch is not constant), the engine returns ERROR rather than EQUIVALENT.
   - Identity never returns NOT_EQUIVALENT on this cohort.

4. The auto frontend routes every SV module through sv2v (the B3C-chosen lowering). No false EQUIVALENT under the sv2v path.

5. Runtime ceiling: p95 over identity + mutation runs is 27.77 s (target: ≤ 90 s).

## What B3D does NOT claim

- Full SystemVerilog production support. The cohort does not exercise clocking blocks, dynamic arrays, covergroups, randomization, user-defined classes, foreach loops, streaming concatenation, or interface arrays — all of which remain on the deny-list (refused on every frontend).

- Whole-system equivalence. Every module is checked in isolation. Multi-module hierarchical equivalence with blackboxes, memories, and interconnect is a separate workstream (B5+).

- Soundness on real RTL beyond the listed cohort. ibex_decoder, ibex_id_stage, ibex_multdiv_fast, full picorv32, and similar designs are NOT in scope and any claim about them needs its own run log.

- A 0-false-equivalent rate at scale. With only 12 mutations across 8 modules, this is a soundness floor — not a statistical guarantee.

## Disallowed marketing claim

> "TapeOut AI fully supports production SystemVerilog."

This claim is NOT supported by the B3D evidence and must not be made.