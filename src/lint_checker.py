#!/usr/bin/env python3
"""
Verilator lint checker for Verilog code
"""

import subprocess
import re
import os

# Warnings to ignore (trivial/acceptable in pipelined designs)
IGNORED_WARNINGS = {
    'DECLFILENAME',    # Filename doesn't match module name
    'EOFNEWLINE',      # Missing newline at EOF
    'WIDTH',           # Width warnings (usually intentional)
    'WIDTHEXPAND',     # Width expansion (acceptable)
    'UNUSEDSIGNAL',    # Unused signals (common in pipelined designs)
    'UNUSEDPARAM',     # Unused parameters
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
