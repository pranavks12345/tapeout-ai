"""
Healing Loop with Verilator Linting Integration
Autonomously fixes both compilation errors AND lint warnings
"""

import os
import sys

# Add parent directory to path so imports work
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from dotenv import load_dotenv
from anthropic import Anthropic
from src.error_parser import analyze_verilog
from src.lint_checker import lint_verilog
from src.graph_builder import VerilogGraphBuilder

load_dotenv()

class HealingLoop:
    def __init__(self, max_iterations=5):
        self.client = Anthropic(api_key=os.getenv("ANTHROPIC_API_KEY"))
        self.graph = VerilogGraphBuilder()
        self.max_iterations = max_iterations
    
    def heal(self, buggy_file: str, fixed_reference: str, spec: str = ""):
        """
        Autonomously fix buggy Verilog code
        NOW WITH LINT CHECKING!
        """
        print("=" * 70)
        print("🔄 RTL-AUTOPILOT: AUTONOMOUS HEALING LOOP (WITH LINTING)")
        print("=" * 70)
        
        # Build knowledge graph
        print("\n📊 Building knowledge graph from correct version...")
        self.graph.clear_graph()
        self.graph.build_graph_from_file(fixed_reference)
        print("✅ Knowledge graph ready")
        
        # Read buggy code
        with open(buggy_file, 'r') as f:
            current_code = f.read()
        
        print(f"\n📝 Initial buggy code from: {buggy_file}")
        print(f"🎯 Target: Fix all compilation errors AND lint warnings\n")
        
        history = []
        
        for iteration in range(1, self.max_iterations + 1):
            print("=" * 70)
            print(f"🔄 ITERATION {iteration}/{self.max_iterations}")
            print("=" * 70)
            
            # Write current code to temp
            temp_file = f'/tmp/healing_iteration_{iteration}.v'
            with open(temp_file, 'w') as f:
                f.write(current_code)
            
            # STEP 1: Check compilation
            print("\n🔍 Step 1: Running compilation check...")
            result = analyze_verilog(temp_file)
            
            compilation_passed = result.get('success', False)
            
            if not compilation_passed:
                # Has compilation errors - fix these first
                errors = result.get('errors', [])
                print(f"\n❌ Found {len(errors)} compilation error(s):")
                
                error_summary = []
                for i, error in enumerate(errors[:3], 1):
                    print(f"\n   Error {i}:")
                    print(f"   Line {error.get('line', '?')}: [{error.get('type', 'unknown')}]")
                    print(f"   {error.get('message', 'No message')}")
                    error_summary.append(error)
                
                # Query graph for insights
                print("\n🧠 Step 2: Querying knowledge graph...")
                insights = self._get_graph_insights(error_summary)
                
                if insights:
                    print("   Graph insights:")
                    for insight in insights:
                        print(f"   - {insight}")
                else:
                    print("   No specific insights from graph")
                
                # Generate fix
                print("\n🔧 Step 3: Generating fix with Claude...")
                current_code = self._generate_fix(
                    code=current_code,
                    errors=error_summary,
                    insights=insights,
                    spec=spec,
                    history=history,
                    error_type="compilation"
                )
                
                history.append({
                    'iteration': iteration,
                    'type': 'compilation_error',
                    'errors': error_summary
                })
                
                continue  # Try again
            
            # STEP 2: Compilation passed, now check lint warnings
            print("\n✅ Compilation passed!")
            print("\n🔍 Step 2: Running lint check (verilator)...")
            
            lint_result = lint_verilog(temp_file)
            
            if lint_result.get('success', False):
                # No warnings! We're done!
                print("\n✅ Lint check passed!")
                print("\n" + "=" * 70)
                print("🎉 SUCCESS! CODE IS CLEAN!")
                print("=" * 70)
                
                return {
                    'success': True,
                    'iterations': iteration,
                    'final_code': current_code,
                    'final_errors': []
                }
            
            # Has lint warnings
            warnings = lint_result.get('warnings', [])
            print(f"\n⚠️  Found {len(warnings)} lint warning(s):")
            
            warning_summary = []
            for i, warning in enumerate(warnings[:3], 1):
                print(f"\n   Warning {i}:")
                print(f"   Line {warning.get('line', '?')}: [{warning.get('code', 'unknown')}]")
                print(f"   {warning.get('message', 'No message')}")
                warning_summary.append(warning)
            
            # Generate fix for warnings
            print("\n🔧 Step 3: Generating fix for lint warnings...")
            current_code = self._generate_lint_fix(
                code=current_code,
                warnings=warning_summary,
                spec=spec,
                history=history
            )
            
            history.append({
                'iteration': iteration,
                'type': 'lint_warning',
                'warnings': warning_summary
            })
        
        # Max iterations reached
        print("\n" + "=" * 70)
        print("⚠️  MAX ITERATIONS REACHED")
        print("=" * 70)
        
        return {
            'success': False,
            'iterations': self.max_iterations,
            'final_code': current_code,
            'final_errors': warnings if 'warnings' in locals() else []
        }
    
    def _get_graph_insights(self, errors):
        """Query knowledge graph for error insights"""
        insights = []
        
        for error in errors:
            error_type = error.get('type', 'unknown')
            
            if error_type == 'undefined_identifier' and 'signal_name' in error:
                signal_name = error['signal_name']
                exists = self.graph.signal_exists(signal_name)
                
                if exists:
                    signal_info = self.graph.get_signal_info(signal_name)
                    insights.append(
                        f"Signal '{signal_name}' exists in correct version: "
                        f"width={signal_info.get('width', 'unknown')}, "
                        f"type={signal_info.get('type', 'unknown')}"
                    )
                else:
                    insights.append(
                        f"Signal '{signal_name}' does NOT exist in correct version - "
                        f"it should be removed or this is a typo"
                    )
            
            elif error_type == 'undefined_identifier' and 'module_name' in error:
                module_name = error['module_name']
                ports = self.graph.get_module_ports(module_name)
                if ports:
                    insights.append(
                        f"Module '{module_name}' ports: {', '.join(ports)}"
                    )
        
        return insights
    
    def _generate_fix(self, code, errors, insights, spec, history, error_type="compilation"):
        """Generate fix using Claude"""
        
        # Build error description
        errors_text = ""
        for i, error in enumerate(errors, 1):
            errors_text += f"\nError {i}:\n"
            errors_text += f"  Line: {error.get('line', '?')}\n"
            errors_text += f"  Type: {error.get('type', 'unknown')}\n"
            errors_text += f"  Message: {error.get('message', 'No message')}\n"
        
        # Build insights text
        insights_text = ""
        if insights:
            insights_text = "\n".join(f"- {insight}" for insight in insights)
        else:
            insights_text = "No specific insights from knowledge graph"
        
        # Build history text
        history_text = ""
        if history:
            history_text = f"\n\nPREVIOUS ATTEMPTS ({len(history)} failed):"
            history_text += "\nMake sure to try a DIFFERENT approach this time."
        
        prompt = f"""Fix this buggy Verilog code.

{f"SPECIFICATION: {spec}" if spec else ""}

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
        return self._clean_response(response)
    
    def _generate_lint_fix(self, code, warnings, spec, history):
        """Generate fix for lint warnings"""
        
        warnings_text = ""
        for i, warning in enumerate(warnings, 1):
            warnings_text += f"\nWarning {i}:\n"
            warnings_text += f"  Line: {warning.get('line', '?')}\n"
            warnings_text += f"  Code: {warning.get('code', 'unknown')}\n"
            warnings_text += f"  Message: {warning.get('message', 'No message')}\n"
            warnings_text += f"  Type: {warning.get('type', 'unknown')}\n"
        
        history_text = ""
        if history:
            history_text = f"\n\nPREVIOUS ATTEMPTS ({len(history)} iterations):"
            history_text += "\nMake sure to try a DIFFERENT approach this time."
        
        prompt = f"""Fix these Verilog lint warnings (design best practices).

{f"SPECIFICATION: {spec}" if spec else ""}

CURRENT CODE (compiles but has warnings):
```verilog
{code}
```

LINT WARNINGS:
{warnings_text}

COMMON FIXES:
- BLKSEQ (blocking in sequential): Change '=' to '<=' in always @(posedge clk) blocks
- LATCH (latch inference): Add default case or else branch
- CASEINCOMPLETE: Add default case in case statements
- UNDRIVEN: Make sure all signals are assigned
{history_text}

TASK: Generate CORRECTED Verilog code that fixes ALL warnings.

RULES:
1. Fix the specific warnings listed
2. Maintain the original functionality
3. Follow Verilog best practices
4. Output ONLY the corrected code
5. No explanations, just the code

CORRECTED CODE:"""
        
        message = self.client.messages.create(
            model="claude-sonnet-4-20250514",
            max_tokens=2000,
            messages=[{"role": "user", "content": prompt}]
        )
        
        response = message.content[0].text
        return self._clean_response(response)
    
    def _clean_response(self, response):
        """Clean up Claude's response to extract just the code"""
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
    
    healer = HealingLoop(max_iterations=5)
    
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
