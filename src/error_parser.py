import subprocess
import re

def run_verilog(verilog_file):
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


def parse_errors(stderr):
    errors = []
    pattern = r'(.+?):(\d+): (.+)'
    
    for line in stderr.split('\n'):
        match = re.match(pattern, line)
        if match:
            message = match.group(3).strip()
            errors.append({
                "file": match.group(1),
                "line": int(match.group(2)),
                "message": message,
                "type": classify_error(message)
            })
    
    return errors


def classify_error(message):
    """
    Classify error type based on message
    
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
          "declared here as wire" in msg_lower or
          "wire in always" in msg_lower):
        return "TYPE_ERROR"
    
    # MODULE errors (typo, missing module, invalid instantiation)
    elif ("unknown module" in msg_lower or
          "invalid module" in msg_lower or
          "module type" in msg_lower):
        return "MODULE_ERROR"
    
    # WIDTH_MISMATCH errors
    elif "width" in msg_lower or "mismatch" in msg_lower:
        return "WIDTH_MISMATCH"
    
    else:
        return "UNKNOWN"


# Test
if __name__ == "__main__":
    print("Testing error_parser.py...\n")
    
    test_files = [
        ("test.v", "working code", True),
        ("buggy.v", "syntax error", False),
        ("buggy_undefined.v", "undefined signal", False),
    ]
    
    for filename, description, should_pass in test_files:
        print(f"=== Testing {filename} ({description}) ===")
        result = run_verilog(filename)
        print(f"Success: {result['success']}")
        print(f"Expected: {should_pass}")
        
        if result['stderr']:
            print(f"\nRaw stderr:\n{result['stderr']}")
            
            errors = parse_errors(result['stderr'])
            if errors:
                print(f"\nParsed errors:")
                for error in errors:
                    print(f"  File: {error['file']}")
                    print(f"  Line: {error['line']}")
                    print(f"  Message: {error['message']}")
                    print(f"  Type: {error['type']}")
        print("\n" + "="*50 + "\n")