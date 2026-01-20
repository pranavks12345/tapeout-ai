"""
RTL-Autopilot Healing Agent
Production-grade autonomous Verilog debugging system
"""

from anthropic import Anthropic
import os
import json
import re
from typing import Dict, List, Optional, Any
from dataclasses import dataclass
from enum import Enum
from src.error_parser import analyze_verilog

MAX_TOKENS = 4096
MODEL = "claude-sonnet-4-20250514"

class FixStatus(Enum):
    SUCCESS = "success"
    FAILED = "failed"
    MAX_ITERATIONS = "max_iterations"

@dataclass
class HealingResult:
    status: FixStatus
    iterations: int
    final_code: str
    errors: List[Dict[str, Any]]
    history: List[Dict[str, Any]]
    total_errors_fixed: int

class HealingAgent:
    def __init__(self, api_key: Optional[str] = None):
        self.api_key = api_key or os.environ.get("ANTHROPIC_API_KEY")
        if not self.api_key:
            raise ValueError("ANTHROPIC_API_KEY not found in environment")
        self.client = Anthropic(api_key=self.api_key)
        self.model = MODEL
        self.history = []
    
    def _build_analysis_prompt(self, code: str, errors: List[Dict]) -> str:
        error_details = []
        for i, error in enumerate(errors, 1):
            details = f"\nError {i}:\n- Type: {error['type']}\n- Line: {error['line']}\n- Message: {error['message']}"
            if 'signal_name' in error:
                details += f"\n- Signal: {error['signal_name']}"
            if 'module_name' in error:
                details += f"\n- Module: {error['module_name']}"
            error_details.append(details)
        
        return f"""You are an expert Verilog hardware designer and debugger.

TASK: Analyze this Verilog code and explain the errors in detail.

VERILOG CODE:
```verilog
{code}
```

COMPILATION ERRORS ({len(errors)} total):
{''.join(error_details)}

ANALYSIS INSTRUCTIONS:
1. Understand what the code is trying to do
2. For each error, explain what it means, why it occurred, and how to fix it
3. Identify patterns across multiple errors
4. Consider module structure and signal flow

Provide a clear, structured analysis."""
    
    def _build_fix_prompt(self, code: str, errors: List[Dict], previous_attempts: List[str]) -> str:
        error_summary = {}
        for error in errors:
            error_type = error['type']
            error_summary[error_type] = error_summary.get(error_type, 0) + 1
        
        error_details = []
        for error in errors:
            detail = f"\nLine {error['line']} - {error['type']}:\n  Message: {error['message']}"
            if 'signal_name' in error:
                detail += f"\n  Signal: '{error['signal_name']}'"
            if 'module_name' in error:
                detail += f"\n  In Module: '{error['module_name']}'"
            if 'context' in error and error['context']:
                detail += "\n  Context:"
                for ctx in error['context']:
                    marker = " >>> " if ctx.get('is_error_line') else "     "
                    detail += f"\n{marker}Line {ctx['line']}: {ctx['code']}"
            error_details.append(detail)
        
        prompt = f"""You are an expert Verilog designer. Fix the following code.

CURRENT CODE:
```verilog
{code}
```

ERRORS TO FIX ({len(errors)} total):
Error Types: {error_summary}

DETAILED ERRORS:
{''.join(error_details)}
"""
        
        if previous_attempts:
            prompt += f"\n\nPREVIOUS ATTEMPTS (that failed):\n{len(previous_attempts)} previous fixes were tried and still had errors.\nMake sure to try a DIFFERENT approach this time.\n"
        
        prompt += """
FIXING INSTRUCTIONS:
1. Carefully read each error and understand the root cause
2. Fix ALL errors, not just the first one
3. Maintain the original functionality and intent
4. Follow Verilog best practices:
   - Use proper sensitivity lists in always blocks
   - Declare all signals before use
   - Match port widths correctly
   - Use correct signal types (wire vs reg)
5. Output ONLY the corrected Verilog code
6. Do NOT include explanations or markdown formatting
7. Ensure the code will compile successfully

Generate the FIXED code now:"""
        
        return prompt
    
    def _extract_code_from_response(self, response_text: str) -> str:
        code_block_pattern = r'```(?:verilog|v)?\s*\n(.*?)\n```'
        matches = re.findall(code_block_pattern, response_text, re.DOTALL)
        if matches:
            return matches[-1].strip()
        if 'module' in response_text and ('endmodule' in response_text or 'end' in response_text):
            return response_text.strip()
        return response_text.strip()
    
    def analyze_code(self, verilog_code: str) -> Dict[str, Any]:
        temp_file = "/tmp/analyze_design.v"
        with open(temp_file, "w") as f:
            f.write(verilog_code)
        
        result = analyze_verilog(temp_file)
        
        if result['success']:
            return {"success": True, "message": "Code compiles successfully! No errors found.", "code": verilog_code}
        
        prompt = self._build_analysis_prompt(verilog_code, result['errors'])
        
        try:
            response = self.client.messages.create(
                model=self.model,
                max_tokens=MAX_TOKENS,
                temperature=0.2,
                messages=[{"role": "user", "content": prompt}]
            )
            
            return {
                "success": False,
                "errors": result['errors'],
                "error_summary": result['error_summary'],
                "claude_analysis": response.content[0].text,
                "code": verilog_code
            }
        except Exception as e:
            return {
                "success": False,
                "errors": result['errors'],
                "error_summary": result['error_summary'],
                "claude_analysis": f"Error during analysis: {str(e)}",
                "code": verilog_code
            }
    
    def heal_code(self, verilog_code: str, max_iterations: int = 5, verbose: bool = True) -> HealingResult:
        if verbose:
            print("=" * 80)
            print("🚀 RTL-AUTOPILOT: AUTONOMOUS HEALING SYSTEM")
            print("=" * 80)
        
        current_code = verilog_code
        history = []
        previous_attempts = []
        initial_error_count = 0
        
        for iteration in range(max_iterations):
            if verbose:
                print(f"\n{'='*80}")
                print(f"🔄 ITERATION {iteration + 1}/{max_iterations}")
                print('='*80)
            
            temp_file = "/tmp/healing_design.v"
            with open(temp_file, "w") as f:
                f.write(current_code)
            
            result = analyze_verilog(temp_file)
            
            if iteration == 0:
                initial_error_count = result['error_summary']['total']
            
            if result['success']:
                if verbose:
                    print("\n✅ SUCCESS! Code compiles without errors!")
                    print(f"📊 Fixed {initial_error_count} errors in {iteration + 1} iterations")
                
                return HealingResult(
                    status=FixStatus.SUCCESS,
                    iterations=iteration + 1,
                    final_code=current_code,
                    errors=[],
                    history=history,
                    total_errors_fixed=initial_error_count
                )
            
            if verbose:
                print(f"\n❌ Found {result['error_summary']['total']} errors:")
                print(f"   By Type: {result['error_summary']['by_type']}")
                
                for error in result['errors'][:3]:
                    print(f"\n   Line {error['line']} [{error['type']}]:")
                    print(f"      {error['message']}")
                    if 'signal_name' in error:
                        print(f"      Signal: '{error['signal_name']}'")
                
                if len(result['errors']) > 3:
                    print(f"\n   ... and {len(result['errors']) - 3} more errors")
            
            history.append({
                "iteration": iteration + 1,
                "errors": result['errors'],
                "error_count": result['error_summary']['total'],
                "code": current_code
            })
            
            if verbose:
                print(f"\n🤖 Asking Claude to generate fix...")
            
            prompt = self._build_fix_prompt(current_code, result['errors'], previous_attempts)
            
            try:
                response = self.client.messages.create(
                    model=self.model,
                    max_tokens=MAX_TOKENS,
                    temperature=0.3,
                    messages=[{"role": "user", "content": prompt}]
                )
                
                fixed_code = self._extract_code_from_response(response.content[0].text)
                
                if verbose:
                    print("✏️  Generated fix")
                
                previous_attempts.append(current_code)
                current_code = fixed_code
                
            except Exception as e:
                if verbose:
                    print(f"⚠️  Error during fix generation: {str(e)}")
                
                return HealingResult(
                    status=FixStatus.FAILED,
                    iterations=iteration + 1,
                    final_code=current_code,
                    errors=result['errors'],
                    history=history,
                    total_errors_fixed=initial_error_count - result['error_summary']['total']
                )
        
        if verbose:
            print(f"\n⚠️  Max iterations ({max_iterations}) reached")
            print(f"📊 Progress: {initial_error_count} → {result['error_summary']['total']} errors")
        
        return HealingResult(
            status=FixStatus.MAX_ITERATIONS,
            iterations=max_iterations,
            final_code=current_code,
            errors=result['errors'],
            history=history,
            total_errors_fixed=initial_error_count - result['error_summary']['total']
        )

if __name__ == "__main__":
    print("\n" + "="*80)
    print("RTL-AUTOPILOT HEALING AGENT - TEST SUITE")
    print("="*80)
    
    buggy_code_1 = """
module counter(
    input clk,
    input rst,
    output reg [3:0] count
);
    always @(posedge clk) begin
        if (rst)
            count <= 0
        else
            count <= count + 1;
    end
endmodule
"""
    
    buggy_code_2 = """
module adder(
    input [7:0] a,
    input [7:0] b,
    output [7:0] sum
);
    assign sum = a + b + carry;
endmodule
"""
    
    agent = HealingAgent()
    
    print("\n" + "="*80)
    print("TEST 1: CODE ANALYSIS")
    print("="*80)
    
    analysis = agent.analyze_code(buggy_code_1)
    print(f"\nCompiles: {analysis['success']}")
    
    if not analysis['success']:
        print(f"\nErrors Found: {analysis['error_summary']['total']}")
        print(f"Error Types: {analysis['error_summary']['by_type']}")
        print(f"\nClaude's Analysis:\n{analysis['claude_analysis']}")
    
    print("\n\n" + "="*80)
    print("TEST 2: AUTONOMOUS HEALING - Missing Semicolon")
    print("="*80)
    
    result_1 = agent.heal_code(buggy_code_1, max_iterations=3)
    
    print(f"\n{'='*80}")
    print("FINAL RESULT:")
    print('='*80)
    print(f"Status: {result_1.status.value}")
    print(f"Iterations: {result_1.iterations}")
    print(f"Errors Fixed: {result_1.total_errors_fixed}")
    
    if result_1.status == FixStatus.SUCCESS:
        print(f"\n✅ FIXED CODE:\n```verilog\n{result_1.final_code}\n```")
    
    print("\n\n" + "="*80)
    print("TEST 3: AUTONOMOUS HEALING - Undefined Signal")
    print("="*80)
    
    result_2 = agent.heal_code(buggy_code_2, max_iterations=3)
    
    print(f"\n{'='*80}")
    print("FINAL RESULT:")
    print('='*80)
    print(f"Status: {result_2.status.value}")
    print(f"Iterations: {result_2.iterations}")
    print(f"Errors Fixed: {result_2.total_errors_fixed}")
    
    if result_2.status == FixStatus.SUCCESS:
        print(f"\n✅ FIXED CODE:\n```verilog\n{result_2.final_code}\n```")
    
    print("\n" + "="*80)
    print("TEST SUITE COMPLETE")
    print("="*80)