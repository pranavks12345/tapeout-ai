#!/usr/bin/env python3
import os
from dotenv import load_dotenv
load_dotenv()

from src.healing_loop import HealingLoop

healer = HealingLoop(max_iterations=3)

# Test on missing semicolon
result = healer.heal(
    buggy_file='golden_tests/test_01_missing_semicolon/buggy.v',
    fixed_reference='golden_tests/test_01_missing_semicolon/fixed.v',
    spec="Simple counter module"
)

print(f"\nResult: {'SUCCESS' if result['success'] else 'FAILED'}")
print(f"Iterations: {result['iterations']}")

healer.close()
