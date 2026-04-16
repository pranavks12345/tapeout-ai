"""
═══════════════════════════════════════════════════════════════════════════════
FORMAL EQUIVALENCE CHECKER — COMPREHENSIVE TEST SUITE

Tests the FEC engine (shared/formal_equivalence.py) across every category
that matters for industry-grade equivalence checking:

  1. IDENTICAL DESIGNS         — trivial pass
  2. LOGICALLY EQUIVALENT      — different coding, same function
  3. FUNCTIONALLY DIFFERENT    — must detect the difference
  4. PORT INTERFACE MISMATCHES — must reject before SAT
  5. COMBINATIONAL DESIGNS     — pure assign/always @(*)
  6. SEQUENTIAL DESIGNS        — FSMs, counters, pipelines
  7. EDGE CASES                — empty, huge, single-bit, multi-module
  8. OPTIMIZATION TRANSFORMS   — constant folding, dead code, gate-level rewrites
  9. ERROR HANDLING            — bad Verilog, missing modules, timeouts
 10. API / INTEGRATION         — validate_modified_verilog with formal_equiv=True

Run:
    pytest tests/unit/test_formal_equivalence.py -v
    pytest tests/unit/test_formal_equivalence.py -v -k "not yosys" --no-header  # skip Yosys-dependent

Author: RTL-Autopilot Team
═══════════════════════════════════════════════════════════════════════════════
"""

import sys
import os
import pytest
from pathlib import Path
from unittest.mock import patch, MagicMock

# Ensure project root is importable
_PROJECT_ROOT = Path(__file__).resolve().parent.parent.parent
sys.path.insert(0, str(_PROJECT_ROOT))

from shared.formal_equivalence import (
    formal_equivalence_check,
    assert_equivalent,
    yosys_available,
    FECResult,
    FECStatus,
    FECMethod,
    CounterExample,
    _extract_module_name,
    _extract_ports_from_code,
    _check_port_compatibility,
    _parse_equiv_status,
    _parse_miter_sat,
    _build_equiv_script,
    _build_miter_script,
)


# ═══════════════════════════════════════════════════════════════════════════════
# TEST FIXTURES — VERILOG DESIGNS
# ═══════════════════════════════════════════════════════════════════════════════

# ── Simple combinational: 2-input AND gate ──
AND_GATE_V1 = """\
module and_gate (
    input  wire a,
    input  wire b,
    output wire y
);
    assign y = a & b;
endmodule
"""

AND_GATE_V2_IDENTICAL = AND_GATE_V1  # Exact copy

AND_GATE_V2_EQUIV_STYLE = """\
module and_gate (
    input  wire a,
    input  wire b,
    output wire y
);
    // Different coding style, same function
    assign y = ~(~a | ~b);  // De Morgan's: AND = NOT(NOT-a OR NOT-b)
endmodule
"""

AND_GATE_V2_WRONG = """\
module and_gate (
    input  wire a,
    input  wire b,
    output wire y
);
    assign y = a | b;  // OR instead of AND — functionally different!
endmodule
"""

# ── Combinational: 4-bit adder ──
ADDER_GOLD = """\
module adder4 (
    input  wire [3:0] a,
    input  wire [3:0] b,
    input  wire       cin,
    output wire [3:0] sum,
    output wire       cout
);
    assign {cout, sum} = a + b + cin;
endmodule
"""

ADDER_EQUIV = """\
module adder4 (
    input  wire [3:0] a,
    input  wire [3:0] b,
    input  wire       cin,
    output wire [3:0] sum,
    output wire       cout
);
    // Equivalent but uses intermediate wire
    wire [4:0] result;
    assign result = {1'b0, a} + {1'b0, b} + {4'b0, cin};
    assign sum = result[3:0];
    assign cout = result[4];
endmodule
"""

ADDER_WRONG_WIDTH = """\
module adder4 (
    input  wire [3:0] a,
    input  wire [3:0] b,
    input  wire       cin,
    output wire [3:0] sum,
    output wire       cout
);
    // Bug: ignores carry-in
    assign {cout, sum} = a + b;
endmodule
"""

# ── Combinational: mux ──
MUX_GOLD = """\
module mux4 (
    input  wire [3:0] d0,
    input  wire [3:0] d1,
    input  wire [3:0] d2,
    input  wire [3:0] d3,
    input  wire [1:0] sel,
    output reg  [3:0] y
);
    always @(*) begin
        case (sel)
            2'b00: y = d0;
            2'b01: y = d1;
            2'b10: y = d2;
            2'b11: y = d3;
            default: y = 4'b0;
        endcase
    end
endmodule
"""

MUX_EQUIV_IF = """\
module mux4 (
    input  wire [3:0] d0,
    input  wire [3:0] d1,
    input  wire [3:0] d2,
    input  wire [3:0] d3,
    input  wire [1:0] sel,
    output reg  [3:0] y
);
    // Same behavior, if-else instead of case
    always @(*) begin
        if (sel == 2'b00)
            y = d0;
        else if (sel == 2'b01)
            y = d1;
        else if (sel == 2'b10)
            y = d2;
        else
            y = d3;
    end
endmodule
"""

MUX_WRONG = """\
module mux4 (
    input  wire [3:0] d0,
    input  wire [3:0] d1,
    input  wire [3:0] d2,
    input  wire [3:0] d3,
    input  wire [1:0] sel,
    output reg  [3:0] y
);
    always @(*) begin
        case (sel)
            2'b00: y = d0;
            2'b01: y = d1;
            2'b10: y = d3;  // SWAPPED d2 and d3!
            2'b11: y = d2;
            default: y = 4'b0;
        endcase
    end
endmodule
"""

# ── Sequential: D flip-flop with async reset ──
DFF_GOLD = """\
module dff_ar (
    input  wire clk,
    input  wire rst_n,
    input  wire d,
    output reg  q
);
    always @(posedge clk or negedge rst_n) begin
        if (!rst_n)
            q <= 1'b0;
        else
            q <= d;
    end
endmodule
"""

DFF_EQUIV = """\
module dff_ar (
    input  wire clk,
    input  wire rst_n,
    input  wire d,
    output reg  q
);
    // Same behavior, different style
    always @(posedge clk or negedge rst_n)
        if (~rst_n)
            q <= 0;
        else
            q <= d;
endmodule
"""

DFF_WRONG_POLARITY = """\
module dff_ar (
    input  wire clk,
    input  wire rst_n,
    input  wire d,
    output reg  q
);
    always @(posedge clk or negedge rst_n) begin
        if (!rst_n)
            q <= 1'b1;  // Resets to 1 instead of 0!
        else
            q <= d;
    end
endmodule
"""

# ── Sequential: 4-bit counter ──
COUNTER_GOLD = """\
module counter4 (
    input  wire       clk,
    input  wire       rst_n,
    input  wire       en,
    output reg  [3:0] count
);
    always @(posedge clk or negedge rst_n) begin
        if (!rst_n)
            count <= 4'b0;
        else if (en)
            count <= count + 1;
    end
endmodule
"""

COUNTER_EQUIV = """\
module counter4 (
    input  wire       clk,
    input  wire       rst_n,
    input  wire       en,
    output reg  [3:0] count
);
    // Equivalent: uses wire for next state
    wire [3:0] next_count;
    assign next_count = count + 4'd1;

    always @(posedge clk or negedge rst_n) begin
        if (!rst_n)
            count <= 4'd0;
        else if (en)
            count <= next_count;
    end
endmodule
"""

COUNTER_WRONG = """\
module counter4 (
    input  wire       clk,
    input  wire       rst_n,
    input  wire       en,
    output reg  [3:0] count
);
    always @(posedge clk or negedge rst_n) begin
        if (!rst_n)
            count <= 4'b0;
        else if (en)
            count <= count + 2;  // Counts by 2, not 1!
    end
endmodule
"""

# ── Sequential: simple FSM ──
FSM_GOLD = """\
module fsm_simple (
    input  wire clk,
    input  wire rst_n,
    input  wire go,
    output reg  busy,
    output reg  done
);
    reg [1:0] state;
    parameter IDLE = 2'b00, RUN = 2'b01, DONE_ST = 2'b10;

    always @(posedge clk or negedge rst_n) begin
        if (!rst_n) begin
            state <= IDLE;
            busy <= 1'b0;
            done <= 1'b0;
        end else begin
            case (state)
                IDLE: begin
                    done <= 1'b0;
                    if (go) begin
                        state <= RUN;
                        busy <= 1'b1;
                    end
                end
                RUN: begin
                    state <= DONE_ST;
                end
                DONE_ST: begin
                    busy <= 1'b0;
                    done <= 1'b1;
                    state <= IDLE;
                end
                default: state <= IDLE;
            endcase
        end
    end
endmodule
"""

FSM_EQUIV_ONEHOT = """\
module fsm_simple (
    input  wire clk,
    input  wire rst_n,
    input  wire go,
    output reg  busy,
    output reg  done
);
    // One-hot encoding: functionally identical FSM
    reg [2:0] state;
    parameter IDLE = 3'b001, RUN = 3'b010, DONE_ST = 3'b100;

    always @(posedge clk or negedge rst_n) begin
        if (!rst_n) begin
            state <= IDLE;
            busy <= 1'b0;
            done <= 1'b0;
        end else begin
            case (1'b1)
                state[0]: begin  // IDLE
                    done <= 1'b0;
                    if (go) begin
                        state <= RUN;
                        busy <= 1'b1;
                    end
                end
                state[1]: begin  // RUN
                    state <= DONE_ST;
                end
                state[2]: begin  // DONE
                    busy <= 1'b0;
                    done <= 1'b1;
                    state <= IDLE;
                end
                default: state <= IDLE;
            endcase
        end
    end
endmodule
"""

# ── Port mismatch designs ──
PORT_MISMATCH_MISSING = """\
module and_gate (
    input  wire a,
    output wire y
);
    assign y = a;
endmodule
"""

PORT_MISMATCH_EXTRA = """\
module and_gate (
    input  wire a,
    input  wire b,
    input  wire c,
    output wire y
);
    assign y = a & b & c;
endmodule
"""

PORT_MISMATCH_DIRECTION = """\
module and_gate (
    output wire a,
    input  wire b,
    output wire y
);
    assign y = a & b;
endmodule
"""

PORT_MISMATCH_WIDTH = """\
module and_gate (
    input  wire [1:0] a,
    input  wire       b,
    output wire       y
);
    assign y = a[0] & b;
endmodule
"""

# ── Optimization transform: constant folding ──
CONST_FOLD_BEFORE = """\
module const_test (
    input  wire [7:0] data_in,
    output wire [7:0] data_out
);
    wire [7:0] mask;
    assign mask = 8'hFF & 8'h0F;  // Constant: 0x0F
    assign data_out = data_in & mask;
endmodule
"""

CONST_FOLD_AFTER = """\
module const_test (
    input  wire [7:0] data_in,
    output wire [7:0] data_out
);
    assign data_out = data_in & 8'h0F;  // Folded constant
endmodule
"""

# ── Optimization transform: dead code removal ──
DEAD_CODE_BEFORE = """\
module dead_code (
    input  wire [3:0] a,
    input  wire [3:0] b,
    output wire [3:0] y
);
    wire [3:0] unused_signal;
    assign unused_signal = a ^ b;  // Never used
    assign y = a + b;
endmodule
"""

DEAD_CODE_AFTER = """\
module dead_code (
    input  wire [3:0] a,
    input  wire [3:0] b,
    output wire [3:0] y
);
    assign y = a + b;
endmodule
"""

# ── Single-bit design ──
SINGLE_BIT = """\
module inv (
    input  wire a,
    output wire y
);
    assign y = ~a;
endmodule
"""

SINGLE_BIT_EQUIV = """\
module inv (
    input  wire a,
    output wire y
);
    assign y = a ^ 1'b1;  // XOR with 1 = NOT
endmodule
"""

# ── Wide datapath ──
WIDE_GOLD = """\
module wide_add (
    input  wire [31:0] a,
    input  wire [31:0] b,
    output wire [31:0] sum,
    output wire        carry
);
    assign {carry, sum} = a + b;
endmodule
"""

WIDE_EQUIV = """\
module wide_add (
    input  wire [31:0] a,
    input  wire [31:0] b,
    output wire [31:0] sum,
    output wire        carry
);
    wire [32:0] result;
    assign result = {1'b0, a} + {1'b0, b};
    assign sum = result[31:0];
    assign carry = result[32];
endmodule
"""


# ═══════════════════════════════════════════════════════════════════════════════
# UNIT TESTS — MODULE NAME EXTRACTION
# ═══════════════════════════════════════════════════════════════════════════════

class TestModuleNameExtraction:

    def test_simple_module(self):
        assert _extract_module_name(AND_GATE_V1) == "and_gate"

    def test_counter_module(self):
        assert _extract_module_name(COUNTER_GOLD) == "counter4"

    def test_fsm_module(self):
        assert _extract_module_name(FSM_GOLD) == "fsm_simple"

    def test_empty_code(self):
        assert _extract_module_name("") is None

    def test_no_module(self):
        assert _extract_module_name("assign y = a;") is None

    def test_module_with_params(self):
        code = "module fifo #(parameter DEPTH=8) (input clk);\nendmodule"
        assert _extract_module_name(code) == "fifo"


# ═══════════════════════════════════════════════════════════════════════════════
# UNIT TESTS — PORT EXTRACTION
# ═══════════════════════════════════════════════════════════════════════════════

class TestPortExtraction:

    def test_and_gate_ports(self):
        ports = _extract_ports_from_code(AND_GATE_V1)
        assert "a" in ports
        assert "b" in ports
        assert "y" in ports
        assert ports["a"]["direction"] == "input"
        assert ports["y"]["direction"] == "output"

    def test_adder_ports(self):
        ports = _extract_ports_from_code(ADDER_GOLD)
        assert ports["a"]["width"] == "3:0"
        assert ports["cin"]["width"] == ""
        assert ports["cout"]["direction"] == "output"

    def test_counter_ports(self):
        ports = _extract_ports_from_code(COUNTER_GOLD)
        assert "clk" in ports
        assert "rst_n" in ports
        assert "en" in ports
        assert "count" in ports
        assert ports["count"]["width"] == "3:0"

    def test_empty_code(self):
        ports = _extract_ports_from_code("")
        assert len(ports) == 0


# ═══════════════════════════════════════════════════════════════════════════════
# UNIT TESTS — PORT COMPATIBILITY CHECK
# ═══════════════════════════════════════════════════════════════════════════════

class TestPortCompatibility:

    def test_identical_ports(self):
        ok, issues = _check_port_compatibility(AND_GATE_V1, AND_GATE_V1)
        assert ok
        assert len(issues) == 0

    def test_equivalent_ports(self):
        ok, issues = _check_port_compatibility(AND_GATE_V1, AND_GATE_V2_EQUIV_STYLE)
        assert ok

    def test_missing_port(self):
        ok, issues = _check_port_compatibility(AND_GATE_V1, PORT_MISMATCH_MISSING)
        assert not ok
        assert any("missing" in i.lower() or "b" in i for i in issues)

    def test_extra_port(self):
        ok, issues = _check_port_compatibility(AND_GATE_V1, PORT_MISMATCH_EXTRA)
        assert not ok
        assert any("added" in i.lower() or "c" in i for i in issues)

    def test_direction_change(self):
        ok, issues = _check_port_compatibility(AND_GATE_V1, PORT_MISMATCH_DIRECTION)
        assert not ok
        assert any("direction" in i.lower() for i in issues)

    def test_width_change(self):
        ok, issues = _check_port_compatibility(AND_GATE_V1, PORT_MISMATCH_WIDTH)
        assert not ok
        assert any("width" in i.lower() for i in issues)


# ═══════════════════════════════════════════════════════════════════════════════
# UNIT TESTS — YOSYS LOG PARSING (equiv_status)
# ═══════════════════════════════════════════════════════════════════════════════

class TestEquivStatusParsing:

    def test_all_proven(self):
        log = """\
Proved 5 equivalence points.
Of 5 cells, 5 are proven and 0 are unproven.
Equivalence successfully proven!
"""
        status, eq, total, unres = _parse_equiv_status(log)
        assert status == FECStatus.EQUIVALENT
        assert eq == 5
        assert total == 5
        assert unres == 0

    def test_unproven_cells(self):
        log = """\
Proved 3 equivalence points.
Found 2 unproven $equiv cells:
  $equiv_1 ...
  $equiv_2 ...
"""
        status, eq, total, unres = _parse_equiv_status(log)
        assert status == FECStatus.UNDETERMINED
        assert eq == 3
        assert total == 5
        assert unres == 2

    def test_assert_failed(self):
        log = "ASSERT FAILED in equiv_status"
        status, _, _, _ = _parse_equiv_status(log)
        assert status == FECStatus.NOT_EQUIVALENT

    def test_empty_log(self):
        status, eq, total, unres = _parse_equiv_status("")
        assert status == FECStatus.UNDETERMINED
        assert eq == 0


# ═══════════════════════════════════════════════════════════════════════════════
# UNIT TESTS — YOSYS LOG PARSING (miter + SAT)
# ═══════════════════════════════════════════════════════════════════════════════

class TestMiterSatParsing:

    def test_no_assertions_violated(self):
        log = "SAT proof finished - no assertions are violated!"
        status, cex = _parse_miter_sat(log)
        assert status == FECStatus.EQUIVALENT
        assert cex is None

    def test_assertion_violated(self):
        log = "SAT proof finished - Loss assertions are VIOLATED!"
        status, cex = _parse_miter_sat(log)
        assert status == FECStatus.NOT_EQUIVALENT

    def test_unsat(self):
        log = "SAT solver: UNSATISFIABLE"
        status, cex = _parse_miter_sat(log)
        assert status == FECStatus.EQUIVALENT

    def test_timeout(self):
        log = "SAT solver: TIMEOUT after 120s"
        status, cex = _parse_miter_sat(log)
        assert status == FECStatus.UNDETERMINED

    def test_induction_failed(self):
        log = "SAT temporal induction failed!"
        status, cex = _parse_miter_sat(log)
        assert status == FECStatus.UNDETERMINED

    def test_empty_log(self):
        status, cex = _parse_miter_sat("")
        assert status == FECStatus.UNDETERMINED


# ═══════════════════════════════════════════════════════════════════════════════
# UNIT TESTS — SCRIPT GENERATION
# ═══════════════════════════════════════════════════════════════════════════════

class TestScriptGeneration:

    def test_equiv_script_has_required_commands(self):
        script = _build_equiv_script("g.v", "m.v", "top", "top")
        assert "read_verilog" in script
        assert "equiv_make" in script
        assert "equiv_struct" in script
        assert "equiv_simple" in script
        assert "equiv_induct" in script
        assert "equiv_status -assert" in script
        assert "__gold" in script
        assert "__gate" in script

    def test_miter_script_has_required_commands(self):
        script = _build_miter_script("g.v", "m.v", "top", "top")
        assert "read_verilog" in script
        assert "miter -equiv" in script
        assert "sat -prove trigger 0" in script
        assert "__gold" in script
        assert "__gate" in script
        assert "-seq" in script
        assert "-set-init-zero" in script

    def test_scripts_use_correct_filenames(self):
        script = _build_equiv_script("/tmp/gold.v", "/tmp/gate.v", "my_mod", "my_mod")
        assert "/tmp/gold.v" in script
        assert "/tmp/gate.v" in script
        assert "my_mod" in script


# ═══════════════════════════════════════════════════════════════════════════════
# UNIT TESTS — FECResult
# ═══════════════════════════════════════════════════════════════════════════════

class TestFECResult:

    def test_equivalent_result(self):
        r = FECResult(
            status=FECStatus.EQUIVALENT,
            method=FECMethod.EQUIV_FLOW,
            equivalent_points=10,
            total_points=10,
        )
        assert r.passed
        assert "PASS" in r.summary

    def test_not_equivalent_result(self):
        r = FECResult(
            status=FECStatus.NOT_EQUIVALENT,
            method=FECMethod.MITER_SAT,
            counterexample=CounterExample(differing_outputs=["y"]),
        )
        assert not r.passed
        assert "FAIL" in r.summary

    def test_error_result(self):
        r = FECResult(status=FECStatus.ERROR, message="Yosys crashed")
        assert not r.passed
        assert "ERROR" in r.summary

    def test_skipped_result(self):
        r = FECResult(status=FECStatus.SKIPPED, message="No Yosys")
        assert not r.passed
        assert "SKIPPED" in r.summary

    def test_undetermined_result(self):
        r = FECResult(
            status=FECStatus.UNDETERMINED,
            unresolved_points=3,
            total_points=10,
        )
        assert not r.passed
        assert "UNDETERMINED" in r.summary


# ═══════════════════════════════════════════════════════════════════════════════
# UNIT TESTS — CounterExample
# ═══════════════════════════════════════════════════════════════════════════════

class TestCounterExample:

    def test_str_representation(self):
        cex = CounterExample(
            cycle=3,
            inputs={"a": "1'1", "b": "1'0"},
            gold_outputs={"y": "1'1"},
            gate_outputs={"y": "1'0"},
            differing_outputs=["y"],
        )
        s = str(cex)
        assert "Cycle 3" in s
        assert "y" in s
        assert "gold=" in s
        assert "gate=" in s


# ═══════════════════════════════════════════════════════════════════════════════
# UNIT TESTS — INPUT VALIDATION (no Yosys needed)
# ═══════════════════════════════════════════════════════════════════════════════

class TestInputValidation:

    def test_empty_gold(self):
        r = formal_equivalence_check("", AND_GATE_V1)
        assert r.status == FECStatus.ERROR
        assert "empty" in r.message.lower()

    def test_empty_gate(self):
        r = formal_equivalence_check(AND_GATE_V1, "")
        assert r.status == FECStatus.ERROR
        assert "empty" in r.message.lower()

    def test_no_module_in_gold(self):
        r = formal_equivalence_check("assign y = 1;", AND_GATE_V1)
        assert r.status == FECStatus.ERROR
        assert "module name" in r.message.lower()

    def test_no_module_in_gate(self):
        r = formal_equivalence_check(AND_GATE_V1, "assign y = 1;")
        assert r.status == FECStatus.ERROR
        assert "module name" in r.message.lower()

    def test_port_mismatch_missing_port(self):
        r = formal_equivalence_check(AND_GATE_V1, PORT_MISMATCH_MISSING)
        assert r.status == FECStatus.NOT_EQUIVALENT
        assert len(r.port_mismatches) > 0

    def test_port_mismatch_extra_port(self):
        r = formal_equivalence_check(AND_GATE_V1, PORT_MISMATCH_EXTRA)
        assert r.status == FECStatus.NOT_EQUIVALENT

    def test_port_mismatch_direction(self):
        r = formal_equivalence_check(AND_GATE_V1, PORT_MISMATCH_DIRECTION)
        assert r.status == FECStatus.NOT_EQUIVALENT

    def test_port_mismatch_width(self):
        r = formal_equivalence_check(AND_GATE_V1, PORT_MISMATCH_WIDTH)
        assert r.status == FECStatus.NOT_EQUIVALENT


# ═══════════════════════════════════════════════════════════════════════════════
# INTEGRATION TESTS — REQUIRE YOSYS
# These tests actually run Yosys and verify full FEC flow.
# Skip if Yosys is not installed.
# ═══════════════════════════════════════════════════════════════════════════════

requires_yosys = pytest.mark.skipif(
    not yosys_available(),
    reason="Yosys not installed (brew install yosys)"
)


@requires_yosys
class TestFECIdenticalDesigns:
    """Identical designs must always pass."""

    def test_identical_and_gate(self):
        r = formal_equivalence_check(AND_GATE_V1, AND_GATE_V2_IDENTICAL)
        assert r.status == FECStatus.EQUIVALENT
        assert r.passed

    def test_identical_adder(self):
        r = formal_equivalence_check(ADDER_GOLD, ADDER_GOLD)
        assert r.passed

    def test_identical_counter(self):
        r = formal_equivalence_check(COUNTER_GOLD, COUNTER_GOLD)
        assert r.passed

    def test_identical_fsm(self):
        r = formal_equivalence_check(FSM_GOLD, FSM_GOLD)
        assert r.passed

    def test_identical_single_bit(self):
        r = formal_equivalence_check(SINGLE_BIT, SINGLE_BIT)
        assert r.passed

    def test_identical_wide(self):
        r = formal_equivalence_check(WIDE_GOLD, WIDE_GOLD)
        assert r.passed


@requires_yosys
class TestFECLogicallyEquivalent:
    """Different code, same logic — must pass."""

    def test_and_demorgan(self):
        r = formal_equivalence_check(AND_GATE_V1, AND_GATE_V2_EQUIV_STYLE)
        assert r.passed, f"Expected EQUIVALENT, got {r.status}: {r.message}"

    def test_adder_intermediate_wire(self):
        r = formal_equivalence_check(ADDER_GOLD, ADDER_EQUIV)
        assert r.passed, f"Expected EQUIVALENT, got {r.status}: {r.message}"

    def test_mux_case_vs_if(self):
        r = formal_equivalence_check(MUX_GOLD, MUX_EQUIV_IF)
        assert r.passed, f"Expected EQUIVALENT, got {r.status}: {r.message}"

    def test_dff_style_difference(self):
        r = formal_equivalence_check(DFF_GOLD, DFF_EQUIV)
        assert r.passed, f"Expected EQUIVALENT, got {r.status}: {r.message}"

    def test_counter_next_state_wire(self):
        r = formal_equivalence_check(COUNTER_GOLD, COUNTER_EQUIV)
        assert r.passed, f"Expected EQUIVALENT, got {r.status}: {r.message}"

    def test_inverter_xor(self):
        r = formal_equivalence_check(SINGLE_BIT, SINGLE_BIT_EQUIV)
        assert r.passed, f"Expected EQUIVALENT, got {r.status}: {r.message}"

    def test_wide_adder_restructured(self):
        r = formal_equivalence_check(WIDE_GOLD, WIDE_EQUIV)
        assert r.passed, f"Expected EQUIVALENT, got {r.status}: {r.message}"


@requires_yosys
class TestFECFunctionallyDifferent:
    """Functionally different designs — must FAIL."""

    def test_and_vs_or(self):
        r = formal_equivalence_check(AND_GATE_V1, AND_GATE_V2_WRONG)
        assert r.status == FECStatus.NOT_EQUIVALENT

    def test_adder_missing_cin(self):
        r = formal_equivalence_check(ADDER_GOLD, ADDER_WRONG_WIDTH)
        assert r.status == FECStatus.NOT_EQUIVALENT

    def test_mux_swapped_inputs(self):
        r = formal_equivalence_check(MUX_GOLD, MUX_WRONG)
        assert r.status == FECStatus.NOT_EQUIVALENT

    def test_dff_wrong_reset_value(self):
        r = formal_equivalence_check(DFF_GOLD, DFF_WRONG_POLARITY)
        assert r.status == FECStatus.NOT_EQUIVALENT

    def test_counter_wrong_increment(self):
        r = formal_equivalence_check(COUNTER_GOLD, COUNTER_WRONG)
        assert r.status == FECStatus.NOT_EQUIVALENT


@requires_yosys
class TestFECOptimizationTransforms:
    """Optimization transforms that should preserve equivalence."""

    def test_constant_folding(self):
        r = formal_equivalence_check(CONST_FOLD_BEFORE, CONST_FOLD_AFTER)
        assert r.passed, f"Constant folding should be equivalent: {r.message}"

    def test_dead_code_removal(self):
        r = formal_equivalence_check(DEAD_CODE_BEFORE, DEAD_CODE_AFTER)
        assert r.passed, f"Dead code removal should be equivalent: {r.message}"


@requires_yosys
class TestFECMethods:
    """Test specific FEC methods."""

    def test_equiv_method_identical(self):
        r = formal_equivalence_check(
            AND_GATE_V1, AND_GATE_V1, method="equiv")
        assert r.passed
        assert r.method == FECMethod.EQUIV_FLOW

    def test_miter_method_identical(self):
        r = formal_equivalence_check(
            AND_GATE_V1, AND_GATE_V1, method="miter")
        assert r.passed
        assert r.method == FECMethod.MITER_SAT

    def test_equiv_method_different(self):
        r = formal_equivalence_check(
            AND_GATE_V1, AND_GATE_V2_WRONG, method="equiv")
        assert r.status == FECStatus.NOT_EQUIVALENT

    def test_miter_method_different(self):
        r = formal_equivalence_check(
            AND_GATE_V1, AND_GATE_V2_WRONG, method="miter")
        assert r.status == FECStatus.NOT_EQUIVALENT

    def test_auto_selects_best(self):
        r = formal_equivalence_check(AND_GATE_V1, AND_GATE_V1, method="auto")
        assert r.passed


@requires_yosys
class TestFECAssertEquivalent:
    """Test the assert_equivalent convenience wrapper."""

    def test_pass_optimization(self):
        r = assert_equivalent(AND_GATE_V1, AND_GATE_V1, context="optimization")
        assert r.passed

    def test_fail_optimization(self):
        r = assert_equivalent(AND_GATE_V1, AND_GATE_V2_WRONG, context="optimization")
        assert not r.passed
        assert "optimization" in r.message

    def test_fail_message_includes_context(self):
        r = assert_equivalent(
            COUNTER_GOLD, COUNTER_WRONG, context="area_optimization")
        assert not r.passed
        assert "area_optimization" in r.message


# ═══════════════════════════════════════════════════════════════════════════════
# INTEGRATION TESTS — validate_modified_verilog with formal_equiv=True
# ═══════════════════════════════════════════════════════════════════════════════

@requires_yosys
class TestValidationIntegration:
    """Test FEC integration through validate_modified_verilog."""

    def test_optimization_pass(self):
        from shared.validation import validate_modified_verilog
        r = validate_modified_verilog(
            CONST_FOLD_BEFORE, CONST_FOLD_AFTER,
            compile=False, formal_equiv=True, context="optimization",
        )
        assert r.passed

    def test_optimization_fail(self):
        from shared.validation import validate_modified_verilog
        r = validate_modified_verilog(
            AND_GATE_V1, AND_GATE_V2_WRONG,
            compile=False, formal_equiv=True, context="optimization",
        )
        assert not r.passed
        assert any("FEC" in e for e in r.errors)

    def test_healing_no_fec(self):
        """Healing mode should NOT run FEC by default."""
        from shared.validation import validate_modified_verilog
        r = validate_modified_verilog(
            AND_GATE_V1, AND_GATE_V2_WRONG,
            compile=False, formal_equiv=False, context="healing",
        )
        # Should pass structural checks (same ports, etc.)
        # FEC is not run, so functional difference is not caught
        assert r.passed  # structural checks pass


# ═══════════════════════════════════════════════════════════════════════════════
# ERROR HANDLING TESTS
# ═══════════════════════════════════════════════════════════════════════════════

class TestErrorHandling:

    def test_yosys_not_available_returns_error(self):
        """When Yosys is missing, formal_equivalence_check returns ERROR."""
        with patch('shared.formal_equivalence._find_yosys', return_value=None):
            with patch('shared.formal_equivalence._yosys_checked', False):
                r = formal_equivalence_check(AND_GATE_V1, AND_GATE_V1)
                assert r.status == FECStatus.ERROR
                assert "not installed" in r.message.lower() or "yosys" in r.message.lower()

    def test_explicit_module_names(self):
        """Explicit module names should be used even if auto-detect differs."""
        r = formal_equivalence_check(
            AND_GATE_V1, AND_GATE_V1,
            gold_module="and_gate", gate_module="and_gate",
        )
        # Should work or fail with Yosys missing, but not crash
        assert r.status in (
            FECStatus.EQUIVALENT, FECStatus.ERROR, FECStatus.SKIPPED,
        )


# ═══════════════════════════════════════════════════════════════════════════════
# MOCK TESTS — Test FEC logic without requiring Yosys
# ═══════════════════════════════════════════════════════════════════════════════

class TestFECWithMockedYosys:
    """Test FEC flows with mocked Yosys execution."""

    def test_equiv_flow_success(self):
        """Mock Yosys returning 'Equivalence successfully proven'."""
        mock_log = """\
Proved 8 equivalence points.
Of 8 cells, 8 are proven and 0 are unproven.
Equivalence successfully proven!
"""
        with patch('shared.formal_equivalence._find_yosys', return_value="/usr/bin/yosys"):
            with patch('shared.formal_equivalence._run_yosys_script',
                       return_value=(0, mock_log, "")):
                r = formal_equivalence_check(AND_GATE_V1, AND_GATE_V1)
                assert r.status == FECStatus.EQUIVALENT
                assert r.equivalent_points == 8
                assert r.total_points == 8

    def test_equiv_flow_failure_falls_to_miter(self):
        """Mock equiv undetermined, miter finds not-equivalent."""
        equiv_log = "Found 2 unproven $equiv cells:\n  $equiv_1\n  $equiv_2"
        miter_log = "SAT proof finished - model assertions are VIOLATED!"

        call_count = [0]
        def mock_run(script, timeout):
            call_count[0] += 1
            if call_count[0] == 1:
                return (1, equiv_log, "")
            return (0, miter_log, "")

        with patch('shared.formal_equivalence._find_yosys', return_value="/usr/bin/yosys"):
            with patch('shared.formal_equivalence._run_yosys_script', side_effect=mock_run):
                r = formal_equivalence_check(AND_GATE_V1, AND_GATE_V2_WRONG)
                assert r.status == FECStatus.NOT_EQUIVALENT
                assert r.method == FECMethod.COMBINED

    def test_miter_sat_proven(self):
        """Mock SAT proving no assertions violated."""
        mock_log = "SAT proof finished - no assertions are violated!"
        with patch('shared.formal_equivalence._find_yosys', return_value="/usr/bin/yosys"):
            with patch('shared.formal_equivalence._run_yosys_script',
                       return_value=(0, mock_log, "")):
                r = formal_equivalence_check(
                    AND_GATE_V1, AND_GATE_V1, method="miter")
                assert r.status == FECStatus.EQUIVALENT

    def test_yosys_timeout(self):
        """Mock Yosys timing out."""
        with patch('shared.formal_equivalence._find_yosys', return_value="/usr/bin/yosys"):
            with patch('shared.formal_equivalence._run_yosys_script',
                       return_value=(-1, "", "Yosys timed out after 120s")):
                r = formal_equivalence_check(AND_GATE_V1, AND_GATE_V1)
                # Undetermined from equiv, then undetermined from miter
                assert r.status in (FECStatus.UNDETERMINED, FECStatus.ERROR)

    def test_yosys_parse_error(self):
        """Mock Yosys encountering a parse error."""
        mock_log = "ERROR: syntax error in gold.v:3"
        with patch('shared.formal_equivalence._find_yosys', return_value="/usr/bin/yosys"):
            with patch('shared.formal_equivalence._run_yosys_script',
                       return_value=(1, mock_log, mock_log)):
                r = formal_equivalence_check(AND_GATE_V1, AND_GATE_V1)
                assert r.status == FECStatus.ERROR


# ═══════════════════════════════════════════════════════════════════════════════
# STAGE 3 INTEGRATION TESTS (mocked)
# ═══════════════════════════════════════════════════════════════════════════════

class TestStage3FECFields:
    """Test that Stage3Result has FEC fields."""

    def test_fec_fields_exist(self):
        from agents.stage3_optimization.stage3_orchestrator import Stage3Result
        r = Stage3Result()
        assert hasattr(r, 'fec_result')
        assert hasattr(r, 'fec_passed')
        assert hasattr(r, 'fec_power_result')
        assert hasattr(r, 'fec_area_result')
        assert r.fec_passed is False
        assert r.fec_result is None

    def test_summary_includes_fec(self):
        from agents.stage3_optimization.stage3_orchestrator import Stage3Result
        r = Stage3Result()
        r.fec_result = FECResult(status=FECStatus.EQUIVALENT)
        r.fec_passed = True
        assert "FEC: PASS" in r.summary

    def test_summary_includes_fec_fail(self):
        from agents.stage3_optimization.stage3_orchestrator import Stage3Result
        r = Stage3Result()
        r.fec_result = FECResult(status=FECStatus.NOT_EQUIVALENT)
        r.fec_passed = False
        assert "FEC: FAIL" in r.summary
