"""
Healer Agent - Generates Perfect Fixes Using Claude + KG Context

Role: Generate corrected Verilog code using rich KG context
- Uses reasoning insights from ReasonerAgent
- Builds optimal prompts with KG examples
- Applies best practices from 2,108 error patterns
- Validates generated code
- Learns from iteration history

This is where the magic happens - KG knowledge → Perfect fixes!

Author: Pranav
Date: January 21, 2026
"""

from typing import Dict, List, Optional
import re
from anthropic import Anthropic
from dotenv import load_dotenv
import os

load_dotenv()  # loads .env into environment

# Anthropic
ANTHROPIC_API_KEY = os.environ["ANTHROPIC_API_KEY"]

# Neo4j
NEO4J_URI = os.environ["NEO4J_URI"]
NEO4J_USER = os.environ["NEO4J_USER"]
NEO4J_PASSWORD = os.environ["NEO4J_PASSWORD"]



class HealerAgent:
    """Generates fixes using Claude with rich KG context"""
    
    def __init__(self):
        """Initialize Healer Agent"""
        self.client = Anthropic(api_key=ANTHROPIC_API_KEY)
        self.model = "claude-sonnet-4-20250514"
        
        # System prompt - minimal but powerful
        self.system_prompt = """You are an expert Verilog hardware designer with 20+ years of experience.

You have access to a knowledge base of 2,108 verified error patterns and fixes.

Your task is to fix Verilog code by applying patterns from this knowledge base.

Always maintain the original functionality while fixing errors."""
    
    def generate_fix(self, verilog_code: str, design_analysis: Dict,
                    reasoning: Dict, iteration_history: List[Dict]) -> Dict:
        """
        Generate fixed Verilog code
        
        Uses:
        - Design context (module type, patterns, complexity)
        - KG reasoning (gold standard + relevant fixes)
        - Iteration history (what was tried before)
        
        Args:
            verilog_code: Current buggy code
            design_analysis: From DesignerAgent
            reasoning: From ReasonerAgent (with KG context)
            iteration_history: Previous attempts
        
        Returns:
            Dict with fixed code, changes, confidence
        """
        
        if not reasoning.get('has_issues'):
            return {
                'success': True,
                'fixed_code': verilog_code,
                'changes_made': ['No issues found'],
                'model_used': self.model,
                'confidence': 'N/A'
            }
        
        # Determine prompting strategy based on complexity
        complexity = reasoning.get('complexity', 'unknown')
        use_chain_of_thought = (complexity in ['moderate', 'complex'])
        
        print(f"      🤖 Generating fix with Claude...", end=" ", flush=True)
        
        # Build the prompt
        if use_chain_of_thought:
            prompt = self._build_cot_prompt(
                verilog_code, 
                design_analysis,
                reasoning,
                iteration_history
            )
        else:
            prompt = self._build_direct_prompt(
                verilog_code,
                design_analysis,
                reasoning,
                iteration_history
            )
        
        # Call Claude
        try:
            response = self.client.messages.create(
                model=self.model,
                max_tokens=4096,
                temperature=0.3,  # Slightly creative but mostly deterministic
                system=self.system_prompt,
                messages=[{"role": "user", "content": prompt}]
            )
            
            # Extract code
            fixed_code = self._extract_code(response.content[0].text)
            
            # Validate fix
            is_valid, validation_msg = self._validate_fix(verilog_code, fixed_code)
            
            print("✓")
            
            # Extract changes made
            changes = self._analyze_changes(verilog_code, fixed_code)
            
            return {
                'success': is_valid,
                'fixed_code': fixed_code,
                'changes_made': changes,
                'model_used': self.model,
                'confidence': reasoning['insights'][0].get('confidence', 'MEDIUM') if reasoning.get('insights') else 'MEDIUM',
                'validation': validation_msg,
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
    
    def _build_direct_prompt(self, code: str, design: Dict, reasoning: Dict,
                            history: List[Dict]) -> str:
        """
        Build direct prompt for simple errors
        
        No chain-of-thought - just: context → fix
        """
        
        # Design context
        design_context = f"""MODULE CONTEXT:
- Module: {design.get('module_name', 'unknown')}
- Type: {', '.join(design.get('design_patterns', ['general']))}
- Complexity: {design.get('complexity', 'unknown')}
- Sequential logic: {design.get('has_sequential_logic', False)}
- Clock domains: {', '.join(design.get('clock_domains', ['none']))}
"""
        
        # Format reasoning insights
        kg_context = reasoning.get('insights', [{}])[0].get('kg_context', {})
        
        kg_examples = ""
        
        # Gold standard (most important)
        manual = kg_context.get('manual_gold_standard')
        if manual:
            kg_examples += f"""
⭐ GOLD STANDARD FIX (Highest Quality):
{manual.get('fix_description', '')}

Example:
BEFORE: {manual.get('fix_before', '')}
AFTER:  {manual.get('fix_after', '')}
"""
        
        # Relevant similar fixes
        relevant = kg_context.get('relevant_similar', [])
        if relevant:
            kg_examples += f"\n✓ VERIFIED FIXES FROM KNOWLEDGE BASE:\n"
            for i, r in enumerate(relevant[:3], 1):
                kg_examples += f"""
{i}. {r.get('fix_description', '')}
   BEFORE: {r.get('fix_before', '')}
   AFTER:  {r.get('fix_after', '')}
"""
        
        # Root cause and strategy
        insight = reasoning.get('insights', [{}])[0]
        error_analysis = f"""ERROR ANALYSIS:
Root Cause: {insight.get('root_cause', 'Unknown')}

Why it happened: {insight.get('why_it_happened', 'Unknown')}

Fix Strategy: {insight.get('fix_strategy', 'Apply standard fix')}
"""
        
        # History (what to avoid)
        history_text = ""
        if len(history) > 0:
            history_text = f"""
⚠️ PREVIOUS ATTEMPTS ({len(history)}):
"""
            for i, h in enumerate(history[-3:], 1):  # Last 3 attempts
                history_text += f"{i}. Tried: {h.get('fix_strategy', 'Unknown')}\n"
                history_text += f"   Result: FAILED\n"
            
            history_text += "\n⚠️ TRY A DIFFERENT APPROACH! Do not repeat the same fix.\n"
        
        # Build full prompt
        prompt = f"""{design_context}

{error_analysis}

{'='*70}
KNOWLEDGE BASE FIXES
{'='*70}
{kg_examples}

{'='*70}
CURRENT CODE (BUGGY)
{'='*70}
```verilog
{code}
```

{history_text}

{'='*70}
YOUR TASK
{'='*70}
Generate CORRECTED Verilog code that fixes ALL errors.

REQUIREMENTS:
1. Apply the fixes from the knowledge base examples above
2. Maintain the original module functionality
3. Follow Verilog best practices:
   - Use 'reg' for variables assigned in sequential always blocks
   - Use non-blocking assignments (<=) in sequential logic
   - Use blocking assignments (=) only in combinational logic
   - Ensure all outputs are properly declared
4. {f"DO NOT repeat previous failed attempts" if history else "Apply fixes carefully"}

OUTPUT FORMAT:
Provide ONLY the corrected Verilog code.
No explanations, no markdown formatting, just the code.

CORRECTED CODE:
"""
        
        return prompt
    
    def _build_cot_prompt(self, code: str, design: Dict, reasoning: Dict,
                         history: List[Dict]) -> str:
        """
        Build chain-of-thought prompt for complex errors
        
        Ask Claude to think step-by-step
        """
        
        # Design context
        design_context = f"""MODULE CONTEXT:
- Module: {design.get('module_name', 'unknown')}
- Type: {', '.join(design.get('design_patterns', ['general']))}
- Complexity: {design.get('complexity', 'unknown')} ⚠️ COMPLEX
- Sequential logic: {design.get('has_sequential_logic', False)}
- Clock domains: {', '.join(design.get('clock_domains', ['none']))}
"""
        
        # KG context
        kg_context = reasoning.get('insights', [{}])[0].get('kg_context', {})
        
        kg_examples = ""
        manual = kg_context.get('manual_gold_standard')
        if manual:
            kg_examples += f"""
⭐ GOLD STANDARD: {manual.get('fix_description', '')}
Example: {manual.get('fix_before', '')} → {manual.get('fix_after', '')}
"""
        
        relevant = kg_context.get('relevant_similar', [])
        for i, r in enumerate(relevant[:2], 1):
            kg_examples += f"\n✓ Pattern {i}: {r.get('fix_description', '')}\n"
        
        # Error analysis
        insight = reasoning.get('insights', [{}])[0]
        error_analysis = f"""ERROR ANALYSIS:
- Root Cause: {insight.get('root_cause', 'Unknown')}
- Why: {insight.get('why_it_happened', 'Unknown')}
- Strategy: {insight.get('fix_strategy', 'Apply standard fix')}
"""
        
        # Build prompt with CoT
        prompt = f"""{design_context}

{error_analysis}

KNOWLEDGE BASE FIXES:
{kg_examples}

CURRENT CODE:
```verilog
{code}
```

YOUR TASK:
Fix this complex Verilog code using a step-by-step approach.

STEP 1 - ANALYZE:
First, briefly explain what needs to be fixed and why.

STEP 2 - PLAN:
Outline the changes you'll make based on the knowledge base patterns.

STEP 3 - FIX:
Generate the corrected code.

OUTPUT FORMAT:
## Analysis
[Your analysis here]

## Plan
[Your plan here]

## Corrected Code
```verilog
[Corrected code here]
```

Begin:
"""
        
        return prompt
    
    def _extract_code(self, response_text: str) -> str:
        """
        Extract Verilog code from Claude's response
        
        Handles:
        - Direct code output
        - Code in ```verilog``` blocks
        - Code in ``` blocks
        - Chain-of-thought responses
        """
        
        # Check for chain-of-thought format
        if '## Corrected Code' in response_text or '## CORRECTED CODE' in response_text:
            # Extract code after "## Corrected Code"
            parts = re.split(r'##\s*(?:Corrected Code|CORRECTED CODE)', response_text, flags=re.IGNORECASE)
            if len(parts) > 1:
                response_text = parts[1]
        
        # Try to find code in markdown blocks
        if '```verilog' in response_text:
            matches = re.findall(r'```verilog\s*(.*?)```', response_text, re.DOTALL)
            if matches:
                return matches[-1].strip()  # Last code block (most likely the fixed one)
        
        if '```' in response_text:
            matches = re.findall(r'```\s*(.*?)```', response_text, re.DOTALL)
            if matches:
                # Filter to get the one that looks like Verilog
                for match in reversed(matches):  # Start from last
                    if 'module' in match and 'endmodule' in match:
                        return match.strip()
                # If no clear Verilog, return last
                return matches[-1].strip()
        
        # No markdown blocks - assume entire response is code
        # But remove common non-code phrases
        cleaned = response_text
        
        # Remove common preambles
        for phrase in [
            'Here is the corrected code:',
            'Here\'s the fixed code:',
            'Corrected code:',
            'CORRECTED CODE:',
            'Here you go:',
            'Fixed:'
        ]:
            cleaned = re.sub(phrase, '', cleaned, flags=re.IGNORECASE)
        
        return cleaned.strip()
    
    def _validate_fix(self, original: str, fixed: str) -> tuple:
        """
        Validate that the fix is reasonable
        
        Returns: (is_valid, message)
        """
        
        # Check 1: Not empty
        if not fixed or len(fixed.strip()) < 10:
            return False, "Generated code is empty or too short"
        
        # Check 2: Has module structure
        if 'module' not in fixed.lower() or 'endmodule' not in fixed.lower():
            return False, "Missing module structure"
        
        # Check 3: Not identical to original (should have changed something)
        if fixed.strip() == original.strip():
            return False, "Code unchanged - no fixes applied"
        
        # Check 4: Reasonable length (not too different)
        orig_lines = len(original.split('\n'))
        fixed_lines = len(fixed.split('\n'))
        
        if fixed_lines > orig_lines * 3:
            return False, f"Generated code is too long ({fixed_lines} vs {orig_lines} lines)"
        
        if fixed_lines < orig_lines * 0.5:
            return False, f"Generated code is too short ({fixed_lines} vs {orig_lines} lines)"
        
        # All checks passed
        return True, "Validation passed"
    
    def _analyze_changes(self, original: str, fixed: str) -> List[str]:
        """
        Analyze what changed between original and fixed code
        
        Returns human-readable list of changes
        """
        
        changes = []
        
        # Check for common fixes
        if 'wire' in original and 'reg' in fixed and 'reg' not in original:
            changes.append("Changed wire declaration to reg")
        
        if original.count('=') > fixed.count('=') and fixed.count('<=') > original.count('<='):
            changes.append("Changed blocking assignments (=) to non-blocking (<=)")
        
        if 'output [' in original and 'output reg [' in fixed:
            changes.append("Added 'reg' to output declaration")
        
        if ';' in fixed and fixed.count(';') > original.count(';'):
            changes.append("Added missing semicolons")
        
        if 'default' in fixed and 'default' not in original:
            changes.append("Added default case to case statement")
        
        # Count line differences
        orig_lines = len(original.split('\n'))
        fixed_lines = len(fixed.split('\n'))
        
        if fixed_lines > orig_lines:
            changes.append(f"Added {fixed_lines - orig_lines} lines")
        elif fixed_lines < orig_lines:
            changes.append(f"Removed {orig_lines - fixed_lines} lines")
        
        # If no specific changes detected, say "Modified code"
        if not changes:
            changes.append("Modified code structure")
        
        return changes


# Convenience function
def generate_fix(verilog_code: str, design_analysis: Dict, reasoning: Dict,
                iteration_history: List[Dict] = None) -> Dict:
    """Quick fix generation"""
    agent = HealerAgent()
    return agent.generate_fix(
        verilog_code,
        design_analysis,
        reasoning,
        iteration_history or []
    )