#!/usr/bin/env python3
"""
Test ALL cases: 15 original + 3 timing tests
"""

import os
import sys
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

from src.healing_loop import HealingLoop

# All 18 test cases
TEST_CASES = [
    # Original 15 (no timing check)
    {'name': 'Test 01: Missing Semicolon', 'buggy': 'golden_tests/test_01_missing_semicolon/buggy.v', 'fixed': 'golden_tests/test_01_missing_semicolon/fixed.v', 'spec': 'Simple adder', 'timing': False},
    {'name': 'Test 02: Undefined Signal', 'buggy': 'golden_tests/test_02_undefined_signal/buggy.v', 'fixed': 'golden_tests/test_02_undefined_signal/fixed.v', 'spec': '8-bit adder', 'timing': False},
    {'name': 'Test 03: Width Mismatch', 'buggy': 'golden_tests/test_03_width_mismatch/buggy.v', 'fixed': 'golden_tests/test_03_width_mismatch/fixed.v', 'spec': 'Signal width', 'timing': False},
    {'name': 'Test 04: Wire in Always', 'buggy': 'golden_tests/test_04_wire_in_always/buggy.v', 'fixed': 'golden_tests/test_04_wire_in_always/fixed.v', 'spec': 'Wire vs reg', 'timing': False},
    {'name': 'Test 05: Missing Begin/End', 'buggy': 'golden_tests/test_05_missing_begin_end/buggy.v', 'fixed': 'golden_tests/test_05_missing_begin_end/fixed.v', 'spec': 'Always block', 'timing': False},
    {'name': 'Test 06: Typo Module', 'buggy': 'golden_tests/test_06_typo_module/buggy.v', 'fixed': 'golden_tests/test_06_typo_module/fixed.v', 'spec': 'Module name', 'timing': False},
    {'name': 'Test 07: Port Mismatch', 'buggy': 'golden_tests/test_07_port_mismatch/buggy.v', 'fixed': 'golden_tests/test_07_port_mismatch/fixed.v', 'spec': 'Port mismatch', 'timing': False},
    {'name': 'Test 08: Multiple Drivers', 'buggy': 'golden_tests/test_08_multiple_drivers/buggy.v', 'fixed': 'golden_tests/test_08_multiple_drivers/fixed.v', 'spec': 'Assignment conflict', 'timing': False},
    {'name': 'Test 09: Case Sensitivity', 'buggy': 'golden_tests/test_09_case_sensitivity/buggy.v', 'fixed': 'golden_tests/test_09_case_sensitivity/fixed.v', 'spec': 'Case sensitive', 'timing': False},
    {'name': 'Test 10: Missing Endmodule', 'buggy': 'golden_tests/test_10_missing_endmodule/buggy.v', 'fixed': 'golden_tests/test_10_missing_endmodule/fixed.v', 'spec': 'Module structure', 'timing': False},
    {'name': 'Test 11: Blocking/Non-blocking', 'buggy': 'golden_tests/test_11_blocking_nonblocking/buggy.v', 'fixed': 'golden_tests/test_11_blocking_nonblocking/fixed.v', 'spec': 'Shift register', 'timing': False},
    {'name': 'Test 12: Sensitivity List', 'buggy': 'golden_tests/test_12_sensitivity_list/buggy.v', 'fixed': 'golden_tests/test_12_sensitivity_list/fixed.v', 'spec': 'Combinational logic', 'timing': False},
    {'name': 'Test 13: Initial Block', 'buggy': 'golden_tests/test_13_initial_block/buggy.v', 'fixed': 'golden_tests/test_13_initial_block/fixed.v', 'spec': 'Counter', 'timing': False},
    {'name': 'Test 14: Latch Inference', 'buggy': 'golden_tests/test_14_latch_inference/buggy.v', 'fixed': 'golden_tests/test_14_latch_inference/fixed.v', 'spec': 'Decoder', 'timing': False},
    {'name': 'Test 15: Array Bounds', 'buggy': 'golden_tests/test_15_array_bounds/buggy.v', 'fixed': 'golden_tests/test_15_array_bounds/fixed.v', 'spec': 'Memory', 'timing': False},
    
    # New timing tests (with timing check enabled)
    {'name': 'Test 16: Deep Math Path (TIMING)', 'buggy': 'golden_tests/test_16_timing_deep_path/buggy.v', 'fixed': 'golden_tests/test_16_timing_deep_path/fixed.v', 'spec': 'Complex arithmetic with deep combinational path', 'timing': True, 'freq': 100},
    {'name': 'Test 17: Complex ALU (TIMING)', 'buggy': 'golden_tests/test_17_timing_arithmetic/buggy.v', 'fixed': 'golden_tests/test_17_timing_arithmetic/fixed.v', 'spec': 'Multiply-add operation', 'timing': True, 'freq': 100},
    {'name': 'Test 18: Nested Ops (TIMING)', 'buggy': 'golden_tests/test_18_timing_nested/buggy.v', 'fixed': 'golden_tests/test_18_timing_nested/fixed.v', 'spec': 'Nested arithmetic operations', 'timing': True, 'freq': 100},
]

def test_all():
    healer = HealingLoop(max_iterations=7)  # Increased for timing tests
    results = []
    
    print("=" * 80)
    print("TESTING ALL 18 CASES (15 ORIGINAL + 3 TIMING)")
    print("=" * 80)
    
    for i, test in enumerate(TEST_CASES, 1):
        print(f"\n{'=' * 80}")
        print(f"TEST {i}/18: {test['name']}")
        print('=' * 80)
        
        # Skip if file doesn't exist
        if not os.path.exists(test['buggy']):
            print(f"⏭️  SKIPPED - File not found: {test['buggy']}")
            results.append({
                'name': test['name'],
                'success': False,
                'iterations': 0,
                'skipped': True
            })
            continue
        
        try:
            result = healer.heal(
                buggy_file=test['buggy'],
                fixed_reference=test['fixed'],
                spec=test['spec'],
                check_timing=test.get('timing', False),
                target_freq_mhz=test.get('freq', 100)
            )
            
            status = "✅" if result['success'] else "❌"
            print(f"\n{status} RESULT: {'SUCCESS' if result['success'] else 'FAILED'}")
            print(f"   Iterations: {result['iterations']}")
            
            results.append({
                'name': test['name'],
                'success': result['success'],
                'iterations': result['iterations'],
                'skipped': False,
                'timing_test': test.get('timing', False)
            })
            
        except Exception as e:
            print(f"\n❌ ERROR: {e}")
            import traceback
            traceback.print_exc()
            results.append({
                'name': test['name'],
                'success': False,
                'iterations': 0,
                'skipped': False,
                'error': str(e)
            })
    
    healer.close()
    
    # Print summary
    print("\n" + "=" * 80)
    print("📊 FINAL RESULTS")
    print("=" * 80)
    
    successes = [r for r in results if r['success']]
    failures = [r for r in results if not r['success'] and not r.get('skipped', False)]
    skipped = [r for r in results if r.get('skipped', False)]
    
    # Separate timing vs non-timing
    timing_successes = [r for r in successes if r.get('timing_test', False)]
    regular_successes = [r for r in successes if not r.get('timing_test', False)]
    
    total_attempted = len(results) - len(skipped)
    
    print(f"\n✅ TOTAL SUCCESSES: {len(successes)}/{total_attempted}")
    print(f"   Regular tests: {len(regular_successes)}/15")
    print(f"   Timing tests: {len(timing_successes)}/3")
    
    if successes:
        avg_iterations = sum(r['iterations'] for r in successes) / len(successes)
        print(f"   Average iterations: {avg_iterations:.1f}")
        
        print("\n   Successful tests:")
        for r in successes:
            timing_tag = " [TIMING]" if r.get('timing_test', False) else ""
            print(f"   ✅ {r['name']}{timing_tag} ({r['iterations']} iterations)")
    
    if failures:
        print(f"\n❌ Failures: {len(failures)}")
        for r in failures:
            print(f"   ❌ {r['name']}")
            if 'error' in r:
                print(f"      Error: {r['error']}")
    
    if skipped:
        print(f"\n⏭️  Skipped: {len(skipped)}")
    
    # Calculate success rate
    if total_attempted > 0:
        success_rate = (len(successes) / total_attempted) * 100
        print(f"\n📊 OVERALL SUCCESS RATE: {success_rate:.1f}%")
    
    return results

if __name__ == "__main__":
    results = test_all()
    
    # Save results
    with open('FINAL_TEST_RESULTS.txt', 'w') as f:
        f.write("RTL-AUTOPILOT COMPLETE TEST RESULTS\n")
        f.write("=" * 80 + "\n\n")
        f.write("TEST SUITE: 15 Original + 3 Timing = 18 Total\n\n")
        
        successes = [r for r in results if r['success']]
        failures = [r for r in results if not r['success'] and not r.get('skipped', False)]
        skipped = [r for r in results if r.get('skipped', False)]
        total_attempted = len(results) - len(skipped)
        
        timing_successes = [r for r in successes if r.get('timing_test', False)]
        regular_successes = [r for r in successes if not r.get('timing_test', False)]
        
        f.write(f"Total Tests: {len(results)}\n")
        f.write(f"Attempted: {total_attempted}\n")
        f.write(f"Passed: {len(successes)}\n")
        f.write(f"  - Regular: {len(regular_successes)}/15\n")
        f.write(f"  - Timing: {len(timing_successes)}/3\n")
        f.write(f"Failed: {len(failures)}\n")
        f.write(f"Skipped: {len(skipped)}\n")
        
        if total_attempted > 0:
            success_rate = (len(successes) / total_attempted) * 100
            f.write(f"Success Rate: {success_rate:.1f}%\n")
        
        if successes:
            avg_iterations = sum(r['iterations'] for r in successes) / len(successes)
            f.write(f"Average Iterations: {avg_iterations:.1f}\n")
        
        f.write("\n" + "=" * 80 + "\n")
        f.write("DETAILED RESULTS\n")
        f.write("=" * 80 + "\n\n")
        
        for r in results:
            status = "✅ PASS" if r['success'] else ("⏭️  SKIP" if r.get('skipped') else "❌ FAIL")
            timing_tag = " [TIMING]" if r.get('timing_test', False) else ""
            f.write(f"{status} - {r['name']}{timing_tag}")
            if not r.get('skipped'):
                f.write(f" ({r['iterations']} iterations)")
            f.write("\n")
    
    print("\n📝 Results saved to FINAL_TEST_RESULTS.txt")
