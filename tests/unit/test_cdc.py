#!/usr/bin/env python3
"""
═══════════════════════════════════════════════════════════════════════════════
CDC AGENT COMPREHENSIVE TEST SUITE
Tests all critical CDC scenarios including edge cases and false positives
═══════════════════════════════════════════════════════════════════════════════
"""

import sys
from pathlib import Path

# Add agents directory to path (adjust as needed)
sys.path.insert(0, str(Path(__file__).parent / 'agents'))

from cdc_detector_agent import CDCAgent

# ═══════════════════════════════════════════════════════════════════════════════
# TEST CASES
# ═══════════════════════════════════════════════════════════════════════════════

TEST_CASES = {
    
    # ═══════════════════════════════════════════════════════════════════════
    # TIER 1: BASIC CDC VIOLATIONS (Must Detect & Fix)
    # ═══════════════════════════════════════════════════════════════════════
    
    "test_01_control_signal": {
        "description": "Simple control signal crossing between domains",
        "code": """
module test_control(
    input clk_a,
    input clk_b,
    input rst,
    input data_in,
    output reg out
);
    reg flag;
    
    // Domain A: Set flag
    always @(posedge clk_a or posedge rst) begin
        if (rst)
            flag <= 0;
        else
            flag <= data_in;
    end
    
    // Domain B: Use flag (CDC!)
    always @(posedge clk_b or posedge rst) begin
        if (rst)
            out <= 0;
        else
            out <= flag;  // CDC VIOLATION!
    end
endmodule
""",
        "expected": {
            "has_violations": True,
            "violation_count": 1,
            "signal_type": "CONTROL",
            "should_auto_fix": True,
            "sync_type": "2FF"
        }
    },
    
    "test_02_counter_pointer": {
        "description": "Counter/pointer crossing (needs Gray code)",
        "code": """
module test_counter(
    input clk_a,
    input clk_b,
    input rst,
    output reg [7:0] read_ptr
);
    reg [7:0] write_ptr;
    
    // Domain A: Increment write pointer
    always @(posedge clk_a or posedge rst) begin
        if (rst)
            write_ptr <= 0;
        else
            write_ptr <= write_ptr + 1;  // Counter!
    end
    
    // Domain B: Read write pointer (CDC!)
    always @(posedge clk_b or posedge rst) begin
        if (rst)
            read_ptr <= 0;
        else
            read_ptr <= write_ptr;  // CDC VIOLATION!
    end
endmodule
""",
        "expected": {
            "has_violations": True,
            "violation_count": 1,
            "signal_type": "COUNTER",
            "should_auto_fix": True,
            "sync_type": "GRAY"
        }
    },
    
    "test_03_data_bus": {
        "description": "Multi-bit data bus crossing",
        "code": """
module test_data_bus(
    input clk_a,
    input clk_b,
    input rst,
    input [15:0] data_in,
    output reg [15:0] data_out
);
    reg [15:0] data_reg;
    
    // Domain A: Capture data
    always @(posedge clk_a or posedge rst) begin
        if (rst)
            data_reg <= 0;
        else
            data_reg <= data_in;
    end
    
    // Domain B: Use data (CDC!)
    always @(posedge clk_b or posedge rst) begin
        if (rst)
            data_out <= 0;
        else
            data_out <= data_reg;  // CDC VIOLATION!
    end
endmodule
""",
        "expected": {
            "has_violations": True,
            "violation_count": 1,
            "signal_type": "DATA",
            "should_auto_fix": True,
            "sync_type": "BUS"
        }
    },
    
    "test_04_pulse_signal": {
        "description": "Pulse signal crossing",
        "code": """
module test_pulse(
    input clk_a,
    input clk_b,
    input rst,
    input trigger,
    output reg pulse_out
);
    reg pulse;
    
    // Domain A: Generate pulse
    always @(posedge clk_a or posedge rst) begin
        if (rst)
            pulse <= 0;
        else
            pulse <= trigger;
    end
    
    // Domain B: Detect pulse (CDC!)
    always @(posedge clk_b or posedge rst) begin
        if (rst)
            pulse_out <= 0;
        else if (pulse)  // CDC VIOLATION!
            pulse_out <= 1;
    end
endmodule
""",
        "expected": {
            "has_violations": True,
            "violation_count": 1,
            "signal_type": "PULSE",
            "should_auto_fix": True,
            "sync_type": "PULSE"
        }
    },
    
    # ═══════════════════════════════════════════════════════════════════════
    # TIER 2: FALSE POSITIVES (Must NOT Detect)
    # ═══════════════════════════════════════════════════════════════════════
    
    "test_05_derived_clock": {
        "description": "Derived clock - should NOT flag as CDC",
        "code": """
module test_derived_clock(
    input clk,
    input enable,
    input rst,
    input data_in,
    output reg data_out
);
    wire clk_gated;
    reg data_reg;
    
    // Derived clock
    assign clk_gated = clk & enable;
    
    // Domain A (original clock)
    always @(posedge clk or posedge rst) begin
        if (rst)
            data_reg <= 0;
        else
            data_reg <= data_in;
    end
    
    // Domain B (derived clock) - NOT CDC!
    always @(posedge clk_gated or posedge rst) begin
        if (rst)
            data_out <= 0;
        else
            data_out <= data_reg;  // SAFE - derived clock
    end
endmodule
""",
        "expected": {
            "has_violations": False,  # Should detect it's derived!
            "violation_count": 0
        }
    },
    
    "test_06_already_synchronized": {
        "description": "Manual synchronizer already present",
        "code": """
module test_already_synced(
    input clk_a,
    input clk_b,
    input rst,
    input sig_in,
    output reg sig_out
);
    reg sig_async;
    reg sync_ff1, sync_ff2;
    
    // Domain A: Source signal
    always @(posedge clk_a or posedge rst) begin
        if (rst)
            sig_async <= 0;
        else
            sig_async <= sig_in;
    end
    
    // Manual synchronizer (user already did it!)
    always @(posedge clk_b or posedge rst) begin
        if (rst) begin
            sync_ff1 <= 0;
            sync_ff2 <= 0;
        end else begin
            sync_ff1 <= sig_async;  // First FF
            sync_ff2 <= sync_ff1;   // Second FF
        end
    end
    
    // Use synchronized signal
    always @(posedge clk_b or posedge rst) begin
        if (rst)
            sig_out <= 0;
        else
            sig_out <= sync_ff2;  // Already safe!
    end
endmodule
""",
        "expected": {
            "has_violations": False,  # Should detect existing sync!
            "violation_count": 0
        }
    },
    
    # ═══════════════════════════════════════════════════════════════════════
    # TIER 3: EDGE CASES (Production Scenarios)
    # ═══════════════════════════════════════════════════════════════════════
    
    "test_07_multiple_crossings": {
        "description": "Same signal crosses to multiple domains",
        "code": """
module test_multiple_crossings(
    input clk_a,
    input clk_b,
    input clk_c,
    input rst,
    input data_in,
    output reg out_b,
    output reg out_c
);
    reg sig;
    
    // Domain A: Source
    always @(posedge clk_a or posedge rst) begin
        if (rst)
            sig <= 0;
        else
            sig <= data_in;
    end
    
    // Domain B: First crossing (CDC 1!)
    always @(posedge clk_b or posedge rst) begin
        if (rst)
            out_b <= 0;
        else
            out_b <= sig;  // CDC VIOLATION 1!
    end
    
    // Domain C: Second crossing (CDC 2!)
    always @(posedge clk_c or posedge rst) begin
        if (rst)
            out_c <= 0;
        else
            out_c <= sig;  // CDC VIOLATION 2!
    end
endmodule
""",
        "expected": {
            "has_violations": True,
            "violation_count": 2,  # Two separate crossings
            "should_auto_fix": True
        }
    },
    
    "test_08_combinational_cdc": {
        "description": "CDC through combinational logic",
        "code": """
module test_combinational_cdc(
    input clk_a,
    input clk_b,
    input rst,
    input data_in,
    input other,
    output reg result
);
    reg sig_a;
    wire comb;
    
    // Domain A: Source
    always @(posedge clk_a or posedge rst) begin
        if (rst)
            sig_a <= 0;
        else
            sig_a <= data_in;
    end
    
    // Combinational logic using sig_a
    assign comb = sig_a & other;
    
    // Domain B: Use combinational (CDC!)
    always @(posedge clk_b or posedge rst) begin
        if (rst)
            result <= 0;
        else
            result <= comb;  // CDC through combinational!
    end
endmodule
""",
        "expected": {
            "has_violations": True,
            "violation_count": 1,
            "should_auto_fix": True
        }
    },
    
    "test_09_reset_crossing": {
        "description": "Reset signal crossing domains",
        "code": """
module test_reset_crossing(
    input clk_a,
    input clk_b,
    input rst_async,
    input data_in,
    output reg [7:0] count
);
    // Domain A with async reset
    reg enable;
    always @(posedge clk_a or posedge rst_async) begin
        if (rst_async)
            enable <= 0;
        else
            enable <= data_in;
    end
    
    // Domain B using same async reset (CDC!)
    always @(posedge clk_b or posedge rst_async) begin
        if (rst_async)  // CDC VIOLATION on reset!
            count <= 0;
        else
            count <= count + 1;
    end
endmodule
""",
        "expected": {
            "has_violations": True,
            "violation_count": 1,  # Reset CDC
            "signal_type": "RESET",
            "should_auto_fix": True,
            "sync_type": "RESET"
        }
    },
    
    "test_10_protocol_handshake": {
        "description": "Valid/Ready protocol crossing",
        "code": """
module test_protocol(
    input clk_a,
    input clk_b,
    input rst,
    input [7:0] data_in,
    output reg [7:0] data_out,
    output reg valid_out
);
    reg [7:0] data;
    reg valid;
    reg ready;
    
    // Domain A: Send data with valid
    always @(posedge clk_a or posedge rst) begin
        if (rst) begin
            data <= 0;
            valid <= 0;
        end else begin
            data <= data_in;
            valid <= 1;  // Always valid for test
        end
    end
    
    // Domain B: Receive (CDC!)
    always @(posedge clk_b or posedge rst) begin
        if (rst) begin
            data_out <= 0;
            valid_out <= 0;
        end else begin
            data_out <= data;    // CDC on data!
            valid_out <= valid;  // CDC on valid!
        end
    end
endmodule
""",
        "expected": {
            "has_violations": True,
            "violation_count": 2,  # data + valid
            "should_auto_fix": True
        }
    }
}


# ═══════════════════════════════════════════════════════════════════════════════
# TEST RUNNER
# ═══════════════════════════════════════════════════════════════════════════════

def run_test(test_name: str, test_data: dict, agent: CDCAgent) -> dict:
    """Run a single CDC test"""
    
    print(f"\n{'='*80}")
    print(f"TEST: {test_name}")
    print(f"Description: {test_data['description']}")
    print(f"{'='*80}")
    
    code = test_data['code']
    expected = test_data['expected']
    
    # Run CDC analysis
    result = agent.analyze_and_fix(code)
    
    # Check results
    passed = True
    issues = []
    
    # Check if violations detected correctly
    if result['has_violations'] != expected['has_violations']:
        passed = False
        issues.append(
            f"Expected has_violations={expected['has_violations']}, "
            f"got {result['has_violations']}"
        )
    
    # Check violation count
    if 'violation_count' in expected:
        actual_count = len(result['violations'])
        if actual_count != expected['violation_count']:
            passed = False
            issues.append(
                f"Expected {expected['violation_count']} violations, "
                f"got {actual_count}"
            )
    
    # Check signal type (if violations expected)
    if expected['has_violations'] and 'signal_type' in expected:
        if result['violations']:
            actual_type = result['violations'][0].signal_type.value
            expected_type = expected['signal_type'].lower()
            if actual_type.lower() != expected_type:
                passed = False
                issues.append(
                    f"Expected signal type {expected_type}, "
                    f"got {actual_type}"
                )
    
    # Check auto-fix behavior
    if 'should_auto_fix' in expected and expected['should_auto_fix']:
        if result['violations']:
            fixed_count = sum(1 for v in result['violations'] if v.fix_applied)
            if fixed_count == 0:
                passed = False
                issues.append("Expected auto-fix but none were applied")
    
    # Print results
    print(f"\nResults:")
    print(f"  Has violations: {result['has_violations']}")
    print(f"  Violation count: {len(result['violations'])}")
    
    if result['violations']:
        for i, v in enumerate(result['violations'], 1):
            print(f"  Violation {i}:")
            print(f"    Signal: {v.signal}")
            print(f"    Type: {v.signal_type.value}")
            print(f"    Confidence: {v.confidence:.2f}")
            print(f"    Fix applied: {v.fix_applied}")
            print(f"    Reason: {v.classification_reason}")
    
    print(f"\n{result['report']}")
    
    # Test result
    if passed:
        print(f"\n✅ TEST PASSED")
    else:
        print(f"\n❌ TEST FAILED")
        for issue in issues:
            print(f"  - {issue}")
    
    return {
        'name': test_name,
        'passed': passed,
        'issues': issues,
        'result': result
    }


def main():
    """Run all CDC tests"""
    
    print("""
╔═══════════════════════════════════════════════════════════════════════════╗
║                   CDC AGENT COMPREHENSIVE TEST SUITE                      ║
║                                                                           ║
║  Testing: Clock Domain Crossing Detection & Fixing                       ║
║  Coverage: Basic violations, False positives, Edge cases                 ║
╚═══════════════════════════════════════════════════════════════════════════╝
""")
    
    # Initialize CDC Agent
    agent = CDCAgent(verbose=True, use_ai=True)
    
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
        print(f"\n❌ FAILED TESTS:")
        for r in failed:
            print(f"\n  {r['name']}:")
            for issue in r['issues']:
                print(f"    - {issue}")
    else:
        print(f"\n✅ ALL TESTS PASSED! 🎉")
    
    return 0 if passed_count == total_count else 1


if __name__ == "__main__":
    sys.exit(main())
