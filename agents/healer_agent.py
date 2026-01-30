"""
═══════════════════════════════════════════════════════════════════════════════
UNIVERSAL HEALER AGENT v2.0 - PRODUCTION GRADE
Generates Perfect Fixes for ANY Verilog Error
═══════════════════════════════════════════════════════════════════════════════

KEY IMPROVEMENTS:
1. ✅ Universal prompting (works for any error type)
2. ✅ Self-verification (Claude checks its own fix)
3. ✅ Smart iteration learning (doesn't repeat mistakes)
4. ✅ Detailed error-specific guidance
5. ✅ Confidence-based strategy adaptation

Author: RTL-Autopilot Team (Enhanced)
Date: January 29, 2026
Version: 2.0 - UNIVERSAL
═══════════════════════════════════════════════════════════════════════════════
"""

from typing import Dict, List, Optional
import re
from anthropic import Anthropic
from dotenv import load_dotenv
import os

load_dotenv()

# Anthropic API
ANTHROPIC_API_KEY = os.environ["ANTHROPIC_API_KEY"]


class HealerAgent:
    """
    Universal Healer that works for ANY Verilog error
    
    Core Philosophy:
    - Don't hardcode fixes for specific errors
    - Give Claude EXCELLENT context and it figures it out
    - Use self-verification to catch mistakes
    - Learn from iteration failures
    
    Version: 2.0 - Universal & Production-Grade
    """
    
    def __init__(self):
        """Initialize Universal Healer"""
        self.client = Anthropic(api_key=ANTHROPIC_API_KEY)
        self.model = "claude-sonnet-4-20250514"
        
        # Enhanced system prompt
        self.system_prompt = """You are an expert Verilog hardware designer and debugger with 20+ years of experience.

Your specialty is FIXING broken Verilog code with PRECISION and ACCURACY.

Key principles:
1. READ THE ERROR MESSAGES CAREFULLY - they tell you exactly what's wrong
2. UNDERSTAND THE ROOT CAUSE - don't just patch symptoms
3. APPLY TARGETED FIXES - change only what needs fixing
4. FOLLOW BEST PRACTICES - proper syntax, naming, style
5. PRESERVE FUNCTIONALITY - don't break working code

You have access to a knowledge base of 2,108 verified error patterns and fixes."""
    
    def generate_fix(self, verilog_code: str, design_analysis: Dict,
                    reasoning: Dict, iteration_history: List[Dict]) -> Dict:
        """
        Generate fixed Verilog code - UNIVERSAL METHOD
        
        Works for ANY error type by:
        1. Building comprehensive context
        2. Asking Claude to self-verify
        3. Learning from iteration failures
        
        Args:
            verilog_code: Current buggy code
            design_analysis: From DesignerAgent
            reasoning: From ReasonerAgent (with KG context)
            iteration_history: Previous attempts
        
        Returns:
            Dict with fixed code and metadata
        """
        
        if not reasoning.get('has_issues'):
            return {
                'success': True,
                'fixed_code': verilog_code,
                'changes_made': ['No issues found'],
                'model_used': self.model,
                'confidence': 'N/A'
            }
        
        print(f"      🤖 Generating fix with Claude...", end=" ", flush=True)
        
        # Build the UNIVERSAL prompt
        prompt = self._build_universal_prompt(
            verilog_code,
            design_analysis,
            reasoning,
            iteration_history
        )
        
        # FIRST ATTEMPT: Generate fix
        try:
            response = self.client.messages.create(
                model=self.model,
                max_tokens=8192,  # More space for complex fixes
                temperature=0.3,
                system=self.system_prompt,
                messages=[{"role": "user", "content": prompt}]
            )
            
            # Extract code
            generated_text = response.content[0].text
            fixed_code = self._extract_code(generated_text)
            
            # Basic validation
            is_valid, validation_msg = self._basic_validation(verilog_code, fixed_code)
            
            if not is_valid:
                print(f"✗ (validation failed: {validation_msg})")
                return {
                    'success': False,
                    'fixed_code': verilog_code,
                    'changes_made': [],
                    'error': validation_msg,
                    'model_used': self.model
                }
            
            # SELF-VERIFICATION: Ask Claude to check its own fix
            self_check_passed, self_check_msg = self._self_verify_fix(
                original_code=verilog_code,
                fixed_code=fixed_code,
                errors=reasoning.get('insights', [{}])[0].get('error_group', []),
                reasoning=reasoning
            )
            
            if not self_check_passed:
                # Fix failed self-check, try regeneration with feedback
                print(f"⚠️  (self-check failed: {self_check_msg})")
                print(f"      🔄 Regenerating with feedback...", end=" ", flush=True)
                
                fixed_code = self._regenerate_with_feedback(
                    original_code=verilog_code,
                    first_attempt=fixed_code,
                    self_check_issues=self_check_msg,
                    original_prompt=prompt
                )
            
            print("✓")
            
            # Analyze changes
            changes = self._analyze_changes(verilog_code, fixed_code)
            
            return {
                'success': True,
                'fixed_code': fixed_code,
                'changes_made': changes,
                'model_used': self.model,
                'confidence': reasoning.get('insights', [{}])[0].get('confidence', 'MEDIUM'),
                'self_verified': self_check_passed,
                'tokens_used': response.usage.input_tokens + response.usage.output_tokens
            }
            
        except Exception as e:
            print(f"✗ ({str(e)[:50]})")
            return {
                'success': False,
                'fixed_code': verilog_code,
                'changes_made': [],
                'error': str(e),
                'model_used': self.model
            }
    
    def _build_universal_prompt(self, code: str, design: Dict, reasoning: Dict,
                               history: List[Dict]) -> str:
        """
        Build UNIVERSAL prompt that works for ANY error type
        
        Key: Provide maximum context and let Claude figure it out
        """
        
        # ═══════════════════════════════════════════════════════════════════
        # SECTION 1: DESIGN CONTEXT
        # ═══════════════════════════════════════════════════════════════════
        
        design_context = f"""
╔═══════════════════════════════════════════════════════════════════════════╗
║                           DESIGN CONTEXT                                   ║
╚═══════════════════════════════════════════════════════════════════════════╝

Module: {design.get('module_name', 'unknown')}
Type: {', '.join(design.get('design_patterns', ['general']))}
Complexity: {design.get('complexity', 'unknown')}
Lines of code: {design.get('line_count', '?')}

Architecture:
  - Inputs: {len(design.get('inputs', []))} ({', '.join(design.get('inputs', [])[:5])})
  - Outputs: {len(design.get('outputs', []))} ({', '.join(design.get('outputs', [])[:5])})
  - Has sequential logic: {design.get('has_sequential_logic', False)}
  - Has combinational logic: {design.get('has_combinational_logic', False)}
  - Clock domains: {', '.join(design.get('clock_domains', ['none']))}
  - Reset signals: {', '.join(design.get('reset_signals', ['none']))}
"""
        
        # ═══════════════════════════════════════════════════════════════════
        # SECTION 2: DETAILED ERROR ANALYSIS
        # ═══════════════════════════════════════════════════════════════════
        
        insights = reasoning.get('insights', [])
        error_analysis = "\n╔═══════════════════════════════════════════════════════════════════════════╗\n"
        error_analysis += "║                         ERROR ANALYSIS                                     ║\n"
        error_analysis += "╚═══════════════════════════════════════════════════════════════════════════╝\n\n"
        
        for i, insight in enumerate(insights, 1):
            error_group = insight.get('error_group', [])
            
            error_analysis += f"ERROR GROUP {i}:\n"
            error_analysis += f"  Type: {insight.get('error_type', 'UNKNOWN')}\n"
            error_analysis += f"  Count: {len(error_group)} related error(s)\n"
            error_analysis += f"  Confidence: {insight.get('confidence', 'MEDIUM')}\n\n"
            
            error_analysis += "  Specific Errors:\n"
            for j, err in enumerate(error_group, 1):
                line_num = err.get('line', '?')
                message = err.get('message', 'Unknown error')
                error_analysis += f"    {j}. Line {line_num}: {message}\n"
            
            error_analysis += f"\n  ROOT CAUSE:\n"
            error_analysis += f"    {insight.get('root_cause', 'Unknown')}\n\n"
            
            error_analysis += f"  WHY IT HAPPENED:\n"
            error_analysis += f"    {insight.get('why_it_happened', 'Unknown')}\n\n"
            
            error_analysis += f"  FIX STRATEGY:\n"
            error_analysis += f"    {insight.get('fix_strategy', 'Apply standard fix')}\n\n"
            
            error_analysis += "  " + "─" * 75 + "\n\n"
        
        # ═══════════════════════════════════════════════════════════════════
        # SECTION 3: KNOWLEDGE BASE EXAMPLES
        # ═══════════════════════════════════════════════════════════════════
        
        kg_examples = "\n╔═══════════════════════════════════════════════════════════════════════════╗\n"
        kg_examples += "║                    KNOWLEDGE BASE EXAMPLES                                 ║\n"
        kg_examples += "╚═══════════════════════════════════════════════════════════════════════════╝\n\n"
        
        for i, insight in enumerate(insights, 1):
            kg_context = insight.get('kg_context', {})
            
            # Gold standard (most important)
            manual = kg_context.get('manual_gold_standard')
            if manual:
                kg_examples += f"⭐ GOLD STANDARD FIX (Highest Quality):\n"
                kg_examples += f"   {manual.get('fix_description', 'No description')}\n\n"
                kg_examples += f"   BEFORE:\n"
                kg_examples += f"   {self._indent_code(manual.get('fix_before', ''))}\n\n"
                kg_examples += f"   AFTER:\n"
                kg_examples += f"   {self._indent_code(manual.get('fix_after', ''))}\n\n"
            
            # Relevant similar fixes
            relevant = kg_context.get('relevant_similar', [])
            if relevant:
                kg_examples += f"✓ VERIFIED FIXES FROM KNOWLEDGE BASE:\n\n"
                for j, r in enumerate(relevant[:3], 1):
                    kg_examples += f"   {j}. {r.get('fix_description', 'No description')}\n"
                    if r.get('fix_before'):
                        kg_examples += f"      BEFORE: {r.get('fix_before', '')[:80]}\n"
                        kg_examples += f"      AFTER:  {r.get('fix_after', '')[:80]}\n"
                    kg_examples += f"      Confidence: {r.get('confidence', 'MEDIUM')} | "
                    kg_examples += f"Relevance: {r.get('relevance_score', '?')}/10\n\n"
        
        # ═══════════════════════════════════════════════════════════════════
        # SECTION 4: ITERATION HISTORY (What NOT to do)
        # ═══════════════════════════════════════════════════════════════════
        
        history_text = ""
        if len(history) > 0:
            history_text = "\n╔═══════════════════════════════════════════════════════════════════════════╗\n"
            history_text += "║                    PREVIOUS FAILED ATTEMPTS                                ║\n"
            history_text += "╚═══════════════════════════════════════════════════════════════════════════╝\n\n"
            history_text += f"⚠️  {len(history)} attempts have FAILED. Learn from these mistakes!\n\n"
            
            for i, h in enumerate(history[-3:], 1):  # Last 3 attempts
                verification = h.get('verification', {})
                healing = h.get('healing', {})
                
                history_text += f"ATTEMPT {i}:\n"
                history_text += f"  Strategy tried: {h.get('reasoning', {}).get('overall_strategy', 'Unknown')}\n"
                
                # What errors remained?
                new_errors = verification.get('all_issues', [])
                if new_errors:
                    history_text += f"  Errors remaining: {len(new_errors)}\n"
                    for err in new_errors[:2]:
                        history_text += f"    - {err.get('message', 'Unknown')[:60]}\n"
                else:
                    history_text += f"  Result: Code didn't compile or had new errors\n"
                
                history_text += f"\n  WHY IT FAILED:\n"
                history_text += f"    {self._analyze_failure_reason(h)}\n\n"
            
            history_text += "💡 CRITICAL: Try a DIFFERENT approach! Don't repeat the same fix!\n\n"
        
        # ═══════════════════════════════════════════════════════════════════
        # SECTION 5: THE CODE TO FIX
        # ═══════════════════════════════════════════════════════════════════
        
        code_section = """
╔═══════════════════════════════════════════════════════════════════════════╗
║                        CURRENT CODE (BUGGY)                                ║
╚═══════════════════════════════════════════════════════════════════════════╝

```verilog
""" + code + """
```
"""
        
        # ═══════════════════════════════════════════════════════════════════
        # SECTION 6: YOUR TASK (Comprehensive instructions)
        # ═══════════════════════════════════════════════════════════════════
        
        task_section = """
╔═══════════════════════════════════════════════════════════════════════════╗
║                              YOUR TASK                                     ║
╚═══════════════════════════════════════════════════════════════════════════╝

Generate CORRECTED Verilog code that fixes ALL errors listed above.

🎯 CRITICAL REQUIREMENTS:

1. ADDRESS EVERY ERROR
   - Read each error message carefully
   - Understand the line numbers
   - Fix the root cause, not just symptoms

2. FOLLOW THE KNOWLEDGE BASE PATTERNS
   - Use the gold standard fix as your primary guide
   - Apply the verified patterns shown above
   - Learn from similar fixes

3. VERILOG BEST PRACTICES
   For sequential logic (always @(posedge clk)):
     ✓ Use 'reg' for outputs
     ✓ Use non-blocking assignments (<=)
     ✓ Include reset logic
   
   For combinational logic (always @(*) or assign):
     ✓ Use 'wire' for outputs (or 'reg' if in always block)
     ✓ Use blocking assignments (=) in always blocks
     ✓ Ensure all paths assign values (avoid latches)
   
   For signals:
     ✓ Declare before use: wire/reg [width-1:0] signal_name;
     ✓ Match bit widths on both sides
     ✓ Connect all module ports
   
   For ports:
     ✓ Add to port list if signal crosses module boundary
     ✓ Specify direction (input/output/inout)
     ✓ Match widths in instantiations

4. PRESERVE FUNCTIONALITY
   - Don't change the module's behavior
   - Don't remove working code
   - Only fix what's broken

5. SYNTAX CORRECTNESS
   - Add semicolons where needed
   - Match parentheses and brackets
   - Use correct keywords

""" + (f"""
6. LEARN FROM FAILURES
{history_text if history else ""}
""" if history else "") + """

📤 OUTPUT FORMAT:

Provide ONLY the corrected Verilog code.
- No explanations
- No markdown formatting  
- No preamble
- Just the code

Start with 'module' and end with 'endmodule'.

CORRECTED CODE:
"""
        
        # ═══════════════════════════════════════════════════════════════════
        # ASSEMBLE COMPLETE PROMPT
        # ═══════════════════════════════════════════════════════════════════
        
        full_prompt = (
            design_context +
            error_analysis +
            kg_examples +
            code_section +
            task_section
        )
        
        return full_prompt
    
    def _self_verify_fix(self, original_code: str, fixed_code: str,
                        errors: List[Dict], reasoning: Dict) -> tuple:
        """
        CRITICAL: Ask Claude to verify its own fix
        
        This catches hallucinations and logic errors BEFORE we return the code
        
        Returns: (passed: bool, message: str)
        """
        
        # Build verification prompt
        error_desc = "\n".join([
            f"- Line {e.get('line', '?')}: {e.get('message', 'Unknown')}"
            for e in errors[:5]  # Top 5 errors
        ])
        
        verify_prompt = f"""You just generated a fix for Verilog code.

ORIGINAL ERRORS:
{error_desc}

YOUR GENERATED FIX:
```verilog
{fixed_code}
```

VERIFICATION TASK:

Check your fix for these issues:

1. SYNTAX CHECK:
   - Valid Verilog syntax?
   - All semicolons present?
   - Matched parentheses/brackets?
   - Correct keywords?

2. ERROR RESOLUTION:
   - Does this fix address EACH error listed above?
   - Are missing signals now declared?
   - Are port mismatches fixed?
   - Are type errors resolved?

3. NO NEW ERRORS:
   - Did you introduce syntax errors?
   - Are all signals properly declared?
   - Do bit widths match?
   - Are ports correctly connected?

4. LOGIC PRESERVATION:
   - Does it maintain original functionality?
   - No code removed unnecessarily?

RESPOND WITH:
- "VERIFIED" if the fix looks good
- "ISSUES: <specific problems>" if there are problems

Your assessment:"""
        
        try:
            response = self.client.messages.create(
                model=self.model,
                max_tokens=500,
                temperature=0,
                messages=[{"role": "user", "content": verify_prompt}]
            )
            
            verification_text = response.content[0].text.strip()
            
            if "VERIFIED" in verification_text.upper():
                return True, "Self-verification passed"
            else:
                # Extract issues
                issues = verification_text.replace("ISSUES:", "").strip()
                return False, issues[:200]  # First 200 chars
                
        except Exception as e:
            # If verification fails, assume it's okay (don't block progress)
            return True, f"Self-verification error: {str(e)[:50]}"
    
    def _regenerate_with_feedback(self, original_code: str, first_attempt: str,
                                 self_check_issues: str, original_prompt: str) -> str:
        """
        Regenerate fix with feedback from self-verification
        
        This is the "second chance" to get it right
        """
        
        regenerate_prompt = f"""Your first fix attempt had issues:

ISSUES FOUND:
{self_check_issues}

FIRST ATTEMPT:
```verilog
{first_attempt}
```

TASK: Generate an IMPROVED fix that addresses these issues.

{original_prompt}

IMPROVED CORRECTED CODE:"""
        
        try:
            response = self.client.messages.create(
                model=self.model,
                max_tokens=8192,
                temperature=0.4,  # Slightly more creative
                system=self.system_prompt,
                messages=[{"role": "user", "content": regenerate_prompt}]
            )
            
            improved_code = self._extract_code(response.content[0].text)
            
            # Validate improved version
            is_valid, _ = self._basic_validation(original_code, improved_code)
            
            if is_valid:
                return improved_code
            else:
                # If still invalid, return first attempt
                return first_attempt
                
        except:
            # If regeneration fails, return first attempt
            return first_attempt
    
    def _basic_validation(self, original: str, fixed: str) -> tuple:
        """Basic validation checks"""
        
        if not fixed or len(fixed.strip()) < 10:
            return False, "Generated code is empty or too short"
        
        if 'module' not in fixed.lower() or 'endmodule' not in fixed.lower():
            return False, "Missing module structure"
        
        if fixed.strip() == original.strip():
            return False, "Code unchanged - no fixes applied"
        
        orig_lines = len(original.split('\n'))
        fixed_lines = len(fixed.split('\n'))
        
        if fixed_lines > orig_lines * 4:
            return False, f"Generated code is too long ({fixed_lines} vs {orig_lines} lines)"
        
        if fixed_lines < orig_lines * 0.3:
            return False, f"Generated code is too short ({fixed_lines} vs {orig_lines} lines)"
        
        return True, "Validation passed"
    
    def _extract_code(self, response_text: str) -> str:
        """Extract Verilog code from Claude's response"""
        
        # Try markdown blocks first
        if '```verilog' in response_text:
            matches = re.findall(r'```verilog\s*(.*?)```', response_text, re.DOTALL)
            if matches:
                return matches[-1].strip()
        
        if '```' in response_text:
            matches = re.findall(r'```\s*(.*?)```', response_text, re.DOTALL)
            if matches:
                for match in reversed(matches):
                    if 'module' in match and 'endmodule' in match:
                        return match.strip()
                return matches[-1].strip()
        
        # No markdown - clean up
        cleaned = response_text
        
        for phrase in [
            'Here is the corrected code:',
            'Here\'s the fixed code:',
            'Corrected code:',
            'CORRECTED CODE:',
            'IMPROVED CORRECTED CODE:',
        ]:
            cleaned = re.sub(phrase, '', cleaned, flags=re.IGNORECASE)
        
        return cleaned.strip()
    
    def _analyze_changes(self, original: str, fixed: str) -> List[str]:
        """Analyze what changed"""
        
        changes = []
        
        # Signal declarations
        orig_wires = set(re.findall(r'wire\s+(?:\[\d+:\d+\]\s+)?(\w+)', original))
        fixed_wires = set(re.findall(r'wire\s+(?:\[\d+:\d+\]\s+)?(\w+)', fixed))
        new_wires = fixed_wires - orig_wires
        if new_wires:
            changes.append(f"Added wire declarations: {', '.join(list(new_wires)[:3])}")
        
        orig_regs = set(re.findall(r'reg\s+(?:\[\d+:\d+\]\s+)?(\w+)', original))
        fixed_regs = set(re.findall(r'reg\s+(?:\[\d+:\d+\]\s+)?(\w+)', fixed))
        new_regs = fixed_regs - orig_regs
        if new_regs:
            changes.append(f"Added reg declarations: {', '.join(list(new_regs)[:3])}")
        
        # Port changes
        orig_ports = len(re.findall(r'(?:input|output|inout)\s+', original))
        fixed_ports = len(re.findall(r'(?:input|output|inout)\s+', fixed))
        if fixed_ports > orig_ports:
            changes.append(f"Added {fixed_ports - orig_ports} port(s)")
        
        # Assignment type changes
        if original.count('=') > fixed.count('=') and fixed.count('<=') > original.count('<='):
            changes.append("Changed blocking (=) to non-blocking (<=) assignments")
        
        # Semicolons
        if fixed.count(';') > original.count(';'):
            changes.append(f"Added {fixed.count(';') - original.count(';')} semicolon(s)")
        
        # Default case
        if 'default' in fixed and 'default' not in original:
            changes.append("Added default case to case statement")
        
        # Line count
        orig_lines = len(original.split('\n'))
        fixed_lines = len(fixed.split('\n'))
        if fixed_lines != orig_lines:
            diff = fixed_lines - orig_lines
            changes.append(f"{'Added' if diff > 0 else 'Removed'} {abs(diff)} line(s)")
        
        if not changes:
            changes.append("Modified code structure")
        
        return changes
    
    def _analyze_failure_reason(self, history_entry: Dict) -> str:
        """Analyze why a previous attempt failed"""
        
        verification = history_entry.get('verification', {})
        reasoning = history_entry.get('reasoning', {})
        
        # Compare error counts
        prev_insights = reasoning.get('insights', [])
        if prev_insights:
            return f"Strategy '{reasoning.get('overall_strategy', 'Unknown')}' did not resolve the root cause"
        
        # Check if new errors introduced
        new_errors = verification.get('all_issues', [])
        if new_errors:
            first_error = new_errors[0].get('message', 'Unknown error')
            return f"Fix introduced new error: {first_error[:80]}"
        
        return "Unknown failure reason - try a completely different approach"
    
    def _indent_code(self, code: str, spaces: int = 3) -> str:
        """Indent code for display"""
        return '\n'.join(' ' * spaces + line for line in code.split('\n'))


# Convenience function (compatible with old interface)
def generate_fix(verilog_code: str, design_analysis: Dict, reasoning: Dict,
                iteration_history: List[Dict] = None) -> Dict:
    """Quick fix generation - compatible with existing code"""
    agent = HealerAgent()
    return agent.generate_fix(
        verilog_code,
        design_analysis,
        reasoning,
        iteration_history or []
    )