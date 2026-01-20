#!/usr/bin/env python3
"""
Test healing loop on all 10 golden test cases
Track success rate, iterations, and failures
"""

import os
import json
from dotenv import load_dotenv
load_dotenv()

from src.healing_loop import HealingLoop

# Define all test cases
TEST_CASES = [
    {
        'name': 'Test 01: Missing Semicolon',
        'buggy': 'golden_tests/test_01_missing_semicolon/buggy.v',
        'fixed': 'golden_tests/test_01_missing_semicolon/fixed.v',
        'spec': 'Simple counter module'
    },
    {
        'name': 'Test 02: Undefined Signal',
        'buggy': 'golden_tests/test_02_undefined_signal/buggy.v',
        'fixed': 'golden_tests/test_02_undefined_signal/fixed.v',
        'spec': '8-bit adder'
    },
    {
        'name': 'Test 04: Wire in Always Block',
        'buggy': 'golden_tests/test_04_wire_in_always/buggy.v',
        'fixed': 'golden_tests/test_04_wire_in_always/fixed.v',
        'spec': 'Register with wire/reg issue'
    },
    {
        'name': 'Test 05: Missing Begin/End',
        'buggy': 'golden_tests/test_05_missing_begin_end/buggy.v',
        'fixed': 'golden_tests/test_05_missing_begin_end/fixed.v',
        'spec': 'Counter with missing begin/end'
    },
    {
        'name': 'Test 06: Typo in Module Name',
        'buggy': 'golden_tests/test_06_typo_module/buggy.v',
        'fixed': 'golden_tests/test_06_typo_module/fixed.v',
        'spec': 'Module with typo in name'
    },
    {
        'name': 'Test 07: Port Mismatch',
        'buggy': 'golden_tests/test_07_port_mismatch/buggy.v',
        'fixed': 'golden_tests/test_07_port_mismatch/fixed.v',
        'spec': 'Module instantiation with wrong ports'
    },
    {
        'name': 'Test 03: Width Mismatch',
        'buggy': 'golden_tests/test_03_width_mismatch/buggy.v',
        'fixed': 'golden_tests/test_03_width_mismatch/fixed.v',
        'spec': 'Signal width mismatch'
    },
    {
        'name': 'Test 08: Multiple Drivers',
        'buggy': 'golden_tests/test_08_multiple_drivers/buggy.v',
        'fixed': 'golden_tests/test_08_multiple_drivers/fixed.v',
        'spec': 'Signal with multiple drivers'
    },
    {
        'name': 'Test 09: Case Sensitivity',
        'buggy': 'golden_tests/test_09_case_sensitivity/buggy.v',
        'fixed': 'golden_tests/test_09_case_sensitivity/fixed.v',
        'spec': 'Case sensitivity issue'
    },
    {
        'name': 'Test 10: Missing Endmodule',
        'buggy': 'golden_tests/test_10_missing_endmodule/buggy.v',
        'fixed': 'golden_tests/test_10_missing_endmodule/fixed.v',
        'spec': 'Module missing endmodule keyword'
    },
        'name': 'Test 09: Missing Port Declaration',
        'buggy': 'golden_tests/test_09_missing_port_declaration/buggy.v',
        'fixed': 'golden_tests/test_09_missing_port_declaration/fixed.v',
        'spec': 'Module missing port in declaration'
    },
    {
        'name': 'Test 10: Inverted Logic',
        'buggy': 'golden_tests/test_10_inverted_logic/buggy.v',
        'fixed': 'golden_tests/test_10_inverted_logic/fixed.v',
        'spec': 'Logic with inverted signal'
    },
]

def run_all_tests():
    """Run healing loop on all test cases"""
    
    print("=" * 80)
    print("RTL-AUTOPILOT: COMPREHENSIVE TEST SUITE")
    print("Testing healing loop on all 10 golden test cases")
    print("=" * 80)
    
    results = []
    healer = HealingLoop(max_iterations=3)
    
    for i, test in enumerate(TEST_CASES, 1):
        print(f"\n\n{'=' * 80}")
        print(f"TEST {i}/{len(TEST_CASES)}: {test['name']}")
        print("=" * 80)
        
        try:
            result = healer.heal(
                buggy_file=test['buggy'],
                fixed_reference=test['fixed'],
                spec=test['spec']
            )
            
            results.append({
                'test_name': test['name'],
                'success': result['success'],
                'iterations': result['iterations'],
                'error': None
            })
            
            status = "✅ SUCCESS" if result['success'] else "❌ FAILED"
            print(f"\n{status} - {result['iterations']} iteration(s)")
            
        except Exception as e:
            print(f"\n❌ ERROR: {str(e)}")
            results.append({
                'test_name': test['name'],
                'success': False,
                'iterations': 0,
                'error': str(e)
            })
    
    healer.close()
    
    # Print summary
    print("\n\n" + "=" * 80)
    print("FINAL RESULTS SUMMARY")
    print("=" * 80)
    
    successes = [r for r in results if r['success']]
    failures = [r for r in results if not r['success']]
    
    print(f"\n✅ Successes: {len(successes)}/{len(results)}")
    for r in successes:
        print(f"   ✅ {r['test_name']} - {r['iterations']} iterations")
    
    print(f"\n❌ Failures: {len(failures)}/{len(results)}")
    for r in failures:
        error_msg = f" ({r['error']})" if r['error'] else ""
        print(f"   ❌ {r['test_name']}{error_msg}")
    
    success_rate = (len(successes) / len(results)) * 100
    avg_iterations = sum(r['iterations'] for r in successes) / len(successes) if successes else 0
    
    print(f"\n" + "=" * 80)
    print(f"SUCCESS RATE: {success_rate:.1f}% ({len(successes)}/{len(results)})")
    print(f"AVG ITERATIONS (successes): {avg_iterations:.1f}")
    print("=" * 80)
    
    # Save results to JSON
    with open('test_results.json', 'w') as f:
        json.dump({
            'results': results,
            'summary': {
                'total': len(results),
                'successes': len(successes),
                'failures': len(failures),
                'success_rate': success_rate,
                'avg_iterations': avg_iterations
            }
        }, f, indent=2)
    
    print("\n✅ Results saved to test_results.json")
    
    return results

if __name__ == "__main__":
    run_all_tests()
