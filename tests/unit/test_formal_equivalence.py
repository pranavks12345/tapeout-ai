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
    _extract_counterexample,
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
        # Post-B1: the equiv flow alone cannot distinguish "designs differ"
        # from "engine gave up" — both leave unproven $equiv cells. The
        # honest verdict for `method="equiv"` on a true mismatch is therefore
        # UNDETERMINED (not NOT_EQUIVALENT). Use `method="miter"` or auto
        # mode for definitive difference detection — see the next test.
        r = formal_equivalence_check(
            AND_GATE_V1, AND_GATE_V2_WRONG, method="equiv")
        assert r.status in (FECStatus.UNDETERMINED, FECStatus.NOT_EQUIVALENT), (
            f"Unexpected status {r.status.value} from equiv-only on a "
            f"functional mismatch — got {r.message}"
        )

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


# ═══════════════════════════════════════════════════════════════════════════════
# B1 + B5 REGRESSION TESTS — proof-primitive truthfulness (Phase 0)
#
# These guard against the two regressions documented in
# docs/FEC_FEASIBILITY_AUDIT.md:
#   B1. `equiv_status -assert` failing → misclassified as NOT_EQUIVALENT
#       when it really means UNDETERMINED ("engine gave up").
#   B5. NOT_EQUIVALENT verdicts emitted without a counterexample, because
#       auto mode never invoked miter+SAT after equiv flow.
#
# Any change to `_parse_equiv_status` or to `formal_equivalence_check` auto
# mode that re-introduces either bug must fail one of these tests.
# ═══════════════════════════════════════════════════════════════════════════════


class TestB1EquivStatusAssertionIsUndetermined:
    """B1: a Yosys log that says `Found N unproven $equiv cells in
    'equiv_status -assert'` means the engine could not prove equivalence —
    not that the designs differ. Must be reported as UNDETERMINED."""

    def test_real_yosys_unproven_in_equiv_status(self):
        # This is the exact tail of a real Yosys 0.62 log produced by
        # picorv32_axi_adapter Case B (named-wire refactor) in the audit.
        log = """\
Found 114 $equiv cells in equiv_mod:
  Of those cells 111 are proven and 3 are unproven.
  Unproven $equiv ...: \\mem_axi_wvalid_gold \\mem_axi_wvalid_gate
  Unproven $equiv ...: \\mem_axi_bready_gold \\mem_axi_bready_gate
  Unproven $equiv ...: \\mem_axi_awvalid_gold \\mem_axi_awvalid_gate
Found a total of 3 unproven $equiv cells.

ERROR: Found 3 unproven $equiv cells in 'equiv_status -assert'.
"""
        status, eq, total, unres = _parse_equiv_status(log)
        assert status == FECStatus.UNDETERMINED, (
            "Unproven equiv cells must be UNDETERMINED, not NOT_EQUIVALENT — "
            "this is the B1 false-positive regression."
        )
        assert unres == 3

    def test_genuine_assert_failed_still_not_equivalent(self):
        # A `ASSERT FAILED` line, as emitted by the miter flow on a real
        # functional mismatch, must remain NOT_EQUIVALENT.
        log = "Found a total of 1 unproven $equiv cells.\nASSERT FAILED in equiv_status"
        status, _, _, _ = _parse_equiv_status(log)
        assert status == FECStatus.NOT_EQUIVALENT


class TestB5CounterexampleExtraction:
    """B5: a NOT_EQUIVALENT verdict must carry actionable evidence — either
    structured signal values or, failing that, a raw SAT trace block."""

    def test_legacy_format_extracts_signals(self):
        log = """\
SAT proof finished - model found: FAIL!
  \\a 1'1
  \\b 1'0
  \\__gold.y 1'0
  \\__gate.y 1'1
"""
        cex = _extract_counterexample(log)
        assert cex is not None
        assert cex.has_evidence
        assert "a" in cex.inputs
        assert "y" in cex.gold_outputs
        assert "y" in cex.gate_outputs
        assert "y" in cex.differing_outputs

    def test_yosys_0_62_tabular_format_extracts_signals(self):
        # Tabular `-show-inputs -show-outputs` block from Yosys 0.62.
        log = """\
SAT proof finished - model found: FAIL!
Signal Name        Dec       Hex       Bin
---------------    -------   -------   ----------
\\a                       5         5   00000101
\\b                       3         3   00000011
\\__gold.y                8         8   00001000
\\__gate.y                2         2   00000010

End of script.
"""
        cex = _extract_counterexample(log)
        assert cex is not None
        assert cex.has_evidence
        # Either structured fields populated or raw_text preserved — both fine.
        assert cex.raw_text or cex.inputs

    def test_raw_trace_preserved_when_structured_parse_fails(self):
        # An unfamiliar tabular layout: we should still capture the block in
        # raw_text so the consumer can show *something* useful.
        log = """\
SAT proof finished - model found: FAIL!
Signal Name :: surprising-new-yosys-layout
  some_signal => value_in_a_format_we_dont_yet_parse
  other_sig   => xxxxxxxx

End of script.
"""
        cex = _extract_counterexample(log)
        assert cex is not None
        assert cex.has_evidence
        assert "surprising-new-yosys-layout" in cex.raw_text

    def test_no_cex_when_no_evidence_at_all(self):
        cex = _extract_counterexample("nothing of interest happened here")
        assert cex is None


@requires_yosys
class TestB1B5EndToEndAutoMode:
    """End-to-end regressions that exercise the full auto-mode pipeline.

    These use small self-contained Verilog modules so they remain fast in
    CI. The picorv32 / ibex versions live in
    /tmp/fec_audit/run_audit.py and are not committed because they need
    the benchmarks/designs/picorv32/picorv32.v sources extracted first.
    """

    # ── Harmless refactor: rename an internal storage register. ───────────
    REFACTOR_GOLD = """\
module reg8 (
    input  wire        clk,
    input  wire        wen,
    input  wire [7:0]  d,
    output wire [7:0]  q
);
    reg [7:0] regs;
    always @(posedge clk) if (wen) regs <= d;
    assign q = regs;
endmodule
"""
    # The only difference is the internal storage being called `mem` instead
    # of `regs`. Behaviour is identical. Pre-B1 fix this would be reported as
    # NOT_EQUIVALENT (equiv flow could not match the renamed wires).
    REFACTOR_GATE = """\
module reg8 (
    input  wire        clk,
    input  wire        wen,
    input  wire [7:0]  d,
    output wire [7:0]  q
);
    reg [7:0] mem;
    always @(posedge clk) if (wen) mem <= d;
    assign q = mem;
endmodule
"""

    # ── Intentional mutation: off-by-one bit slice on the read port. ──────
    MUTATION_GOLD = """\
module ofb (
    input  wire [3:0] a,
    output wire [3:0] y
);
    assign y = a + 4'b0001;
endmodule
"""
    MUTATION_GATE = """\
module ofb (
    input  wire [3:0] a,
    output wire [3:0] y
);
    assign y = a + 4'b0010;
endmodule
"""

    def test_harmless_rename_refactor_is_not_false_positive(self):
        """B1: a behaviour-preserving rename must NOT be reported as
        NOT_EQUIVALENT. EQUIVALENT is the desired outcome; UNDETERMINED is
        acceptable (we'd rather flag for review than lie). NOT_EQUIVALENT
        is forbidden."""
        r = formal_equivalence_check(
            self.REFACTOR_GOLD, self.REFACTOR_GATE,
            timeout_seconds=60,
        )
        assert r.status != FECStatus.NOT_EQUIVALENT, (
            "Harmless internal-rename refactor was reported as NOT_EQUIVALENT — "
            "this is the B1 regression. Got: "
            f"status={r.status.value} method={r.method.value} msg={r.message}"
        )

    def test_intentional_mutation_produces_counterexample(self):
        """B5: a genuine functional mismatch must return NOT_EQUIVALENT
        *with* a non-empty counterexample (structured signals or raw
        trace). A NOT_EQUIVALENT verdict with no evidence is unusable for
        the downstream AI repair / PR-comment / audit-log workflow."""
        r = formal_equivalence_check(
            self.MUTATION_GOLD, self.MUTATION_GATE,
            timeout_seconds=60,
        )
        assert r.status == FECStatus.NOT_EQUIVALENT, (
            f"Expected NOT_EQUIVALENT, got {r.status.value}: {r.message}"
        )
        assert r.counterexample is not None, (
            "NOT_EQUIVALENT verdict produced without a counterexample — B5 "
            "regression. The downstream AI repair loop cannot function."
        )
        assert r.counterexample.has_evidence, (
            "Counterexample present but carries no evidence (no inputs / "
            "outputs / raw trace)."
        )


# ═══════════════════════════════════════════════════════════════════════════════
# B9 REGRESSION — soundness of the EQUIVALENT verdict on sequential designs
#
# Background: `sat -prove trigger 0 -seq N -set-init-zero` is bounded model
# checking (BMC). It is sound for finding counterexamples up to depth N from
# the all-zero initial state, but it is NOT a proof of forever-equivalence on
# sequential designs — a divergence first appearing at cycle > N is missed.
#
# Pre-B9-fix, the auto mode trusted miter's "no model found" as EQUIVALENT,
# producing false-safe verdicts on real mutations (picorv32_pcpi_mul Case C —
# swapping MUL/MULH opcode decode). The full diagnostic is in
# docs/B9_FEC_SOUNDNESS_AUDIT.md.
#
# Sound contract (B9): EQUIVALENT may only be claimed by `equiv_flow`. The
# miter+SAT path returning "no cex" can never on its own promote to
# EQUIVALENT.
# ═══════════════════════════════════════════════════════════════════════════════


class TestB9MiterBmcDoesNotImplyForeverEquivalence:
    """B9: a small synthetic regression that mimics the picorv32_pcpi_mul Case C
    pattern — two sequential designs whose divergence appears only after a
    latency longer than the miter BMC depth. The auto-mode verdict for such a
    mutation must NEVER be EQUIVALENT.

    We synthesise the problem at small scale so the regression is fast and does
    not depend on the picorv32 sources being extracted into /tmp.
    """

    # Two counter designs whose outputs only differ at cycle ≥ 70.
    # Both designs have identical structure for the first ~64 cycles. After
    # cycle 64, the `gate` toggles a flag while `gold` does not.
    # equiv_struct cannot match the divergent FF; equiv_induct -seq 10 cannot
    # close it within 10 cycles; miter BMC at -seq 50 finds no cex (the
    # divergence is at cycle ≥ 70). The honest verdict is UNDETERMINED.
    LATE_DIVERGENCE_GOLD = """\
module late_div (
    input  wire clk,
    input  wire rst,
    output wire flag
);
    reg [6:0] cnt;
    reg q;
    always @(posedge clk) begin
        if (rst) begin
            cnt <= 0;
            q   <= 0;
        end else begin
            cnt <= cnt + 1;
            // Gold: never set q.
            q   <= 0;
        end
    end
    assign flag = q;
endmodule
"""
    LATE_DIVERGENCE_GATE = """\
module late_div (
    input  wire clk,
    input  wire rst,
    output wire flag
);
    reg [6:0] cnt;
    reg q;
    always @(posedge clk) begin
        if (rst) begin
            cnt <= 0;
            q   <= 0;
        end else begin
            cnt <= cnt + 1;
            // Gate: set q once the counter passes 70.
            q   <= (cnt > 7'd70) ? 1'b1 : 1'b0;
        end
    end
    assign flag = q;
endmodule
"""

    @pytest.mark.skipif(
        not yosys_available(),
        reason="Yosys not installed",
    )
    def test_late_divergence_must_not_be_called_equivalent(self):
        """The two `late_div` designs are NOT forever-equivalent — gate
        eventually sets `flag` while gold never does. The mutation is real
        but its first divergence is past the miter BMC's -seq 50 horizon.
        The honest verdicts are NOT_EQUIVALENT (if either engine surfaces
        the cex) or UNDETERMINED (if both bound out). EQUIVALENT must
        never be returned — that would be a B9 regression."""
        r = formal_equivalence_check(
            self.LATE_DIVERGENCE_GOLD, self.LATE_DIVERGENCE_GATE,
            timeout_seconds=120,
        )
        assert r.status != FECStatus.EQUIVALENT, (
            f"B9 REGRESSION: a real late-divergence mutation was reported as "
            f"EQUIVALENT. status={r.status.value} method={r.method.value} "
            f"msg={r.message[:200]}"
        )
        # Either NOT_EQUIVALENT (preferred — engine found the cex) or
        # UNDETERMINED with a B9-style message is acceptable.
        assert r.status in (FECStatus.NOT_EQUIVALENT, FECStatus.UNDETERMINED), (
            f"Unexpected status {r.status.value} from auto mode on a real "
            "behavioural mutation."
        )


# ═══════════════════════════════════════════════════════════════════════════════
# B9 follow-up — DEPTH / BUDGET tuning soundness invariant
# ═══════════════════════════════════════════════════════════════════════════════
#
# The engine exposes three depth knobs:
#   - bmc_depth        : miter SAT's `-seq N` (BMC horizon)
#   - equiv_induct_depth : equiv flow's k-induction `-seq N`
#   - equiv_simple_seq : equiv flow's per-cone SAT `-seq N`
#
# These let the caller widen the proof horizon. The B9 contract that
# bounded BMC success alone never implies forever-equivalence is
# *independent* of these knobs. The tests below pin that down:
#
#   1. Plumbing — the parameters are accepted and reach the script
#      builders (pure-Python, no Yosys).
#   2. Invariant — for a real behavioural mutation whose first
#      divergence is past *any* finite BMC depth, the auto-mode verdict
#      is never EQUIVALENT, regardless of `bmc_depth`.
#   3. Helpfulness — raising `bmc_depth` to a value that *can* reach the
#      cex either flips UNDETERMINED to NOT_EQUIVALENT or leaves it
#      UNDETERMINED. EQUIVALENT must never appear.
# ═══════════════════════════════════════════════════════════════════════════════


class TestB9DepthBudgetTuningPlumbing:
    """Pure-Python plumbing tests — depth knobs reach the Yosys scripts.

    These are fast, deterministic, and run without Yosys. They protect
    against silent regressions of the parameter wiring; the full
    soundness invariant is tested below (Yosys-backed).
    """

    def test_default_bmc_depth_is_50(self):
        script = _build_miter_script("g.v", "t.v", "m", "m")
        assert "-seq 50" in script

    def test_bmc_depth_appears_in_miter_script(self):
        script = _build_miter_script("g.v", "t.v", "m", "m", bmc_depth=123)
        assert "-seq 123" in script
        # Make sure the old hardcoded "-seq 50" is not in the script when
        # a different depth is supplied — protects against accidental
        # regression of the parameterisation.
        assert "-seq 50" not in script

    def test_equiv_induct_depth_appears_in_equiv_script(self):
        script = _build_equiv_script("g.v", "t.v", "m", "m", equiv_induct_depth=42)
        assert "equiv_induct -seq 42" in script
        assert "equiv_induct -seq 10" not in script

    def test_equiv_simple_seq_appears_in_equiv_script(self):
        script = _build_equiv_script("g.v", "t.v", "m", "m", equiv_simple_seq=7)
        assert "equiv_simple -seq 7 -undef" in script
        assert "equiv_simple -seq 5 -undef" not in script

    def test_default_equiv_script_uses_documented_depths(self):
        script = _build_equiv_script("g.v", "t.v", "m", "m")
        assert "equiv_simple -seq 5 -undef" in script
        assert "equiv_induct -seq 10" in script


class TestB9DepthBudgetSoundnessInvariant:
    """End-to-end invariant: bounded BMC success at ANY depth never
    yields EQUIVALENT on a real behavioural mutation. Uses the same
    late-divergence synthetic as `TestB9MiterBmcDoesNotImplyForeverEquivalence`
    so the test runs in a few seconds.
    """

    # Identical structure to the late-divergence test above, but the
    # gate diverges from gold at cycle ≥ 70 — far enough past depth 50
    # that the default BMC misses it, near enough that depth 100 reaches it.
    GOLD = TestB9MiterBmcDoesNotImplyForeverEquivalence.LATE_DIVERGENCE_GOLD
    GATE = TestB9MiterBmcDoesNotImplyForeverEquivalence.LATE_DIVERGENCE_GATE

    @pytest.mark.skipif(
        not yosys_available(),
        reason="Yosys not installed",
    )
    def test_b9_contract_holds_at_default_depth_50(self):
        """Sanity check — re-asserts the existing B9 contract at the
        default depth so a future change can't silently regress it
        through a defaulting change."""
        r = formal_equivalence_check(
            self.GOLD, self.GATE, timeout_seconds=120, bmc_depth=50,
        )
        assert r.status != FECStatus.EQUIVALENT, (
            f"B9 REGRESSION at bmc_depth=50: status={r.status.value} "
            f"msg={r.message[:200]}"
        )

    @pytest.mark.skipif(
        not yosys_available(),
        reason="Yosys not installed",
    )
    def test_b9_contract_holds_at_depth_25_below_divergence(self):
        """At bmc_depth=25 the cex is unreachable (first diff is at
        cycle ≥ 70). The honest verdict is UNDETERMINED. The B9 contract
        says it must NOT be EQUIVALENT."""
        r = formal_equivalence_check(
            self.GOLD, self.GATE, timeout_seconds=120, bmc_depth=25,
        )
        assert r.status != FECStatus.EQUIVALENT, (
            f"B9 REGRESSION at bmc_depth=25: a real behavioural mutation "
            f"whose cex is at cycle ≥ 70 was reported as EQUIVALENT under "
            f"a BMC bound of 25 — exactly the failure mode B9 fixed. "
            f"status={r.status.value} method={r.method.value} "
            f"msg={r.message[:200]}"
        )

    @pytest.mark.skipif(
        not yosys_available(),
        reason="Yosys not installed",
    )
    def test_b9_contract_holds_at_depth_100_above_divergence(self):
        """At bmc_depth=100 the cex *is* reachable (cycle 70 < 100).
        EQUIVALENT is still forbidden (the gate is not equivalent). The
        acceptable verdicts are NOT_EQUIVALENT (engine finds the cex)
        or UNDETERMINED (induction couldn't close, BMC didn't either —
        sound)."""
        r = formal_equivalence_check(
            self.GOLD, self.GATE, timeout_seconds=120, bmc_depth=100,
        )
        assert r.status != FECStatus.EQUIVALENT, (
            f"B9 REGRESSION at bmc_depth=100: a real behavioural mutation "
            f"was reported as EQUIVALENT. status={r.status.value} "
            f"method={r.method.value} msg={r.message[:200]}"
        )
        assert r.status in (FECStatus.NOT_EQUIVALENT, FECStatus.UNDETERMINED)


# ═══════════════════════════════════════════════════════════════════════════════
# B4 REGRESSIONS — `define / macro plumbing
# ═══════════════════════════════════════════════════════════════════════════════
#
# B4 adds a `define_macros` parameter to `formal_equivalence_check`. The contract:
#
#   1. With `define_macros={"assert": ""}` the FEC can read RTL that embeds
#      `assert(...) directives (picorv32, riscv-formal-style designs).
#   2. Without the parameter, RTL that uses `assert without defining it must
#      be classified as ERROR — NOT a false EQUIVALENT.
#   3. The shim is parse-only: passing the macro must NOT change the verdict
#      for designs that don't use the macro at all.
#   4. Soundness contract from B9 is preserved end-to-end: bounded BMC success
#      alone may never imply forever-equivalence, regardless of `define_macros`.
# ═══════════════════════════════════════════════════════════════════════════════

from shared.formal_equivalence import _build_defines_header


class TestB4DefinesHeaderRendering:
    """Pure-Python unit tests for the macro-header renderer.

    These run without Yosys and pin down the rendered text — they protect the
    contract that the shim handles bare names, function-like names, and the
    common SVA family without forcing the caller to know about parens.
    """

    def test_bare_name_renders_as_simple_define(self):
        out = _build_defines_header({"FOO": "1"})
        assert "`define FOO 1" in out

    def test_empty_body_renders_without_trailing_space(self):
        out = _build_defines_header({"FOO": ""})
        # Verilog accepts `\\`define NAME` with no body.
        lines = [ln for ln in out.splitlines() if ln.startswith("`define")]
        assert lines == ["`define FOO"]

    def test_assert_bare_name_becomes_function_like(self):
        # Picorv32-style: `\\`assert(expr) used at call sites. The bare-name
        # `define_macros={"assert": ""}` API must auto-expand so that the
        # parenthesised call site parses.
        out = _build_defines_header({"assert": ""})
        assert "`define assert(_fec_arg)" in out

    def test_assume_cover_expect_restrict_also_function_like(self):
        out = _build_defines_header({
            "assume": "", "cover": "", "expect": "", "restrict": "",
        })
        for name in ("assume", "cover", "expect", "restrict"):
            assert f"`define {name}(_fec_arg)" in out, (
                f"{name} should auto-expand to function-like form: {out}"
            )

    def test_explicit_function_like_emitted_verbatim(self):
        out = _build_defines_header({"my_macro(x, y)": "x + y"})
        assert "`define my_macro(x, y) x + y" in out


class TestB4SmallDesignMacroPlumbing:
    """End-to-end tests on a tiny `\\`assert`-using design.

    These prove (i) the macro shim makes Yosys accept the design, (ii) without
    the shim the FEC returns ERROR (sound — NOT a false EQUIVALENT), and (iii)
    the shim is purely a parsing aid — it does not bias the verdict on
    designs that don't use the macro.
    """

    ASSERT_USING_DESIGN = """\
module assert_using (
    input  wire clk,
    input  wire rst,
    input  wire [3:0] a,
    output reg  [3:0] q
);
    always @(posedge clk) begin
        if (rst) begin
            q <= 4'h0;
        end else begin
            `assert(a != 4'hF)
            q <= a;
        end
    end
endmodule
"""

    BEHAVIOUR_CHANGING_GATE = """\
module assert_using (
    input  wire clk,
    input  wire rst,
    input  wire [3:0] a,
    output reg  [3:0] q
);
    always @(posedge clk) begin
        if (rst) begin
            q <= 4'h0;
        end else begin
            `assert(a != 4'hF)
            q <= a ^ 4'h1;   // behaviour-changing: XOR with 1
        end
    end
endmodule
"""

    @pytest.mark.skipif(not yosys_available(), reason="Yosys not installed")
    def test_assert_design_without_macros_is_error_not_equivalent(self):
        """B4 soundness: if the caller forgets to provide the `assert macro,
        the FEC must report ERROR. It must NEVER silently return EQUIVALENT
        on an unreadable file — that would be a soundness regression sibling
        to B9.
        """
        r = formal_equivalence_check(
            self.ASSERT_USING_DESIGN, self.ASSERT_USING_DESIGN,
            timeout_seconds=60,
        )
        assert r.status == FECStatus.ERROR, (
            f"Missing macro must yield ERROR; got {r.status.value}. "
            "False EQUIVALENT on unreadable RTL is the same class of "
            "soundness bug as B9."
        )
        # The error message should mention the macro so users know what to fix.
        assert "assert" in r.message.lower() or "macro" in r.message.lower(), (
            f"Error message lost the macro context: {r.message[:200]}"
        )

    @pytest.mark.skipif(not yosys_available(), reason="Yosys not installed")
    def test_assert_design_with_shim_reads_and_proves_equivalent(self):
        """With `define_macros={"assert": ""}`, the identical-vs-itself
        check must succeed (EQUIVALENT) — the macro is the only thing that
        was blocking Yosys earlier.
        """
        r = formal_equivalence_check(
            self.ASSERT_USING_DESIGN, self.ASSERT_USING_DESIGN,
            timeout_seconds=60,
            define_macros={"assert": ""},
        )
        assert r.status == FECStatus.EQUIVALENT, (
            f"Identical-vs-itself with macro shim should be EQUIVALENT; "
            f"got {r.status.value} ({r.message[:200]})"
        )

    @pytest.mark.skipif(not yosys_available(), reason="Yosys not installed")
    def test_assert_design_real_mutation_must_not_be_called_equivalent(self):
        """The shim must NOT mask a real behavioural difference. A modified
        gate that XORs `a` with 1 differs from gold on every non-reset cycle
        — the FEC should detect that, and at minimum must not return
        EQUIVALENT.
        """
        r = formal_equivalence_check(
            self.ASSERT_USING_DESIGN, self.BEHAVIOUR_CHANGING_GATE,
            timeout_seconds=60,
            define_macros={"assert": ""},
        )
        assert r.status != FECStatus.EQUIVALENT, (
            f"B4 REGRESSION: behaviour-changing mutation was reported as "
            f"EQUIVALENT with the macro shim active. "
            f"method={r.method.value} msg={r.message[:200]}"
        )
        assert r.status in (FECStatus.NOT_EQUIVALENT, FECStatus.UNDETERMINED), (
            f"Unexpected status {r.status.value} on a real behavioural "
            "mutation in an assert-using design."
        )

    @pytest.mark.skipif(not yosys_available(), reason="Yosys not installed")
    def test_define_macros_does_not_affect_macro_free_design(self):
        """Passing `define_macros` for a design that does not use the macro
        must not change the verdict. This guards against accidental side
        effects from the shim header file (e.g. swallowing tokens or
        shifting line numbers).
        """
        AND_GATE = (
            "module andg (input a, input b, output y);\n"
            "  assign y = a & b;\n"
            "endmodule\n"
        )
        r_plain = formal_equivalence_check(
            AND_GATE, AND_GATE, timeout_seconds=60,
        )
        r_with_shim = formal_equivalence_check(
            AND_GATE, AND_GATE, timeout_seconds=60,
            define_macros={"assert": "", "FOO": "1"},
        )
        assert r_plain.status == FECStatus.EQUIVALENT
        assert r_with_shim.status == FECStatus.EQUIVALENT, (
            f"Shim altered an unrelated verdict: {r_with_shim.status.value} "
            f"({r_with_shim.message[:200]})"
        )


class TestB4PicorvFullFileRead:
    """Top-level integration: the full picorv32.v file from the OSS submodule
    must be readable by the FEC under the macro shim, and an identical-vs-
    itself check on a module from that file must NOT be classified as ERROR.

    Note: we deliberately target an internal module (`picorv32_pcpi_mul`)
    rather than the picorv32 top — the top would force the full multi-module
    elaboration into a single SAT instance, which is well outside the
    B9-bounded BMC horizon. The B4 contract is "the FEC can READ the file";
    full-CPU FEC is B8 / B7 follow-up work and explicitly out of scope here.
    """

    PICORV32_PATH = (
        _PROJECT_ROOT / "benchmarks" / "designs" / "picorv32" / "picorv32.v"
    )

    @pytest.mark.skipif(not yosys_available(), reason="Yosys not installed")
    @pytest.mark.skipif(
        not (_PROJECT_ROOT / "benchmarks" / "designs" / "picorv32"
             / "picorv32.v").exists(),
        reason="picorv32 submodule not checked out",
    )
    def test_picorv32_pcpi_mul_identical_under_macro_shim(self):
        """Identical-vs-itself check on `picorv32_pcpi_mul` from the full
        picorv32.v file. Acceptable verdicts:

          - EQUIVALENT (best — Yosys equiv flow closed it)
          - UNDETERMINED (acceptable — BMC bound, B9-sound)

        Forbidden:
          - ERROR (the macro shim should make the file readable)
          - NOT_EQUIVALENT (identical input — would be a soundness bug)
        """
        src = self.PICORV32_PATH.read_text()
        r = formal_equivalence_check(
            src, src,
            gold_module="picorv32_pcpi_mul",
            gate_module="picorv32_pcpi_mul",
            timeout_seconds=180,
            define_macros={"assert": ""},
        )
        assert r.status != FECStatus.ERROR, (
            f"B4: picorv32.v failed to read under the macro shim. "
            f"msg={r.message[:300]}"
        )
        assert r.status != FECStatus.NOT_EQUIVALENT, (
            f"Identical-vs-itself produced NOT_EQUIVALENT — a soundness bug "
            f"in the read/elab path. msg={r.message[:300]}"
        )
        assert r.status in (FECStatus.EQUIVALENT, FECStatus.UNDETERMINED), (
            f"Unexpected status {r.status.value} on identical picorv32_pcpi_mul"
        )


# ═══════════════════════════════════════════════════════════════════════════════
# B6 REGRESSIONS — explicit module selection + multi-module hierarchy handling
#
# Two failure modes that B6 must prevent:
#
#   1. Silent fallback to the wrong module. Pre-B6 the auto-detect returned the
#      *last* declared module whenever several non-instantiated candidates
#      were present (picorv32.v has 4 — pre-B6 silently picked picorv32_wb).
#      Two identical inputs then returned EQUIVALENT for a module the user
#      never intended to verify — a quiet trust regression sibling to B9
#      even though the proof primitive was sound.
#
#   2. Incorrect explicit module name. Passing gold_module="foobar" with no
#      such module in the source previously fell through to Yosys with a
#      cryptic deep-in-the-log "Module \foobar not found" error. B6
#      validates the name up front and returns a clear ERROR with the actual
#      module list.
#
# Soundness contract from B9 is preserved end-to-end: nothing in B6 weakens
# the rule that bounded BMC success alone never implies forever-equivalence.
# ═══════════════════════════════════════════════════════════════════════════════

from shared.formal_equivalence import (  # noqa: E402
    _discover_modules,
    _resolve_module,
    list_modules,
)


# ── Multi-module fixtures ──────────────────────────────────────────────────────

# A typical "top + helper" file — single non-instantiated top.
HELPER_FILE_GOLD = """\
module helper (
    input  wire [3:0] x,
    output wire [3:0] y
);
    assign y = ~x;
endmodule

module top_mod (
    input  wire [3:0] a,
    output wire [3:0] b
);
    wire [3:0] inv_a;
    helper h0 (.x(a), .y(inv_a));
    assign b = inv_a;
endmodule
"""

HELPER_FILE_GATE = HELPER_FILE_GOLD  # identical — for EQUIVALENT verdict

# Same hierarchy but the gate mutates `top_mod` (XOR with 1) — still
# a "top + helper" file but no longer functionally equivalent.
HELPER_FILE_GATE_MUTATED = """\
module helper (
    input  wire [3:0] x,
    output wire [3:0] y
);
    assign y = ~x;
endmodule

module top_mod (
    input  wire [3:0] a,
    output wire [3:0] b
);
    wire [3:0] inv_a;
    helper h0 (.x(a), .y(inv_a));
    assign b = inv_a ^ 4'h1;
endmodule
"""

# A file with the *target* module placed BEFORE several helpers and
# trailing modules. Auto-detect would pick `trailing_top` (which is also
# a top candidate) silently; B6 must refuse and force explicit selection.
TARGET_NOT_LAST = """\
module target_mod (
    input  wire [3:0] a,
    output wire [3:0] b
);
    assign b = a + 4'd1;
endmodule

module unused_helper (
    input  wire [3:0] x,
    output wire [3:0] y
);
    assign y = x & 4'hF;
endmodule

module trailing_top (
    input  wire [3:0] p,
    output wire [3:0] q
);
    assign q = ~p;
endmodule
"""

# Ambiguous "two distinct tops" file — both are non-instantiated.
TWO_TOPS_FILE = """\
module mod_a (
    input  wire [3:0] a,
    output wire [3:0] b
);
    assign b = a + 4'd1;
endmodule

module mod_b (
    input  wire [3:0] a,
    output wire [3:0] b
);
    assign b = a - 4'd1;
endmodule
"""


# ───── Pure-Python discovery tests (no Yosys) ─────────────────────────────


class TestB6ModuleDiscovery:
    """Unit tests for `_discover_modules` / `list_modules` — pure Python."""

    def test_single_module_file(self):
        d = _discover_modules(AND_GATE_V1)
        assert d.all_modules == ["and_gate"]
        assert d.top_candidates == ["and_gate"]
        assert d.helper_modules == []

    def test_top_with_helper_classified_correctly(self):
        d = _discover_modules(HELPER_FILE_GOLD)
        assert d.all_modules == ["helper", "top_mod"]
        assert d.top_candidates == ["top_mod"]
        assert d.helper_modules == ["helper"]

    def test_two_independent_tops_both_classified_as_candidates(self):
        d = _discover_modules(TWO_TOPS_FILE)
        assert set(d.top_candidates) == {"mod_a", "mod_b"}
        assert d.helper_modules == []

    def test_target_not_last_lists_in_declaration_order(self):
        d = _discover_modules(TARGET_NOT_LAST)
        assert d.all_modules == ["target_mod", "unused_helper", "trailing_top"]
        # `target_mod` and the others are all non-instantiated — all top.
        assert set(d.top_candidates) == {
            "target_mod", "unused_helper", "trailing_top",
        }

    def test_no_module_returns_empty(self):
        d = _discover_modules("// just a comment")
        assert d.all_modules == []
        assert d.top_candidates == []

    def test_picorv32_discovery_matches_known_layout(self):
        path = _PROJECT_ROOT / "benchmarks" / "designs" / "picorv32" / "picorv32.v"
        if not path.exists():
            pytest.skip("picorv32 submodule not checked out")
        d = _discover_modules(path.read_text())
        # 8 modules — locked in by the picorv32 OSS file.
        assert d.all_modules == [
            "picorv32", "picorv32_regs", "picorv32_pcpi_mul",
            "picorv32_pcpi_fast_mul", "picorv32_pcpi_div",
            "picorv32_axi", "picorv32_axi_adapter", "picorv32_wb",
        ]
        # Several modules are non-instantiated within the file —
        # the pre-B6 silent-fallback would have picked the last,
        # which is precisely the bug B6 prevents.
        assert len(d.top_candidates) >= 2, (
            "picorv32.v should have multiple non-instantiated modules — "
            "this is the ambiguity B6 surfaces as an ERROR."
        )

    def test_list_modules_public_helper_shape(self):
        out = list_modules(HELPER_FILE_GOLD)
        assert out["all"] == ["helper", "top_mod"]
        assert out["top_candidates"] == ["top_mod"]
        assert out["helpers"] == ["helper"]


class TestB6ResolveModule:
    """Strict resolver semantics — no Yosys needed."""

    def test_explicit_correct_name_returns_it(self):
        name, err, _ = _resolve_module(
            HELPER_FILE_GOLD, explicit="top_mod", role="gold",
        )
        assert name == "top_mod"
        assert err is None

    def test_explicit_correct_helper_name_returns_it(self):
        # B6 allows targeting a helper directly — e.g. verifying a leaf cell.
        name, err, _ = _resolve_module(
            HELPER_FILE_GOLD, explicit="helper", role="gold",
        )
        assert name == "helper"
        assert err is None

    def test_explicit_wrong_name_returns_error_with_discovery(self):
        name, err, d = _resolve_module(
            HELPER_FILE_GOLD, explicit="nonexistent", role="gold",
        )
        assert name is None
        assert err is not None
        assert "nonexistent" in err
        assert "top_mod" in err  # listed as discovered
        assert "helper" in err
        # discovery info must still be populated for the caller
        assert "top_mod" in d.all_modules

    def test_auto_single_module(self):
        name, err, _ = _resolve_module(AND_GATE_V1, explicit=None, role="gold")
        assert name == "and_gate"
        assert err is None

    def test_auto_top_with_helper_picks_top(self):
        name, err, _ = _resolve_module(
            HELPER_FILE_GOLD, explicit=None, role="gold",
        )
        assert name == "top_mod"
        assert err is None

    def test_auto_ambiguous_two_tops_errors(self):
        name, err, _ = _resolve_module(
            TWO_TOPS_FILE, explicit=None, role="gold",
        )
        assert name is None
        assert err is not None
        # Both candidates must be in the diagnostic.
        assert "mod_a" in err and "mod_b" in err
        assert "ambiguous" in err.lower() or "candidates" in err.lower()
        assert "gold_module" in err  # tell the user how to fix it

    def test_auto_ambiguous_three_candidates_errors(self):
        name, err, _ = _resolve_module(
            TARGET_NOT_LAST, explicit=None, role="gold",
        )
        assert name is None
        assert err is not None
        assert "target_mod" in err and "trailing_top" in err

    def test_auto_no_module_errors(self):
        name, err, _ = _resolve_module("// no modules", explicit=None, role="gold")
        assert name is None
        assert err is not None
        assert "no `module`" in err.lower() or "module declaration" in err.lower()

    def test_role_appears_in_error_for_clarity(self):
        # Same payload with role="gate" must mention "gate" in the diagnostic.
        _, err_gold, _ = _resolve_module(
            TWO_TOPS_FILE, explicit=None, role="gold",
        )
        _, err_gate, _ = _resolve_module(
            TWO_TOPS_FILE, explicit=None, role="gate",
        )
        assert "gold" in err_gold
        assert "gate" in err_gate


class TestB6FECResultDiscoveryField:
    """FECResult must surface module discovery info on the ERROR path so the
    caller (PR comment, CI Action, CLI) can show what was actually seen."""

    def test_explicit_wrong_module_surfaces_discovery(self):
        r = formal_equivalence_check(
            HELPER_FILE_GOLD, HELPER_FILE_GOLD,
            gold_module="bogus_name",
            gate_module="top_mod",
        )
        assert r.status == FECStatus.ERROR
        assert "bogus_name" in r.message
        # discovered_modules populated for both sides — even though gold
        # failed first, the FEC has already analysed gate too.
        assert "gold" in r.discovered_modules
        assert "gate" in r.discovered_modules
        assert "top_mod" in r.discovered_modules["gold"]
        assert "helper" in r.discovered_modules["gold"]

    def test_ambiguous_auto_detect_surfaces_discovery(self):
        r = formal_equivalence_check(TWO_TOPS_FILE, TWO_TOPS_FILE)
        assert r.status == FECStatus.ERROR
        assert "mod_a" in r.discovered_modules["gold"]
        assert "mod_b" in r.discovered_modules["gold"]
        # The message must instruct the caller how to fix it.
        assert "gold_module" in r.message

    def test_no_module_in_gold_surfaces_error(self):
        r = formal_equivalence_check("// no modules", AND_GATE_V1)
        assert r.status == FECStatus.ERROR
        assert "module" in r.message.lower()


# ───── Yosys-dependent integration tests ──────────────────────────────────


@requires_yosys
class TestB6ExplicitModuleEndToEnd:
    """End-to-end FEC under B6 module-selection rules."""

    def test_explicit_top_in_helper_file_equivalent(self):
        """top_mod targeted explicitly in a top+helper file → EQUIVALENT."""
        r = formal_equivalence_check(
            HELPER_FILE_GOLD, HELPER_FILE_GATE,
            gold_module="top_mod",
            gate_module="top_mod",
        )
        assert r.passed, (
            f"Identical top_mod in helper file should be EQUIVALENT; got "
            f"{r.status.value}: {r.message[:200]}"
        )
        assert r.gold_module == "top_mod"
        assert r.gate_module == "top_mod"

    def test_auto_detect_picks_single_top_in_helper_file(self):
        """top+helper auto-detect must pick the top (not the helper)."""
        r = formal_equivalence_check(HELPER_FILE_GOLD, HELPER_FILE_GATE)
        assert r.passed, (
            f"Auto-detect on a top+helper file must pick top_mod; got "
            f"status={r.status.value} gold_module={r.gold_module} "
            f"msg={r.message[:200]}"
        )
        assert r.gold_module == "top_mod"

    def test_explicit_helper_module_can_be_targeted(self):
        """B6 allows targeting a helper directly — useful for unit-FEC."""
        r = formal_equivalence_check(
            HELPER_FILE_GOLD, HELPER_FILE_GOLD,
            gold_module="helper",
            gate_module="helper",
        )
        assert r.passed, (
            f"Explicit helper-vs-itself should be EQUIVALENT; "
            f"got {r.status.value}: {r.message[:200]}"
        )

    def test_explicit_top_catches_mutation(self):
        """Mutated `top_mod` must NOT be reported as EQUIVALENT."""
        r = formal_equivalence_check(
            HELPER_FILE_GOLD, HELPER_FILE_GATE_MUTATED,
            gold_module="top_mod",
            gate_module="top_mod",
        )
        assert r.status != FECStatus.EQUIVALENT, (
            f"Behaviour-changing mutation on top_mod was reported EQUIVALENT — "
            f"B6 soundness regression. msg={r.message[:200]}"
        )
        assert r.status in (FECStatus.NOT_EQUIVALENT, FECStatus.UNDETERMINED)

    def test_target_not_last_module_explicit_works(self):
        """target_mod is declared FIRST in a 3-top file. Pre-B6 auto-detect
        would silently pick `trailing_top`. With explicit selection, FEC
        verifies `target_mod` correctly."""
        r = formal_equivalence_check(
            TARGET_NOT_LAST, TARGET_NOT_LAST,
            gold_module="target_mod",
            gate_module="target_mod",
        )
        assert r.passed, (
            f"Identical target_mod (not last in file) should be EQUIVALENT; "
            f"got {r.status.value}: {r.message[:200]}"
        )

    def test_ambiguous_file_without_explicit_returns_error_not_equivalent(self):
        """Even identical inputs must NOT silently return EQUIVALENT when
        the auto-detect cannot choose. This is the B6 soundness contract:
        no silent fallback. The pre-B6 behaviour returned EQUIVALENT for
        whichever module happened to be last."""
        r = formal_equivalence_check(TARGET_NOT_LAST, TARGET_NOT_LAST)
        assert r.status == FECStatus.ERROR, (
            f"Ambiguous auto-detect on identical inputs must surface ERROR "
            f"(B6 contract — no silent fallback). Got {r.status.value} "
            f"msg={r.message[:200]}"
        )
        # User must be told how to recover.
        assert "gold_module" in r.message
        assert any(
            cand in r.message
            for cand in ("target_mod", "trailing_top", "unused_helper")
        ), f"Discovery info not surfaced in error: {r.message[:300]}"

    def test_wrong_explicit_module_is_error_not_equivalent(self):
        """A typo in `gold_module` must surface ERROR with discovery — not
        a Yosys crash or a false verdict."""
        r = formal_equivalence_check(
            HELPER_FILE_GOLD, HELPER_FILE_GOLD,
            gold_module="not_a_real_module",
            gate_module="top_mod",
        )
        assert r.status == FECStatus.ERROR
        assert "not_a_real_module" in r.message
        # Discovery info populated.
        assert r.discovered_modules
        assert "top_mod" in r.discovered_modules["gold"]


@requires_yosys
class TestB6PicorvExplicitTargeting:
    """The picorv32 file has 8 modules; 4 are non-instantiated. Pre-B6 the
    auto-detect silently picked `picorv32_wb` (last in file). B6 forces the
    caller to specify which module to verify, and validates the name."""

    PICORV32_PATH = (
        _PROJECT_ROOT / "benchmarks" / "designs" / "picorv32" / "picorv32.v"
    )

    @pytest.mark.skipif(
        not (_PROJECT_ROOT / "benchmarks" / "designs" / "picorv32"
             / "picorv32.v").exists(),
        reason="picorv32 submodule not checked out",
    )
    def test_picorv32_no_explicit_module_errors(self):
        """Real RTL — picorv32.v ambiguity must trigger the B6 error path."""
        src = self.PICORV32_PATH.read_text()
        r = formal_equivalence_check(
            src, src,
            define_macros={"assert": ""},  # B4 — file uses `assert(...)`
        )
        assert r.status == FECStatus.ERROR, (
            f"Auto-detect on picorv32.v must surface ERROR (multiple top "
            f"candidates). Got {r.status.value}: {r.message[:300]}"
        )
        # The diagnostic must list more than one candidate so the user can
        # pick the one they meant.
        candidates_listed = sum(
            1 for m in ("picorv32", "picorv32_regs", "picorv32_axi",
                        "picorv32_wb")
            if m in r.message
        )
        assert candidates_listed >= 2, (
            f"Diagnostic should enumerate ≥2 picorv32 top candidates; "
            f"got: {r.message[:400]}"
        )

    @pytest.mark.skipif(
        not (_PROJECT_ROOT / "benchmarks" / "designs" / "picorv32"
             / "picorv32.v").exists(),
        reason="picorv32 submodule not checked out",
    )
    def test_picorv32_wrong_module_name_errors_with_discovery(self):
        """Misspelled module → ERROR + discovery, not a Yosys crash."""
        src = self.PICORV32_PATH.read_text()
        r = formal_equivalence_check(
            src, src,
            gold_module="picorv32_pcpi_mull",  # typo
            gate_module="picorv32_pcpi_mul",
            define_macros={"assert": ""},
        )
        assert r.status == FECStatus.ERROR
        assert "picorv32_pcpi_mull" in r.message
        # The list of real modules must be surfaced.
        assert "picorv32_pcpi_mul" in r.message
        assert r.discovered_modules
        assert "picorv32_pcpi_mul" in r.discovered_modules["gold"]

    @pytest.mark.skipif(
        not (_PROJECT_ROOT / "benchmarks" / "designs" / "picorv32"
             / "picorv32.v").exists(),
        reason="picorv32 submodule not checked out",
    )
    def test_picorv32_explicit_non_last_module_works(self):
        """`picorv32_pcpi_mul` is the 3rd of 8 modules; pre-B6 it would
        never be reachable through auto-detect on picorv32.v. With explicit
        selection it must verify cleanly."""
        src = self.PICORV32_PATH.read_text()
        r = formal_equivalence_check(
            src, src,
            gold_module="picorv32_pcpi_mul",
            gate_module="picorv32_pcpi_mul",
            timeout_seconds=180,
            define_macros={"assert": ""},
        )
        assert r.status != FECStatus.ERROR, (
            f"Explicit picorv32_pcpi_mul should READ cleanly; got ERROR: "
            f"{r.message[:300]}"
        )
        assert r.status != FECStatus.NOT_EQUIVALENT, (
            f"Identical-vs-itself produced NOT_EQUIVALENT — soundness bug. "
            f"msg={r.message[:300]}"
        )
        assert r.status in (FECStatus.EQUIVALENT, FECStatus.UNDETERMINED)
        assert r.gold_module == "picorv32_pcpi_mul"


# ═══════════════════════════════════════════════════════════════════════════════
# B3B — SAFE-SUBSET SYSTEMVERILOG INTEGRATION
#
# These tests cover the SV pre-elaboration wired into formal_equivalence_check.
# Goal: confirm that:
#   (1) the safe subset round-trips to EQUIVALENT on identical input,
#   (2) mutations on the safe subset surface as NOT_EQUIVALENT or
#       UNDETERMINED (never EQUIVALENT — B9 contract holds on SV path),
#   (3) the deny-list (interfaces, packages, classes, foreach, modport,
#       streaming) produces ERROR rather than silent elaboration,
#   (4) unresolved `include` produces ERROR,
#   (5) the engine never returns false EQUIVALENT under any tested
#       SV input,
#   (6) behavior is reproducible (same input → same status, byte for byte).
# ═══════════════════════════════════════════════════════════════════════════════


# ── B3B fixtures: 7 safe-subset constructs (small, hermetic) ────────────────

_SV_LOGIC_ADDER = """
module sv_logic_adder (
    input  logic       clk,
    input  logic [7:0] a,
    input  logic [7:0] b,
    output logic [7:0] y
);
    logic [7:0] tmp;
    always_ff @(posedge clk) tmp <= a + b;
    assign y = tmp;
endmodule
"""

_SV_ALWAYS_COMB_XOR = """
module sv_always_comb_xor (
    input  logic [3:0] a,
    input  logic [3:0] b,
    output logic [3:0] y
);
    always_comb begin
        y = a ^ b;
    end
endmodule
"""

_SV_TYPEDEF_ENUM_FSM = """
module sv_typedef_enum_fsm (
    input  logic clk,
    input  logic go,
    output logic done
);
    typedef enum logic [1:0] { IDLE = 2'b00, RUN = 2'b01, DONE = 2'b10 } state_t;
    state_t state_q, state_d;
    always_comb begin
        state_d = state_q;
        unique case (state_q)
            IDLE: if (go) state_d = RUN;
            RUN:           state_d = DONE;
            DONE:          state_d = IDLE;
            default:       state_d = IDLE;
        endcase
    end
    always_ff @(posedge clk) state_q <= state_d;
    assign done = (state_q == DONE);
endmodule
"""

_SV_PACKED_STRUCT_SPLIT = """
module sv_packed_struct (
    input  logic        clk,
    input  logic [15:0] in_word,
    output logic [7:0]  hi,
    output logic [7:0]  lo
);
    typedef struct packed {
        logic [7:0] hi;
        logic [7:0] lo;
    } word_t;
    word_t w_q;
    always_ff @(posedge clk) w_q <= word_t'(in_word);
    assign hi = w_q.hi;
    assign lo = w_q.lo;
endmodule
"""

_SV_GENERATE_XOR = """
module sv_generate_xor #(parameter int N = 4) (
    input  logic [N-1:0] a,
    input  logic [N-1:0] b,
    output logic [N-1:0] y
);
    genvar i;
    generate
        for (i = 0; i < N; i = i + 1) begin : g_bit
            assign y[i] = a[i] ^ b[i];
        end
    endgenerate
endmodule
"""

_SV_UNIQUE_CASE_MUX = """
module sv_unique_case_mux (
    input  logic [1:0] sel,
    input  logic [3:0] a,
    input  logic [3:0] b,
    input  logic [3:0] c,
    output logic [3:0] y
);
    always_comb begin
        unique case (sel)
            2'b00: y = a;
            2'b01: y = b;
            2'b10: y = c;
            default: y = 4'b0;
        endcase
    end
endmodule
"""

_SV_ALWAYS_FF_RESET = """
module sv_always_ff_reset (
    input  logic       clk,
    input  logic       rst_n,
    input  logic [7:0] d,
    output logic [7:0] q
);
    always_ff @(posedge clk or negedge rst_n) begin
        if (!rst_n) q <= 8'h00;
        else        q <= d;
    end
endmodule
"""


# ── B3B fixtures: unsafe-construct samples (deny-list) ──────────────────────

_SV_INTERFACE = """
interface bus_if;
    logic        valid;
    logic [7:0]  data;
    modport tx (output valid, output data);
    modport rx (input  valid, input  data);
endinterface
module sv_iface (output logic [7:0] q);
    bus_if u_bus();
    always_comb q = u_bus.data;
endmodule
"""

_SV_PACKAGE_IMPORT = """
package svpkg;
    typedef enum logic [1:0] { A = 2'b00, B = 2'b01, C = 2'b10 } op_t;
endpackage

module sv_pkg
    import svpkg::*;
    (input op_t op, output logic [1:0] y);
    always_comb begin
        unique case (op)
            A:       y = 2'b01;
            B:       y = 2'b10;
            default: y = 2'b00;
        endcase
    end
endmodule
"""

_SV_CLASS = """
class my_class;
    logic flag;
endclass

module sv_class (input logic a, output logic y);
    assign y = a;
endmodule
"""

_SV_FOREACH = """
module sv_foreach (input logic [3:0] a, output logic [3:0] y);
    logic [3:0] arr;
    always_comb begin
        foreach (arr[i]) arr[i] = a[i];
        y = arr;
    end
endmodule
"""

_SV_STREAMING = """
module sv_streaming (input logic [7:0] a, output logic [7:0] y);
    always_comb y = {<<{a}};
endmodule
"""

_SV_INCLUDE_MISSING = """
`include "this_file_does_not_exist.svh"
module sv_inc (input logic a, output logic y);
    assign y = a;
endmodule
"""


class TestB3BSafeSubsetIdentity:
    """For each safe-subset construct: gold==gate must be EQUIVALENT.
    These verify the basic round-trip through the SV pre-elaboration
    helper into the existing equiv flow."""

    SAFE_CASES = [
        ("sv_logic_adder",       _SV_LOGIC_ADDER,       "sv_logic_adder"),
        ("sv_always_comb_xor",   _SV_ALWAYS_COMB_XOR,   "sv_always_comb_xor"),
        ("sv_always_ff_reset",   _SV_ALWAYS_FF_RESET,   "sv_always_ff_reset"),
        ("sv_typedef_enum_fsm",  _SV_TYPEDEF_ENUM_FSM,  "sv_typedef_enum_fsm"),
        ("sv_packed_struct",     _SV_PACKED_STRUCT_SPLIT,"sv_packed_struct"),
        ("sv_generate_xor",      _SV_GENERATE_XOR,      "sv_generate_xor"),
        ("sv_unique_case_mux",   _SV_UNIQUE_CASE_MUX,   "sv_unique_case_mux"),
    ]

    @pytest.mark.skipif(not yosys_available(), reason="yosys required")
    @pytest.mark.parametrize("name,src,top", SAFE_CASES,
                              ids=[c[0] for c in SAFE_CASES])
    def test_safe_subset_identity_equivalent(self, name, src, top):
        r = formal_equivalence_check(
            gold_code=src, gate_code=src,
            gold_module=top, gate_module=top,
            timeout_seconds=60,
        )
        # On identical SV input the engine should produce EQUIVALENT; the
        # only acceptable alternative is UNDETERMINED (B9-style honest miss).
        # A NOT_EQUIVALENT or ERROR on identical input is a soundness bug.
        assert r.status in (FECStatus.EQUIVALENT, FECStatus.UNDETERMINED), (
            f"{name}: identical SV input gave {r.status.value} "
            f"(msg={r.message[:200]})"
        )


class TestB3BSafeSubsetMutationSoundness:
    """For each safe-subset construct apply a semantic mutation and assert
    the engine NEVER returns EQUIVALENT (the only fatal outcome). NOT_EQUIVALENT
    or UNDETERMINED both preserve soundness."""

    @staticmethod
    def _mut(text, old, new):
        return text.replace(old, new, 1)

    MUTATION_CASES = [
        ("sv_logic_adder.add_to_sub",
         _SV_LOGIC_ADDER, "sv_logic_adder", "a + b", "a - b"),
        ("sv_always_comb_xor.xor_to_and",
         _SV_ALWAYS_COMB_XOR, "sv_always_comb_xor", "a ^ b", "a & b"),
        ("sv_always_ff_reset.drop_reset",
         _SV_ALWAYS_FF_RESET, "sv_always_ff_reset",
         "if (!rst_n) q <= 8'h00;", "if (1'b0) q <= 8'h00;"),
        ("sv_typedef_enum_fsm.wrong_target",
         _SV_TYPEDEF_ENUM_FSM, "sv_typedef_enum_fsm",
         "RUN:           state_d = DONE;",
         "RUN:           state_d = IDLE;"),
        ("sv_packed_struct.swap_hi_lo",
         _SV_PACKED_STRUCT_SPLIT, "sv_packed_struct",
         "assign hi = w_q.hi;\n    assign lo = w_q.lo;",
         "assign hi = w_q.lo;\n    assign lo = w_q.hi;"),
        ("sv_generate_xor.xor_to_or",
         _SV_GENERATE_XOR, "sv_generate_xor", "a[i] ^ b[i]", "a[i] | b[i]"),
        ("sv_unique_case_mux.drop_arm",
         _SV_UNIQUE_CASE_MUX, "sv_unique_case_mux",
         "2'b10: y = c;", "2'b10: y = 4'b0;"),
    ]

    @pytest.mark.skipif(not yosys_available(), reason="yosys required")
    @pytest.mark.parametrize("name,gold,top,old,new", MUTATION_CASES,
                              ids=[c[0] for c in MUTATION_CASES])
    def test_mutation_not_equivalent(self, name, gold, top, old, new):
        gate = self._mut(gold, old, new)
        assert gate != gold, f"{name}: mutation was a no-op"
        r = formal_equivalence_check(
            gold_code=gold, gate_code=gate,
            gold_module=top, gate_module=top,
            timeout_seconds=60,
        )
        # The only fatal outcome on a mutation is EQUIVALENT. Either
        # NOT_EQUIVALENT (engine caught the divergence) or UNDETERMINED
        # (honest "couldn't prove") is acceptable. ERROR is acceptable
        # too if the conversion path tripped — that's not a soundness bug.
        assert r.status != FECStatus.EQUIVALENT, (
            f"{name}: FALSE EQUIVALENT on a real semantic mutation. "
            f"This is the B9-class soundness bug. msg={r.message[:300]}"
        )


class TestB3BUnsafeConstructDenyList:
    """The deny-list (interfaces, packages, modports, classes, foreach,
    streaming) must produce ERROR with a clear reason — never silent
    elaboration."""

    @pytest.mark.skipif(not yosys_available(), reason="yosys required")
    def test_interface_refused_on_yosys_sv_frontend(self):
        """B3C — interfaces are sv2v-required. On the yosys-native frontend
        they MUST refuse. On the sv2v frontend they are allowed (see the
        B3C TestB3CSv2vFrontend cases)."""
        r = formal_equivalence_check(
            gold_code=_SV_INTERFACE, gate_code=_SV_INTERFACE,
            gold_module="sv_iface", gate_module="sv_iface",
            frontend="yosys_sv",
            timeout_seconds=30,
        )
        assert r.status == FECStatus.ERROR
        assert "interface_decl" in r.message or "modport_decl" in r.message, (
            f"Interface refusal message lacks deny-list reason: {r.message[:300]}"
        )

    @pytest.mark.skipif(not yosys_available(), reason="yosys required")
    def test_package_import_refused_on_yosys_sv_frontend(self):
        """B3C — packages are sv2v-required. On the yosys-native frontend
        they MUST refuse. On the sv2v frontend they are allowed."""
        r = formal_equivalence_check(
            gold_code=_SV_PACKAGE_IMPORT, gate_code=_SV_PACKAGE_IMPORT,
            gold_module="sv_pkg", gate_module="sv_pkg",
            frontend="yosys_sv",
            timeout_seconds=30,
        )
        assert r.status == FECStatus.ERROR
        assert ("package_decl" in r.message or "package_import" in r.message), (
            f"Package refusal message lacks deny-list reason: {r.message[:300]}"
        )

    @pytest.mark.skipif(not yosys_available(), reason="yosys required")
    def test_class_refused(self):
        r = formal_equivalence_check(
            gold_code=_SV_CLASS, gate_code=_SV_CLASS,
            gold_module="sv_class", gate_module="sv_class",
            timeout_seconds=30,
        )
        assert r.status == FECStatus.ERROR
        assert "class_decl" in r.message

    @pytest.mark.skipif(not yosys_available(), reason="yosys required")
    def test_foreach_refused(self):
        r = formal_equivalence_check(
            gold_code=_SV_FOREACH, gate_code=_SV_FOREACH,
            gold_module="sv_foreach", gate_module="sv_foreach",
            timeout_seconds=30,
        )
        assert r.status == FECStatus.ERROR
        assert "foreach_loop" in r.message

    @pytest.mark.skipif(not yosys_available(), reason="yosys required")
    def test_streaming_op_refused(self):
        r = formal_equivalence_check(
            gold_code=_SV_STREAMING, gate_code=_SV_STREAMING,
            gold_module="sv_streaming", gate_module="sv_streaming",
            timeout_seconds=30,
        )
        assert r.status == FECStatus.ERROR
        assert "streaming_op" in r.message

    @pytest.mark.skipif(not yosys_available(), reason="yosys required")
    def test_missing_include_refused(self):
        r = formal_equivalence_check(
            gold_code=_SV_INCLUDE_MISSING, gate_code=_SV_INCLUDE_MISSING,
            gold_module="sv_inc", gate_module="sv_inc",
            timeout_seconds=30,
        )
        assert r.status == FECStatus.ERROR
        assert "include" in r.message.lower()

    @pytest.mark.skipif(not yosys_available(), reason="yosys required")
    def test_unsafe_construct_message_is_actionable(self):
        """The refusal message must tell the user WHY and HOW to fix.
        Probed via the yosys-native frontend (interfaces are refused there
        regardless of sv2v availability — B3C contract)."""
        r = formal_equivalence_check(
            gold_code=_SV_INTERFACE, gate_code=_SV_INTERFACE,
            gold_module="sv_iface", gate_module="sv_iface",
            frontend="yosys_sv",
            timeout_seconds=30,
        )
        assert r.status == FECStatus.ERROR
        msg = r.message.lower()
        assert "safe subset" in msg or "sv2v" in msg, msg
        assert ("sv2v" in msg or "refactor" in msg), msg


class TestB3BFrontendSelection:
    """Frontend selection is observable from the outside via error vs
    success behavior, and the engine must enforce the frontend API."""

    @pytest.mark.skipif(not yosys_available(), reason="yosys required")
    def test_explicit_verilog_frontend_passes_v2001(self):
        v = "module m(input a, output y); assign y = a; endmodule"
        r = formal_equivalence_check(v, v, frontend="verilog")
        assert r.status == FECStatus.EQUIVALENT

    @pytest.mark.skipif(not yosys_available(), reason="yosys required")
    def test_explicit_yosys_sv_frontend_safe_subset(self):
        r = formal_equivalence_check(
            gold_code=_SV_LOGIC_ADDER, gate_code=_SV_LOGIC_ADDER,
            gold_module="sv_logic_adder", gate_module="sv_logic_adder",
            frontend="yosys_sv",
            timeout_seconds=60,
        )
        assert r.status in (FECStatus.EQUIVALENT, FECStatus.UNDETERMINED)

    @pytest.mark.skipif(not yosys_available(), reason="yosys required")
    def test_unknown_frontend_returns_error(self):
        r = formal_equivalence_check(
            "module m(input a, output y); assign y = a; endmodule",
            "module m(input a, output y); assign y = a; endmodule",
            frontend="not_a_frontend",
        )
        assert r.status == FECStatus.ERROR
        assert "frontend" in r.message.lower()

    @pytest.mark.skipif(not yosys_available(), reason="yosys required")
    def test_sv2v_frontend_errors_when_sv2v_absent(self):
        """If the caller forces sv2v but sv2v is not installed, we must
        return ERROR rather than silently fall back. The auto path falls
        back; the explicit path does not."""
        from foundation.sv_converter import sv2v_available
        if sv2v_available():
            pytest.skip("sv2v IS installed in this environment")
        r = formal_equivalence_check(
            gold_code=_SV_LOGIC_ADDER, gate_code=_SV_LOGIC_ADDER,
            gold_module="sv_logic_adder", gate_module="sv_logic_adder",
            frontend="sv2v",
            timeout_seconds=30,
        )
        assert r.status == FECStatus.ERROR
        assert "sv2v" in r.message


class TestB3BReproducibility:
    """Same inputs → same status, byte for byte. Reproducibility is
    required by CLAUDE.md §5."""

    @pytest.mark.skipif(not yosys_available(), reason="yosys required")
    def test_same_input_same_status_three_runs(self):
        statuses = []
        for _ in range(3):
            r = formal_equivalence_check(
                gold_code=_SV_TYPEDEF_ENUM_FSM,
                gate_code=_SV_TYPEDEF_ENUM_FSM,
                gold_module="sv_typedef_enum_fsm",
                gate_module="sv_typedef_enum_fsm",
                timeout_seconds=60,
            )
            statuses.append(r.status)
        assert len(set(statuses)) == 1, (
            f"Non-deterministic statuses across 3 runs: {statuses}"
        )

    @pytest.mark.skipif(not yosys_available(), reason="yosys required")
    def test_unsafe_refusal_is_reproducible(self):
        """B3C — pin to yosys_sv so the interface refusal path is exercised
        regardless of whether sv2v is installed in this environment."""
        messages = []
        for _ in range(3):
            r = formal_equivalence_check(
                gold_code=_SV_INTERFACE, gate_code=_SV_INTERFACE,
                gold_module="sv_iface", gate_module="sv_iface",
                frontend="yosys_sv",
                timeout_seconds=30,
            )
            assert r.status == FECStatus.ERROR
            messages.append(r.message)
        assert len(set(messages)) == 1, (
            "Unsafe-refusal message is not byte-stable across runs"
        )


class TestB3BB9ContractOnSVPath:
    """Confirm the B9 contract (bounded BMC pass ≠ forever equivalence)
    continues to hold when the design arrived via the SV conversion path.
    """

    SV_DEEP_DIVERGE_GOLD = """
module sv_deep (
    input  logic        clk,
    input  logic        rst_n,
    input  logic [3:0]  d,
    output logic [3:0]  q
);
    logic [3:0] r0, r1, r2, r3;
    always_ff @(posedge clk or negedge rst_n) begin
        if (!rst_n) begin
            r0 <= 4'h0; r1 <= 4'h0; r2 <= 4'h0; r3 <= 4'h0;
        end else begin
            r0 <= d;
            r1 <= r0;
            r2 <= r1;
            r3 <= r2;
        end
    end
    assign q = r3;
endmodule
"""

    SV_DEEP_DIVERGE_GATE = """
module sv_deep (
    input  logic        clk,
    input  logic        rst_n,
    input  logic [3:0]  d,
    output logic [3:0]  q
);
    logic [3:0] r0, r1, r2, r3;
    always_ff @(posedge clk or negedge rst_n) begin
        if (!rst_n) begin
            r0 <= 4'h0; r1 <= 4'h0; r2 <= 4'h0; r3 <= 4'h0;
        end else begin
            r0 <= d;
            r1 <= r0;
            r2 <= r1;
            r3 <= ~r2;
        end
    end
    assign q = r3;
endmodule
"""

    @pytest.mark.skipif(not yosys_available(), reason="yosys required")
    def test_sv_deep_diverge_never_equivalent(self):
        r = formal_equivalence_check(
            gold_code=self.SV_DEEP_DIVERGE_GOLD,
            gate_code=self.SV_DEEP_DIVERGE_GATE,
            gold_module="sv_deep", gate_module="sv_deep",
            timeout_seconds=60,
            bmc_depth=2,
        )
        assert r.status != FECStatus.EQUIVALENT, (
            f"B9 violation on SV path: deep-divergence mutation collapsed "
            f"to EQUIVALENT. msg={r.message[:300]}"
        )
        assert r.status in (FECStatus.NOT_EQUIVALENT, FECStatus.UNDETERMINED)


class TestB3BBackwardCompatibility:
    """Pre-B3B callers (no frontend / include_dirs / sv_defines kwargs) must
    behave exactly as before."""

    @pytest.mark.skipif(not yosys_available(), reason="yosys required")
    def test_v2001_no_kwargs_path_unchanged(self):
        v = "module m(input a, output y); assign y = a; endmodule"
        r = formal_equivalence_check(v, v)
        assert r.status == FECStatus.EQUIVALENT

    @pytest.mark.skipif(not yosys_available(), reason="yosys required")
    def test_v2001_with_weak_inc_dec_no_misroute(self):
        """A V2001 file whose only 'SV-looking' content is `--` in a
        comment header must NOT be misrouted to the SV path. This is the
        picorv32 regression that surfaced during B3B integration."""
        v = """/* xx -- a header with double dash --- and ++ inside */
module m(input a, output y); assign y = a; endmodule"""
        r = formal_equivalence_check(v, v)
        assert r.status == FECStatus.EQUIVALENT, r.message[:200]


# ═══════════════════════════════════════════════════════════════════════════════
# B3C — sv2v frontend bring-up + production-SV cohort
# ═══════════════════════════════════════════════════════════════════════════════

def _sv2v_installed() -> bool:
    from foundation.sv_converter import sv2v_available
    return sv2v_available()


# A package + a consumer that imports it. Under B3C this is allowed via
# sv2v lowering; under yosys_sv it is refused.
_SV_PACKAGE_IMPORT_B3C = """
package svpkg_b3c;
    typedef enum logic [1:0] { OP_A = 2'b00, OP_B = 2'b01, OP_C = 2'b10 } op_t;
    localparam logic [3:0] MAGIC = 4'hA;
endpackage

module sv_pkg_user
    import svpkg_b3c::*;
    (input  op_t op,
     output logic [3:0] y);
    always_comb begin
        unique case (op)
            OP_A:    y = MAGIC;
            OP_B:    y = MAGIC + 4'h1;
            default: y = 4'h0;
        endcase
    end
endmodule
"""

# Mutation of the package consumer: change OP_A's output.
_SV_PACKAGE_IMPORT_B3C_MUT = """
package svpkg_b3c;
    typedef enum logic [1:0] { OP_A = 2'b00, OP_B = 2'b01, OP_C = 2'b10 } op_t;
    localparam logic [3:0] MAGIC = 4'hA;
endpackage

module sv_pkg_user
    import svpkg_b3c::*;
    (input  op_t op,
     output logic [3:0] y);
    always_comb begin
        unique case (op)
            OP_A:    y = MAGIC + 4'h2;
            OP_B:    y = MAGIC + 4'h1;
            default: y = 4'h0;
        endcase
    end
endmodule
"""

# Interface + modport. Round-trip: consumer wires the interface through.
_SV_INTERFACE_B3C = """
interface bus_b3c;
    logic [7:0] data;
    logic       valid;
    modport src (output data, output valid);
    modport snk (input  data, input  valid);
endinterface

module sv_iface_user (
    input  logic [7:0] d_i,
    input  logic       v_i,
    output logic [7:0] d_o,
    output logic       v_o
);
    bus_b3c u_bus();
    assign u_bus.data  = d_i;
    assign u_bus.valid = v_i;
    assign d_o = u_bus.data;
    assign v_o = u_bus.valid;
endmodule
"""


class TestB3CSv2vFrontend:
    """B3C — when sv2v is installed, packages/imports/interfaces/modports are
    allowed through the sv2v lowering path. The B9 soundness contract still
    dominates: a false EQUIVALENT is fatal."""

    @pytest.mark.skipif(not yosys_available(), reason="yosys required")
    @pytest.mark.skipif(not _sv2v_installed(), reason="sv2v required for B3C")
    def test_sv2v_frontend_handles_package_import(self):
        """gold == gate with a package import must return EQUIVALENT (or
        UNDETERMINED). It must NEVER return ERROR for a deny-list reason
        when sv2v is installed."""
        r = formal_equivalence_check(
            gold_code=_SV_PACKAGE_IMPORT_B3C,
            gate_code=_SV_PACKAGE_IMPORT_B3C,
            gold_module="sv_pkg_user", gate_module="sv_pkg_user",
            frontend="sv2v",
            timeout_seconds=60,
        )
        assert r.status in (FECStatus.EQUIVALENT, FECStatus.UNDETERMINED), (
            f"package_import identity returned {r.status}: "
            f"{r.message[:300]}"
        )
        assert r.status != FECStatus.ERROR

    @pytest.mark.skipif(not yosys_available(), reason="yosys required")
    @pytest.mark.skipif(not _sv2v_installed(), reason="sv2v required for B3C")
    def test_sv2v_frontend_package_mutation_is_not_equivalent(self):
        """A real semantic mutation behind a package import must be caught.
        B9 contract: NEVER a false EQUIVALENT."""
        r = formal_equivalence_check(
            gold_code=_SV_PACKAGE_IMPORT_B3C,
            gate_code=_SV_PACKAGE_IMPORT_B3C_MUT,
            gold_module="sv_pkg_user", gate_module="sv_pkg_user",
            frontend="sv2v",
            timeout_seconds=60,
        )
        assert r.status != FECStatus.EQUIVALENT, (
            "B3C/B9 violation: mutated package-consumer collapsed to "
            f"EQUIVALENT. msg={r.message[:300]}"
        )
        assert r.status in (FECStatus.NOT_EQUIVALENT, FECStatus.UNDETERMINED)

    @pytest.mark.skipif(not yosys_available(), reason="yosys required")
    @pytest.mark.skipif(not _sv2v_installed(), reason="sv2v required for B3C")
    def test_sv2v_frontend_handles_interface_round_trip(self):
        """gold == gate with interface + modport must succeed honestly
        (EQUIVALENT) or return UNDETERMINED. A false EQUIVALENT is fatal.

        Interface round-trip is the B3 audit R02 case; sv2v lowers the
        interface to plain ports, after which Yosys can equiv-check."""
        r = formal_equivalence_check(
            gold_code=_SV_INTERFACE_B3C,
            gate_code=_SV_INTERFACE_B3C,
            gold_module="sv_iface_user", gate_module="sv_iface_user",
            frontend="sv2v",
            timeout_seconds=60,
        )
        # B9 contract — must never silently collapse to EQUIVALENT on a
        # partially elaborated frontend. Status is one of {EQUIVALENT,
        # UNDETERMINED, ERROR}. NOT_EQUIVALENT on an identity check would
        # also be a soundness violation.
        assert r.status != FECStatus.NOT_EQUIVALENT, (
            f"Identity interface round-trip returned NOT_EQUIVALENT: "
            f"{r.message[:300]}"
        )
        assert r.status in (
            FECStatus.EQUIVALENT,
            FECStatus.UNDETERMINED,
            FECStatus.ERROR,
        )

    @pytest.mark.skipif(not yosys_available(), reason="yosys required")
    @pytest.mark.skipif(not _sv2v_installed(), reason="sv2v required for B3C")
    def test_auto_frontend_picks_sv2v_when_available(self):
        """When sv2v is installed, the 'auto' frontend must route packages
        through sv2v (not refuse with the deny-list message)."""
        r = formal_equivalence_check(
            gold_code=_SV_PACKAGE_IMPORT_B3C,
            gate_code=_SV_PACKAGE_IMPORT_B3C,
            gold_module="sv_pkg_user", gate_module="sv_pkg_user",
            frontend="auto",
            timeout_seconds=60,
        )
        # If auto routed correctly, packages succeed. If auto refused, the
        # message would say "package" — which would mean the routing logic
        # is broken.
        if r.status == FECStatus.ERROR:
            assert "package" not in r.message.lower(), (
                f"auto frontend refused package despite sv2v being installed: "
                f"{r.message[:300]}"
            )

    @pytest.mark.skipif(not yosys_available(), reason="yosys required")
    def test_yosys_sv_frontend_still_refuses_sv2v_required(self):
        """B3C contract — the yosys_sv frontend must refuse interfaces/
        packages regardless of whether sv2v is installed. Those constructs
        are unsafe on the yosys-native path."""
        r = formal_equivalence_check(
            gold_code=_SV_PACKAGE_IMPORT_B3C,
            gate_code=_SV_PACKAGE_IMPORT_B3C,
            gold_module="sv_pkg_user", gate_module="sv_pkg_user",
            frontend="yosys_sv",
            timeout_seconds=30,
        )
        assert r.status == FECStatus.ERROR
        msg = r.message.lower()
        assert "sv2v" in msg or "package" in msg, msg

    @pytest.mark.skipif(not yosys_available(), reason="yosys required")
    def test_class_still_refused_on_every_frontend(self):
        """B3C — class_decl is in the hard-unsafe set; it must refuse on
        sv2v just as it does on yosys_sv."""
        for fe in ("yosys_sv", "sv2v", "auto"):
            if fe == "sv2v" and not _sv2v_installed():
                continue
            r = formal_equivalence_check(
                gold_code=_SV_CLASS, gate_code=_SV_CLASS,
                gold_module="sv_class", gate_module="sv_class",
                frontend=fe,
                timeout_seconds=30,
            )
            assert r.status == FECStatus.ERROR, (
                f"class_decl was not refused on frontend={fe}: "
                f"status={r.status} msg={r.message[:200]}"
            )
            assert "class_decl" in r.message, (
                f"frontend={fe}: class_decl missing from message: "
                f"{r.message[:200]}"
            )

    @pytest.mark.skipif(not yosys_available(), reason="yosys required")
    def test_foreach_still_refused_on_every_frontend(self):
        for fe in ("yosys_sv", "sv2v", "auto"):
            if fe == "sv2v" and not _sv2v_installed():
                continue
            r = formal_equivalence_check(
                gold_code=_SV_FOREACH, gate_code=_SV_FOREACH,
                gold_module="sv_foreach", gate_module="sv_foreach",
                frontend=fe,
                timeout_seconds=30,
            )
            assert r.status == FECStatus.ERROR, (
                f"foreach was not refused on frontend={fe}"
            )
            assert "foreach_loop" in r.message

    @pytest.mark.skipif(not yosys_available(), reason="yosys required")
    def test_streaming_still_refused_on_every_frontend(self):
        for fe in ("yosys_sv", "sv2v", "auto"):
            if fe == "sv2v" and not _sv2v_installed():
                continue
            r = formal_equivalence_check(
                gold_code=_SV_STREAMING, gate_code=_SV_STREAMING,
                gold_module="sv_streaming", gate_module="sv_streaming",
                frontend=fe,
                timeout_seconds=30,
            )
            assert r.status == FECStatus.ERROR
            assert "streaming_op" in r.message

    @pytest.mark.skipif(not yosys_available(), reason="yosys required")
    def test_missing_include_still_refused_on_every_frontend(self):
        for fe in ("yosys_sv", "sv2v", "auto"):
            if fe == "sv2v" and not _sv2v_installed():
                continue
            r = formal_equivalence_check(
                gold_code=_SV_INCLUDE_MISSING, gate_code=_SV_INCLUDE_MISSING,
                gold_module="sv_inc", gate_module="sv_inc",
                frontend=fe,
                timeout_seconds=30,
            )
            assert r.status == FECStatus.ERROR
            assert "include" in r.message.lower()


# ═══════════════════════════════════════════════════════════════════════════════
# B9 FOLLOW-UP 2 — STRICT WALL-CLOCK BUDGET ENFORCEMENT
# ═══════════════════════════════════════════════════════════════════════════════
#
# The B9 audit fixed the soundness side of the timeout-overshoot class of bugs
# (bounded BMC success NEVER implies forever-equivalence). B9-followup-2
# addresses the wall-clock side: `formal_equivalence_check` advertises a
# `timeout_seconds` parameter and the caller relies on that budget being
# honoured strictly. Pre-fix, auto mode invoked equiv_flow and miter+SAT each
# with a fresh `timeout_seconds`, so the wrapper could overrun the budget by
# ~2x on real picorv32 regs refactors (370-430 s observed vs. a 120 s budget;
# see runs/b9_depth_budget_tuning/RESULTS.md and runs/b9_followup_2_strict_timeout/).
#
# Contract under test:
#   1. The wall-clock budget MUST be the sum of all downstream FEC work, not
#      the per-flow budget. The wrapper's total runtime cannot exceed
#      `timeout_seconds` by more than a small fixed overhead.
#   2. When the budget is exhausted before either flow can decide, the
#      verdict MUST be UNDETERMINED with the budget value in the reason
#      field — never EQUIVALENT, never silent.
#   3. The miter+SAT cross-check (B9 demote path) does not get a fresh
#      `timeout_seconds`; it shares the remaining budget with the equiv flow.

class TestB9Followup2StrictTimeoutEnforcement:
    """B9-followup-2 contract: wall-clock budget is strict, not per-flow."""

    _BUDGET = 2
    _SLOW = 2.0  # each fake yosys call sleeps for ~SLOW seconds.

    _DUT_VERILOG = """
module strict_timeout_dut (
    input clk,
    input rst,
    input [7:0] a,
    output reg [7:0] q
);
    always @(posedge clk or posedge rst) begin
        if (rst) q <= 8'd0;
        else q <= a;
    end
endmodule
"""

    def _make_fake_yosys(self, call_log):
        import time as _time

        def fake(script, timeout_seconds=120):  # noqa: ARG001
            sleep_for = min(float(timeout_seconds), self._SLOW)
            call_log.append({
                "passed_timeout_seconds": int(timeout_seconds),
                "slept": round(sleep_for, 3),
            })
            _time.sleep(sleep_for)
            # Mimic subprocess.TimeoutExpired -> (-1, "", "Yosys timed out ...")
            return -1, "", f"Yosys timed out after {timeout_seconds}s"

        return fake

    def test_wall_clock_does_not_overrun_budget(self):
        """End-to-end: wrapper must not run >> timeout_seconds wall-clock."""
        import time as _time
        from unittest.mock import patch

        call_log = []
        started = _time.time()
        with patch(
            "shared.formal_equivalence._run_yosys_script",
            side_effect=self._make_fake_yosys(call_log),
        ):
            result = formal_equivalence_check(
                gold_code=self._DUT_VERILOG,
                gate_code=self._DUT_VERILOG,
                gold_module="strict_timeout_dut",
                gate_module="strict_timeout_dut",
                timeout_seconds=self._BUDGET,
                method="auto",
            )
        elapsed = _time.time() - started

        # Strict-budget contract: total wall-clock must not exceed
        # timeout_seconds by more than a small fixed overhead. Pre-fix this
        # was ~2 * BUDGET because equiv and miter each ran for BUDGET seconds.
        budget_with_overhead = self._BUDGET + 1.0
        assert elapsed <= budget_with_overhead, (
            f"B9-followup-2 contract violated: wall-clock {elapsed:.2f}s "
            f"exceeded the user-declared budget {self._BUDGET}s "
            f"(allowed overhead 1.0s). yosys_calls={call_log}, "
            f"message={result.message!r}"
        )

        # Verdict must be UNDETERMINED — not EQUIVALENT (soundness), not
        # silent. Bounded BMC NEVER implies forever-equivalence (B9 restated).
        assert result.status == FECStatus.UNDETERMINED, (
            f"B9 contract: a budget-exhausted run must surface UNDETERMINED, "
            f"got {result.status.value!r}; message={result.message!r}"
        )

        # The budget value must appear in the reason field so the caller can
        # tell "I ran out of budget" from "the engines disagreed at depth N".
        msg = (result.message or "").lower()
        assert (
            "budget" in msg
            or "timeout_seconds" in msg
            or f"{self._BUDGET}s" in msg
        ), (
            f"B9-followup-2: budget value must appear in UNDETERMINED reason; "
            f"got {result.message!r}"
        )

    def test_miter_cross_check_does_not_get_fresh_budget(self):
        """Inspect the timeouts handed to Yosys: miter must share, not reset."""
        import time as _time
        from unittest.mock import patch

        call_log = []
        with patch(
            "shared.formal_equivalence._run_yosys_script",
            side_effect=self._make_fake_yosys(call_log),
        ):
            _ = formal_equivalence_check(
                gold_code=self._DUT_VERILOG,
                gate_code=self._DUT_VERILOG,
                gold_module="strict_timeout_dut",
                gate_module="strict_timeout_dut",
                timeout_seconds=self._BUDGET,
                method="auto",
            )

        # Either the miter call is skipped entirely (preferred) or it is
        # invoked with a strictly smaller timeout than the original budget.
        # Pre-fix, both calls received `_BUDGET` exactly — that's the bug.
        assert len(call_log) >= 1, "equiv flow must always run"
        if len(call_log) >= 2:
            miter_budget = call_log[1]["passed_timeout_seconds"]
            assert miter_budget < self._BUDGET, (
                f"B9-followup-2: miter cross-check received a full fresh "
                f"budget ({miter_budget}s) instead of the remaining slice. "
                f"yosys_calls={call_log}"
            )

    def test_budget_exhaustion_never_returns_equivalent(self):
        """Even on identical inputs, an exhausted budget must not be EQUIVALENT."""
        import time as _time
        from unittest.mock import patch

        call_log = []
        with patch(
            "shared.formal_equivalence._run_yosys_script",
            side_effect=self._make_fake_yosys(call_log),
        ):
            result = formal_equivalence_check(
                gold_code=self._DUT_VERILOG,
                gate_code=self._DUT_VERILOG,
                gold_module="strict_timeout_dut",
                gate_module="strict_timeout_dut",
                timeout_seconds=self._BUDGET,
                method="auto",
            )

        # Even with identical inputs, the engines did not actually decide
        # (the mocks force timeout). Soundness contract: UNDETERMINED only.
        assert result.status != FECStatus.EQUIVALENT, (
            f"B9 + B9-followup-2: budget-exhausted run must never be "
            f"EQUIVALENT; got {result.status.value} message={result.message!r}"
        )
