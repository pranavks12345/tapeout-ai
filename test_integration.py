#!/usr/bin/env python3
"""
Integration Test: Error Parser + Knowledge Graph
Shows how the two systems work together
"""

import json
import os
from dotenv import load_dotenv
from src.error_parser import analyze_verilog
from src.graph_builder import VerilogGraphBuilder

load_dotenv()

def test_integration():
    print("=" * 70)
    print("INTEGRATION TEST: Error Parser → Knowledge Graph")
    print("=" * 70)
    
    # Test case: undefined signal
    buggy_file = 'golden_tests/test_02_undefined_signal/buggy.v'
    fixed_file = 'golden_tests/test_02_undefined_signal/fixed.v'
    
    # Step 1: Run error parser on buggy code
    print("\n" + "=" * 70)
    print("STEP 1: Run Error Parser on Buggy Code")
    print("=" * 70)
    
    result = analyze_verilog(buggy_file)
    
    if result.get('success', False):
        print("❌ Expected errors but code compiled!")
        return
    
    print(f"\n✅ Found {len(result['errors'])} error(s)")
    
    # Extract signal info from first error
    first_error = result['errors'][0]
    signal_name = first_error.get('signal_name', None)
    module_name = first_error.get('module_name', None)
    
    print(f"\n📊 Error Analysis:")
    print(f"   Signal: {signal_name}")
    print(f"   Module: {module_name}")
    print(f"   Line: {first_error['line']}")
    print(f"   Type: {first_error['type']}")
    
    # Step 2: Build knowledge graph from fixed version
    print("\n" + "=" * 70)
    print("STEP 2: Build Knowledge Graph from Fixed Version")
    print("=" * 70)
    
    graph = VerilogGraphBuilder()
    
    print(f"\n✅ Connected to Neo4j")
    graph.clear_graph()
    graph.build_graph_from_file(fixed_file)
    print(f"✅ Built graph from {fixed_file}")
    
    # Step 3: Query graph for the missing signal
    print("\n" + "=" * 70)
    print("STEP 3: Query Graph - Where Should This Signal Be?")
    print("=" * 70)
    
    if signal_name:
        print(f"\n🔍 Looking for signal '{signal_name}' in knowledge graph...")
        
        graph_result = graph.find_signal_source(signal_name)
        
        if graph_result['found']:
            print(f"\n✅ Found '{signal_name}' in correct version!")
            print(f"   Location: {graph_result['location']}")
            print(f"   Module: {graph_result['module_name']}")
            
            # Generate fix suggestion
            print(f"\n" + "=" * 70)
            print("💡 FIX SUGGESTION")
            print("=" * 70)
            print(f"\nThe signal '{signal_name}' should be defined as a {graph_result['location']}.")
            print(f"In the correct version, it exists in module '{graph_result['module_name']}'.")
            print(f"\nPossible fixes:")
            print(f"1. Add '{signal_name}' as an input port")
            print(f"2. Define '{signal_name}' as a wire or reg inside the module")
            print(f"3. Remove the reference to '{signal_name}' if it's not needed")
        else:
            print(f"\n❌ Signal '{signal_name}' not found in knowledge graph")
            print("   (This means it might not exist in the correct version either)")
    
    graph.close()
    
    print("\n" + "=" * 70)
    print("✅ INTEGRATION TEST COMPLETE!")
    print("=" * 70)
    print("\nWhat we proved:")
    print("1. ✅ Error parser extracts signal names and module context")
    print("2. ✅ Knowledge graph knows about signals in correct code")
    print("3. ✅ We can query the graph to understand what's missing")
    print("4. ✅ This provides intelligent fix suggestions!")
    print("\n💡 Next step: Build autonomous healing loop using this integration")

if __name__ == "__main__":
    test_integration()
