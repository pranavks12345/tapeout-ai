import subprocess
import re
import json
from typing import List, Dict, Any

def run_verilog(verilog_file):
    """
    Run iverilog on a Verilog file
    
    Args:
        verilog_file: Path to .v file
        
    Returns:
        dict with success, stdout, stderr, returncode
    """
    result = subprocess.run(
        ["iverilog", "-o", "temp.vvp", verilog_file],
        capture_output=True,
        text=True
    )
    
    return {
        "success": result.returncode == 0,
        "stdout": result.stdout,
        "stderr": result.stderr,
        "returncode": result.returncode
    }


def parse_errors(stderr, verilog_file=None):
    """
    Parse iverilog error messages with enhanced context
    
    Args:
        stderr: Error output from iverilog
        verilog_file: Optional path to source file (for context)
        
    Returns:
        List of error dicts with:
        - file, line, message, type
        - source_code (the failing line)
        - signal_name (extracted from error)
        - module_name (which module contains error)
        - context (surrounding lines)
    """
    if "I give up" in stderr:
        # Extract errors before "I give up" line
        stderr = stderr.split("I give up")[0]
        # If still no parseable errors, return generic error
        if not re.search(r'(.+?):(\d+): (.+)', stderr):
            return [{
                "file": verilog_file or "unknown",
                "line": 0,
                "message": "Syntax error (iverilog gave up parsing)",
                "type": "SYNTAX",
                "source_code": "",
                "signal_name": None,
                "module_name": None,
                "context": []
            }]
    errors = []
    pattern = r'(.+?):(\d+): (.+)'
    
    # Read source file if provided
    source_lines = []
    if verilog_file:
        try:
            with open(verilog_file, 'r') as f:
                source_lines = f.readlines()
        except:
            pass
    
    for line in stderr.split('\n'):
        match = re.match(pattern, line)
        if match:
            message = match.group(3).strip()
            line_num = int(match.group(2))
            
            error = {
                "file": match.group(1),
                "line": line_num,
                "message": message,
                "type": classify_error(message)
            }
            
            # Add source code context
            if source_lines and 0 < line_num <= len(source_lines):
                error["source_code"] = source_lines[line_num - 1].strip()
            
            # ENHANCEMENT 1: Extract signal name from error
            error = extract_signal_info(error)
            
            # ENHANCEMENT 2: Find module context
            if verilog_file and source_lines:
                module_ctx = get_module_context(source_lines, line_num)
                error.update(module_ctx)
                
                # ENHANCEMENT 3: Add surrounding code context
                context = get_context_lines(source_lines, line_num, context=2)
                error["context"] = context
            
            errors.append(error)
    
    return errors


def classify_error(message):
    """
    Classify error type based on error message
    
    Supported types:
    - SYNTAX: Malformed syntax
    - UNDEFINED_SIGNAL: Signal not declared or not found
    - TYPE_ERROR: Wrong type (wire in always, etc.)
    - MODULE_ERROR: Module typo or not found
    - WIDTH_MISMATCH: Bit width issues
    - UNKNOWN: Unclassified errors
    """
    msg_lower = message.lower()
    
    # SYNTAX errors
    if "syntax" in msg_lower:
        return "SYNTAX"
    
    # UNDEFINED_SIGNAL errors
    elif ("not declared" in msg_lower or 
          "undeclared" in msg_lower or 
          "unable to bind" in msg_lower or 
          "unable to elaborate" in msg_lower or
          "could not find variable" in msg_lower or
          "could not find" in msg_lower):
        return "UNDEFINED_SIGNAL"
    
    # TYPE errors (wire in always, reg issues, etc.)
    elif ("not a valid l-value" in msg_lower or
          "declared here as wire" in msg_lower):
        return "TYPE_ERROR"
    
    # MODULE errors (typo, missing module, invalid instantiation)
    elif ("unknown module" in msg_lower or
          "invalid module" in msg_lower):
        return "MODULE_ERROR"
    
    # WIDTH_MISMATCH errors
    elif "width" in msg_lower or "mismatch" in msg_lower:
        return "WIDTH_MISMATCH"
    
    else:
        return "UNKNOWN"


def extract_signal_info(error: dict) -> dict:
    """
    Extract signal name from error message
    
    CRITICAL FOR KNOWLEDGE GRAPH: Helps Sriya's graph builder
    know which signal to look up in the graph
    
    Example:
    - "signal 'carry' not found" → extracts "carry"
    - "count is not a valid l-value" → extracts "count"
    """
    message = error['message']
    
    # UNDEFINED_SIGNAL errors - look for signal in quotes or message
    if error['type'] == 'UNDEFINED_SIGNAL':
        # Pattern 1: "signal 'carry' not found"
        match = re.search(r"['`](\w+)['`]", message)
        if match:
            error['signal_name'] = match.group(1)
        else:
            # Pattern 2: "Unable to bind wire/reg/memory `carry' in `adder'"
            match = re.search(r"`(\w+)'", message)
            if match:
                error['signal_name'] = match.group(1)
            else:
                # Pattern 3: "carry is not declared"
                match = re.search(r"(\w+) (?:is not|could not)", message)
                if match:
                    error['signal_name'] = match.group(1)
    
    # TYPE_ERROR errors - extract the signal with type issue
    elif error['type'] == 'TYPE_ERROR':
        # Pattern: "count is not a valid l-value"
        match = re.search(r"(\w+) is not", message)
        if match:
            error['signal_name'] = match.group(1)
    
    return error


def get_module_context(source_lines: List[str], error_line: int) -> Dict[str, Any]:
    """
    Extract module context around an error
    
    Args:
        source_lines: All lines of source code
        error_line: Line number where error occurred (1-indexed)
        
    Returns:
        Dict with module name and relevant context
    """
    context = {
        'module_name': None,
        'lines_before': [],
        'lines_after': []
    }
    
    # Convert to 0-indexed
    line_idx = error_line - 1
    
    # Bounds check
    if line_idx < 0 or line_idx >= len(source_lines):
        return context
    
    # Find module declaration (search backwards from error line)
    for i in range(line_idx, -1, -1):
        if i >= len(source_lines):  # Safety check
            continue
        
        line = source_lines[i]
        match = re.match(r'\s*module\s+(\w+)', line)
        if match:
            context['module_name'] = match.group(1)
            break
    
    # Get surrounding lines (3 before, 3 after)
    start = max(0, line_idx - 3)
    end = min(len(source_lines), line_idx + 4)
    
    for i in range(start, line_idx):
        if i < len(source_lines):
            context['lines_before'].append({
                'line': i + 1,
                'code': source_lines[i].rstrip()
            })
    
    for i in range(line_idx + 1, end):
        if i < len(source_lines):
            context['lines_after'].append({
                'line': i + 1,
                'code': source_lines[i].rstrip()
            })
    
    return context


def get_context_lines(source_lines: list, line_num: int, context: int = 2) -> list:
    """
    Get surrounding lines for better understanding
    
    HELPFUL FOR LLM: Shows what's happening before/after the error
    Helps LLM understand the intent and generate better fixes
    
    Args:
        source_lines: All lines from the file
        line_num: The error line number (1-indexed)
        context: Number of lines before/after to include
        
    Returns:
        List of dicts with line number, code, and is_error_line flag
    """
    start = max(0, line_num - context - 1)
    end = min(len(source_lines), line_num + context)
    
    context_lines = []
    for i in range(start, end):
        context_lines.append({
            "line": i + 1,
            "code": source_lines[i].rstrip(),
            "is_error_line": (i + 1) == line_num
        })
    
    return context_lines


def analyze_verilog(verilog_file):
    """
    Complete analysis: run simulation and return structured results
    
    This is the main entry point - one function call does everything!
    
    Args:
        verilog_file: Path to .v file
        
    Returns:
        dict with:
        - file: path to file
        - success: True if no errors
        - errors: list of enhanced error dicts
        - error_summary: counts by type
    """
    result = run_verilog(verilog_file)
    
    if result['success']:
        return {
            "file": verilog_file,
            "success": True,
            "errors": [],
            "error_summary": {
                "total": 0,
                "by_type": {}
            }
        }
    
    # Use enhanced parser
    errors = parse_errors(result['stderr'], verilog_file)
    
    # Count errors by type
    error_types = {}
    for error in errors:
        error_type = error['type']
        error_types[error_type] = error_types.get(error_type, 0) + 1
    
    return {
        "file": verilog_file,
        "success": False,
        "errors": errors,
        "error_summary": {
            "total": len(errors),
            "by_type": error_types
        }
    }


# Test
if __name__ == "__main__":
    print("Testing enhanced error_parser.py...\n")
    
    # Test on undefined signal error (shows all enhancements)
    print("=" * 70)
    print("TEST: Undefined Signal Error")
    print("=" * 70)
    
    result = analyze_verilog("golden_tests/test_02_undefined_signal/buggy.v")
    
    print(f"File: {result['file']}")
    print(f"Success: {result['success']}")
    print(f"\nError Summary:")
    print(f"  Total: {result['error_summary']['total']}")
    print(f"  By Type: {result['error_summary']['by_type']}")
    
    if result['errors']:
        print("\nEnhanced Error Details:")
        error = result['errors'][0]
        
        print(f"\nBasic Info:")
        print(f"  Line: {error['line']}")
        print(f"  Type: [{error['type']}]")
        print(f"  Message: {error['message']}")
        
        if 'signal_name' in error:
            print(f"\nExtracted Signal Info:")
            print(f"  Signal Name: {error['signal_name']}")
        
        if 'module_name' in error:
            print(f"\nModule Context:")
            print(f"  Module: {error['module_name']}")
            print(f"  Module Starts: Line {error['module_start_line']}")
        
        if 'context' in error:
            print(f"\nCode Context:")
            for ctx in error['context']:
                marker = ">>> " if ctx['is_error_line'] else "    "
                print(f"  {marker}Line {ctx['line']}: {ctx['code']}")
        
        print("\n" + "=" * 70)
        print("Full JSON Output:")
        print("=" * 70)
        print(json.dumps(error, indent=2))
