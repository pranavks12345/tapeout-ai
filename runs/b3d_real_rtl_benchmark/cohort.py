"""
B3D — Real-RTL / SystemVerilog benchmark cohort manifest.

Single source of truth shared by:
  - runs/b3d_real_rtl_benchmark/run_eval.py
  - tests/integration/test_sv_real_rtl_benchmark.py

A "module spec" describes one benchmark unit. A "mutation spec" describes
one behavior-changing edit applied to that unit. Both data structures are
pure data — they carry no side effects — so the eval and the integration
test see identical input.

`module_type` is one of:
  real           — file checked into benchmarks/designs/* unchanged
  real_subset    — file derived from a real upstream module with explicit
                   redactions documented in the fixture header
  real_inspired  — written from scratch using widely-known RTL patterns
                   (e.g. canonical 8-N-1 UART), not copied from any
                   specific vendor design
  synthetic      — written from scratch with no real-RTL counterpart

Mutation families ("mutation_family"):
  operator_flip            arithmetic / bitwise operator swap (e.g. `+` → `-`)
  constant_flip            change a literal constant (e.g. `'0` → `'1`)
  branch_condition_flip    invert / swap an `if (...)` condition
  case_arm_swap            swap two arms of a `case` statement
  reset_polarity_flip      change reset edge or active-level
  assignment_target_flip   write to / read from the wrong port or field
  state_transition_flip    change an FSM next-state arm
  bit_slice_flip           index the wrong bit / field of a vector
  comparison_flip          change a comparison operator (e.g. `==` → `!=`)
  enable_signal_flip       change an enable / reduction condition
"""
from __future__ import annotations

from dataclasses import dataclass, field
from pathlib import Path
from typing import List, Optional


ROOT = Path(__file__).resolve().parent.parent.parent

# Real-RTL source directories used by the cohort.
IBEX_RTL_DIR = ROOT / "benchmarks" / "designs" / "ibex" / "rtl"
PRIM_ASSERT_DIR = (
    ROOT / "benchmarks" / "designs" / "ibex"
    / "vendor" / "lowrisc_ip" / "ip" / "prim" / "rtl"
)
FIXTURES_DIR = ROOT / "tests" / "fixtures" / "sv_real_rtl_benchmark"


@dataclass
class ModuleSpec:
    fixture_id:    str           # short id, used in CSV/JSON keys
    module_name:   str           # filename of the SV source (preferred name)
    module_type:   str           # real | real_subset | real_inspired | synthetic
    top_module:    str           # name of the top-level module to FEC
    source_paths:  List[Path]    # list; if >1, concatenated in order before FEC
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
    apply_to:          str = "primary"  # always operates on primary source file
    expected_result:   str = "NOT_EQUIVALENT|UNDETERMINED|ERROR"


# ─── 8 benchmark modules ────────────────────────────────────────────────────
#
# Coverage tally (verified by run_eval.py):
#   total ≥ 8           ✓ 8
#   real / real_subset  ≥ 3 ✓ 4 (ibex_alu, ibex_counter, ibex_regfile_ff,
#                              prim_arbiter_fixed_subset)
#   SV constructs       ≥ 3 ✓ all 8 use SV
#   control logic       ≥ 3 ✓ ibex_alu, prim_arbiter, simple_fsm, simple_fifo,
#                              uart_tx, ibex_regfile_ff
#   datapath logic      ≥ 3 ✓ ibex_alu, ibex_counter, ibex_regfile_ff,
#                              simple_fifo, register_file, uart_tx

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
        timeout_s=90,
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
              "synthesizable RTL (priority tree, mux network) is byte-"
              "identical to upstream.",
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
]


# ─── 12 mutation specs (≥1 per module, 10 distinct families) ───────────────

MUTATIONS: List[MutationSpec] = [
    # 1. ibex_alu — state_transition_flip on ALU opcode (B3C-known case)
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
    # 2. ibex_counter — operator_flip on increment adder
    MutationSpec(
        fixture_id="ibex_counter",
        mutation_id="incr_minus",
        mutation_family="operator_flip",
        description="Flip the counter increment from `+` to `-` so increment "
                    "events decrement the counter instead.",
        search="assign counter_upd = counter[CounterWidth-1:0] + {{CounterWidth - 1{1'b0}}, 1'b1};",
        replace="assign counter_upd = counter[CounterWidth-1:0] - {{CounterWidth - 1{1'b0}}, 1'b1};",
    ),
    # 3. ibex_counter — enable_signal_flip on we-OR
    MutationSpec(
        fixture_id="ibex_counter",
        mutation_id="we_or_to_and",
        mutation_family="enable_signal_flip",
        description="Combine the two write enables with AND instead of OR; "
                    "writes now require both bits asserted simultaneously.",
        search="we = counter_we_i | counterh_we_i;",
        replace="we = counter_we_i & counterh_we_i;",
    ),
    # 4. ibex_register_file_ff — assignment_target_flip on read port
    MutationSpec(
        fixture_id="ibex_register_file_ff",
        mutation_id="raddr_a_swapped",
        mutation_family="assignment_target_flip",
        description="Read port A returns rf_reg[raddr_b_i] instead of "
                    "rf_reg[raddr_a_i]. Both reads now alias to port B.",
        search="assign rdata_a_o = rf_reg[raddr_a_i];",
        replace="assign rdata_a_o = rf_reg[raddr_b_i];",
    ),
    # 5. prim_arbiter_fixed_subset — branch_condition_flip on tree selector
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
    # 6. simple_fsm — state_transition_flip on S_RUN arm
    MutationSpec(
        fixture_id="simple_fsm",
        mutation_id="run_skips_wait",
        mutation_family="state_transition_flip",
        description="On done_i, S_RUN goes directly to S_IDLE instead of "
                    "S_WAIT, skipping the one-cycle drain state.",
        search="S_RUN:  if (done_i) state_d = S_WAIT;",
        replace="S_RUN:  if (done_i) state_d = S_IDLE;",
    ),
    # 7. simple_fsm — case_arm_swap (S_IDLE ↔ S_WAIT bodies)
    MutationSpec(
        fixture_id="simple_fsm",
        mutation_id="swap_idle_wait_bodies",
        mutation_family="case_arm_swap",
        description="Swap the bodies of the S_IDLE and S_WAIT case arms; "
                    "the FSM now waits for go_i in S_WAIT and self-loops in "
                    "S_IDLE.",
        search=("            S_IDLE: if (go_i)   state_d = S_RUN;\n"
                "            S_RUN:  if (done_i) state_d = S_WAIT;\n"
                "            S_WAIT:             state_d = S_IDLE;"),
        replace=("            S_IDLE:             state_d = S_IDLE;\n"
                 "            S_RUN:  if (done_i) state_d = S_WAIT;\n"
                 "            S_WAIT: if (go_i)   state_d = S_RUN;"),
    ),
    # 8. simple_fifo — comparison_flip on empty detector
    MutationSpec(
        fixture_id="simple_fifo",
        mutation_id="empty_inverted",
        mutation_family="comparison_flip",
        description="Invert the `==` to `!=` in the empty detector so the "
                    "FIFO reports empty exactly when it is non-empty.",
        search="assign empty_o = (wr_ptr_q == rd_ptr_q);",
        replace="assign empty_o = (wr_ptr_q != rd_ptr_q);",
    ),
    # 9. register_file — branch_condition_flip on R0-protect
    MutationSpec(
        fixture_id="register_file",
        mutation_id="r0_writable",
        mutation_family="branch_condition_flip",
        description="Invert the R0-protect condition: writes now ONLY occur "
                    "when waddr_i == 0, exactly the address that should be "
                    "read-only.",
        search="end else if (we_i && waddr_i != 3'd0) begin",
        replace="end else if (we_i && waddr_i == 3'd0) begin",
    ),
    # 10. register_file — constant_flip on R0 read value
    MutationSpec(
        fixture_id="register_file",
        mutation_id="r0_reads_ones",
        mutation_family="constant_flip",
        description="R0 read no longer returns `'0` (zero) — it returns `'1` "
                    "(all-ones).",
        search="assign rdata_o = (raddr_i == 3'd0) ? '0 : mem[raddr_i];",
        replace="assign rdata_o = (raddr_i == 3'd0) ? '1 : mem[raddr_i];",
    ),
    # 11. uart_tx — bit_slice_flip on shift-out tap
    MutationSpec(
        fixture_id="uart_tx",
        mutation_id="msb_first",
        mutation_family="bit_slice_flip",
        description="UART transmits the MSB (shift_q[7]) instead of the LSB "
                    "(shift_q[0]) — inverts on-the-wire bit order.",
        search="S_DATA:  tx_o = shift_q[0];",
        replace="S_DATA:  tx_o = shift_q[7];",
    ),
    # 12. uart_tx — reset_polarity_flip on the always_ff sensitivity
    MutationSpec(
        fixture_id="uart_tx",
        mutation_id="active_high_reset",
        mutation_family="reset_polarity_flip",
        description="Flip the reset edge (negedge → posedge) and the matching "
                    "if-test polarity: reset now fires on rst_ni HIGH.",
        search=("    always_ff @(posedge clk_i or negedge rst_ni) begin\n"
                "        if (!rst_ni) begin"),
        replace=("    always_ff @(posedge clk_i or posedge rst_ni) begin\n"
                 "        if (rst_ni) begin"),
    ),
]


def find_module(fixture_id: str) -> ModuleSpec:
    for m in MODULES:
        if m.fixture_id == fixture_id:
            return m
    raise KeyError(f"unknown fixture_id: {fixture_id}")


def load_sources(spec: ModuleSpec) -> str:
    """Concatenate the spec's source files into a single string. Order is
    preserved (matters when a package must precede its consumer)."""
    parts = []
    for p in spec.source_paths:
        parts.append(Path(p).read_text())
    return "\n\n".join(parts)


def load_primary_source(spec: ModuleSpec) -> str:
    """Return the contents of the LAST source path (the one the mutations
    operate on; packages and other prefixes precede it untouched)."""
    return Path(spec.source_paths[-1]).read_text()


def apply_mutation(spec: ModuleSpec, mut: MutationSpec) -> str:
    """Apply `mut` to `spec`'s primary source, prepend any preceding
    package/dep sources untouched, return the full mutated source string."""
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
    # Preserve any preceding package / dep files.
    prefix_parts = [Path(p).read_text() for p in spec.source_paths[:-1]]
    return "\n\n".join(prefix_parts + [mutated_primary])
