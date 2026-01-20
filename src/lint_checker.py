#!/usr/bin/env python3
"""
Verilator lint checker for Verilog code
"""

import subprocess
import re
import os

# Warnings to ignore (trivial/formatting issues)
IGNORED_WARNINGS = {
    'DECLFILENAME',  # Filename doesn't match module name
    'EOFNEWLINE',    # Missing newline at EOF (trivial)
    'WIDTH',         # Width warnings (usually intentional)
}

def lint_verilog(verilog_file):
    """
    Run verilator lint on Verilog file
    
    Returns:
        dict with success, warnings, errors
    """
    result = subprocess.run(
        ["verilator", "--lint-only", "-Wall", verilog_file],
        capture_output=True,
        text=True
    )
    
    warnings = []
    errors = []
    
    for line in result.stderr.split('\n'):
        parsed = parse_lint_line(line)
        if parsed:
            # Skip ignored warnings
            if parsed['code'] in IGNORED_WARNINGS:
                continue
                
            if parsed['severity'] == 'Warning':
                warnings.append(parsed)
            elif parsed['severity'] == 'Error':
                errors.append(parsed)
    
    return {
        "success": len(errors) == 0 and len(warnings) == 0,
        "has_errors": len(errors) > 0,
        "has_warnings": len(warnings) > 0,
        "errors": errors,
        "warnings": warnings,
        "stdout": result.stdout,
        "stderr": result.stderr
    }

def parse_lint_line(line):
    """Parse verilator output line"""
    pattern = r'%(\w+)-(\w+):\s*([^:]+):(\d+):(\d+):\s*(.+)'
    match = re.match(pattern, line)
    
    if not match:
        return None
    
    severity = match.group(1)
    code = match.group(2)
    file = match.group(3)
    line_num = int(match.group(4))
    column = int(match.group(5))
    message = match.group(6)
    
    return {
        "severity": severity,
        "code": code,
        "file": file,
        "line": line_num,
        "column": column,
        "message": message,
        "type": classify_lint_issue(code, message)
    }

def classify_lint_issue(code, message):
    """Classify lint issue type"""
    code_map = {
        'BLKSEQ': 'BLOCKING_IN_SEQUENTIAL',
        'UNDRIVEN': 'UNDRIVEN_SIGNAL',
        'UNUSED': 'UNUSED_SIGNAL',
        'LATCH': 'LATCH_INFERENCE',
        'CASEINCOMPLETE': 'INCOMPLETE_CASE',
        'IMPLICIT': 'IMPLICIT_DECLARATION',
        'COMBDLY': 'COMBINATIONAL_DELAY',
        'SYNCASYNCNET': 'MIXED_EDGE_SENSITIVITY',
    }
    return code_map.get(code, code)

# Test
if __name__ == "__main__":
    print("Testing lint checker...\n")
    
    test_files = [
        "golden_tests/test_11_blocking_nonblocking/buggy.v",
        "golden_tests/test_14_latch_inference/buggy.v",
    ]
    
    for test_file in test_files:
        if not os.path.exists(test_file):
            continue
            
        print(f"Testing: {test_file}")
        result = lint_verilog(test_file)
        
        print(f"  Success: {result['success']}")
        print(f"  Warnings: {len(result['warnings'])}")
        
        if result['warnings']:
            for w in result['warnings'][:3]:
                print(f"    Line {w['line']}: [{w['code']}] {w['message']}")
        
        print()
