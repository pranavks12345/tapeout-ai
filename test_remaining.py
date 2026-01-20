#!/usr/bin/env python3
"""Test the 4 cases we haven't tested yet"""

import os
from dotenv import load_dotenv
load_dotenv()

from src.healing_loop import HealingLoop

REMAINING_TESTS = [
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
]

healer = HealingLoop(max_iterations=3)

results = []
for i, test in enumerate(REMAINING_TESTS, 1):
    print(f"\n{'=' * 70}")
    print(f"TEST {i}/4: {test['name']}")
    print('=' * 70)
    
    try:
        result = healer.heal(
            buggy_file=test['buggy'],
            fixed_reference=test['fixed'],
            spec=test['spec']
        )
        
        status = "✅ SUCCESS" if result['success'] else "❌ FAILED"
        print(f"\n{status} - {result['iterations']} iteration(s)")
        results.append({'name': test['name'], 'success': result['success'], 'iterations': result['iterations']})
        
    except Exception as e:
        print(f"\n❌ ERROR: {e}")
        results.append({'name': test['name'], 'success': False, 'iterations': 0, 'error': str(e)})

healer.close()

print("\n" + "=" * 70)
print("REMAINING 4 TESTS RESULTS:")
print("=" * 70)
for r in results:
    status = "✅" if r['success'] else "❌"
    print(f"{status} {r['name']} - {r.get('iterations', 0)} iterations")

successes = sum(1 for r in results if r['success'])
print(f"\nSuccess: {successes}/4")
