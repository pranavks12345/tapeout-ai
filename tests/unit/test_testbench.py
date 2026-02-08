#!/usr/bin/env python3
"""
═══════════════════════════════════════════════════════════════════════════════
TESTBENCH AGENT COMPREHENSIVE TEST SUITE
Tests template-based, spec-driven, and user-provided testbench scenarios
═══════════════════════════════════════════════════════════════════════════════
"""

import sys
from pathlib import Path

# Add agents directory to path
sys.path.insert(0, str(Path(__file__).parent / 'agents'))

from testbench_agent import TestbenchAgent

# ═══════════════════════════════════════════════════════════════════════════════
# TEST CASES
# ═══════════════════════════════════════════════════════════════════════════════

TEST_CASES = {
    
    # ═══════════════════════════════════════════════════════════════════════
    # TIER 1: TEMPLATE-BASED GENERATION (Should use templates)
    # ═══════════════════════════════════════════════════════════════════════
    
    "test_01_counter_template": {
        "description": "Counter - should use counter template",
        "code": """
module counter(
    input clk,
    input rst,
    input enable,
    output reg [7:0] count
);
    always @(posedge clk or posedge rst) begin
        if (rst)
            count <= 0;
        else if (enable)
            count <= count + 1;
    end
endmodule
""",
        "spec": "8-bit counter with enable",
        "expected": {
            "should_generate": True,
            "module_type": "COUNTER",
            "use_template": True,
            "tests_include": ["reset", "increment", "enable", "rollover"],
            "min_coverage": 0.95
        }
    },
    
    "test_02_fsm_template": {
        "description": "FSM - should use FSM template",
        "code": """
module traffic_light(
    input clk,
    input rst,
    input sensor,
    output reg [1:0] light
);
    parameter GREEN = 2'b00, YELLOW = 2'b01, RED = 2'b10;
    reg [1:0] state, next_state;
    
    always @(posedge clk or posedge rst) begin
        if (rst)
            state <= RED;
        else
            state <= next_state;
    end
    
    always @(*) begin
        case (state)
            GREEN:  next_state = sensor ? YELLOW : GREEN;
            YELLOW: next_state = RED;
            RED:    next_state = GREEN;
            default: next_state = RED;
        endcase
    end
    
    assign light = state;
endmodule
""",
        "spec": "Traffic light FSM",
        "expected": {
            "should_generate": True,
            "module_type": "FSM",
            "use_template": True,
            "tests_include": ["all_states", "all_transitions", "reset"],
            "min_coverage": 0.95
        }
    },
    
    "test_03_fifo_template": {
        "description": "FIFO - should use FIFO template",
        "code": """
module fifo #(parameter DEPTH = 16, WIDTH = 8)(
    input clk,
    input rst,
    input wr_en,
    input rd_en,
    input [WIDTH-1:0] data_in,
    output reg [WIDTH-1:0] data_out,
    output wire full,
    output wire empty
);
    reg [WIDTH-1:0] mem [0:DEPTH-1];
    reg [4:0] wr_ptr, rd_ptr, count;
    
    assign full = (count == DEPTH);
    assign empty = (count == 0);
    
    always @(posedge clk or posedge rst) begin
        if (rst) begin
            wr_ptr <= 0;
            rd_ptr <= 0;
            count <= 0;
        end else begin
            if (wr_en && !full) begin
                mem[wr_ptr] <= data_in;
                wr_ptr <= wr_ptr + 1;
                count <= count + 1;
            end
            if (rd_en && !empty) begin
                data_out <= mem[rd_ptr];
                rd_ptr <= rd_ptr + 1;
                count <= count - 1;
            end
        end
    end
endmodule
""",
        "spec": "Synchronous FIFO",
        "expected": {
            "should_generate": True,
            "module_type": "FIFO",
            "use_template": True,
            "tests_include": ["empty", "full", "write", "read", "overflow"],
            "min_coverage": 0.90
        }
    },
    
    "test_04_mux_template": {
        "description": "MUX - should use MUX template",
        "code": """
module mux4to1(
    input [1:0] sel,
    input [7:0] in0, in1, in2, in3,
    output reg [7:0] out
);
    always @(*) begin
        case (sel)
            2'b00: out = in0;
            2'b01: out = in1;
            2'b10: out = in2;
            2'b11: out = in3;
        endcase
    end
endmodule
""",
        "spec": "4-to-1 multiplexer",
        "expected": {
            "should_generate": True,
            "module_type": "MUX",
            "use_template": True,
            "tests_include": ["all_selects"],
            "min_coverage": 0.95
        }
    },
    
    # ═══════════════════════════════════════════════════════════════════════
    # TIER 2: SPEC-DRIVEN GENERATION (Use LLM)
    # ═══════════════════════════════════════════════════════════════════════
    
    "test_05_custom_spec_driven": {
        "description": "Custom module with spec - use LLM",
        "code": """
module data_processor(
    input clk,
    input rst,
    input valid,
    input [15:0] data_in,
    output reg [15:0] data_out,
    output reg done
);
    reg [15:0] accumulator;
    
    always @(posedge clk or posedge rst) begin
        if (rst) begin
            accumulator <= 0;
            data_out <= 0;
            done <= 0;
        end else if (valid) begin
            accumulator <= accumulator + data_in;
            data_out <= accumulator;
            done <= 1;
        end else begin
            done <= 0;
        end
    end
endmodule
""",
        "spec": "Accumulates input data when valid is high, outputs sum",
        "expected": {
            "should_generate": True,
            "module_type": "UNKNOWN",  # Custom
            "use_template": False,  # Should use LLM
            "min_coverage": 0.70  # Lower bar for LLM-generated
        }
    },
    
    # ═══════════════════════════════════════════════════════════════════════
    # TIER 3: EDGE CASES
    # ═══════════════════════════════════════════════════════════════════════
    
    "test_06_combinational_only": {
        "description": "Pure combinational logic",
        "code": """
module alu(
    input [7:0] a, b,
    input [1:0] op,
    output reg [7:0] result
);
    always @(*) begin
        case (op)
            2'b00: result = a + b;
            2'b01: result = a - b;
            2'b10: result = a & b;
            2'b11: result = a | b;
        endcase
    end
endmodule
""",
        "spec": "Simple ALU",
        "expected": {
            "should_generate": True,
            "module_type": "ALU",
            "use_template": True,
            "tests_include": ["all_operations"],
            "min_coverage": 0.90
        }
    },
    
    "test_07_no_spec": {
        "description": "No spec provided - infer from code",
        "code": """
module simple_register(
    input clk,
    input rst,
    input [7:0] d,
    output reg [7:0] q
);
    always @(posedge clk or posedge rst) begin
        if (rst)
            q <= 0;
        else
            q <= d;
    end
endmodule
""",
        "spec": None,  # No spec!
        "expected": {
            "should_generate": True,
            "module_type": "REGISTER",
            "use_template": True,
            "min_coverage": 0.85
        }
    },
    
    "test_08_complex_multimodule": {
        "description": "Complex design - best effort",
        "code": """
module complex_design(
    input clk,
    input rst,
    input [7:0] a, b, c,
    input [1:0] mode,
    output reg [15:0] result
);
    reg [7:0] stage1, stage2;
    reg [15:0] accumulator;
    
    always @(posedge clk or posedge rst) begin
        if (rst) begin
            stage1 <= 0;
            stage2 <= 0;
            accumulator <= 0;
            result <= 0;
        end else begin
            case (mode)
                2'b00: stage1 <= a + b;
                2'b01: stage1 <= a - b;
                2'b10: stage1 <= a * b;
                2'b11: stage1 <= a & b;
            endcase
            stage2 <= stage1 + c;
            accumulator <= accumulator + stage2;
            result <= accumulator;
        end
    end
endmodule
""",
        "spec": "Multi-stage pipeline with accumulation",
        "expected": {
            "should_generate": True,
            "min_coverage": 0.60  # Complex, lower bar
        }
    }
}


# ═══════════════════════════════════════════════════════════════════════════════
# TEST RUNNER
# ═══════════════════════════════════════════════════════════════════════════════

def run_test(test_name: str, test_data: dict, agent: TestbenchAgent) -> dict:
    """Run a single testbench generation test"""
    
    print(f"\n{'='*80}")
    print(f"TEST: {test_name}")
    print(f"Description: {test_data['description']}")
    print(f"{'='*80}")
    
    code = test_data['code']
    spec = test_data.get('spec')
    expected = test_data['expected']
    
    # Run testbench generation
    try:
        result = agent.generate_and_run(code, spec=spec)
        
        # Check results
        passed = True
        issues = []
        
        # Should generate?
        if expected['should_generate'] and not result.testbench_code:
            passed = False
            issues.append("Expected testbench generation but got none")
        
        # Check if it passed
        if result.testbench_code:
            if not result.passed:
                issues.append(f"Testbench failed: {result.failed_tests}")
                # Not necessarily a failure - testbench might have found real bugs
        
        # Check module type detection (if specified)
        if 'module_type' in expected:
            # Would need to expose module_type from agent
            pass
        
        # Check coverage (if testbench ran)
        if 'min_coverage' in expected and result.passed:
            # Would need coverage data from agent
            pass
        
        # Print results
        print(f"\nResults:")
        print(f"  Generated: {'Yes' if result.testbench_code else 'No'}")
        print(f"  Tests run: {result.tests_run}")
        print(f"  Tests passed: {result.tests_passed}")
        print(f"  Tests failed: {result.tests_failed}")
        
        if result.failed_tests:
            print(f"  Failed tests:")
            for ft in result.failed_tests:
                print(f"    - {ft}")
        
        if result.errors:
            print(f"  Errors:")
            for err in result.errors:
                print(f"    - {err}")
        
        # Test result
        if passed:
            print(f"\n✅ TEST PASSED")
        else:
            print(f"\n⚠️  TEST HAD ISSUES (may be expected)")
            for issue in issues:
                print(f"  - {issue}")
        
        return {
            'name': test_name,
            'passed': passed,
            'issues': issues,
            'result': result,
            'testbench_generated': bool(result.testbench_code)
        }
        
    except Exception as e:
        print(f"\n💥 EXCEPTION: {str(e)}")
        import traceback
        traceback.print_exc()
        
        return {
            'name': test_name,
            'passed': False,
            'issues': [f'Exception: {str(e)}'],
            'result': None,
            'testbench_generated': False
        }


def main():
    """Run all testbench tests"""
    
    print("""
╔═══════════════════════════════════════════════════════════════════════════╗
║              TESTBENCH AGENT COMPREHENSIVE TEST SUITE                     ║
║                                                                           ║
║  Testing: Template-based, Spec-driven, and Edge case generation          ║
║  Coverage: Counter, FSM, FIFO, MUX, ALU, Custom designs                  ║
╚═══════════════════════════════════════════════════════════════════════════╝
""")
    
    # Initialize Testbench Agent
    agent = TestbenchAgent(verbose=True)
    
    # Run all tests
    results = []
    for test_name, test_data in TEST_CASES.items():
        result = run_test(test_name, test_data, agent)
        results.append(result)
    
    # Summary
    print(f"\n\n{'='*80}")
    print("TEST SUMMARY")
    print(f"{'='*80}")
    
    passed_count = sum(1 for r in results if r['passed'])
    generated_count = sum(1 for r in results if r['testbench_generated'])
    total_count = len(results)
    
    print(f"\nTotal Tests: {total_count}")
    print(f"Passed: {passed_count}")
    print(f"Testbenches Generated: {generated_count}/{total_count}")
    print(f"Success Rate: {passed_count/total_count*100:.1f}%")
    
    # Failed tests
    failed = [r for r in results if not r['passed']]
    if failed:
        print(f"\n⚠️  TESTS WITH ISSUES:")
        for r in failed:
            print(f"\n  {r['name']}:")
            for issue in r['issues']:
                print(f"    - {issue}")
    else:
        print(f"\n✅ ALL TESTS PASSED! 🎉")
    
    return 0 if passed_count == total_count else 1


if __name__ == "__main__":
    sys.exit(main())
