#!/usr/bin/env python3
"""
Test timing analysis on a single case
"""

import os
import sys
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

from src.healing_loop import HealingLoop

print("=" * 80)
print("TESTING TIMING ANALYSIS - Test 16: Deep Math Path")
print("=" * 80)

healer = HealingLoop(max_iterations=5)

result = healer.heal(
    buggy_file='golden_tests/test_16_timing_deep_path/buggy.v',
    fixed_reference='golden_tests/test_16_timing_deep_path/fixed.v',
    spec='Complex arithmetic with multiple additions and multiplication',
    check_timing=True,  # ENABLE TIMING CHECK
    target_freq_mhz=100
)

print("\n" + "=" * 80)
print("FINAL RESULT")
print("=" * 80)
print(f"Success: {result['success']}")
print(f"Iterations: {result['iterations']}")

if result['success']:
    print("\n✅ TIMING FIX SUCCESSFUL!")
    print("\nFinal code:")
    print("-" * 80)
    print(result['final_code'])
    print("-" * 80)
else:
    print(f"\n⚠️  Could not fix within {result['iterations']} iterations")

healer.close()
