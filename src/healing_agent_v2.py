"""
RTL-Autopilot Healing Agent v2
Combines Pranav's structure + Sriya's features
- Graph reasoning (Sriya)
- Lint checking (Sriya)
- Timing analysis (Sriya)
- Clean architecture (Pranav)
- Production-ready error handling (Pranav)
"""

from anthropic import Anthropic
import os
from typing import Dict, List, Optional, Any
from dataclasses import dataclass
from enum import Enum
from dotenv import load_dotenv

from src.error_parser import analyze_verilog
from src.lint_checker import lint_verilog
from src.timing_checker import analyze_timing
from src.graph_builder import VerilogGraphBuilder

load_dotenv()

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
    graph_insights_used: bool = False
    lint_warnings_fixed: int = 0
    timing_violations_fixed: int = 0

class HealingAgentV2:
    def __init__(self, use_graph=True, check_lint=True, check_timing=True):
        self.api_key = os.environ.get("ANTHROPIC_API_KEY")
        if not self.api_key:
            raise ValueError("ANTHROPIC_API_KEY not found")
        
        self.client = Anthropic(api_key=self.api_key)
        self.model = MODEL
        self.use_graph = use_graph
        self.check_lint = check_lint
        self.check_timing = check_timing
        self.history = []
        
        if use_graph:
            self.graph = VerilogGraphBuilder()
    
    def heal_code(self, verilog_code, max_iterations=5, verbose=True, 
                  reference_code=None, target_freq_mhz=100):
        """
        Autonomous healing with:
        1. Compilation error fixing
        2. Graph-based reasoning (if enabled)
        3. Lint warning fixing (if enabled)
        4. Timing violation fixing (if enabled)
        """
        if verbose:
            print("=" * 80)
            features = []
            if self.use_graph:
                features.append("GRAPH REASONING")
            if self.check_lint:
                features.append("LINT CHECKING")
            if self.check_timing:
                features.append("TIMING ANALYSIS")
            
            print(f"🚀 RTL-AUTOPILOT V2: {' + '.join(features) if features else 'BASIC'}")
            print("=" * 80)
        
        # Build knowledge graph if reference provided
        if self.use_graph and reference_code:
            if verbose:
                print("\n📊 Building knowledge graph from reference...")
            temp_ref = "/tmp/reference.v"
            with open(temp_ref, 'w') as f:
                f.write(reference_code)
            try:
                self.graph.clear_graph()
                self.graph.build_graph_from_file(temp_ref)
                if verbose:
                    print("✅ Knowledge graph ready")
            except Exception as e:
                if verbose:
                    print(f"⚠️  Graph build failed: {e}")
        
        current_code = verilog_code
        history = []
        previous_attempts = []
        initial_error_count = 0
        lint_warnings_fixed = 0
        timing_violations_fixed = 0
        graph_insights_used = False
        
        for iteration in range(max_iterations):
            if verbose:
                print(f"\n{'='*80}")
                print(f"🔄 ITERATION {iteration + 1}/{max_iterations}")
                print('='*80)
            
            temp_file = "/tmp/healing_design.v"
            with open(temp_file, "w") as f:
                f.write(current_code)
            
            # PHASE 1: Check compilation
            if verbose:
                print(f"\n🔍 Phase 1: Compilation check...")
            
            result = analyze_verilog(temp_file)
            
            if iteration == 0:
                initial_error_count = result['error_summary']['total']
            
            if not result['success']:
                # Has compilation errors
                if verbose:
                    print(f"❌ Found {result['error_summary']['total']} compilation errors")
                    for error in result['errors'][:3]:
                        print(f"   Line {error['line']}: {error['message']}")
                
                # Get graph insights
                graph_insights = []
                if self.use_graph:
                    graph_insights = self._get_graph_insights(current_code, result['errors'])
                    if graph_insights and verbose:
                        print(f"\n🧠 Graph insights:")
                        for insight in graph_insights:
                            print(f"   - {insight}")
                        graph_insights_used = True
                
                history.append({
                    "iteration": iteration + 1,
                    "type": "compilation",
                    "errors": result['errors'],
                    "graph_insights": graph_insights
                })
                
                if verbose:
                    print(f"\n🤖 Generating fix...")
                
                # Generate fix
                fixed_code = self._generate_compilation_fix(
                    current_code, result['errors'], previous_attempts, graph_insights
                )
                
                previous_attempts.append(current_code)
                current_code = fixed_code
                continue
            
            # PHASE 2: Compilation passed, check lint
            if verbose:
                print(f"✅ Compilation passed!")
            
            if self.check_lint:
                if verbose:
                    print(f"\n🔍 Phase 2: Lint check...")
                
                lint_result = lint_verilog(temp_file)
                
                if not lint_result['success']:
                    # Has lint warnings
                    warnings = lint_result.get('warnings', [])
                    lint_warnings_fixed += len(warnings)
                    
                    if verbose:
                        print(f"⚠️  Found {len(warnings)} lint warnings")
                        for warning in warnings[:3]:
                            print(f"   Line {warning['line']}: [{warning['code']}] {warning['message']}")
                    
                    history.append({
                        "iteration": iteration + 1,
                        "type": "lint",
                        "warnings": warnings
                    })
                    
                    if verbose:
                        print(f"\n🤖 Generating lint fix...")
                    
                    # Generate lint fix
                    fixed_code = self._generate_lint_fix(current_code, warnings, previous_attempts)
                    
                    previous_attempts.append(current_code)
                    current_code = fixed_code
                    continue
                else:
                    if verbose:
                        print(f"✅ Lint passed!")
            
            # PHASE 3: Lint passed (or disabled), check timing
            if self.check_timing:
                if verbose:
                    print(f"\n🔍 Phase 3: Timing check...")
                
                timing_result = analyze_timing(temp_file, target_freq_mhz)
                
                if not timing_result['passed']:
                    # Has timing violations
                    violations = timing_result.get('violations', [])
                    timing_violations_fixed += len(violations)
                    
                    if verbose:
                        print(f"⚠️  Found {len(violations)} timing violations")
                        for violation in violations[:3]:
                            print(f"   {violation['message']}")
                            print(f"      Suggestion: {violation['suggestion']}")
                    
                    history.append({
                        "iteration": iteration + 1,
                        "type": "timing",
                        "violations": violations
                    })
                    
                    if verbose:
                        print(f"\n🤖 Generating timing fix...")
                    
                    # Generate timing fix
                    fixed_code = self._generate_timing_fix(
                        current_code, violations, previous_attempts, target_freq_mhz
                    )
                    
                    previous_attempts.append(current_code)
                    current_code = fixed_code
                    continue
                else:
                    if verbose:
                        print(f"✅ Timing passed!")
            
            # ALL CHECKS PASSED!
            if verbose:
                print(f"\n✅ SUCCESS!")
                print(f"📊 Fixed {initial_error_count} errors + {lint_warnings_fixed} warnings + {timing_violations_fixed} timing violations")
            
            return HealingResult(
                status=FixStatus.SUCCESS,
                iterations=iteration + 1,
                final_code=current_code,
                errors=[],
                history=history,
                total_errors_fixed=initial_error_count,
                graph_insights_used=graph_insights_used,
                lint_warnings_fixed=lint_warnings_fixed,
                timing_violations_fixed=timing_violations_fixed
            )
        
        # Max iterations reached
        if verbose:
            print(f"\n⚠️  Max iterations ({max_iterations}) reached")
        
        return HealingResult(
            status=FixStatus.MAX_ITERATIONS,
            iterations=max_iterations,
            final_code=current_code,
            errors=result.get('errors', []),
            history=history,
            total_errors_fixed=max(0, initial_error_count - result['error_summary'].get('total', 0)),
            graph_insights_used=graph_insights_used,
            lint_warnings_fixed=lint_warnings_fixed,
            timing_violations_fixed=timing_violations_fixed
        )
    
    def _get_graph_insights(self, code, errors):
        """Query Neo4j graph for error context"""
        if not self.use_graph:
            return []
        
        insights = []
        for error in errors:
            if error.get('type') == 'UNDEFINED_SIGNAL' and error.get('signal_name'):
                try:
                    result = self.graph.find_signal_source(error['signal_name'])
                    if result['found']:
                        insights.append(
                            f"Signal '{error['signal_name']}' exists as {result['location']} "
                            f"in module '{result['module_name']}'"
                        )
                    else:
                        insights.append(
                            f"Signal '{error['signal_name']}' not found in reference design - "
                            f"needs to be declared or is a typo"
                        )
                except Exception:
                    pass
        
        return insights
    
    def _generate_compilation_fix(self, code, errors, previous_attempts, graph_insights):
        """Generate fix for compilation errors"""
        errors_text = "\n".join([
            f"Line {e['line']}: [{e['type']}] {e['message']}"
            for e in errors[:5]
        ])
        
        insights_text = ""
        if graph_insights:
            insights_text = "\n\nKNOWLEDGE GRAPH INSIGHTS:\n" + "\n".join([
                f"- {insight}" for insight in graph_insights
            ])
        
        history_text = ""
        if previous_attempts:
            history_text = f"\n\nPREVIOUS {len(previous_attempts)} ATTEMPTS FAILED. Try a DIFFERENT approach."
        
        prompt = f"""Fix this Verilog code with compilation errors.

CURRENT CODE:
```verilog
{code}
```

COMPILATION ERRORS:
{errors_text}
{insights_text}
{history_text}

TASK: Generate CORRECTED Verilog code.

RULES:
- Fix ALL errors listed
- Use graph insights if provided
- Maintain original functionality
- Output ONLY corrected code, no explanations

CORRECTED CODE:"""
        
        response = self.client.messages.create(
            model=self.model,
            max_tokens=MAX_TOKENS,
            temperature=0.3,
            messages=[{"role": "user", "content": prompt}]
        )
        
        return self._extract_code(response.content[0].text)
    
    def _generate_lint_fix(self, code, warnings, previous_attempts):
        """Generate fix for lint warnings"""
        warnings_text = "\n".join([
            f"Line {w['line']}: [{w['code']}] {w['message']}"
            for w in warnings[:5]
        ])
        
        history_text = ""
        if previous_attempts:
            history_text = f"\n\nPREVIOUS {len(previous_attempts)} ATTEMPTS. Try different approach."
        
        prompt = f"""Fix these Verilog lint warnings (best practices).

CURRENT CODE (compiles but has warnings):
```verilog
{code}
```

LINT WARNINGS:
{warnings_text}

COMMON FIXES:
- BLKSEQ: Use <= instead of = in always @(posedge clk)
- LATCH: Add default case or else branch
- CASEINCOMPLETE: Add default case
{history_text}

TASK: Fix warnings while maintaining functionality.

Output ONLY corrected code:"""
        
        response = self.client.messages.create(
            model=self.model,
            max_tokens=MAX_TOKENS,
            temperature=0.3,
            messages=[{"role": "user", "content": prompt}]
        )
        
        return self._extract_code(response.content[0].text)
    
    def _generate_timing_fix(self, code, violations, previous_attempts, target_freq_mhz):
        """Generate fix for timing violations"""
        violations_text = "\n".join([
            f"- {v['message']}\n  Suggestion: {v['suggestion']}"
            for v in violations[:3]
        ])
        
        history_text = ""
        if previous_attempts:
            history_text = f"\n\nPREVIOUS {len(previous_attempts)} ATTEMPTS. Try different pipelining strategy."
        
        has_clock = any(v.get('has_clock', False) for v in violations) or 'clk' in code.lower()
        
        prompt = f"""Fix timing violations in this Verilog code.

TARGET FREQUENCY: {target_freq_mhz} MHz

CURRENT CODE:
```verilog
{code}
```

TIMING VIOLATIONS:
{violations_text}

FIXING STRATEGIES:
{"1. Add pipeline stages (registers) to break long combinational paths" if has_clock else "1. Add sequential logic with clock for pipelining"}
2. Simplify complex expressions
3. Break multi-operator expressions into multiple cycles
4. Use intermediate registers

EXAMPLE FIX (if applicable):
// Before: assign result = a + b + c + d + e + f;  // Too deep
// After:
//   always @(posedge clk) begin
//     stage1 <= a + b + c;
//     result <= stage1 + d + e + f;
//   end
{history_text}

TASK: Generate timing-clean Verilog code.

RULES:
- Add pipeline registers if design has clock
- Break deep combinational paths
- Maintain functionality (may add latency)
- Output ONLY corrected code

CORRECTED CODE:"""
        
        response = self.client.messages.create(
            model=self.model,
            max_tokens=MAX_TOKENS,
            temperature=0.3,
            messages=[{"role": "user", "content": prompt}]
        )
        
        return self._extract_code(response.content[0].text)
    
    def _extract_code(self, response_text):
        """Extract Verilog code from response"""
        if '```verilog' in response_text:
            start = response_text.find('```verilog') + len('```verilog')
            end = response_text.find('```', start)
            return response_text[start:end].strip()
        elif '```' in response_text:
            start = response_text.find('```') + 3
            end = response_text.find('```', start)
            return response_text[start:end].strip()
        else:
            return response_text.strip()
    
    def close(self):
        """Close connections"""
        if self.use_graph:
            self.graph.close()