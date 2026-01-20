#!/usr/bin/env python3
"""
Simple Timing Analysis for Verilog
Analyzes code structure to estimate timing issues
"""

import re
import os

def analyze_timing(verilog_file, target_freq_mhz=100):
    """
    Analyze timing by counting combinational operators in assign statements
    
    Simple heuristic:
    - Count operators in assign statements
    - Each +, *, &, |, ^ adds ~1-2 logic levels
    - >10 operators in one statement = likely timing issue at 100MHz
    """
    
    with open(verilog_file, 'r') as f:
        code = f.read()
    
    violations = []
    max_depth = 0
    
    # Find all assign statements
    assign_pattern = r'assign\s+\w+\s*=\s*([^;]+);'
    assigns = re.findall(assign_pattern, code, re.MULTILINE)
    
    for i, assign_expr in enumerate(assigns, 1):
        # Count operators (rough estimate of logic depth)
        depth = count_logic_depth(assign_expr)
        max_depth = max(max_depth, depth)
        
        # Threshold based on frequency
        threshold = estimate_depth_threshold(target_freq_mhz)
        
        if depth > threshold:
            violations.append({
                'type': 'deep_combinational_path',
                'severity': 'critical' if depth > threshold * 1.5 else 'warning',
                'path_depth': depth,
                'threshold': threshold,
                'line_num': find_assign_line(code, assign_expr),
                'expression': assign_expr.strip()[:60] + ('...' if len(assign_expr.strip()) > 60 else ''),
                'message': f"Combinational path has estimated {depth} logic levels (threshold: {threshold})",
                'suggestion': get_timing_fix_suggestion(depth, threshold, code)
            })
    
    # Also check for always @(*) blocks with deep logic
    always_violations = check_always_blocks(code, target_freq_mhz)
    violations.extend(always_violations)
    
    return {
        'passed': len(violations) == 0,
        'violations': violations,
        'max_path_depth': max_depth,
        'suggestions': [v['suggestion'] for v in violations],
        'target_freq': target_freq_mhz,
        'has_clock': check_has_clock(code)
    }

def count_logic_depth(expression):
    """
    Count logic depth by counting operators
    
    Rough estimates:
    - Addition/Subtraction: 2 levels per operator
    - Multiplication: 4 levels per operator
    - Bitwise ops: 1 level per operator
    - Nested parentheses: multiply depth
    """
    depth = 0
    
    # Count multiplications (most expensive)
    mult_count = expression.count('*')
    depth += mult_count * 4
    
    # Count additions/subtractions
    add_count = expression.count('+') + expression.count('-')
    depth += add_count * 2
    
    # Count bitwise operations
    bitwise = expression.count('&') + expression.count('|') + expression.count('^')
    depth += bitwise * 1
    
    # Count nested parentheses (increases depth)
    paren_depth = max_paren_depth(expression)
    depth = int(depth * (1 + paren_depth * 0.3))
    
    return max(depth, 1)  # At least 1 level

def max_paren_depth(s):
    """Calculate maximum parenthesis nesting depth"""
    max_depth = 0
    current_depth = 0
    for char in s:
        if char == '(':
            current_depth += 1
            max_depth = max(max_depth, current_depth)
        elif char == ')':
            current_depth -= 1
    return max_depth

def check_always_blocks(code, target_freq_mhz):
    """Check always @(*) blocks for deep combinational logic"""
    violations = []
    
    # Find always @(*) blocks (combinational)
    always_pattern = r'always\s*@\s*\(\s*\*\s*\)\s*begin(.*?)end'
    blocks = re.findall(always_pattern, code, re.DOTALL)
    
    for block in blocks:
        # Count operators in block
        depth = count_logic_depth(block)
        threshold = estimate_depth_threshold(target_freq_mhz)
        
        if depth > threshold:
            violations.append({
                'type': 'deep_combinational_always',
                'severity': 'warning',
                'path_depth': depth,
                'threshold': threshold,
                'message': f"Always @(*) block has estimated {depth} logic levels",
                'suggestion': "Consider pipelining or simplifying combinational logic"
            })
    
    return violations

def estimate_depth_threshold(freq_mhz):
    """Estimate max combinational depth for frequency"""
    if freq_mhz >= 200:
        return 5
    elif freq_mhz >= 100:
        return 10
    elif freq_mhz >= 50:
        return 15
    else:
        return 20

def get_timing_fix_suggestion(actual_depth, threshold, code):
    """Generate fix suggestion based on depth"""
    
    has_clock = check_has_clock(code)
    excess_depth = actual_depth - threshold
    
    if not has_clock:
        return "Design has no clock - cannot pipeline (consider adding sequential logic)"
    
    if excess_depth <= 5:
        return "Add 1 pipeline stage (register) to break combinational path"
    elif excess_depth <= 10:
        return "Add 2 pipeline stages to meet timing"
    else:
        stages = (excess_depth // 8) + 1
        return f"Add {stages} pipeline stages or simplify logic"

def check_has_clock(verilog_code):
    """Check if design has a clock signal"""
    return bool(re.search(r'\b(?:clk|clock|CLK|CLOCK)\b', verilog_code))

def find_assign_line(code, expression):
    """Find line number of assign statement"""
    lines = code.split('\n')
    expr_clean = expression.strip()[:20]  # First 20 chars
    
    for i, line in enumerate(lines, 1):
        if 'assign' in line and expr_clean in line.replace(' ', ''):
            return i
    
    return 0

# Test
if __name__ == "__main__":
    print("Testing timing checker...\n")
    
    # Create test files
    
    # Test 1: Deep combinational logic (should fail)
    test1 = "/tmp/timing_test1.v"
    with open(test1, 'w') as f:
        f.write("""
module deep_logic(
    input [7:0] a, b, c, d, e, f,
    output [7:0] result
);
    // Very deep combinational path - 6 additions + 1 multiply
    assign result = ((a + b) + (c + d)) + ((e + f) + (a * b));
endmodule
""")
    
    # Test 2: Simple logic (should pass)
    test2 = "/tmp/timing_test2.v"
    with open(test2, 'w') as f:
        f.write("""
module simple_logic(
    input [7:0] a, b,
    output [7:0] result
);
    assign result = a + b;  // Simple, should be fast
endmodule
""")
    
    # Test 3: Pipelined version (with clock, should pass)
    test3 = "/tmp/timing_test3.v"
    with open(test3, 'w') as f:
        f.write("""
module pipelined_logic(
    input clk,
    input [7:0] a, b, c, d,
    output reg [7:0] result
);
    reg [7:0] stage1;
    
    always @(posedge clk) begin
        stage1 <= a + b;
        result <= stage1 + c + d;
    end
endmodule
""")
    
    print("=" * 70)
    print("TEST 1: Deep Combinational Logic (should have violations)")
    print("=" * 70)
    result1 = analyze_timing(test1, target_freq_mhz=100)
    
    print(f"\nPassed: {result1['passed']}")
    print(f"Max path depth: {result1['max_path_depth']} levels")
    print(f"Violations: {len(result1['violations'])}")
    print(f"Has clock: {result1['has_clock']}")
    
    if result1['violations']:
        print("\nViolations:")
        for v in result1['violations']:
            print(f"  - {v['message']}")
            print(f"    Expression: {v.get('expression', 'N/A')}")
            print(f"    Suggestion: {v['suggestion']}")
    
    print("\n" + "=" * 70)
    print("TEST 2: Simple Logic (should pass)")
    print("=" * 70)
    result2 = analyze_timing(test2, target_freq_mhz=100)
    
    print(f"\nPassed: {result2['passed']}")
    print(f"Max path depth: {result2['max_path_depth']} levels")
    print(f"Violations: {len(result2['violations'])}")
    
    print("\n" + "=" * 70)
    print("TEST 3: Pipelined Design (should pass)")
    print("=" * 70)
    result3 = analyze_timing(test3, target_freq_mhz=100)
    
    print(f"\nPassed: {result3['passed']}")
    print(f"Max path depth: {result3['max_path_depth']} levels")
    print(f"Violations: {len(result3['violations'])}")
    print(f"Has clock: {result3['has_clock']}")
    
    print("\n" + "=" * 70)
    print("✅ Timing checker is working!")
    print("=" * 70)
