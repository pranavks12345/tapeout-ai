#!/usr/bin/env python3
"""
Simple Healing Loop - v1
Autonomously fixes Verilog bugs using error parser + knowledge graph + Claude
"""

import os
from dotenv import load_dotenv
from anthropic import Anthropic
from src.error_parser import analyze_verilog
from src.graph_builder import VerilogGraphBuilder

load_dotenv()

class HealingLoop:
    def __init__(self, max_iterations=3):
        self.client = Anthropic(api_key=os.getenv("ANTHROPIC_API_KEY"))
        self.graph = VerilogGraphBuilder()
        self.max_iterations = max_iterations
    
    def heal(self, buggy_file: str, fixed_reference: str, spec: str = ""):
        """
        Autonomously fix buggy Verilog code
        
        Args:
            buggy_file: Path to buggy Verilog file
            fixed_reference: Path to correct version (for graph building)
            spec: Optional description of what the code should do
        
        Returns:
            dict with success status, iterations, and final code
        """
        print("=" * 70)
        print("🔄 RTL-AUTOPILOT: AUTONOMOUS HEALING LOOP")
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
            for i, error in enumerate(errors[:3], 1):  # Show first 3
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
                    module = error.get('module_name', 'unknown')
                    
                    # Check if signal exists in correct version
                    graph_result = self.graph.find_signal_source(signal)
                    
                    if graph_result['found']:
                        insight = f"Signal '{signal}' exists as {graph_result['location']} in correct version (module '{graph_result['module_name']}')"
                        insights.append(insight)
                        print(f"   ✅ {insight}")
                    else:
                        insight = f"Signal '{signal}' does NOT exist in correct version - should be removed or defined"
                        insights.append(insight)
                        print(f"   ⚠️  {insight}")
            
            # Get module ports for context
            if errors and errors[0].get('module_name'):
                module_name = errors[0]['module_name']
                ports = self.graph.get_module_ports(module_name)
                if ports:
                    port_list = [f"{p['name']} ({p['direction']})" for p in ports]
                    insights.append(f"Module '{module_name}' has ports: {', '.join(port_list)}")
                    print(f"   📋 Module ports: {', '.join(port_list)}")
            
            # Step 4: Generate fix with Claude
            print(f"\n🤖 Asking Claude to generate fix...")
            
            fixed_code = self._generate_fix(
                code=current_code,
                errors=error_summary,
                insights=insights,
                spec=spec,
                iteration=iteration,
                history=history
            )
            
            print(f"✏️  Generated fix")
            
            # Record attempt
            history.append({
                'iteration': iteration,
                'errors': error_summary,
                'insights': insights,
                'attempted_fix': fixed_code
            })
            
            # Update for next iteration
            current_code = fixed_code
        
        # Max iterations reached without success
        print("\n" + "=" * 70)
        print("⚠️  Reached maximum iterations without full success")
        print("=" * 70)
        
        return {
            'success': False,
            'iterations': self.max_iterations,
            'final_code': current_code,
            'final_errors': error_summary,
            'history': history
        }
    
    def _generate_fix(self, code, errors, insights, spec, iteration, history):
        """Use Claude to generate a fix"""
        
        # Format errors
        errors_text = "\n".join([
            f"Line {e['line']}: [{e['type']}] {e['message']}"
            for e in errors
        ])
        
        # Format insights
        insights_text = "\n".join(f"- {i}" for i in insights) if insights else "No graph insights available"
        
        # Format history
        history_text = ""
        if history:
            history_text = "\n\nPrevious attempts:"
            for h in history[-2:]:  # Last 2 attempts
                history_text += f"\n- Iteration {h['iteration']}: Tried to fix but still had errors"
        
        prompt = f"""You are an expert Verilog debugging assistant. Fix this buggy Verilog code.

{"SPECIFICATION: " + spec if spec else ""}

CURRENT BUGGY CODE:
```verilog
{code}
```

COMPILATION ERRORS:
{errors_text}

KNOWLEDGE GRAPH INSIGHTS:
{insights_text}
{history_text}

TASK: Generate CORRECTED Verilog code that fixes ALL the errors above.

RULES:
1. Fix the specific errors listed
2. Use insights from the knowledge graph
3. If a signal doesn't exist in the correct version, remove it or define it properly
4. Maintain the original intended functionality
5. Output ONLY the corrected Verilog code
6. No explanations, no markdown formatting, just the code

CORRECTED CODE:"""
        
        message = self.client.messages.create(
            model="claude-sonnet-4-20250514",
            max_tokens=2000,
            messages=[{"role": "user", "content": prompt}]
        )
        
        response = message.content[0].text
        
        # Clean up response (remove markdown if present)
        if '```verilog' in response:
            start = response.find('```verilog') + len('```verilog')
            end = response.find('```', start)
            return response[start:end].strip()
        elif '```' in response:
            start = response.find('```') + 3
            end = response.find('```', start)
            return response[start:end].strip()
        else:
            return response.strip()
    
    def close(self):
        """Close connections"""
        self.graph.close()


def test_healing_loop():
    """Test the healing loop on test case 2"""
    
    healer = HealingLoop(max_iterations=3)
    
    result = healer.heal(
        buggy_file='golden_tests/test_02_undefined_signal/buggy.v',
        fixed_reference='golden_tests/test_02_undefined_signal/fixed.v',
        spec="8-bit adder that adds two inputs"
    )
    
    print("\n" + "=" * 70)
    print("FINAL RESULT")
    print("=" * 70)
    print(f"Success: {result['success']}")
    print(f"Iterations: {result['iterations']}")
    
    if result['success']:
        print("\n✅ AUTONOMOUS FIX SUCCESSFUL!")
        print("\nFinal working code:")
        print("-" * 70)
        print(result['final_code'])
        print("-" * 70)
    else:
        print("\n⚠️  Could not fix within iteration limit")
        print(f"Remaining errors: {len(result.get('final_errors', []))}")
    
    healer.close()
    
    return result


if __name__ == "__main__":
    test_healing_loop()
