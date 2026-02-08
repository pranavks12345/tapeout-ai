#!/usr/bin/env python3
"""
═══════════════════════════════════════════════════════════════════════════════
SIMULATION AGENT COMPREHENSIVE TEST SUITE
Tests user testbenches, generated testbenches, timeout, parsing, etc.
═══════════════════════════════════════════════════════════════════════════════
"""

import sys
import tempfile
from pathlib import Path

# Add parent to path
sys.path.insert(0, str(Path(__file__).parent / 'agents'))

from simulation_agent import SimulationAgent

# ═══════════════════════════════════════════════════════════════════════════════
# TEST CASES
# ═══════════════════════════════════════════════════════════════════════════════

TEST_CASES = {
    
    # ═══════════════════════════════════════════════════════════════════════
    # TIER 1: USER-PROVIDED TESTBENCHES (Must respect their work!)
    # ═══════════════════════════════════════════════════════════════════════
    
    "test_01_user_testbench_pass": {
        "description": "User testbench with PASS format",
        "design": """
module counter(input clk, input rst, output reg [7:0] count);
    always @(posedge clk or posedge rst)
        if (rst) count <= 0;
        else count <= count + 1;
endmodule
""",
        "testbench": """
`timescale 1ns/1ps
module tb_counter;
    reg clk, rst;
    wire [7:0] count;
    
    counter dut(.clk(clk), .rst(rst), .count(count));
    
    initial clk = 0;
    always #5 clk = ~clk;
    
    initial begin
        rst = 1; #20;
        rst = 0; #100;
        
        if (count > 5) $display("PASS: Counter working");
        else $error("FAIL: Counter not incrementing");
        
        $finish;
    end
endmodule
""",
        "expected": {
            "success": True,
            "tests_passed": 1,
            "tests_failed": 0,
            "timeout": False
        }
    },
    
    "test_02_user_testbench_custom_format": {
        "description": "User testbench with custom output format",
        "design": """
module adder(input [7:0] a, b, output [7:0] sum);
    assign sum = a + b;
endmodule
""",
        "testbench": """
`timescale 1ns/1ps
module tb_adder;
    reg [7:0] a, b;
    wire [7:0] sum;
    
    adder dut(.a(a), .b(b), .sum(sum));
    
    initial begin
        a = 5; b = 3; #10;
        if (sum == 8) $display("✓ Test 1 OK");
        else $display("✗ Test 1 FAILED");
        
        a = 100; b = 50; #10;
        if (sum == 150) $display("✓ Test 2 OK");
        else $display("✗ Test 2 FAILED");
        
        $finish;
    end
endmodule
""",
        "expected": {
            "success": True,
            "tests_passed": 2,
            "timeout": False
        }
    },
    
    "test_03_user_testbench_with_errors": {
        "description": "User testbench that finds bugs",
        "design": """
module buggy_counter(input clk, input rst, output reg [7:0] count);
    always @(posedge clk or posedge rst)
        if (rst) count <= 0;
        else count <= count + 2;  // BUG: increments by 2!
endmodule
""",
        "testbench": """
`timescale 1ns/1ps
module tb_buggy;
    reg clk, rst;
    wire [7:0] count;
    
    buggy_counter dut(.clk(clk), .rst(rst), .count(count));
    
    initial clk = 0;
    always #5 clk = ~clk;
    
    initial begin
        rst = 1; #20;
        rst = 0; #10;
        
        if (count == 1) $display("PASS: Increment by 1");
        else $error("FAIL: Expected 1, got %d", count);
        
        $finish;
    end
endmodule
""",
        "expected": {
            "success": False,  # Testbench should fail
            "tests_failed": 1,
            "timeout": False
        }
    },
    
    # ═══════════════════════════════════════════════════════════════════════
    # TIER 2: TIMEOUT SCENARIOS (Must handle gracefully)
    # ═══════════════════════════════════════════════════════════════════════
    
    "test_04_infinite_loop": {
        "description": "Simulation with infinite loop - must timeout",
        "design": """
module infinite(input clk, output reg out);
    always @(posedge clk) out <= out;  // Does nothing
endmodule
""",
        "testbench": """
`timescale 1ns/1ps
module tb_infinite;
    reg clk;
    wire out;
    
    infinite dut(.clk(clk), .out(out));
    
    initial clk = 0;
    always #5 clk = ~clk;
    
    initial begin
        // No $finish - runs forever!
        forever #10 $display("Running...");
    end
endmodule
""",
        "expected": {
            "timeout": True,
            "success": False
        }
    },
    
    # ═══════════════════════════════════════════════════════════════════════
    # TIER 3: PARSING CHALLENGES (LLM fallback)
    # ═══════════════════════════════════════════════════════════════════════
    
    "test_05_minimal_output": {
        "description": "Testbench with minimal output - LLM parsing",
        "design": """
module simple(input a, output b);
    assign b = a;
endmodule
""",
        "testbench": """
`timescale 1ns/1ps
module tb_simple;
    reg a;
    wire b;
    
    simple dut(.a(a), .b(b));
    
    initial begin
        a = 0; #10;
        a = 1; #10;
        $finish;  // No explicit pass/fail!
    end
endmodule
""",
        "expected": {
            "success": True,  # Should infer from clean exit
            "timeout": False
        }
    },
    
    "test_06_assertion_format": {
        "description": "SystemVerilog assertions",
        "design": """
module checker(input clk, input [7:0] data, output reg valid);
    always @(posedge clk) valid <= (data < 100);
endmodule
""",
        "testbench": """
`timescale 1ns/1ps
module tb_checker;
    reg clk;
    reg [7:0] data;
    wire valid;
    
    checker dut(.clk(clk), .data(data), .valid(valid));
    
    initial clk = 0;
    always #5 clk = ~clk;
    
    initial begin
        data = 50; #10;
        assert(valid) else $error("Assertion 1 failed");
        
        data = 150; #10;
        assert(!valid) else $error("Assertion 2 failed");
        
        $finish;
    end
endmodule
""",
        "expected": {
            "success": True,
            "tests_passed": 2,
            "timeout": False
        }
    },
    
    # ═══════════════════════════════════════════════════════════════════════
    # TIER 4: COMPILATION FAILURES
    # ═══════════════════════════════════════════════════════════════════════
    
    "test_07_testbench_compile_error": {
        "description": "Testbench has syntax error",
        "design": """
module good(input a, output b);
    assign b = a;
endmodule
""",
        "testbench": """
`timescale 1ns/1ps
module tb_bad;
    reg a;
    wire b;
    
    good dut(.a(a), .b(b))  // Missing semicolon!
    
    initial begin
        a = 0; #10;
        $finish;
    end
endmodule
""",
        "expected": {
            "success": False,
            "errors_contain": "compilation"
        }
    }
}


# ═══════════════════════════════════════════════════════════════════════════════
# TEST RUNNER
# ═══════════════════════════════════════════════════════════════════════════════

def run_test(test_name: str, test_data: dict, agent: SimulationAgent) -> dict:
    """Run a single simulation test"""
    
    print(f"\n{'='*80}")
    print(f"TEST: {test_name}")
    print(f"Description: {test_data['description']}")
    print(f"{'='*80}")
    
    design_code = test_data['design']
    testbench_code = test_data['testbench']
    expected = test_data['expected']
    
    # Write to temp files
    with tempfile.NamedTemporaryFile(mode='w', suffix='.v', delete=False) as f_design:
        f_design.write(design_code)
        design_file = Path(f_design.name)
    
    with tempfile.NamedTemporaryFile(mode='w', suffix='.v', delete=False) as f_tb:
        f_tb.write(testbench_code)
        tb_file = Path(f_tb.name)
    
    try:
        # Run simulation
        result = agent.run_testbench(
            design_files=[design_file],
            testbench_file=tb_file,
            timeout=5 if 'infinite' not in test_name else 3  # Short timeout for infinite loop test
        )
        
        # Check results
        passed = True
        issues = []
        
        # Check success
        if 'success' in expected:
            if result.success != expected['success']:
                passed = False
                issues.append(
                    f"Expected success={expected['success']}, "
                    f"got {result.success}"
                )
        
        # Check timeout
        if 'timeout' in expected:
            if result.timeout != expected['timeout']:
                passed = False
                issues.append(
                    f"Expected timeout={expected['timeout']}, "
                    f"got {result.timeout}"
                )
        
        # Check test counts
        if 'tests_passed' in expected:
            if result.tests_passed != expected['tests_passed']:
                issues.append(
                    f"Expected {expected['tests_passed']} tests passed, "
                    f"got {result.tests_passed}"
                )
        
        if 'tests_failed' in expected:
            if result.tests_failed != expected['tests_failed']:
                issues.append(
                    f"Expected {expected['tests_failed']} tests failed, "
                    f"got {result.tests_failed}"
                )
        
        # Check error content
        if 'errors_contain' in expected:
            found = any(expected['errors_contain'].lower() in str(e).lower() 
                       for e in result.errors)
            if not found:
                issues.append(
                    f"Expected errors to contain '{expected['errors_contain']}'"
                )
        
        # Print results
        print(f"\nResults:")
        print(f"  Success: {result.success}")
        print(f"  Tests run: {result.tests_run}")
        print(f"  Tests passed: {result.tests_passed}")
        print(f"  Tests failed: {result.tests_failed}")
        print(f"  Timeout: {result.timeout}")
        print(f"  Simulation time: {result.simulation_time:.3f}s")
        
        if result.errors:
            print(f"  Errors:")
            for err in result.errors[:3]:
                print(f"    - {err}")
        
        # Test result
        if passed and not issues:
            print(f"\n✅ TEST PASSED")
        else:
            print(f"\n⚠️  TEST HAD ISSUES")
            for issue in issues:
                print(f"  - {issue}")
        
        return {
            'name': test_name,
            'passed': passed and not issues,
            'issues': issues,
            'result': result
        }
        
    except Exception as e:
        print(f"\n💥 EXCEPTION: {str(e)}")
        import traceback
        traceback.print_exc()
        
        return {
            'name': test_name,
            'passed': False,
            'issues': [f'Exception: {str(e)}'],
            'result': None
        }
    
    finally:
        # Cleanup
        design_file.unlink(missing_ok=True)
        tb_file.unlink(missing_ok=True)


def main():
    """Run all simulation tests"""
    
    print("""
╔═══════════════════════════════════════════════════════════════════════════╗
║             SIMULATION AGENT COMPREHENSIVE TEST SUITE                     ║
║                                                                           ║
║  Testing: User testbenches, Timeout, Parsing, Compilation errors         ║
║  Coverage: All output formats, Edge cases                                ║
╚═══════════════════════════════════════════════════════════════════════════╝
""")
    
    # Initialize Simulation Agent
    agent = SimulationAgent()
    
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
    total_count = len(results)
    
    print(f"\nTotal Tests: {total_count}")
    print(f"Passed: {passed_count}")
    print(f"Failed: {total_count - passed_count}")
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
    
    # Cleanup
    agent.cleanup()
    
    return 0 if passed_count == total_count else 1


if __name__ == "__main__":
    sys.exit(main())
