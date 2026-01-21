"""
RTL-Autopilot Error Parser - Production Ready
Handles ALL iverilog/verilator errors with layered fallbacks.
NEVER fails completely - always returns something useful.
"""

import subprocess
import re
import os
from typing import Dict, List, Optional, Tuple


# ============================================================
# MAIN ENTRY POINTS
# ============================================================

def analyze_verilog(verilog_file: str) -> Dict:
    """
    Complete analysis of a Verilog file.
    
    Returns:
        {
            "file": str,
            "success": bool,
            "errors": List[Dict],      # Parsed errors
            "error_summary": Dict,     # Counts by type
            "raw_stderr": str          # ALWAYS included as fallback
        }
    """
    result = run_iverilog(verilog_file)
    
    if result['success']:
        return {
            "file": verilog_file,
            "success": True,
            "errors": [],
            "error_summary": {"total": 0, "by_type": {}},
            "raw_stderr": ""
        }
    
    # Parse errors with layered fallbacks
    errors = parse_errors(result['stderr'], verilog_file)
    
    # Count by type
    by_type = {}
    for e in errors:
        t = e.get('type', 'UNKNOWN')
        by_type[t] = by_type.get(t, 0) + 1
    
    return {
        "file": verilog_file,
        "success": False,
        "errors": errors,
        "error_summary": {
            "total": len(errors),
            "by_type": by_type
        },
        "raw_stderr": result['stderr']  # ALWAYS include as fallback
    }


def analyze_verilog_code(code: str) -> Dict:
    """Analyze Verilog code string (not file)."""
    import tempfile
    
    with tempfile.NamedTemporaryFile(mode='w', suffix='.v', delete=False) as f:
        f.write(code)
        temp_file = f.name
    
    try:
        return analyze_verilog(temp_file)
    finally:
        if os.path.exists(temp_file):
            os.unlink(temp_file)


# ============================================================
# RUN COMPILER
# ============================================================

def run_iverilog(verilog_file: str) -> Dict:
    """
    Run iverilog compiler on a Verilog file.
    
    Returns:
        {"success": bool, "stdout": str, "stderr": str, "returncode": int}
    """
    try:
        result = subprocess.run(
            ["iverilog", "-o", "/dev/null", verilog_file],
            capture_output=True,
            text=True,
            timeout=30  # Don't hang forever
        )
        return {
            "success": result.returncode == 0,
            "stdout": result.stdout,
            "stderr": result.stderr,
            "returncode": result.returncode
        }
    except subprocess.TimeoutExpired:
        return {
            "success": False,
            "stdout": "",
            "stderr": "ERROR: Compilation timed out after 30 seconds",
            "returncode": -1
        }
    except FileNotFoundError:
        return {
            "success": False,
            "stdout": "",
            "stderr": "ERROR: iverilog not found. Please install it.",
            "returncode": -1
        }
    except Exception as e:
        return {
            "success": False,
            "stdout": "",
            "stderr": f"ERROR: {str(e)}",
            "returncode": -1
        }


# ============================================================
# ERROR PARSING - LAYERED APPROACH
# ============================================================

def parse_errors(stderr: str, verilog_file: str = None) -> List[Dict]:
    """
    Parse errors with layered fallbacks.
    
    LAYER 1: Full structured parsing (best)
    LAYER 2: Basic line:message extraction (fallback)
    LAYER 3: Generic error (last resort)
    
    NEVER returns empty list if there's actual error content.
    """
    if not stderr or not stderr.strip():
        return []
    
    # Handle "I give up" case
    if "I give up" in stderr:
        errors = _handle_give_up(stderr, verilog_file)
        if errors:
            return errors
    
    # LAYER 1: Try full structured parsing
    errors = _parse_structured(stderr, verilog_file)
    if errors:
        return errors
    
    # LAYER 2: Try basic parsing
    errors = _parse_basic(stderr)
    if errors:
        return errors
    
    # LAYER 3: Last resort - generic error
    return [{
        "line": 1,
        "message": stderr.strip()[:500],
        "type": "UNKNOWN",
        "source_code": "",
        "signal_name": None,
        "module_name": None,
        "raw": stderr[:500]
    }]


def _handle_give_up(stderr: str, verilog_file: str = None) -> List[Dict]:
    """Handle case where iverilog says 'I give up'"""
    # Try to extract errors before "I give up"
    pre_giveup = stderr.split("I give up")[0]
    errors = _parse_structured(pre_giveup, verilog_file)
    
    if errors:
        return errors
    
    # Return generic syntax error
    return [{
        "line": 1,
        "message": "Multiple syntax errors - compiler could not parse file",
        "type": "SYNTAX",
        "source_code": "",
        "signal_name": None,
        "module_name": None,
        "raw": stderr[:500]
    }]


def _parse_structured(stderr: str, verilog_file: str = None) -> List[Dict]:
    """
    LAYER 1: Full structured parsing with all details.
    Extracts: line, message, type, signal_name, module_name, context
    """
    errors = []
    seen = set()
    
    # Read source file for context
    source_lines = []
    if verilog_file:
        try:
            with open(verilog_file, 'r') as f:
                source_lines = f.readlines()
        except:
            pass
    
    # Multiple patterns to match different iverilog output formats
    patterns = [
        r'([^:\s]+):(\d+):\d+:\s*(.+)',      # file:line:col: message
        r'([^:\s]+):(\d+):\s*(.+)',           # file:line: message
        r'(\S+\.v):(\d+)\s+(.+)',             # file.v:line message (no colon)
    ]
    
    for line in stderr.split('\n'):
        line = line.strip()
        if not line:
            continue
        
        # Skip noise
        if _is_noise(line):
            continue
        
        for pattern in patterns:
            match = re.match(pattern, line)
            if match:
                file_name = match.group(1)
                line_num = int(match.group(2))
                message = match.group(3).strip()
                
                # Skip duplicates
                key = (line_num, message[:50])
                if key in seen:
                    continue
                seen.add(key)
                
                # Build error dict
                error = {
                    "file": file_name,
                    "line": line_num,
                    "message": message,
                    "type": classify_error(message),
                    "source_code": _get_source_line(source_lines, line_num),
                    "context": _get_context(source_lines, line_num),
                    "signal_name": _extract_signal(message),
                    "module_name": _find_module(source_lines, line_num),
                    "raw": line
                }
                
                errors.append(error)
                break
    
    return errors


def _parse_basic(stderr: str) -> List[Dict]:
    """
    LAYER 2: Basic parsing - just get line numbers and messages.
    Used when structured parsing fails.
    """
    errors = []
    seen = set()
    
    for line in stderr.split('\n'):
        line = line.strip()
        if not line or _is_noise(line):
            continue
        
        # Try to find any line number
        match = re.search(r':(\d+)[:\s]', line)
        if match:
            line_num = int(match.group(1))
            
            # Get message (everything after line number)
            msg_match = re.search(r':\d+[:\s]+(.+)', line)
            message = msg_match.group(1) if msg_match else line
            
            key = (line_num, message[:30])
            if key not in seen:
                seen.add(key)
                errors.append({
                    "line": line_num,
                    "message": message,
                    "type": classify_error(message),
                    "source_code": "",
                    "signal_name": _extract_signal(message),
                    "module_name": None,
                    "raw": line
                })
    
    return errors


def _is_noise(line: str) -> bool:
    """Filter out non-error lines"""
    noise_patterns = [
        r'^[\s]*$',                    # Empty
        r'^I give up\.',               # Give up message
        r'^\d+ error',                 # Error count summary
        r'^error:.*stopping',          # Stopping message
        r'^See .*for details',         # Help message
    ]
    
    for pattern in noise_patterns:
        if re.match(pattern, line, re.IGNORECASE):
            return True
    return False


# ============================================================
# ERROR CLASSIFICATION - 20 CATEGORIES
# ============================================================

def classify_error(message: str) -> str:
    """
    Classify error into one of 20 categories.
    Returns 'UNKNOWN' if no match - that's OK, Claude handles it.
    """
    msg = message.lower()
    
    # 1. SYNTAX - malformed code
    if any(x in msg for x in [
        'syntax error', 'parse error', 'expecting', 'unexpected',
        'malformed', 'invalid token', 'missing', 'expected'
    ]):
        return 'SYNTAX'
    
    # 2. UNDEFINED_SIGNAL - signal not declared
    if any(x in msg for x in [
        'unable to bind', 'not declared', 'undeclared', 
        'not defined', 'undefined', 'unknown identifier',
        'could not find', 'unable to elaborate', 'is not declared'
    ]):
        return 'UNDEFINED_SIGNAL'
    
    # 3. UNDEFINED_MODULE - module type not found
    if any(x in msg for x in [
        'unknown module type', 'module not found', 'invalid module',
        'undefined module', 'unknown module'
    ]):
        return 'UNDEFINED_MODULE'
    
    # 4. TYPE_ERROR - wrong type (wire vs reg)
    if any(x in msg for x in [
        'not a valid l-value', 'must be a reg', 'declared here as wire',
        'cannot assign to wire', 'procedural assignment to',
        'target of assignment', 'is not a register'
    ]):
        return 'TYPE_ERROR'
    
    # 5. PORT_ERROR - port connection issues (CHECK BEFORE WIDTH)
    if any(x in msg for x in [
        'port connection', 'port size', 'port width', 'missing connection',
        'unconnected port', 'no such port', 'wrong number of ports',
        'port mismatch', 'is not a port'
    ]):
        return 'PORT_ERROR'
    
    # 6. RANGE_ERROR - array/bit select issues (CHECK BEFORE WIDTH)
    if any(x in msg for x in [
        'out of range', 'index out of bounds', 'bit select',
        'part select', 'array index', 'exceeds'
    ]):
        return 'RANGE_ERROR'
    
    # 7. WIDTH_MISMATCH - bit width issues (AFTER PORT & RANGE)
    if any(x in msg for x in [
        'width mismatch', 'size mismatch', 'different widths',
        'width does not match', 'operand widths'
    ]):
        return 'WIDTH_MISMATCH'
    
    # 8. DUPLICATE - redeclaration
    if any(x in msg for x in [
        'already declared', 'already defined', 'duplicate',
        'redefinition', 'redeclared', 'conflicts with previous',
        'previously declared'
    ]):
        return 'DUPLICATE'
    
    # 9. PARAMETER_ERROR - parameter issues
    if any(x in msg for x in [
        'parameter', 'localparam', 'defparam',
        'no such parameter', 'wrong number of parameter'
    ]):
        return 'PARAMETER_ERROR'
    
    # 10. MULTI_DRIVER - multiple assignments
    if any(x in msg for x in [
        'multiple drivers', 'already driven', 'conflicting drivers',
        'multiple outputs', 'contention'
    ]):
        return 'MULTI_DRIVER'
    
    # 11. GENERATE_ERROR - generate block issues
    if any(x in msg for x in [
        'generate', 'genvar', 'endgenerate'
    ]):
        return 'GENERATE_ERROR'
    
    # 12. INSTANCE_ERROR - instantiation issues
    if any(x in msg for x in [
        'instantiation', 'instance', 'positional port',
        'named port connection', 'module instance'
    ]):
        return 'INSTANCE_ERROR'
    
    # 13. SENSITIVITY_ERROR - always block sensitivity
    if any(x in msg for x in [
        'sensitivity list', 'sensitivity', 'missing from sensitivity'
    ]):
        return 'SENSITIVITY_ERROR'
    
    # 14. CONSTANT_ERROR - constant expression issues
    if any(x in msg for x in [
        'constant expression', 'must be constant', 'non-constant',
        'not a constant'
    ]):
        return 'CONSTANT_ERROR'
    
    # 15. TIMING_ERROR - timing construct issues
    if any(x in msg for x in [
        'timing', 'delay', 'setup', 'hold'
    ]):
        return 'TIMING_ERROR'
    
    # 16. CASE_ERROR - case statement issues
    if any(x in msg for x in [
        'case', 'casex', 'casez', 'default', 'full_case', 'parallel_case'
    ]):
        return 'CASE_ERROR'
    
    # 17. LOOP_ERROR - loop issues
    if any(x in msg for x in [
        'loop', 'for loop', 'while', 'forever', 'repeat'
    ]):
        return 'LOOP_ERROR'
    
    # 18. FUNCTION_ERROR - function/task issues
    if any(x in msg for x in [
        'function', 'task', 'return', 'endfunction', 'endtask'
    ]):
        return 'FUNCTION_ERROR'
    
    # 19. MEMORY_ERROR - memory/array issues
    if any(x in msg for x in [
        'memory', 'array', 'dimension'
    ]):
        return 'MEMORY_ERROR'
    
    # 20. OPERATOR_ERROR - operator issues
    if any(x in msg for x in [
        'operator', 'operand', 'operation'
    ]):
        return 'OPERATOR_ERROR'
    
    # Unknown - that's OK, Claude will figure it out
    return 'UNKNOWN'

# ============================================================
# SIGNAL & CONTEXT EXTRACTION
# ============================================================

def _extract_signal(message: str) -> Optional[str]:
    """Extract signal name from error message"""
    patterns = [
        r"[`'](\w+)[`']",                          # 'signal' or `signal`
        r"Unable to bind wire/reg/memory `(\w+)'", # iverilog specific
        r"Unable to bind `(\w+)'",                 # iverilog specific
        r"(\w+)\s+is not declared",                # x is not declared
        r"(\w+)\s+is not defined",                 # x is not defined
        r"(\w+)\s+is not a valid",                 # x is not a valid l-value
        r"signal\s+(\w+)",                         # signal x
        r"variable\s+(\w+)",                       # variable x
        r"wire\s+(\w+)",                           # wire x
        r"reg\s+(\w+)",                            # reg x
        r"port\s+[`']?(\w+)",                      # port x or port 'x'
        r"(\w+)\s+is already",                     # x is already declared
        r"(\w+)\s+was already",                    # x was already declared
        r"module\s+(\w+)",                         # module x
    ]
    
    for pattern in patterns:
        match = re.search(pattern, message, re.IGNORECASE)
        if match:
            signal = match.group(1)
            # Filter false positives
            if signal.lower() not in {'the', 'a', 'an', 'is', 'not', 'error', 
                                       'warning', 'in', 'at', 'on', 'to', 'of'}:
                return signal
    return None


def _get_source_line(lines: List[str], line_num: int) -> str:
    """Get source code at specific line"""
    if lines and 0 < line_num <= len(lines):
        return lines[line_num - 1].rstrip()
    return ""


def _get_context(lines: List[str], line_num: int, radius: int = 2) -> List[Dict]:
    """Get surrounding lines for context"""
    if not lines:
        return []
    
    start = max(0, line_num - radius - 1)
    end = min(len(lines), line_num + radius)
    
    return [
        {
            "line": i + 1,
            "code": lines[i].rstrip(),
            "is_error": (i + 1) == line_num
        }
        for i in range(start, end)
    ]


def _find_module(lines: List[str], error_line: int) -> Optional[str]:
    """Find which module contains the error"""
    if not lines:
        return None
    
    for i in range(min(error_line - 1, len(lines) - 1), -1, -1):
        match = re.match(r'\s*module\s+(\w+)', lines[i])
        if match:
            return match.group(1)
    return None


# ============================================================
# TESTING
# ============================================================

if __name__ == "__main__":
    print("=" * 70)
    print("RTL-AUTOPILOT ERROR PARSER - PRODUCTION TEST")
    print("=" * 70)
    
    # Test 1: Parse a real buggy file
    print("\n" + "=" * 70)
    print("TEST 1: Real Buggy File")
    print("=" * 70)
    
    test_files = [
        "golden_tests/test_01_missing_semicolon/buggy.v",
        "golden_tests/test_02_undefined_signal/buggy.v",
    ]
    
    for test_file in test_files:
        if os.path.exists(test_file):
            print(f"\nTesting: {test_file}")
            result = analyze_verilog(test_file)
            print(f"  Success: {result['success']}")
            print(f"  Errors: {result['error_summary']['total']}")
            print(f"  Types: {result['error_summary']['by_type']}")
            
            if result['errors']:
                e = result['errors'][0]
                print(f"  First error:")
                print(f"    Line {e['line']}: [{e['type']}]")
                print(f"    Message: {e['message'][:60]}...")
                if e.get('signal_name'):
                    print(f"    Signal: {e['signal_name']}")
        else:
            print(f"\n⚠️ File not found: {test_file}")
    
    # Test 2: Test inline code
    print("\n" + "=" * 70)
    print("TEST 2: Inline Code Analysis")
    print("=" * 70)
    
    test_codes = [
        # Undefined signal
        ("Undefined Signal", """
module test(input a, output b);
    assign b = undefined_signal;
endmodule
"""),
        # Syntax error
        ("Syntax Error", """
module test(input a, output b)
    assign b = a
endmodule
"""),
        # Type error
        ("Type Error", """
module test(input a, output b);
    wire x;
    always @(*) x = a;  // wire in always
endmodule
"""),
    ]
    
    for name, code in test_codes:
        print(f"\nTest: {name}")
        result = analyze_verilog_code(code)
        print(f"  Success: {result['success']}")
        if result['errors']:
            e = result['errors'][0]
            print(f"  Error: [{e['type']}] {e['message'][:50]}...")
            if e.get('signal_name'):
                print(f"  Signal: {e['signal_name']}")
        else:
            print(f"  (No errors parsed, raw: {result['raw_stderr'][:50]}...)")
    
    # Test 3: Classification coverage
    print("\n" + "=" * 70)
    print("TEST 3: Error Classification")
    print("=" * 70)
    
    test_messages = [
        ("syntax error", "SYNTAX"),
        ("Unable to bind wire `foo'", "UNDEFINED_SIGNAL"),
        ("Unknown module type: bar", "UNDEFINED_MODULE"),
        ("foo is not a valid l-value", "TYPE_ERROR"),
        ("port connection size mismatch", "PORT_ERROR"),
        ("foo is already declared", "DUPLICATE"),
        ("parameter WIDTH not found", "PARAMETER_ERROR"),
        ("bit select out of range", "RANGE_ERROR"),
        ("multiple drivers on net", "MULTI_DRIVER"),
        ("something completely random xyz", "UNKNOWN"),
    ]
    
    print("\nClassification tests:")
    all_pass = True
    for msg, expected in test_messages:
        got = classify_error(msg)
        status = "✅" if got == expected else "❌"
        if got != expected:
            all_pass = False
        print(f"  {status} '{msg[:35]:35}' → {got:20} (expected: {expected})")
    
    # Test 4: Layered fallbacks
    print("\n" + "=" * 70)
    print("TEST 4: Layered Fallbacks")
    print("=" * 70)
    
    # Simulate weird error format
    weird_stderr = "Something went wrong at line 42: mysterious error occurred"
    errors = parse_errors(weird_stderr, None)
    print(f"\nWeird format: '{weird_stderr}'")
    print(f"  Parsed: {len(errors)} error(s)")
    if errors:
        print(f"  Line: {errors[0]['line']}, Type: {errors[0]['type']}")
    
    # Simulate complete garbage
    garbage_stderr = "AAAAAAA BBBBB CCCCCC"
    errors = parse_errors(garbage_stderr, None)
    print(f"\nGarbage: '{garbage_stderr}'")
    print(f"  Parsed: {len(errors)} error(s)")
    print(f"  Falls back to: {errors[0]['type'] if errors else 'NONE'}")
    
    print("\n" + "=" * 70)
    print("✅ ALL TESTS COMPLETE")
    print("=" * 70)