#!/usr/bin/env python3
"""
Healing Loop with Linting AND Timing Analysis
Autonomously fixes compilation errors, lint warnings, AND timing violations
"""

import os
import sys
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from dotenv import load_dotenv
from anthropic import Anthropic
from src.error_parser import analyze_verilog
from src.lint_checker import lint_verilog
from src.timing_checker import analyze_timing  # NEW!
from src.graph_builder import VerilogGraphBuilder

load_dotenv()

class HealingLoop:
    def __init__(self, max_iterations=5):
        self.client = Anthropic(api_key=os.getenv("ANTHROPIC_API_KEY"))
        self.graph = VerilogGraphBuilder()
        self.max_iterations = max_iterations
    
    def heal(self, buggy_file: str, fixed_reference: str, spec: str = "", 
             check_timing: bool = False, target_freq_mhz: int = 100):
        """
        Autonomously fix buggy Verilog code
        NOW WITH TIMING ANALYSIS!
        
        Args:
            buggy_file: Path to buggy Verilog
            fixed_reference: Path to correct version
            spec: Description of what code should do
            check_timing: Whether to check timing violations
            target_freq_mhz: Target clock frequency
        """
        print("=" * 70)
        title = "🔄 RTL-AUTOPILOT: AUTONOMOUS HEALING LOOP"
        if check_timing:
            title += " (WITH TIMING)"
        print(title)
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
        print(f"🎯 Target: Fix all errors" + (f" + meet {target_freq_mhz}MHz timing" if check_timing else ""))
        print()
        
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
                print(f"\n❌ Found {len(errors)} compilation error(s)")
                
                error_summary = []
                for i, error in enumerate(errors[:3], 1):
                    print(f"   Error {i}: Line {error.get('line', '?')} - {error.get('type', 'unknown')}")
                    error_summary.append(error)
                
                # Generate fix
                print("\n🔧 Generating fix with Claude...")
                current_code = self._generate_fix(
                    code=current_code,
                    errors=error_summary,
                    insights=self._get_graph_insights(error_summary),
                    spec=spec,
                    history=history,
                    error_type="compilation"
                )
                
                history.append({
                    'iteration': iteration,
                    'type': 'compilation_error',
                    'errors': error_summary
                })
                
                continue
            
            # STEP 2: Compilation passed, check lint warnings
            print("\n✅ Compilation passed!")
            print("\n🔍 Step 2: Running lint check...")
            
            lint_result = lint_verilog(temp_file)
            
            if not lint_result.get('success', False):
                # Has lint warnings
                warnings = lint_result.get('warnings', [])
                print(f"\n⚠️  Found {len(warnings)} lint warning(s)")
                
                warning_summary = []
                for i, warning in enumerate(warnings[:3], 1):
                    print(f"   Warning {i}: Line {warning.get('line', '?')} - {warning.get('code', 'unknown')}")
                    warning_summary.append(warning)
                
                # Generate fix for warnings
                print("\n🔧 Generating fix for lint warnings...")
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
                
                continue
            
            print("✅ Lint check passed!")
            
            # STEP 3: If timing check enabled, check timing
            if check_timing:
                print(f"\n🔍 Step 3: Running timing analysis ({target_freq_mhz}MHz)...")
                
                timing_result = analyze_timing(temp_file, target_freq_mhz=target_freq_mhz)
                
                if not timing_result.get('passed', False):
                    # Has timing violations
                    violations = timing_result.get('violations', [])
                    print(f"\n⏱️  Found {len(violations)} timing violation(s)")
                    
                    for i, v in enumerate(violations[:3], 1):
                        print(f"   Violation {i}: {v['message']}")
                    
                    # Generate timing fix
                    print("\n🔧 Generating timing fix...")
                    current_code = self._generate_timing_fix(
                        code=current_code,
                        violations=violations,
                        spec=spec,
                        history=history,
                        target_freq=target_freq_mhz
                    )
                    
                    history.append({
                        'iteration': iteration,
                        'type': 'timing_violation',
                        'violations': violations
                    })
                    
                    continue
                
                print("✅ Timing check passed!")
            
            # All checks passed!
            print("\n" + "=" * 70)
            print("🎉 SUCCESS! CODE IS CLEAN!")
            if check_timing:
                print(f"   ✅ Meets {target_freq_mhz}MHz timing requirement")
            print("=" * 70)
            
            return {
                'success': True,
                'iterations': iteration,
                'final_code': current_code,
                'final_errors': []
            }
        
        # Max iterations reached
        print("\n" + "=" * 70)
        print("⚠️  MAX ITERATIONS REACHED")
        print("=" * 70)
        
        return {
            'success': False,
            'iterations': self.max_iterations,
            'final_code': current_code,
            'final_errors': violations if 'violations' in locals() else []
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
        
        return insights
    
    def _generate_fix(self, code, errors, insights, spec, history, error_type="compilation"):
        """Generate fix using Claude"""
        
        errors_text = ""
        for i, error in enumerate(errors, 1):
            errors_text += f"\nError {i}:\n"
            errors_text += f"  Line: {error.get('line', '?')}\n"
            errors_text += f"  Type: {error.get('type', 'unknown')}\n"
            errors_text += f"  Message: {error.get('message', 'No message')}\n"
        
        insights_text = "\n".join(f"- {i}" for i in insights) if insights else "No specific insights"
        history_text = f"\n\nPREVIOUS ATTEMPTS ({len(history)} failed):\nTry a DIFFERENT approach." if history else ""
        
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

TASK: Generate CORRECTED Verilog code that fixes ALL errors.

RULES:
1. Fix the specific errors listed
2. Use insights from the knowledge graph
3. Maintain the original functionality
4. Output ONLY the corrected code
5. No explanations, just the code

CORRECTED CODE:"""
        
        message = self.client.messages.create(
            model="claude-sonnet-4-20250514",
            max_tokens=2000,
            messages=[{"role": "user", "content": prompt}]
        )
        
        return self._clean_response(message.content[0].text)
    
    def _generate_lint_fix(self, code, warnings, spec, history):
        """Generate fix for lint warnings"""
        
        warnings_text = ""
        for i, warning in enumerate(warnings, 1):
            warnings_text += f"\nWarning {i}:\n"
            warnings_text += f"  Line: {warning.get('line', '?')}\n"
            warnings_text += f"  Code: {warning.get('code', 'unknown')}\n"
            warnings_text += f"  Message: {warning.get('message', 'No message')}\n"
        
        history_text = f"\n\nPREVIOUS ATTEMPTS ({len(history)} iterations):\nTry a DIFFERENT approach." if history else ""
        
        prompt = f"""Fix these Verilog lint warnings.

{f"SPECIFICATION: {spec}" if spec else ""}

CURRENT CODE (compiles but has warnings):
```verilog
{code}
```

LINT WARNINGS:
{warnings_text}

COMMON FIXES:
- BLKSEQ: Change '=' to '<=' in always @(posedge clk) blocks
- LATCH: Add default case or else branch
- CASEINCOMPLETE: Add default case
{history_text}

TASK: Generate CORRECTED code that fixes ALL warnings.

RULES:
1. Fix the specific warnings
2. Maintain functionality
3. Follow Verilog best practices
4. Output ONLY the corrected code

CORRECTED CODE:"""
        
        message = self.client.messages.create(
            model="claude-sonnet-4-20250514",
            max_tokens=2000,
            messages=[{"role": "user", "content": prompt}]
        )
        
        return self._clean_response(message.content[0].text)
    
    def _generate_timing_fix(self, code, violations, spec, history, target_freq):
        """Generate fix for timing violations - NEW!"""
        
        violations_text = ""
        for i, v in enumerate(violations, 1):
            violations_text += f"\nViolation {i}:\n"
            violations_text += f"  Type: {v.get('type', 'unknown')}\n"
            violations_text += f"  Path depth: {v.get('path_depth', '?')} levels (threshold: {v.get('threshold', '?')})\n"
            violations_text += f"  Message: {v.get('message', 'No message')}\n"
            violations_text += f"  Suggestion: {v.get('suggestion', 'No suggestion')}\n"
            if 'expression' in v:
                violations_text += f"  Expression: {v['expression']}\n"
        
        history_text = f"\n\nPREVIOUS ATTEMPTS ({len(history)} iterations):\nTry a DIFFERENT approach." if history else ""
        
        prompt = f"""Fix timing violations in this Verilog code.

{f"SPECIFICATION: {spec}" if spec else ""}

CURRENT CODE (compiles and lint-clean, but has TIMING violations):
```verilog
{code}
```

TARGET FREQUENCY: {target_freq}MHz

TIMING VIOLATIONS:
{violations_text}

HOW TO FIX TIMING:
1. Add pipeline stages (registers) to break deep combinational paths
2. Split complex expressions across multiple clock cycles
3. Use intermediate registers: always @(posedge clk) stage1 <= a + b;

EXAMPLE:
```verilog
// BEFORE (too deep):
assign result = a + b + c + d + e + f;

// AFTER (pipelined):
always @(posedge clk) begin
    stage1 <= a + b + c;
    stage2 <= d + e + f;
    result <= stage1 + stage2;
end
```
{history_text}

TASK: Generate TIMING-CLEAN code that meets {target_freq}MHz.

CRITICAL RULES:
1. Must have 'input clk' port if not already present
2. Use 'always @(posedge clk)' for pipeline stages
3. Use non-blocking assignments '<=', not '='
4. Add enough pipeline stages to break deep paths
5. Output ONLY the corrected code

CORRECTED CODE:"""
        
        message = self.client.messages.create(
            model="claude-sonnet-4-20250514",
            max_tokens=2500,
            messages=[{"role": "user", "content": prompt}]
        )
        
        return self._clean_response(message.content[0].text)
    
    def _clean_response(self, response):
        """Clean up Claude's response"""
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
    """Test on simple case"""
    healer = HealingLoop(max_iterations=5)
    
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
    
    healer.close()
    return result


if __name__ == "__main__":
    test_healing_loop()
