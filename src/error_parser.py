import subprocess
import re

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
    Parse iverilog error messages
    
    Args:
        stderr: Error output from iverilog
        verilog_file: Optional path to source file (for context)
        
    Returns:
        List of error dicts with file, line, message, type, and optional source_code
    """
    errors = []
    pattern = r'(.+?):(\d+): (.+)'
    
    # Read source file if provided (for context)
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
            
            # Add source code context if available
            if source_lines and 0 < line_num <= len(source_lines):
                error["source_code"] = source_lines[line_num - 1].strip()
            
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


def analyze_verilog(verilog_file):
    """
    Complete analysis: run simulation and return structured results
    
    Args:
        verilog_file: Path to .v file
        
    Returns:
        dict with:
        - file: path to file
        - success: True if no errors
        - errors: list of error dicts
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
    print("Testing error_parser.py...\n")
    
    # Test on a buggy file
    result = analyze_verilog("golden_tests/test_01_missing_semicolon/buggy.v")
    
    print(f"File: {result['file']}")
    print(f"Success: {result['success']}")
    print(f"\nError Summary:")
    print(f"  Total: {result['error_summary']['total']}")
    print(f"  By Type: {result['error_summary']['by_type']}")
    
    if result['errors']:
        print("\nDetailed Errors:")
        for error in result['errors']:
            print(f"\n  Line {error['line']}: [{error['type']}]")
            print(f"    Message: {error['message']}")
            if 'source_code' in error:
                print(f"    Code: {error['source_code']}")