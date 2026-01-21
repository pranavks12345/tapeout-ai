"""
Verilator Lint Parser for RTL-Autopilot

Parses Verilator lint warnings and errors:
- BLKSEQ: Blocking assignment in sequential block
- LATCH: Inferred latch
- CASEINCOMPLETE: Case statement without default
- UNDRIVEN: Signal never assigned
- UNUSED: Signal declared but never used
- WIDTH: Width mismatch
- And 50+ other warning types

Author: Pranav
Date: January 21, 2026
"""

import subprocess
import re
from typing import List, Dict, Optional
from dataclasses import dataclass
from pathlib import Path


@dataclass
class VerilatorWarning:
    """Structured Verilator warning/error"""
    file: str
    line: int
    warning_type: str  # BLKSEQ, LATCH, etc.
    severity: str  # Warning or Error
    message: str
    suggestion: Optional[str] = None
    
    def to_dict(self) -> Dict:
        return {
            'file': self.file,
            'line': self.line,
            'type': self.warning_type,
            'severity': self.severity,
            'message': self.message,
            'suggestion': self.suggestion
        }


class VerilatorParser:
    """Parse Verilator lint output"""
    
    # Map Verilator warning codes to our error taxonomy
    WARNING_TYPE_MAP = {
        'BLKSEQ': 'BLKSEQ',
        'LATCH': 'LATCH',
        'CASEINCOMPLETE': 'LATCH',  # Also causes latches
        'UNDRIVEN': 'UNDRIVEN',
        'UNUSED': 'UNUSED',
        'WIDTH': 'WIDTH_MISMATCH',
        'WIDTHCONCAT': 'WIDTH_MISMATCH',
        'WIDTHEXPAND': 'WIDTH_MISMATCH',
        'WIDTHTRUNC': 'WIDTH_MISMATCH',
        'COMBDLY': 'TIMING_ERROR',
        'MULTIDRIVEN': 'MULTI_DRIVER',
        'UNOPT': 'LINT',
        'UNOPTFLAT': 'LINT',
        'DECLFILENAME': 'LINT',
        'UNUSED': 'UNUSED',
        'UNUSEDPARAM': 'UNUSED',
        'UNUSEDSIGNAL': 'UNUSED',
        'PINMISSING': 'PORT_ERROR',
        'PINCONNECTEMPTY': 'PORT_ERROR',
        'IMPLICIT': 'UNDEFINED_SIGNAL',
        'IMPLICITSTATIC': 'UNDEFINED_SIGNAL',
        'UNDRIVEN': 'UNDRIVEN',
        'UNDRIVENBIT': 'UNDRIVEN',
        'SELRANGE': 'RANGE_ERROR',
    }
    
    def __init__(self):
        self.verilator_path = self._find_verilator()
    
    def _find_verilator(self) -> str:
        """Find verilator executable"""
        try:
            result = subprocess.run(['which', 'verilator'], 
                                  capture_output=True, text=True, check=True)
            return result.stdout.strip()
        except:
            return 'verilator'  # Hope it's in PATH
    
    def run_lint(self, verilog_file: str, top_module: Optional[str] = None) -> Dict:
        """
        Run Verilator lint on a Verilog file
        
        Args:
            verilog_file: Path to .v file
            top_module: Optional top module name
        
        Returns:
            Dict with success status, warnings, and errors
        """
        cmd = [
            self.verilator_path,
            '--lint-only',  # Lint mode (no compilation)
            '-Wall',  # Enable all warnings
            '--error-limit', '100',  # Show up to 100 errors
        ]
        
        # Add top module if specified
        if top_module:
            cmd.extend(['--top-module', top_module])
        
        cmd.append(verilog_file)
        
        try:
            result = subprocess.run(
                cmd,
                capture_output=True,
                text=True,
                timeout=30
            )
            
            # Verilator returns non-zero if warnings/errors found
            has_issues = result.returncode != 0
            
            # Parse output
            warnings = self.parse_output(result.stderr)
            
            return {
                'success': not has_issues or len([w for w in warnings if w.severity == 'Error']) == 0,
                'warnings': [w.to_dict() for w in warnings if w.severity == 'Warning'],
                'errors': [w.to_dict() for w in warnings if w.severity == 'Error'],
                'all_issues': [w.to_dict() for w in warnings],
                'raw_output': result.stderr
            }
            
        except subprocess.TimeoutExpired:
            return {
                'success': False,
                'warnings': [],
                'errors': [{'message': 'Verilator timeout after 30 seconds'}],
                'raw_output': ''
            }
        except FileNotFoundError:
            return {
                'success': False,
                'warnings': [],
                'errors': [{'message': 'Verilator not found. Install: brew install verilator'}],
                'raw_output': ''
            }
    
    def parse_output(self, stderr: str) -> List[VerilatorWarning]:
        """
        Parse Verilator stderr output
        
        Format examples:
        %Warning-BLKSEQ: test.v:10:9: Blocking assignment in sequential block
        %Error-IMPLICIT: test.v:5:1: Signal 'data' not declared
        """
        warnings = []
        
        for line in stderr.split('\n'):
            if not line.strip():
                continue
            
            # Match Verilator warning/error format
            # %Warning-TYPE: file:line:col: message
            match = re.match(
                r'%(?P<severity>Warning|Error)-(?P<type>\w+):\s+'
                r'(?P<file>[^:]+):(?P<line>\d+):(?P<col>\d+):\s+'
                r'(?P<message>.+)',
                line
            )
            
            if match:
                warning_code = match.group('type')
                
                # Map to our taxonomy
                our_type = self.WARNING_TYPE_MAP.get(warning_code, 'LINT')
                
                # Get suggestion if available
                suggestion = self._get_suggestion(warning_code, match.group('message'))
                
                warnings.append(VerilatorWarning(
                    file=match.group('file'),
                    line=int(match.group('line')),
                    warning_type=our_type,
                    severity=match.group('severity'),
                    message=match.group('message'),
                    suggestion=suggestion
                ))
        
        return warnings
    
    def _get_suggestion(self, warning_code: str, message: str) -> Optional[str]:
        """Get fix suggestion based on warning type"""
        suggestions = {
            'BLKSEQ': 'Use non-blocking assignment (<=) in sequential always blocks',
            'LATCH': 'Add default case or ensure all paths assign a value',
            'CASEINCOMPLETE': 'Add default case to case statement',
            'UNDRIVEN': 'Assign a value to this signal or remove it',
            'UNUSED': 'Remove unused signal or mark with /* verilator lint_off UNUSED */',
            'WIDTH': 'Match bit widths on both sides of assignment',
            'MULTIDRIVEN': 'Remove duplicate driver - signal should only be assigned in one block',
            'IMPLICIT': 'Declare signal before use: wire/reg [width-1:0] signal_name;',
            'PINMISSING': 'Connect all module ports or use .* for auto-connection',
        }
        return suggestions.get(warning_code)
    
    def get_error_summary(self, result: Dict) -> str:
        """Get human-readable summary"""
        if result['success']:
            return "✅ No lint issues found"
        
        error_count = len(result['errors'])
        warning_count = len(result['warnings'])
        
        lines = []
        if error_count > 0:
            lines.append(f"❌ {error_count} error(s)")
        if warning_count > 0:
            lines.append(f"⚠️  {warning_count} warning(s)")
        
        # Group by type
        by_type = {}
        for issue in result['all_issues']:
            t = issue['type']
            by_type[t] = by_type.get(t, 0) + 1
        
        lines.append("\nBreakdown:")
        for issue_type, count in sorted(by_type.items(), key=lambda x: -x[1]):
            lines.append(f"  {issue_type}: {count}")
        
        return '\n'.join(lines)


def analyze_verilog_lint(verilog_file: str, top_module: Optional[str] = None) -> Dict:
    """
    Main entry point - analyze Verilog file with Verilator
    
    Args:
        verilog_file: Path to .v file
        top_module: Optional top module name
    
    Returns:
        Dict with lint results
    """
    parser = VerilatorParser()
    return parser.run_lint(verilog_file, top_module)


if __name__ == "__main__":
    # Test the parser
    import sys
    
    if len(sys.argv) < 2:
        print("Usage: python verilator_parser.py <verilog_file> [top_module]")
        sys.exit(1)
    
    verilog_file = sys.argv[1]
    top_module = sys.argv[2] if len(sys.argv) > 2 else None
    
    print(f"🔍 Running Verilator lint on: {verilog_file}")
    if top_module:
        print(f"   Top module: {top_module}")
    print()
    
    result = analyze_verilog_lint(verilog_file, top_module)
    
    parser = VerilatorParser()
    print(parser.get_error_summary(result))
    
    if not result['success'] and result['all_issues']:
        print("\n📋 Detailed issues:")
        for i, issue in enumerate(result['all_issues'][:10], 1):
            print(f"\n{i}. [{issue['severity']}] {issue['type']}")
            print(f"   Line {issue['line']}: {issue['message']}")
            if issue.get('suggestion'):
                print(f"   💡 {issue['suggestion']}")