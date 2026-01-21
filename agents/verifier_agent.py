"""
Verifier Agent - Runs all verification tools

Role: Execute ALL verification checks and consolidate results
- Phase 1: Compilation (iverilog) - BLOCKING
- Phase 2: Lint (verilator) + Synthesis (yosys) - PARALLEL
- Phase 3: Timing (OpenSTA) - CONDITIONAL

Author: Pranav
Date: January 21, 2026
"""

from typing import Dict, List, Optional
from concurrent.futures import ThreadPoolExecutor
import sys
import os

# Add parent directory to path
sys.path.insert(0, os.path.join(os.path.dirname(__file__), '..'))

from src.error_parser import analyze_verilog
from src.lint_parser import analyze_verilog_lint
from src.yosys_parser import analyze_verilog_synthesis


class VerifierAgent:
    """Runs all verification tools and consolidates results"""
    
    def __init__(self):
        """Initialize Verifier Agent"""
        self.tools_available = {
            'iverilog': True,   # Compilation
            'verilator': True,  # Lint
            'yosys': True,      # Synthesis - NOW ENABLED!
            'opensta': False    # Timing (TODO: add later)
        }
    
    def verify_all(self, verilog_code: str, design_analysis: Dict, 
                   target_freq_mhz: Optional[float] = None) -> Dict:
        """
        Run ALL verification checks
        
        Args:
            verilog_code: The Verilog code to verify
            design_analysis: Results from DesignerAgent
            target_freq_mhz: Target clock frequency
        
        Returns:
            Comprehensive verification results
        """
        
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
            'priority_order': []
        }
        
        # PHASE 1: COMPILATION (BLOCKING)
        print("   Phase 1: Compilation (iverilog)...", end=" ", flush=True)
        compile_result = self._run_compilation(temp_file)
        results['results']['compilation'] = compile_result
        results['tools_run'].append('iverilog')
        
        if not compile_result['success']:
            print("❌ FAIL")
            results['blocking_errors'] = compile_result['errors']
            results['all_issues'].extend(compile_result['errors'])
            results['priority_order'] = ['compilation']
            return results
        
        print("✅ PASS")
        
        # PHASE 2: QUALITY CHECKS (PARALLEL)
        print("   Phase 2: Quality checks (parallel)...", end=" ", flush=True)
        
        phase2_results = {}
        with ThreadPoolExecutor(max_workers=3) as executor:
            futures = {}
            
            # Submit lint check
            if self.tools_available['verilator']:
                futures['lint'] = executor.submit(self._run_lint, temp_file, design_analysis)
            
            # Submit synthesis check
            if self.tools_available['yosys']:
                futures['synthesis'] = executor.submit(self._run_synthesis, temp_file, design_analysis)
            
            # Collect results
            for name, future in futures.items():
                try:
                    phase2_results[name] = future.result()
                    results['tools_run'].append(name)
                except Exception as e:
                    phase2_results[name] = {
                        'success': False,
                        'error': str(e)
                    }
        
        results['results'].update(phase2_results)
        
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
        
        # Collect issues
        if not lint_passed:
            lint_warnings = phase2_results['lint'].get('warnings', [])
            results['all_issues'].extend(lint_warnings)
        
        if not synth_passed:
            synth_errors = phase2_results['synthesis'].get('errors', [])
            results['all_issues'].extend(synth_errors)
        
        # Determine success
        results['success'] = compile_result['success'] and lint_passed and synth_passed
        
        # Priority order
        results['priority_order'] = self._determine_priority(results['results'])
        
        return results
    
    def _run_compilation(self, verilog_file: str) -> Dict:
        """Run iverilog compilation"""
        try:
            result = analyze_verilog(verilog_file)
            return {
                'success': result['success'],
                'errors': result.get('errors', []),
                'tool': 'iverilog'
            }
        except Exception as e:
            return {
                'success': False,
                'errors': [{'message': f'Tool error: {str(e)}', 'line': 0, 'type': 'TOOL_ERROR'}],
                'tool': 'iverilog'
            }
    
    def _run_lint(self, verilog_file: str, design_analysis: Dict) -> Dict:
        """Run verilator lint"""
        try:
            top_module = design_analysis.get('module_name')
            result = analyze_verilog_lint(verilog_file, top_module)
            
            return {
                'success': result['success'],
                'warnings': result.get('all_issues', []),
                'tool': 'verilator'
            }
        except Exception as e:
            return {
                'success': False,
                'warnings': [{'message': f'Tool error: {str(e)}', 'line': 0, 'type': 'TOOL_ERROR'}],
                'tool': 'verilator'
            }
    
    def _run_synthesis(self, verilog_file: str, design_analysis: Dict) -> Dict:
        """Run yosys synthesis"""
        try:
            top_module = design_analysis.get('module_name')
            result = analyze_verilog_synthesis(verilog_file, top_module)
            
            return {
                'success': result['success'],
                'errors': result.get('errors', []),
                'warnings': result.get('warnings', []),
                'stats': result.get('stats', {}),
                'tool': 'yosys'
            }
        except Exception as e:
            return {
                'success': False,
                'errors': [{'message': f'Synthesis error: {str(e)}', 'line': 0, 'type': 'TOOL_ERROR'}],
                'tool': 'yosys'
            }
    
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
    
    def get_summary(self, results: Dict) -> str:
        """Human-readable summary"""
        if results['success']:
            tools = ', '.join(results['tools_run'])
            
            # Show synthesis stats if available
            synth_stats = results['results'].get('synthesis', {}).get('stats', {})
            if synth_stats.get('cells'):
                return f"✅ All checks passed ({tools}) - {synth_stats['cells']} cells, {synth_stats.get('wires', 0)} wires"
            
            return f"✅ All checks passed ({tools})"
        
        issues = []
        if results['blocking_errors']:
            issues.append(f"{len(results['blocking_errors'])} compilation errors")
        
        synth_result = results['results'].get('synthesis', {})
        if not synth_result.get('success', True):
            issues.append(f"{len(synth_result.get('errors', []))} synthesis errors")
        
        lint_result = results['results'].get('lint', {})
        if not lint_result.get('success', True):
            issues.append(f"{len(lint_result.get('warnings', []))} lint warnings")
        
        return f"❌ Issues: {', '.join(issues)}"