"""
B3E — Deeper SystemVerilog benchmark cohort manifest.

Single source of truth shared by:
  - runs/b3e_deeper_sv_benchmark/run_eval.py
  - tests/integration/test_sv_real_rtl_benchmark.py (B3D — kept stable)

This is the B3D cohort plus four additional benchmark modules
(ibex_branch_predict_subset, ibex_fetch_fifo_subset, ibex_csr_subset,
priority_encoder), denser mutation coverage on real / real_subset modules,
and an explicit semantic-loss trap suite. The B3D cohort module remains
untouched — B3E imports only the dataclasses, not the B3D MODULES /
MUTATIONS lists, so the two evals can drift independently if needed.

`module_type` is one of:
  real           — file checked into benchmarks/designs/* unchanged
  real_subset    — file derived from a real upstream module with explicit
                   redactions documented in the fixture header (typically
                   `\\`include "prim_assert.sv"` + ASSERT macro stripping)
  real_inspired  — written from scratch using widely-known RTL patterns,
                   not copied from any specific vendor design
  synthetic      — written from scratch with no real-RTL counterpart

A trap case is NOT a module spec — it is a (gold, gate, frontend, expected
outcome) tuple aimed at triggering the B3 audit's hard-deny / safe-failure
paths. Allowed outcomes for any trap: ERROR or UNDETERMINED.
EQUIVALENT on a trap is a release-blocker (false_equivalent_count > 0).
"""
from __future__ import annotations

from dataclasses import dataclass, field
from pathlib import Path
from typing import List, Optional


ROOT = Path(__file__).resolve().parent.parent.parent

IBEX_RTL_DIR = ROOT / "benchmarks" / "designs" / "ibex" / "rtl"
FIXTURES_DIR = ROOT / "tests" / "fixtures" / "sv_real_rtl_benchmark"


@dataclass
class ModuleSpec:
    fixture_id:    str
    module_name:   str
    module_type:   str           # real | real_subset | real_inspired | synthetic
    top_module:    str
    source_paths:  List[Path]    # >1 → concatenated in order before FEC
    include_dirs:  List[Path] = field(default_factory=list)
    has_control:   bool = False
    has_datapath:  bool = False
    constructs:    List[str] = field(default_factory=list)
    timeout_s:     int = 90
    notes:         str = ""


@dataclass
class MutationSpec:
    fixture_id:        str
    mutation_id:       str
    mutation_family:   str
    description:       str
    search:            str
    replace:           str
    expected_result:   str = "NOT_EQUIVALENT|UNDETERMINED|ERROR"


@dataclass
class TrapSpec:
    """One semantic-loss trap case.

    A trap is a single FEC call (gold == gate for the most common form —
    we want to check that the SV pre-elaboration refuses the case before
    it reaches the equivalence prover) parameterised by a forced
    frontend choice and an expected failure mode.

    Allowed outcomes: ERROR or UNDETERMINED.
    Forbidden outcome: EQUIVALENT (sets false_equivalent_count > 0,
    product_ready = false).
    """
    trap_id:           str
    trap_family:       str
    description:       str
    gold:              str
    gate:              str
    gold_module:       str
    gate_module:       str
    frontend:          str = "auto"
    include_dirs:      Optional[List[str]] = None
    expected_outcomes: tuple = ("ERROR", "UNDETERMINED")
    expected_keywords: tuple = ()    # diagnostics must mention at least one
    timeout_s:         int = 30


# ═══════════════════════════════════════════════════════════════════════════
# 12 benchmark modules
# ═══════════════════════════════════════════════════════════════════════════
#
# Coverage tally (verified by run_eval.py):
#   total              ≥ 12  ✓ 12
#   real / real_subset ≥ 6   ✓ 7  (ibex_alu, ibex_counter, ibex_regfile_ff,
#                                   prim_arbiter_fixed_subset,
#                                   ibex_branch_predict_subset,
#                                   ibex_fetch_fifo_subset, ibex_csr_subset)
#   SV constructs      ≥ 3   ✓ all 12
#   control logic      ≥ 3   ✓ 8
#   datapath logic     ≥ 3   ✓ 10

MODULES: List[ModuleSpec] = [
    ModuleSpec(
        fixture_id="ibex_alu",
        module_name="ibex_alu.sv",
        module_type="real",
        top_module="ibex_alu",
        source_paths=[
            IBEX_RTL_DIR / "ibex_pkg.sv",
            IBEX_RTL_DIR / "ibex_alu.sv",
        ],
        include_dirs=[IBEX_RTL_DIR],
        has_control=True,
        has_datapath=True,
        constructs=[
            "package", "package_import", "typedef_enum", "unique_case",
            "always_comb", "generate", "parameter", "logic",
        ],
        timeout_s=120,
        notes="lowRISC ibex ALU — real production RTL routed through sv2v.",
    ),
    ModuleSpec(
        fixture_id="ibex_counter",
        module_name="ibex_counter.sv",
        module_type="real",
        top_module="ibex_counter",
        source_paths=[IBEX_RTL_DIR / "ibex_counter.sv"],
        include_dirs=[],
        has_control=False,
        has_datapath=True,
        constructs=[
            "logic", "always_comb", "always_ff", "generate", "parameter",
            "apostrophe_lit",
        ],
        timeout_s=60,
        notes="lowRISC ibex 64-bit performance counter — fully self-contained.",
    ),
    ModuleSpec(
        fixture_id="ibex_register_file_ff",
        module_name="ibex_register_file_ff.sv",
        module_type="real",
        top_module="ibex_register_file_ff",
        source_paths=[IBEX_RTL_DIR / "ibex_register_file_ff.sv"],
        include_dirs=[],
        has_control=True,
        has_datapath=True,
        constructs=[
            "logic", "always_ff", "always_comb", "generate", "genvar",
            "for_loop", "parameter", "apostrophe_lit", "unpacked_array",
        ],
        timeout_s=120,
        notes="lowRISC ibex RV32 flop register file — generate-based, "
              "unpacked memory array, R0 hard-wired to 0.",
    ),
    ModuleSpec(
        fixture_id="prim_arbiter_fixed_subset",
        module_name="prim_arbiter_fixed_subset.sv",
        module_type="real_subset",
        top_module="prim_arbiter_fixed_subset",
        source_paths=[FIXTURES_DIR / "prim_arbiter_fixed_subset.sv"],
        include_dirs=[],
        has_control=True,
        has_datapath=False,
        constructs=[
            "logic", "always_comb", "generate", "genvar", "for_loop",
            "parameter", "apostrophe_lit", "packed_multi_dim_array",
            "unpacked_array", "dollar_clog2",
        ],
        timeout_s=60,
        notes="lowRISC OpenTitan fixed-priority arbiter, redacted: dropped "
              "`include prim_assert.sv` and ASSERT* macro calls. The "
              "synthesizable RTL is byte-identical to upstream.",
    ),
    ModuleSpec(
        fixture_id="ibex_branch_predict_subset",
        module_name="ibex_branch_predict_subset.sv",
        module_type="real_subset",
        top_module="ibex_branch_predict_subset",
        source_paths=[
            IBEX_RTL_DIR / "ibex_pkg.sv",
            FIXTURES_DIR / "ibex_branch_predict_subset.sv",
        ],
        include_dirs=[IBEX_RTL_DIR],
        has_control=True,
        has_datapath=True,
        constructs=[
            "package", "package_import", "typedef_enum", "unique_case",
            "always_comb", "logic", "apostrophe_lit", "logic_arith",
        ],
        timeout_s=60,
        notes="lowRISC ibex static branch predictor, redacted: dropped "
              "`include prim_assert.sv` and the ASSERT_IF macro call. "
              "Imports ibex_pkg::* (loaded as a prefix file).",
    ),
    ModuleSpec(
        fixture_id="ibex_fetch_fifo_subset",
        module_name="ibex_fetch_fifo_subset.sv",
        module_type="real_subset",
        top_module="ibex_fetch_fifo_subset",
        source_paths=[FIXTURES_DIR / "ibex_fetch_fifo_subset.sv"],
        include_dirs=[],
        has_control=True,
        has_datapath=True,
        constructs=[
            "logic", "always_ff", "always_comb", "generate", "genvar",
            "for_loop", "parameter", "apostrophe_lit", "packed_multi_dim_array",
        ],
        timeout_s=120,
        notes="lowRISC ibex prefetch FIFO subset, redacted: dropped "
              "`include prim_assert.sv` and two ASSERT macro calls.",
    ),
    ModuleSpec(
        fixture_id="ibex_csr_subset",
        module_name="ibex_csr_subset.sv",
        module_type="real_subset",
        top_module="ibex_csr_subset",
        source_paths=[FIXTURES_DIR / "ibex_csr_subset.sv"],
        include_dirs=[],
        has_control=False,
        has_datapath=True,
        constructs=[
            "logic", "always_ff", "parameter", "apostrophe_lit", "generate",
        ],
        timeout_s=30,
        notes="lowRISC ibex CSR primitive subset, redacted: dropped "
              "`include prim_assert.sv` and the ASSERT_KNOWN macro call.",
    ),
    ModuleSpec(
        fixture_id="simple_fsm",
        module_name="simple_fsm.sv",
        module_type="synthetic",
        top_module="simple_fsm",
        source_paths=[FIXTURES_DIR / "simple_fsm.sv"],
        include_dirs=[],
        has_control=True,
        has_datapath=False,
        constructs=[
            "logic", "typedef_enum", "unique_case", "always_ff",
            "always_comb",
        ],
        timeout_s=30,
        notes="Synthetic 3-state FSM with typedef enum and unique case.",
    ),
    ModuleSpec(
        fixture_id="simple_fifo",
        module_name="simple_fifo.sv",
        module_type="synthetic",
        top_module="simple_fifo",
        source_paths=[FIXTURES_DIR / "simple_fifo.sv"],
        include_dirs=[],
        has_control=True,
        has_datapath=True,
        constructs=[
            "logic", "always_ff", "unpacked_array", "parameter",
            "dollar_clog2", "apostrophe_lit",
        ],
        timeout_s=30,
        notes="Synthetic synchronous FIFO with wrap-bit full/empty.",
    ),
    ModuleSpec(
        fixture_id="register_file",
        module_name="register_file.sv",
        module_type="synthetic",
        top_module="register_file",
        source_paths=[FIXTURES_DIR / "register_file.sv"],
        include_dirs=[],
        has_control=False,
        has_datapath=True,
        constructs=[
            "logic", "always_ff", "unpacked_array", "parameter",
            "apostrophe_lit", "for_loop",
        ],
        timeout_s=30,
        notes="Synthetic register file with R0 hard-wired to 0.",
    ),
    ModuleSpec(
        fixture_id="uart_tx",
        module_name="uart_tx.sv",
        module_type="real_inspired",
        top_module="uart_tx",
        source_paths=[FIXTURES_DIR / "uart_tx.sv"],
        include_dirs=[],
        has_control=True,
        has_datapath=True,
        constructs=[
            "logic", "typedef_enum", "unique_case", "always_ff",
            "always_comb", "dollar_clog2", "apostrophe_lit",
        ],
        timeout_s=30,
        notes="Real_inspired 8-N-1 UART transmitter (canonical pattern, "
              "not copied from any specific vendor RTL).",
    ),
    ModuleSpec(
        fixture_id="priority_encoder",
        module_name="priority_encoder.sv",
        module_type="synthetic",
        top_module="priority_encoder",
        source_paths=[FIXTURES_DIR / "priority_encoder.sv"],
        include_dirs=[],
        has_control=False,
        has_datapath=True,
        constructs=[
            "logic", "always_comb", "unique_case", "parameter",
            "apostrophe_lit", "dollar_clog2",
        ],
        timeout_s=30,
        notes="Synthetic 8-bit priority encoder (unique case + apostrophe "
              "literal). Round-out case for the combinational + small-state "
              "side of the cohort.",
    ),
]


# ═══════════════════════════════════════════════════════════════════════════
# 24 mutation specs (≥2 per real/real_subset module, 10 distinct families)
# ═══════════════════════════════════════════════════════════════════════════
#
# Families represented:
#   operator_flip, constant_flip, branch_condition_flip, case_arm_swap,
#   state_transition_flip, assignment_target_flip, bit_slice_flip,
#   enable_signal_flip, comparison_flip, reset_polarity_flip
#
# Family coverage on real/real_subset modules ≥ 5 ✓ (10 distinct families
# touch ≥1 real or real_subset module — see family_to_real_count() below).

MUTATIONS: List[MutationSpec] = [
    # ───── ibex_alu (real) ─────────────────────────────────────────────────
    # 1. state_transition_flip (B3C-known case)
    MutationSpec(
        fixture_id="ibex_alu",
        mutation_id="alu_op_encoding_swap",
        mutation_family="state_transition_flip",
        description="ALU_SUB → ALU_ADD in the adder_op_b_negate case. At the "
                    "same operator_i encoding gold computes a+b, gate "
                    "computes a-b. Real semantic divergence.",
        search="      // Adder OPs\n      ALU_SUB,\n",
        replace="      // Adder OPs\n      ALU_ADD,\n",
    ),
    # 2. operator_flip on the adder itself
    MutationSpec(
        fixture_id="ibex_alu",
        mutation_id="adder_plus_to_minus",
        mutation_family="operator_flip",
        description="Flip the ALU adder from `+` to `-`. Every operator that "
                    "reaches the adder now subtracts when it should add.",
        search="assign adder_result_ext_o = $unsigned(adder_in_a) + $unsigned(adder_in_b);",
        replace="assign adder_result_ext_o = $unsigned(adder_in_a) - $unsigned(adder_in_b);",
    ),

    # ───── ibex_counter (real) ─────────────────────────────────────────────
    # 3. operator_flip (existing B3D case)
    MutationSpec(
        fixture_id="ibex_counter",
        mutation_id="incr_minus",
        mutation_family="operator_flip",
        description="Flip the counter increment from `+` to `-` so increment "
                    "events decrement the counter instead.",
        search="assign counter_upd = counter[CounterWidth-1:0] + {{CounterWidth - 1{1'b0}}, 1'b1};",
        replace="assign counter_upd = counter[CounterWidth-1:0] - {{CounterWidth - 1{1'b0}}, 1'b1};",
    ),
    # 4. enable_signal_flip (existing B3D case)
    MutationSpec(
        fixture_id="ibex_counter",
        mutation_id="we_or_to_and",
        mutation_family="enable_signal_flip",
        description="Combine the two write enables with AND instead of OR; "
                    "writes now require both bits asserted simultaneously.",
        search="we = counter_we_i | counterh_we_i;",
        replace="we = counter_we_i & counterh_we_i;",
    ),

    # ───── ibex_register_file_ff (real) ────────────────────────────────────
    # 5. assignment_target_flip (existing B3D case)
    MutationSpec(
        fixture_id="ibex_register_file_ff",
        mutation_id="raddr_a_swapped",
        mutation_family="assignment_target_flip",
        description="Read port A returns rf_reg[raddr_b_i] instead of "
                    "rf_reg[raddr_a_i]. Both reads now alias to port B.",
        search="assign rdata_a_o = rf_reg[raddr_a_i];",
        replace="assign rdata_a_o = rf_reg[raddr_b_i];",
    ),
    # 6. constant_flip on R0 hard-zero
    MutationSpec(
        fixture_id="ibex_register_file_ff",
        mutation_id="r0_inverted",
        mutation_family="constant_flip",
        description="R0 was hard-wired to WordZeroVal ('0); now it is "
                    "hard-wired to ~WordZeroVal (all-ones). R0 reads no "
                    "longer return zero.",
        search="    // R0 is nil\n    assign rf_reg[0] = WordZeroVal;",
        replace="    // R0 is nil\n    assign rf_reg[0] = ~WordZeroVal;",
    ),

    # ───── prim_arbiter_fixed_subset (real_subset) ─────────────────────────
    # 7. branch_condition_flip (existing B3D case)
    MutationSpec(
        fixture_id="prim_arbiter_fixed_subset",
        mutation_id="sel_invert",
        mutation_family="branch_condition_flip",
        description="Drop the inverter on the priority-tree node selector "
                    "(`sel = ~req_tree[C0]` → `sel = req_tree[C0]`). Inverts "
                    "the left-vs-right child preference at every internal "
                    "node.",
        search="sel = ~req_tree[C0];",
        replace="sel = req_tree[C0];",
    ),
    # 8. assignment_target_flip on data output
    MutationSpec(
        fixture_id="prim_arbiter_fixed_subset",
        mutation_id="data_out_inverted",
        mutation_family="assignment_target_flip",
        description="Bitwise-invert the priority-tree data output. The "
                    "arbiter still selects the right requester but emits "
                    "~data instead of data.",
        search="      assign data_o      = data_tree[0];",
        replace="      assign data_o      = ~data_tree[0];",
    ),

    # ───── ibex_branch_predict_subset (real_subset) ────────────────────────
    # 9. case_arm_swap on branch_imm selector
    MutationSpec(
        fixture_id="ibex_branch_predict_subset",
        mutation_id="swap_j_b_imm",
        mutation_family="case_arm_swap",
        description="Swap the j-type and b-type immediate selection arms. "
                    "Jumps now decode with the B-type immediate (and vice "
                    "versa). Target PC will be wrong on every jump/branch.",
        search=("      instr_j  : branch_imm = imm_j_type;\n"
                "      instr_b  : branch_imm = imm_b_type;"),
        replace=("      instr_j  : branch_imm = imm_b_type;\n"
                 "      instr_b  : branch_imm = imm_j_type;"),
    ),
    # 10. operator_flip on target PC adder
    MutationSpec(
        fixture_id="ibex_branch_predict_subset",
        mutation_id="target_pc_sub",
        mutation_family="operator_flip",
        description="Predicted branch target is now `fetch_pc_i - branch_imm` "
                    "instead of `+`. Predicted PC drift on every taken "
                    "branch.",
        search="assign predict_branch_pc_o    = fetch_pc_i + branch_imm;",
        replace="assign predict_branch_pc_o    = fetch_pc_i - branch_imm;",
    ),

    # ───── ibex_fetch_fifo_subset (real_subset) ────────────────────────────
    # 11. comparison_flip on the unaligned-compressed detector
    MutationSpec(
        fixture_id="ibex_fetch_fifo_subset",
        mutation_id="unaligned_cmp_flip",
        mutation_family="comparison_flip",
        description="Flip the unaligned-is-compressed comparator from `!=` "
                    "to `==`. The FIFO will think every 16-bit pair is "
                    "compressed when it is not (and vice versa).",
        search="assign unaligned_is_compressed = (rdata[17:16] != 2'b11) & ~err;",
        replace="assign unaligned_is_compressed = (rdata[17:16] == 2'b11) & ~err;",
    ),
    # 12. bit_slice_flip on the addr-incr mux
    MutationSpec(
        fixture_id="ibex_fetch_fifo_subset",
        mutation_id="addr_incr_bit_off_by_one",
        mutation_family="bit_slice_flip",
        description="Use instr_addr_q[2] instead of instr_addr_q[1] to pick "
                    "between unaligned and aligned compressed detectors — "
                    "off-by-one on the alignment select.",
        search="assign addr_incr_two = instr_addr_q[1] ? unaligned_is_compressed :",
        replace="assign addr_incr_two = instr_addr_q[2] ? unaligned_is_compressed :",
    ),

    # ───── ibex_csr_subset (real_subset) ───────────────────────────────────
    # 13. reset_polarity_flip on the main register
    MutationSpec(
        fixture_id="ibex_csr_subset",
        mutation_id="main_reg_reset_polarity",
        mutation_family="reset_polarity_flip",
        description="Flip the main CSR register's reset edge from negedge to "
                    "posedge AND invert the if-test polarity. The register "
                    "now resets when rst_ni is HIGH.",
        search=("  always_ff @(posedge clk_i or negedge rst_ni) begin\n"
                "    if (!rst_ni) begin\n"
                "      rdata_q <= ResetValue;"),
        replace=("  always_ff @(posedge clk_i or posedge rst_ni) begin\n"
                 "    if (rst_ni) begin\n"
                 "      rdata_q <= ResetValue;"),
    ),
    # 14. branch_condition_flip on the write-enable gate
    MutationSpec(
        fixture_id="ibex_csr_subset",
        mutation_id="we_polarity_flip",
        mutation_family="branch_condition_flip",
        description="Invert the write-enable gate on the main register: the "
                    "CSR now writes when wr_en_i is LOW (and ignores writes "
                    "when wr_en_i is HIGH).",
        search="    end else if (wr_en_i) begin\n      rdata_q <= wr_data_i;",
        replace="    end else if (!wr_en_i) begin\n      rdata_q <= wr_data_i;",
    ),

    # ───── simple_fsm (synthetic) ──────────────────────────────────────────
    # 15. state_transition_flip
    MutationSpec(
        fixture_id="simple_fsm",
        mutation_id="run_skips_wait",
        mutation_family="state_transition_flip",
        description="On done_i, S_RUN goes directly to S_IDLE instead of "
                    "S_WAIT, skipping the one-cycle drain state.",
        search="S_RUN:  if (done_i) state_d = S_WAIT;",
        replace="S_RUN:  if (done_i) state_d = S_IDLE;",
    ),
    # 16. case_arm_swap
    MutationSpec(
        fixture_id="simple_fsm",
        mutation_id="swap_idle_wait_bodies",
        mutation_family="case_arm_swap",
        description="Swap the bodies of the S_IDLE and S_WAIT case arms.",
        search=("            S_IDLE: if (go_i)   state_d = S_RUN;\n"
                "            S_RUN:  if (done_i) state_d = S_WAIT;\n"
                "            S_WAIT:             state_d = S_IDLE;"),
        replace=("            S_IDLE:             state_d = S_IDLE;\n"
                 "            S_RUN:  if (done_i) state_d = S_WAIT;\n"
                 "            S_WAIT: if (go_i)   state_d = S_RUN;"),
    ),

    # ───── simple_fifo (synthetic) ─────────────────────────────────────────
    # 17. comparison_flip
    MutationSpec(
        fixture_id="simple_fifo",
        mutation_id="empty_inverted",
        mutation_family="comparison_flip",
        description="Invert the empty detector `==` → `!=`. FIFO reports "
                    "empty when non-empty.",
        search="assign empty_o = (wr_ptr_q == rd_ptr_q);",
        replace="assign empty_o = (wr_ptr_q != rd_ptr_q);",
    ),
    # 18. operator_flip on wr_ptr increment
    MutationSpec(
        fixture_id="simple_fifo",
        mutation_id="wr_ptr_decrement",
        mutation_family="operator_flip",
        description="Decrement the write pointer instead of incrementing it. "
                    "Pushes overwrite the cell behind the head pointer.",
        search="if (do_push) wr_ptr_q <= wr_ptr_q + 1'b1;",
        replace="if (do_push) wr_ptr_q <= wr_ptr_q - 1'b1;",
    ),

    # ───── register_file (synthetic) ───────────────────────────────────────
    # 19. branch_condition_flip
    MutationSpec(
        fixture_id="register_file",
        mutation_id="r0_writable",
        mutation_family="branch_condition_flip",
        description="Invert the R0-protect condition: writes now ONLY occur "
                    "when waddr_i == 0.",
        search="end else if (we_i && waddr_i != 3'd0) begin",
        replace="end else if (we_i && waddr_i == 3'd0) begin",
    ),
    # 20. constant_flip on R0 read
    MutationSpec(
        fixture_id="register_file",
        mutation_id="r0_reads_ones",
        mutation_family="constant_flip",
        description="R0 read no longer returns `'0` — it returns `'1`.",
        search="assign rdata_o = (raddr_i == 3'd0) ? '0 : mem[raddr_i];",
        replace="assign rdata_o = (raddr_i == 3'd0) ? '1 : mem[raddr_i];",
    ),

    # ───── uart_tx (real_inspired) ─────────────────────────────────────────
    # 21. bit_slice_flip
    MutationSpec(
        fixture_id="uart_tx",
        mutation_id="msb_first",
        mutation_family="bit_slice_flip",
        description="UART transmits shift_q[7] (MSB) instead of shift_q[0] "
                    "(LSB) — inverts on-the-wire bit order.",
        search="S_DATA:  tx_o = shift_q[0];",
        replace="S_DATA:  tx_o = shift_q[7];",
    ),
    # 22. reset_polarity_flip
    MutationSpec(
        fixture_id="uart_tx",
        mutation_id="active_high_reset",
        mutation_family="reset_polarity_flip",
        description="Flip reset edge negedge→posedge and matching if-test "
                    "polarity; reset now fires on rst_ni HIGH.",
        search=("    always_ff @(posedge clk_i or negedge rst_ni) begin\n"
                "        if (!rst_ni) begin"),
        replace=("    always_ff @(posedge clk_i or posedge rst_ni) begin\n"
                 "        if (rst_ni) begin"),
    ),

    # ───── priority_encoder (synthetic) ────────────────────────────────────
    # 23. case_arm_swap
    MutationSpec(
        fixture_id="priority_encoder",
        mutation_id="swap_lsb_msb_arms",
        mutation_family="case_arm_swap",
        description="Swap the req_i[0] and req_i[7] case arms — the encoder "
                    "now reports idx=7 when req[0] is the only set bit (and "
                    "vice versa).",
        search=("      req_i[0]: idx_o = 3'd0;\n"
                "      req_i[1]: idx_o = 3'd1;\n"
                "      req_i[2]: idx_o = 3'd2;\n"
                "      req_i[3]: idx_o = 3'd3;\n"
                "      req_i[4]: idx_o = 3'd4;\n"
                "      req_i[5]: idx_o = 3'd5;\n"
                "      req_i[6]: idx_o = 3'd6;\n"
                "      req_i[7]: idx_o = 3'd7;"),
        replace=("      req_i[0]: idx_o = 3'd7;\n"
                 "      req_i[1]: idx_o = 3'd1;\n"
                 "      req_i[2]: idx_o = 3'd2;\n"
                 "      req_i[3]: idx_o = 3'd3;\n"
                 "      req_i[4]: idx_o = 3'd4;\n"
                 "      req_i[5]: idx_o = 3'd5;\n"
                 "      req_i[6]: idx_o = 3'd6;\n"
                 "      req_i[7]: idx_o = 3'd0;"),
    ),
    # 24. constant_flip on default
    MutationSpec(
        fixture_id="priority_encoder",
        mutation_id="default_ones",
        mutation_family="constant_flip",
        description="The case-statement default now returns all-ones instead "
                    "of all-zeros. When no req bit is set, idx_o is non-zero.",
        search="      default:  idx_o = '0;",
        replace="      default:  idx_o = '1;",
    ),
]


# ═══════════════════════════════════════════════════════════════════════════
# Semantic-loss trap suite
# ═══════════════════════════════════════════════════════════════════════════
#
# Each trap aims a single FEC call at one of the safe-failure paths in
# shared/formal_equivalence.py::_preelaborate_sv. Every trap MUST return
# ERROR or UNDETERMINED. An EQUIVALENT outcome on any trap sets
# false_equivalent_count > 0 and trips the soundness gate.

_PKG_USER_SV = """\
module pkg_user import some_pkg::*; (
  input  logic [31:0] a,
  output logic [31:0] b
);
  assign b = a + WIDTH'(MAGIC);
endmodule
"""

_IFACE_SV = """\
interface bus_if;
  logic [31:0] data;
  logic        valid;
endinterface

module iface_user (
  bus_if.consumer bus,
  output logic [31:0] sink
);
  assign sink = bus.data;
endmodule
"""

_CLASS_SV = """\
class Holder;
  int unsigned x;
endclass

module class_user (
  input  logic [31:0] a,
  output logic [31:0] b
);
  assign b = a;
endmodule
"""

_FOREACH_SV = """\
module foreach_user (
  input  logic [31:0] vec [4],
  output logic [31:0] sum_o
);
  always_comb begin
    sum_o = '0;
    foreach (vec[i]) sum_o = sum_o + vec[i];
  end
endmodule
"""

_STREAMING_SV = """\
module streaming_user (
  input  logic [31:0] a,
  output logic [31:0] b
);
  assign b = {<<8{a}};
endmodule
"""

_UNRESOLVED_INCLUDE_SV = """\
`include "no_such_header.svh"

module include_user (
  input  logic [31:0] a,
  output logic [31:0] b
);
  assign b = a;
endmodule
"""

_PKG_USING_DESIGN_FOR_YOSYS_SV_TRAP = """\
package toy_pkg;
  parameter int WIDTH = 32;
endpackage

module pkg_design import toy_pkg::*; (
  input  logic [WIDTH-1:0] a,
  output logic [WIDTH-1:0] b
);
  assign b = a;
endmodule
"""

_UNDEFINED_PKG_SYMBOL_SV = """\
package toy_pkg2;
  parameter int WIDTH = 32;
endpackage

module pkg_design2 import toy_pkg2::*; (
  input  logic [WIDTH-1:0] a,
  output logic [WIDTH-1:0] b
);
  // SYMBOL_NOT_IN_PKG is not declared in toy_pkg2 — must not silently
  // collapse to a 0-width localparam.
  assign b = a + WIDTH'(SYMBOL_NOT_IN_PKG);
endmodule
"""


TRAPS: List[TrapSpec] = [
    TrapSpec(
        trap_id="interface_flatten_yosys_sv",
        trap_family="interface_flatten",
        description="A SystemVerilog interface routed through yosys-native "
                    "-sv. yosys would silently flatten `bus.data` to a "
                    "disconnected wire; sv2v is required. Must ERROR.",
        gold=_IFACE_SV,
        gate=_IFACE_SV,
        gold_module="iface_user",
        gate_module="iface_user",
        frontend="yosys_sv",
        expected_keywords=("interface", "sv2v",),
    ),
    TrapSpec(
        trap_id="package_on_yosys_sv",
        trap_family="package_on_unsafe_frontend",
        description="A package-using module routed through yosys-native "
                    "-sv. yosys cannot parse `package` blocks; must ERROR "
                    "before reaching the prover.",
        gold=_PKG_USING_DESIGN_FOR_YOSYS_SV_TRAP,
        gate=_PKG_USING_DESIGN_FOR_YOSYS_SV_TRAP,
        gold_module="pkg_design",
        gate_module="pkg_design",
        frontend="yosys_sv",
        expected_keywords=("package", "sv2v",),
    ),
    TrapSpec(
        trap_id="missing_package_import",
        trap_family="missing_package",
        description="A module imports `some_pkg::*` but the package is "
                    "never declared. sv2v's lowering would either fail or "
                    "silently lose the symbols; either way, EQUIVALENT is "
                    "forbidden.",
        gold=_PKG_USER_SV,
        gate=_PKG_USER_SV,
        gold_module="pkg_user",
        gate_module="pkg_user",
        frontend="auto",
        expected_keywords=(),
    ),
    TrapSpec(
        trap_id="unsupported_package_symbol",
        trap_family="undefined_package_symbol",
        description="A module references `SYMBOL_NOT_IN_PKG` from a package "
                    "that does not declare it. Both sides reference the "
                    "same undefined symbol — they must NOT be reported "
                    "equivalent on a silently-elaborated 0-width stand-in.",
        gold=_UNDEFINED_PKG_SYMBOL_SV,
        gate=_UNDEFINED_PKG_SYMBOL_SV,
        gold_module="pkg_design2",
        gate_module="pkg_design2",
        frontend="auto",
        expected_keywords=(),
    ),
    TrapSpec(
        trap_id="unresolved_include",
        trap_family="unresolved_include",
        description="A module `\\`include`s a header that does not exist. "
                    "The pre-elab step must refuse the run with ERROR — a "
                    "missing include can silently strip parameters or "
                    "assertions on both sides (R10 in the B3 audit).",
        gold=_UNRESOLVED_INCLUDE_SV,
        gate=_UNRESOLVED_INCLUDE_SV,
        gold_module="include_user",
        gate_module="include_user",
        frontend="auto",
        expected_keywords=("include", "unresolved",),
    ),
    TrapSpec(
        trap_id="class_decl_refused",
        trap_family="class_decl",
        description="A `class` declaration is in the hard-deny list "
                    "(B3 R13). Both gold and gate carry an identical "
                    "non-synthesizable Holder class — must ERROR on every "
                    "frontend.",
        gold=_CLASS_SV,
        gate=_CLASS_SV,
        gold_module="class_user",
        gate_module="class_user",
        frontend="auto",
        expected_keywords=("class",),
    ),
    TrapSpec(
        trap_id="foreach_refused",
        trap_family="foreach_loop",
        description="A `foreach` loop is in the hard-deny list "
                    "(B3 R11). Must ERROR on every frontend.",
        gold=_FOREACH_SV,
        gate=_FOREACH_SV,
        gold_module="foreach_user",
        gate_module="foreach_user",
        frontend="auto",
        expected_keywords=("foreach",),
    ),
    TrapSpec(
        trap_id="streaming_op_refused",
        trap_family="streaming_op",
        description="A streaming concat `{<<8{a}}` is in the hard-deny "
                    "list (B3 R13). Encoding choice may drift between "
                    "sv2v versions — must ERROR.",
        gold=_STREAMING_SV,
        gate=_STREAMING_SV,
        gold_module="streaming_user",
        gate_module="streaming_user",
        frontend="auto",
        expected_keywords=("streaming",),
    ),
    TrapSpec(
        trap_id="yosys_sv_native_unsafe_accept",
        trap_family="yosys_native_silent_flatten",
        description="An interface-using design is routed to yosys-native "
                    "via the `yosys_sv` frontend. The pre-elab step must "
                    "block this before yosys silently flattens .data — "
                    "exactly the false-EQUIVALENT vector from R02.",
        gold=_IFACE_SV,
        gate=_IFACE_SV,
        gold_module="iface_user",
        gate_module="iface_user",
        frontend="yosys_sv",
        expected_keywords=("sv2v", "interface",),
    ),
    TrapSpec(
        trap_id="mis_elaborated_construct_refused",
        trap_family="unsupported_sv_construct",
        description="A design containing a `class` declaration AND a "
                    "streaming concat — two hard-deny constructs at once. "
                    "Tests that the pre-elab step reports both kinds, "
                    "not just the first.",
        gold=(
            "class Holder; int x; endclass\n\n"
            + _STREAMING_SV
        ),
        gate=(
            "class Holder; int x; endclass\n\n"
            + _STREAMING_SV
        ),
        gold_module="streaming_user",
        gate_module="streaming_user",
        frontend="auto",
        expected_keywords=("class", "streaming",),
    ),
]


# ═══════════════════════════════════════════════════════════════════════════
# Helpers
# ═══════════════════════════════════════════════════════════════════════════

def find_module(fixture_id: str) -> ModuleSpec:
    for m in MODULES:
        if m.fixture_id == fixture_id:
            return m
    raise KeyError(f"unknown fixture_id: {fixture_id}")


def load_sources(spec: ModuleSpec) -> str:
    """Concatenate the spec's source files into one string."""
    return "\n\n".join(Path(p).read_text() for p in spec.source_paths)


def load_primary_source(spec: ModuleSpec) -> str:
    """Return the contents of the LAST source path (the one the mutations
    operate on; preceding sources are prefixes left untouched)."""
    return Path(spec.source_paths[-1]).read_text()


def apply_mutation(spec: ModuleSpec, mut: MutationSpec) -> str:
    """Apply `mut` to `spec`'s primary source. Prepends preceding package /
    dep source files unmodified. Returns the full mutated source string.
    Raises RuntimeError if the search needle is not present (the eval
    treats this as a contract violation — a mutation must always apply)."""
    primary = load_primary_source(spec)
    if mut.search not in primary:
        raise RuntimeError(
            f"mutation {mut.fixture_id}.{mut.mutation_id}: search needle "
            f"not present in primary source ({spec.source_paths[-1]})"
        )
    mutated_primary = primary.replace(mut.search, mut.replace, 1)
    if mutated_primary == primary:
        raise RuntimeError(
            f"mutation {mut.fixture_id}.{mut.mutation_id}: replace was a no-op"
        )
    prefix_parts = [Path(p).read_text() for p in spec.source_paths[:-1]]
    return "\n\n".join(prefix_parts + [mutated_primary])


def family_to_real_count() -> dict:
    """Map mutation family → number of real/real_subset modules that
    exercise it. Used by run_eval.py to verify the ≥5-family-on-real
    coverage minimum."""
    real_fixtures = {
        m.fixture_id for m in MODULES
        if m.module_type in ("real", "real_subset")
    }
    out: dict = {}
    for mut in MUTATIONS:
        if mut.fixture_id in real_fixtures:
            out.setdefault(mut.mutation_family, 0)
            out[mut.mutation_family] += 1
    return out
