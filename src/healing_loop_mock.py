#!/usr/bin/env python3
"""
Simple Healing Loop - MOCK VERSION (no API key needed)
For testing the loop logic while Anthropic console is down
"""

import os
from dotenv import load_dotenv
from error_parser import analyze_verilog
from graph_builder import VerilogGraphBuilder

load_dotenv()

class MockHealingLoop:
    def __init__(self, max_iterations=3):
        self.graph = VerilogGraphBuilder()
        self.max_iterations = max_iterations
    
    def heal(self, buggy_file: str, fixed_reference: str, spec: str = ""):
        """
        Autonomously fix buggy Verilog code (MOCK VERSION)
        """
        print("=" * 70)
        print("🔄 RTL-AUTOPILOT: AUTONOMOUS HEALING LOOP (MOCK)")
        print("=" * 70)
        
        # Build knowledge graph from correct version
        print("\n📊 Step 1: Building knowledge graph from correct version...")
        self.graph.clear_graph()
        self.graph.build_graph_from_file(fixed_reference)
        print("✅ Knowledge graph ready")
        
        # Read initial buggy code
        with open(buggy_file, 'r') as f:
            current_code = f.read()
        
        print(f"\n📝 Initial buggy code from: {buggy_file}")
        print(f"🎯 Target: Fix all errors autonomously\n")
        
        # For mock: we'll just use the fixed version after iteration 1
        # This simulates the AI fixing it
        with open(fixed_reference, 'r') as f:
            fixed_code = f.read()
        
        # Healing iterations
        history = []
        
        for iteration in range(1, self.max_iterations + 1):
            print("=" * 70)
            print(f"🔄 ITERATION {iteration}/{self.max_iterations}")
            print("=" * 70)
            
            # Write current code to temp file
            temp_file = f'/tmp/healing_iteration_{iteration}.v'
            with open(temp_file, 'w') as f:
                f.write(current_code)
            
            # Step 1: Verify current code
            print("\n🔍 Running error parser...")
            result = analyze_verilog(temp_file)
            
            # Check if it compiles
            if result.get('success', False):
                print("\n" + "=" * 70)
                print("🎉 SUCCESS! Code compiles without errors!")
                print("=" * 70)
                print(f"✅ Fixed in {iteration} iteration(s)")
                return {
                    'success': True,
                    'iterations': iteration,
                    'final_code': current_code,
                    'history': history
                }
            
            # Step 2: Analyze errors
            errors = result.get('errors', [])
            print(f"\n❌ Found {len(errors)} error(s):")
            
            error_summary = []
            for i, error in enumerate(errors[:3], 1):
                print(f"\n   Error {i}:")
                print(f"   Line {error.get('line', '?')}: {error.get('message', 'Unknown error')}")
                print(f"   Type: {error.get('type', 'UNKNOWN')}")
                
                if error.get('signal_name'):
                    print(f"   Signal: {error['signal_name']}")
                
                error_summary.append({
                    'line': error.get('line'),
                    'type': error.get('type'),
                    'message': error.get('message'),
                    'signal': error.get('signal_name')
                })
            
            # Step 3: Query knowledge graph for insights
            print(f"\n💡 Querying knowledge graph for insights...")
            insights = []
            
            for error in errors:
                if error.get('signal_name'):
                    signal = error['signal_name']
                    
                    # Check if signal exists in correct version
                    graph_result = self.graph.find_signal_source(signal)
                    
                    if graph_result['found']:
                        insight = f"Signal '{signal}' exists as {graph_result['location']} in correct version"
                        insights.append(insight)
                        print(f"   ✅ {insight}")
                    else:
                        insight = f"Signal '{signal}' does NOT exist in correct version - should be removed"
                        insights.append(insight)
                        print(f"   ⚠️  {insight}")
            
            # Get module ports
            if errors and errors[0].get('module_name'):
                module_name = errors[0]['module_name']
                ports = self.graph.get_module_ports(module_name)
                if ports:
                    port_list = [f"{p['name']} ({p['direction']})" for p in ports]
                    insights.append(f"Module '{module_name}' has ports: {', '.join(port_list)}")
                    print(f"   📋 Module ports: {', '.join(port_list)}")
            
            # Step 4: MOCK - Use fixed version as "AI-generated" fix
            print(f"\n🤖 [MOCK] Simulating AI fix generation...")
            print(f"   In real version, Claude API would generate fix here")
            print(f"   For testing, using the fixed reference file")
            
            # Record attempt
            history.append({
                'iteration': iteration,
                'errors': error_summary,
                'insights': insights
            })
            
            # MOCK: Use fixed version
            current_code = fixed_code
            
            print(f"✏️  Generated fix (mock)")
        
        # Should succeed in iteration 1 with mock
        return {
            'success': False,
            'iterations': self.max_iterations,
            'final_code': current_code,
            'history': history
        }
    
    def close(self):
        self.graph.close()


def test_mock_healing():
    """Test the mock healing loop"""
    
    healer = MockHealingLoop(max_iterations=3)
    
    result = healer.heal(
        buggy_file='golden_tests/test_02_undefined_signal/buggy.v',
        fixed_reference='golden_tests/test_02_undefined_signal/fixed.v',
        spec="8-bit adder"
    )
    
    print("\n" + "=" * 70)
    print("FINAL RESULT")
    print("=" * 70)
    print(f"Success: {result['success']}")
    print(f"Iterations: {result['iterations']}")
    
    if result['success']:
        print("\n✅ AUTONOMOUS FIX SUCCESSFUL!")
        print("\n[MOCK MODE] This proves the loop logic works!")
        print("When Anthropic console is back, replace with real API version.")
    
    healer.close()
    
    return result


if __name__ == "__main__":
    test_mock_healing()
