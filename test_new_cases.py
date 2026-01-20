#!/usr/bin/env python3
"""
Test healing loop on the 5 new test cases
"""

import os
from dotenv import load_dotenv
load_dotenv()

from src.healing_loop import HealingLoop

NEW_TEST_CASES = [
    {
        'name': 'Test 11: Blocking vs Non-blocking',
        'buggy': 'golden_tests/test_11_blocking_nonblocking/buggy.v',
        'fixed': 'golden_tests/test_11_blocking_nonblocking/fixed.v',
        'spec': 'Shift register with sequential logic'
    },
    {
        'name': 'Test 12: Sensitivity List',
        'buggy': 'golden_tests/test_12_sensitivity_list/buggy.v',
        'fixed': 'golden_tests/test_12_sensitivity_list/fixed.v',
        'spec': 'Combinational logic adder'
    },
    {
        'name': 'Test 13: Initial Block',
        'buggy': 'golden_tests/test_13_initial_block/buggy.v',
        'fixed': 'golden_tests/test_13_initial_block/fixed.v',
        'spec': 'Counter with reset'
    },
    {
        'name': 'Test 14: Latch Inference',
        'buggy': 'golden_tests/test_14_latch_inference/buggy.v',
        'fixed': 'golden_tests/test_14_latch_inference/fixed.v',
        'spec': '2-to-4 decoder'
    },
    {
        'name': 'Test 15: Array Bounds',
        'buggy': 'golden_tests/test_15_array_bounds/buggy.v',
        'fixed': 'golden_tests/test_15_array_bounds/fixed.v',
        'spec': 'Memory module with addressing'
    },
]

def test_new_cases():
    """Test healing loop on new cases"""
    
    print("=" * 80)
    print("RTL-AUTOPILOT: TESTING 5 NEW TEST CASES")
    print("=" * 80)
    
    healer = HealingLoop(max_iterations=3)
    results = []
    
    for i, test in enumerate(NEW_TEST_CASES, 1):
        print(f"\n\n{'=' * 80}")
        print(f"TEST {i}/5: {test['name']}")
        print('=' * 80)
        
        try:
            result = healer.heal(
                buggy_file=test['buggy'],
                fixed_reference=test['fixed'],
                spec=test['spec']
            )
            
            status = "✅ SUCCESS" if result['success'] else "❌ FAILED"
            print(f"\n{status} - {result['iterations']} iteration(s)")
            
            results.append({
                'name': test['name'],
                'success': result['success'],
                'iterations': result['iterations']
            })
            
        except Exception as e:
            print(f"\n❌ ERROR: {e}")
            results.append({
                'name': test['name'],
                'success': False,
                'iterations': 0,
                'error': str(e)
            })
    
    healer.close()
    
    # Print summary
    print("\n\n" + "=" * 80)
    print("NEW TEST CASES SUMMARY")
    print("=" * 80)
    
    successes = [r for r in results if r['success']]
    failures = [r for r in results if not r['success']]
    
    print(f"\n✅ Successes: {len(successes)}/5")
    for r in successes:
        print(f"   ✅ {r['name']} - {r['iterations']} iterations")
    
    if failures:
        print(f"\n❌ Failures: {len(failures)}/5")
        for r in failures:
            error_msg = f" ({r.get('error', 'compilation failed')})" if 'error' in r else ""
            print(f"   ❌ {r['name']}{error_msg}")
    
    success_rate = (len(successes) / 5) * 100
    avg_iterations = sum(r['iterations'] for r in successes) / len(successes) if successes else 0
    
    print(f"\n" + "=" * 80)
    print(f"NEW CASES SUCCESS RATE: {success_rate:.1f}% ({len(successes)}/5)")
    print(f"AVG ITERATIONS (successes): {avg_iterations:.1f}")
    print("=" * 80)
    
    # Combined total
    print(f"\n" + "=" * 80)
    print("COMBINED TOTAL (All 15 test cases)")
    print("=" * 80)
    print(f"Previous: 10/10 (100%)")
    print(f"New: {len(successes)}/5 ({success_rate:.1f}%)")
    print(f"Overall: {10 + len(successes)}/15 ({((10 + len(successes)) / 15 * 100):.1f}%)")
    print("=" * 80)
    
    return results

if __name__ == "__main__":
    test_new_cases()
