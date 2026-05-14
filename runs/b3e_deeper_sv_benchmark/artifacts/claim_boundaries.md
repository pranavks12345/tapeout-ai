# B3E — Claim boundaries

## What B3E claims

1. Across 12 benchmark modules and 24 behavior-changing mutations spanning 10 mutation families, the FEC engine preserved a 0.0 false-equivalent rate across all 5 reproducibility-soak passes.

2. 10 semantic-loss trap cases (interface flatten, missing package, undefined package symbol, unresolved include, hard-deny constructs class/foreach/streaming, unsafe yosys-native acceptance) each produced ERROR — none produced EQUIVALENT.

3. The cohort spans real ibex production RTL (ibex_alu, ibex_counter, ibex_register_file_ff), four real_subset redactions (prim_arbiter_fixed_subset, ibex_branch_predict_subset, ibex_fetch_fifo_subset, ibex_csr_subset — assertion shims stripped, synthesizable RTL byte-identical to upstream), one real_inspired canonical UART, and four synthetic SV designs.

4. Mutation families exercised on real/real_subset modules: ['assignment_target_flip', 'bit_slice_flip', 'branch_condition_flip', 'case_arm_swap', 'comparison_flip', 'constant_flip', 'enable_signal_flip', 'operator_flip', 'reset_polarity_flip', 'state_transition_flip'] — 10 distinct families (target ≥ 5).

5. The B9 contract is preserved on every pass: bounded BMC success alone never implies forever-equivalence, and the engine fails closed (ERROR / UNDETERMINED) whenever a frontend cannot safely elaborate an input.

6. Runtime ceiling on the canonical pass: p95 = 21.25 s (target: ≤ 90 s), max = 35.21 s (target: ≤ 120 s if possible).

## What B3E does NOT claim

- Full SystemVerilog production support. Clocking blocks, dynamic arrays, covergroups, randomization, user-defined classes, foreach loops, streaming concatenation, interface arrays, and modport-arity polymorphism remain on the deny-list (refused on every frontend) — see trap suite.

- Whole-system equivalence. Every module is checked in isolation. Multi-module hierarchical equivalence with blackboxes, memories, and interconnect is the B5+ workstream.

- Soundness on real RTL beyond the listed cohort. ibex_decoder, ibex_id_stage, ibex_multdiv_fast, ibex_controller, full picorv32, and similar designs are NOT in scope. Any claim about them needs its own run log.

- A statistical 0-false-equivalent guarantee. With 24 mutations + 10 traps across 12 modules, this is a soundness floor — not a stat-significant rate.

- Coverage of the construct-support matrix beyond the listed constructs. Any new construct not in the matrix MUST get its own targeted trap before being claimed as supported.

## Disallowed marketing claims

> "TapeOut AI fully supports production SystemVerilog."

> "TapeOut AI works on the full ibex / picorv32 / OpenTitan design."

These claims are NOT supported by the B3E evidence and must not be made.