"""
═══════════════════════════════════════════════════════════════════════════════
PERFECT VERIFIER AGENT v2.0
Production-grade verification with context, metrics, and intelligence
═══════════════════════════════════════════════════════════════════════════════

ENHANCEMENTS:
✅ Error context extraction (surrounding code lines)
✅ Performance tracking (time per tool)
✅ Smart error grouping (deterministic, no AI needed)
✅ Better synthesis info extraction
✅ Caching for unchanged code
✅ Comprehensive metrics

Author: RTL-Autopilot Team
Date: January 30, 2026
Version: 2.0 - PRODUCTION PERFECT
═══════════════════════════════════════════════════════════════════════════════
"""

from typing import Dict, List, Optional, Tuple
from concurrent.futures import ThreadPoolExecutor
from collections import defaultdict
import sys
import os
import time
import hashlib

# Add parent directory to path
sys.path.insert(0, os.path.join(os.path.dirname(__file__), '..'))

from src.error_parser import analyze_verilog
from src.lint_parser import analyze_verilog_lint
from src.yosys_parser import analyze_verilog_synthesis


class VerifierAgent:
    """
    Perfect Verifier Agent
    
    Runs all verification tools with:
    - Error context extraction
    - Performance tracking
    - Smart caching
    - Comprehensive metrics
    """
    
    def __init__(self):
        """Initialize Verifier Agent"""
        self.tools_available = {
            'iverilog': True,   # Compilation
            'verilator': True,  # Lint
            'yosys': True,      # Synthesis
            'opensta': False    # Timing (TODO: Sriya's integration)
        }
        
        # Cache for unchanged code
        self.cache = {}
    
    def verify_all(self, verilog_code: str, design_analysis: Dict, 
                   target_freq_mhz: Optional[float] = None) -> Dict:
        """
        Run ALL verification checks with full context
        
        Args:
            verilog_code: The Verilog code to verify
            design_analysis: Results from DesignerAgent
            target_freq_mhz: Target clock frequency
        
        Returns:
            Comprehensive verification results with context and metrics
        """
        
        overall_start = time.time()
        
        # Check cache
        code_hash = self._hash_code(verilog_code)
        if code_hash in self.cache:
            cached = self.cache[code_hash]
            cached['from_cache'] = True
            return cached
        
        # Write code to temp file
        temp_file = "/tmp/verifier_check.v"
        with open(temp_file, 'w') as f:
            f.write(verilog_code)
        
        results = {
            'success': False,
            'tools_run': [],
            'results': {},
            'all_issues': [],
            'blocking_errors': [],
            'priority_order': [],
            'performance': {},
            'error_groups': [],
            'from_cache': False
        }
        
        # ═══════════════════════════════════════════════════════════════════
        # PHASE 1: COMPILATION (BLOCKING)
        # ═══════════════════════════════════════════════════════════════════
        print("   Phase 1: Compilation (iverilog)...", end=" ", flush=True)
        
        compile_start = time.time()
        compile_result = self._run_compilation(temp_file, verilog_code)
        compile_time = time.time() - compile_start
        
        results['results']['compilation'] = compile_result
        results['tools_run'].append('iverilog')
        results['performance']['compilation_time'] = compile_time
        
        if not compile_result['success']:
            print("❌ FAIL")
            results['blocking_errors'] = compile_result['errors']
            results['all_issues'].extend(compile_result['errors'])
            results['priority_order'] = ['compilation']
            
            # Group errors for better presentation
            results['error_groups'] = self._group_errors(compile_result['errors'])
            
            results['performance']['total_time'] = time.time() - overall_start
            
            # Cache result
            self.cache[code_hash] = results
            
            return results
        
        print("✅ PASS")
        
        # ═══════════════════════════════════════════════════════════════════
        # PHASE 2: QUALITY CHECKS (PARALLEL)
        # ═══════════════════════════════════════════════════════════════════
        print("   Phase 2: Quality checks (parallel)...", end=" ", flush=True)
        
        phase2_start = time.time()
        phase2_results = {}
        phase2_times = {}
        
        with ThreadPoolExecutor(max_workers=3) as executor:
            futures = {}
            
            # Submit lint check
            if self.tools_available['verilator']:
                futures['lint'] = executor.submit(
                    self._run_lint_timed, temp_file, verilog_code, design_analysis
                )
            
            # Submit synthesis check
            if self.tools_available['yosys']:
                futures['synthesis'] = executor.submit(
                    self._run_synthesis_timed, temp_file, verilog_code, design_analysis
                )
            
            # Collect results
            for name, future in futures.items():
                try:
                    result, exec_time = future.result()
                    phase2_results[name] = result
                    phase2_times[name] = exec_time
                    results['tools_run'].append(name)
                except Exception as e:
                    phase2_results[name] = {
                        'success': False,
                        'error': str(e)
                    }
                    phase2_times[name] = 0
        
        phase2_time = time.time() - phase2_start
        
        results['results'].update(phase2_results)
        results['performance'].update(phase2_times)
        results['performance']['phase2_parallel_time'] = phase2_time
        
        # Check Phase 2
        lint_passed = phase2_results.get('lint', {}).get('success', True)
        synth_passed = phase2_results.get('synthesis', {}).get('success', True)
        
        if lint_passed and synth_passed:
            print("✅ PASS")
        else:
            issues = []
            if not lint_passed:
                issues.append("lint")
            if not synth_passed:
                issues.append("synthesis")
            print(f"⚠️  {', '.join(issues).upper()} ISSUES")
        
        # Collect all issues with priority
        all_issues = []
        
        if not lint_passed:
            lint_issues = phase2_results['lint'].get('critical_warnings', [])
            all_issues.extend(lint_issues)
        
        if not synth_passed:
            synth_errors = phase2_results['synthesis'].get('errors', [])
            all_issues.extend(synth_errors)
        
        results['all_issues'] = all_issues
        
        # Group errors intelligently
        if all_issues:
            results['error_groups'] = self._group_errors(all_issues)
        
        # Determine success
        results['success'] = compile_result['success'] and lint_passed and synth_passed
        
        # Priority order
        results['priority_order'] = self._determine_priority(results['results'])
        
        # Total time
        results['performance']['total_time'] = time.time() - overall_start
        
        # Cache successful results
        if results['success']:
            self.cache[code_hash] = results
        
        return results
    
    # ═══════════════════════════════════════════════════════════════════════
    # ENHANCED COMPILATION WITH CONTEXT
    # ═══════════════════════════════════════════════════════════════════════
    
    def _run_compilation(self, verilog_file: str, code: str) -> Dict:
        """Run iverilog compilation with context extraction"""
        try:
            result = analyze_verilog(verilog_file)
            
            # Add code context to errors
            if not result['success'] and result.get('errors'):
                result['errors'] = self._add_code_context(
                    result['errors'], 
                    code
                )
            
            return {
                'success': result['success'],
                'errors': result.get('errors', []),
                'tool': 'iverilog'
            }
        except Exception as e:
            return {
                'success': False,
                'errors': [{
                    'message': f'Tool error: {str(e)}', 
                    'line': 0, 
                    'type': 'TOOL_ERROR'
                }],
                'tool': 'iverilog'
            }
    
    def _add_code_context(self, errors: List[Dict], code: str) -> List[Dict]:
        """
        Add surrounding code lines to each error
        
        Makes errors much more informative for the healer!
        """
        lines = code.split('\n')
        
        for error in errors:
            line_num = error.get('line', 0)
            
            if 1 <= line_num <= len(lines):
                # Extract 3 lines before and 2 lines after
                start = max(0, line_num - 3)
                end = min(len(lines), line_num + 2)
                
                error['context'] = [
                    {
                        'line': i + 1,
                        'code': lines[i],
                        'is_error': (i + 1) == line_num
                    }
                    for i in range(start, end)
                ]
                
                # Also store the actual error line
                error['source_code'] = lines[line_num - 1] if line_num > 0 else ''
                
                # Extract signal name if present
                import re
                signal_match = re.search(r"'(\w+)'|`(\w+)'", error.get('message', ''))
                if signal_match:
                    error['signal_name'] = signal_match.group(1) or signal_match.group(2)
                
                # Extract module name
                module_match = re.search(r'module\s+(\w+)', '\n'.join(lines[max(0, line_num-10):line_num]))
                if module_match:
                    error['module_name'] = module_match.group(1)
        
        return errors
    
    # ═══════════════════════════════════════════════════════════════════════
    # TIMED EXECUTION WRAPPERS
    # ═══════════════════════════════════════════════════════════════════════
    
    def _run_lint_timed(self, verilog_file: str, code: str, 
                       design_analysis: Dict) -> Tuple[Dict, float]:
        """Run lint with timing"""
        start = time.time()
        result = self._run_lint(verilog_file, code, design_analysis)
        return result, time.time() - start
    
    def _run_synthesis_timed(self, verilog_file: str, code: str,
                            design_analysis: Dict) -> Tuple[Dict, float]:
        """Run synthesis with timing"""
        start = time.time()
        result = self._run_synthesis(verilog_file, code, design_analysis)
        return result, time.time() - start
    
    # ═══════════════════════════════════════════════════════════════════════
    # ENHANCED LINT WITH CONTEXT
    # ═══════════════════════════════════════════════════════════════════════
    
    def _run_lint(self, verilog_file: str, code: str, design_analysis: Dict) -> Dict:
        """Run verilator lint with context"""
        try:
            top_module = design_analysis.get('module_name')
            result = analyze_verilog_lint(verilog_file, top_module)
            
            # Get all warnings
            all_warnings = result.get('all_issues', [])
            
            # Add context to warnings
            if all_warnings:
                all_warnings = self._add_code_context(all_warnings, code)
            
            # Critical warnings that should trigger healing
            CRITICAL_WARNING_TYPES = [
                'BLKSEQ',           # Blocking assignment in sequential logic
                'LATCH',            # Inferred latch
                'WIDTH',            # Width mismatch
                'CASEINCOMPLETE',   # Incomplete case statement
                'COMBDLY',          # Combinational delay
                'UNDRIVEN',         # Signal never driven
                'MULTIDRIVEN',      # Signal driven from multiple always blocks
                'UNOPTFLAT',        # Circular logic
            ]
            
            # Filter for critical warnings
            critical_warnings = [
                w for w in all_warnings 
                if any(crit in w.get('type', '').upper() for crit in CRITICAL_WARNING_TYPES)
            ]
            
            # Fail if there are critical warnings
            has_critical_warnings = len(critical_warnings) > 0
            
            return {
                'success': not has_critical_warnings,
                'warnings': all_warnings,
                'critical_warnings': critical_warnings,
                'warning_count': len(all_warnings),
                'critical_count': len(critical_warnings),
                'tool': 'verilator'
            }
        except Exception as e:
            return {
                'success': False,
                'warnings': [{'message': f'Tool error: {str(e)}', 'line': 0, 'type': 'TOOL_ERROR'}],
                'critical_warnings': [],
                'tool': 'verilator'
            }
    
    # ═══════════════════════════════════════════════════════════════════════
    # ENHANCED SYNTHESIS WITH DETAILED INFO
    # ═══════════════════════════════════════════════════════════════════════
    
    def _run_synthesis(self, verilog_file: str, code: str, design_analysis: Dict) -> Dict:
        """Run yosys synthesis with detailed info"""
        try:
            top_module = design_analysis.get('module_name')
            result = analyze_verilog_synthesis(verilog_file, top_module)
            
            # Add context to errors
            if not result['success'] and result.get('errors'):
                result['errors'] = self._add_code_context(result['errors'], code)
            
            # Extract detailed stats
            stats = result.get('stats', {})
            
            # Calculate complexity from gate count
            gate_count = stats.get('cells', 0)
            if gate_count == 0:
                complexity = 'minimal'
            elif gate_count < 50:
                complexity = 'simple'
            elif gate_count < 200:
                complexity = 'moderate'
            elif gate_count < 500:
                complexity = 'complex'
            else:
                complexity = 'very_complex'
            
            stats['complexity'] = complexity
            
            return {
                'success': result['success'],
                'errors': result.get('errors', []),
                'warnings': result.get('warnings', []),
                'stats': stats,
                'tool': 'yosys'
            }
        except Exception as e:
            return {
                'success': False,
                'errors': [{'message': f'Synthesis error: {str(e)}', 'line': 0, 'type': 'TOOL_ERROR'}],
                'tool': 'yosys'
            }
    
    # ═══════════════════════════════════════════════════════════════════════
    # SMART ERROR GROUPING (NO AI NEEDED!)
    # ═══════════════════════════════════════════════════════════════════════
    
    def _group_errors(self, errors: List[Dict]) -> List[List[Dict]]:
        """
        Smart deterministic error grouping
        
        Groups errors by:
        1. Same error type
        2. Same signal name
        3. Proximity (within 5 lines)
        
        NO AI needed - fast and free!
        """
        
        if not errors:
            return []
        
        groups = []
        
        # First, group by type
        by_type = defaultdict(list)
        for err in errors:
            error_type = err.get('type', 'UNKNOWN')
            by_type[error_type].append(err)
        
        # Then, within each type, group by signal or proximity
        for type_errors in by_type.values():
            if not type_errors:
                continue
            
            # Sort by line number
            sorted_errors = sorted(type_errors, key=lambda e: e.get('line', 0))
            
            # Group by signal name first
            by_signal = defaultdict(list)
            no_signal = []
            
            for err in sorted_errors:
                signal = err.get('signal_name')
                if signal:
                    by_signal[signal].append(err)
                else:
                    no_signal.append(err)
            
            # Add signal-based groups
            for signal_errors in by_signal.values():
                if len(signal_errors) > 0:
                    groups.append(signal_errors)
            
            # Group remaining by proximity
            if no_signal:
                current_group = [no_signal[0]]
                
                for err in no_signal[1:]:
                    # Group if within 5 lines
                    if err.get('line', 0) - current_group[-1].get('line', 0) <= 5:
                        current_group.append(err)
                    else:
                        if current_group:
                            groups.append(current_group)
                        current_group = [err]
                
                if current_group:
                    groups.append(current_group)
        
        return groups
    
    # ═══════════════════════════════════════════════════════════════════════
    # HELPERS
    # ═══════════════════════════════════════════════════════════════════════
    
    def _determine_priority(self, results: Dict) -> List[str]:
        """Determine fix priority"""
        priority = []
        
        if not results.get('compilation', {}).get('success', True):
            priority.append('compilation')
        
        if not results.get('synthesis', {}).get('success', True):
            priority.append('synthesis')
        
        if not results.get('lint', {}).get('success', True):
            priority.append('lint')
        
        return priority
    
    def _hash_code(self, code: str) -> str:
        """Hash code for caching"""
        return hashlib.md5(code.encode()).hexdigest()
    
    def get_summary(self, results: Dict) -> str:
        """Human-readable summary"""
        if results['success']:
            tools = ', '.join(results['tools_run'])
            
            # Show synthesis stats if available
            synth_stats = results['results'].get('synthesis', {}).get('stats', {})
            if synth_stats.get('cells'):
                complexity = synth_stats.get('complexity', 'unknown')
                return f"✅ All checks passed ({tools}) - {synth_stats['cells']} cells, {complexity} complexity"
            
            # Show performance
            perf = results.get('performance', {})
            total_time = perf.get('total_time', 0)
            
            return f"✅ All checks passed ({tools}) in {total_time:.2f}s"
        
        issues = []
        if results['blocking_errors']:
            issues.append(f"{len(results['blocking_errors'])} compilation errors")
        
        synth_result = results['results'].get('synthesis', {})
        if not synth_result.get('success', True):
            issues.append(f"{len(synth_result.get('errors', []))} synthesis errors")
        
        lint_result = results['results'].get('lint', {})
        if not lint_result.get('success', True):
            critical_count = lint_result.get('critical_count', 0)
            issues.append(f"{critical_count} critical lint warnings")
        
        return f"❌ Issues: {', '.join(issues)}"
    
    def clear_cache(self):
        """Clear verification cache"""
        self.cache = {}