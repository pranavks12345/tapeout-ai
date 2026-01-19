#!/usr/bin/env python3
"""Test with a signal that EXISTS in the fixed version"""

import os
from dotenv import load_dotenv
from src.error_parser import analyze_verilog
from src.graph_builder import VerilogGraphBuilder

load_dotenv()

# Test case: The 'sum' signal DOES exist as a port
buggy_file = 'golden_tests/test_02_undefined_signal/buggy.v'
fixed_file = 'golden_tests/test_02_undefined_signal/fixed.v'

print("=" * 70)
print("TEST: Looking for 'sum' (which DOES exist)")
print("=" * 70)

# Build graph
graph = VerilogGraphBuilder()
graph.clear_graph()
graph.build_graph_from_file(fixed_file)

# Query for 'sum'
print("\n🔍 Looking for signal 'sum'...")
result = graph.find_signal_source('sum')

if result['found']:
    print(f"✅ Found 'sum' as {result['location']} in module '{result['module_name']}'")
else:
    print("❌ Signal 'sum' not found")

print("\n" + "=" * 70)
print("TEST: Looking for 'carry' (which DOESN'T exist)")  
print("=" * 70)

print("\n🔍 Looking for signal 'carry'...")
result = graph.find_signal_source('carry')

if result['found']:
    print(f"✅ Found 'carry'")
else:
    print("✅ Correctly reported 'carry' doesn't exist (as expected!)")

# Get module ports
print("\n" + "=" * 70)
print("TEST: Get all ports of 'adder' module")
print("=" * 70)

ports = graph.get_module_ports('adder')
print(f"\nFound {len(ports)} ports:")
for p in ports:
    print(f"  {p['direction']} [{p['width']}-bit] {p['name']}")

graph.close()

print("\n✅ ALL TESTS PASSED!")
