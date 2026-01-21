"""
RTL-Autopilot Verilog Parser v3 - Simple & Robust
Extracts structure for Knowledge Graph
"""

import re
from typing import List, Dict, Optional


def extract_modules(verilog_code: str) -> List[Dict]:
    """
    Extract all modules from Verilog code.
    
    Returns list of modules with:
    - name, line, parameters, ports, signals, assignments, instances
    """
    # Remove comments
    code = _remove_comments(verilog_code)
    
    modules = []
    
    # Split into module blocks
    # Find all 'module' and 'endmodule' positions
    module_blocks = _split_into_modules(code)
    
    for block, start_pos in module_blocks:
        module = _parse_single_module(block, verilog_code, start_pos)
        if module:
            modules.append(module)
    
    return modules


def _remove_comments(code: str) -> str:
    """Remove // and /* */ comments"""
    # Single line comments
    code = re.sub(r'//.*?$', '', code, flags=re.MULTILINE)
    # Multi-line comments
    code = re.sub(r'/\*.*?\*/', '', code, flags=re.DOTALL)
    return code


def _split_into_modules(code: str) -> List[tuple]:
    """Split code into individual module blocks"""
    blocks = []
    
    # Find module...endmodule pairs
    pattern = r'module\s+\w+.*?endmodule'
    
    for match in re.finditer(pattern, code, re.DOTALL):
        blocks.append((match.group(), match.start()))
    
    return blocks


def _parse_single_module(block: str, original_code: str, start_pos: int) -> Optional[Dict]:
    """Parse a single module block"""
    
    # Extract module name
    name_match = re.match(r'module\s+(\w+)', block)
    if not name_match:
        return None
    
    module_name = name_match.group(1)
    line_num = original_code[:start_pos].count('\n') + 1
    
    # Find header end (first semicolon after module declaration)
    header_match = re.search(r'module\s+\w+\s*(?:#\s*\([^)]*\))?\s*\([^)]*\)\s*;', block, re.DOTALL)
    if header_match:
        header = header_match.group()
        body = block[header_match.end():]
    else:
        # Simple module with no ports
        header = ""
        body = block
    
    # Parse components
    parameters = _parse_parameters(header, body)
    ports = _parse_ports(header, body)
    signals = _parse_signals(body, ports)
    assignments = _parse_assignments(body)
    instances = _parse_instances(body)
    always_blocks = _parse_always_blocks(body)
    
    return {
        'name': module_name,
        'line': line_num,
        'parameters': parameters,
        'ports': ports,
        'signals': signals,
        'assignments': assignments,
        'instances': instances,
        'always_blocks': always_blocks
    }


# ============================================================
# PARAMETER PARSING
# ============================================================

def _parse_parameters(header: str, body: str) -> List[Dict]:
    """Parse parameters from header and body"""
    params = []
    seen = set()
    
    # From header: #(parameter X = Y, ...)
    header_params = re.findall(r'parameter\s+(\w+)\s*=\s*([^,\)]+)', header)
    for name, value in header_params:
        if name not in seen:
            seen.add(name)
            params.append({'name': name, 'value': value.strip(), 'type': 'parameter'})
    
    # From body: parameter X = Y; or localparam X = Y;
    body_params = re.findall(r'(parameter|localparam)\s+(\w+)\s*=\s*([^;]+);', body)
    for ptype, name, value in body_params:
        if name not in seen:
            seen.add(name)
            params.append({'name': name, 'value': value.strip(), 'type': ptype.lower()})
    
    return params


# ============================================================
# PORT PARSING
# ============================================================

def _parse_ports(header: str, body: str) -> List[Dict]:
    """Parse ports from header and body"""
    ports = []
    seen = set()
    
    # Get port list from header
    port_list_match = re.search(r'\(\s*([^)]+)\s*\)\s*;', header, re.DOTALL)
    if port_list_match:
        port_list = port_list_match.group(1)
        ports.extend(_parse_port_list(port_list, seen))
    
    # Also check body for port declarations (non-ANSI style)
    ports.extend(_parse_port_declarations(body, seen))
    
    return ports


def _parse_port_list(port_list: str, seen: set) -> List[Dict]:
    """Parse ANSI-style port list"""
    ports = []
    
    # Current state
    direction = None
    sig_type = 'wire'
    width = 1
    width_expr = None
    signed = False
    
    # Split by comma, respecting brackets
    items = _smart_split(port_list, ',')
    
    for item in items:
        item = item.strip()
        if not item:
            continue
        
        # Check for direction keyword
        dir_match = re.match(r'(input|output|inout)\s*(.*)', item, re.IGNORECASE)
        if dir_match:
            direction = dir_match.group(1).lower()
            item = dir_match.group(2).strip()
            # Reset type for new direction group
            sig_type = 'wire'
            width = 1
            width_expr = None
            signed = False
        
        # Check for reg/wire/logic
        type_match = re.match(r'(reg|wire|logic)\s*(.*)', item, re.IGNORECASE)
        if type_match:
            sig_type = type_match.group(1).lower()
            item = type_match.group(2).strip()
        
        # Check for signed
        signed_match = re.match(r'signed\s*(.*)', item, re.IGNORECASE)
        if signed_match:
            signed = True
            item = signed_match.group(1).strip()
        
        # Check for width [X:Y]
        width_match = re.match(r'\[\s*([^\]]+)\s*\]\s*(.*)', item)
        if width_match:
            width_expr = width_match.group(1).strip()
            width = _parse_width(width_expr)
            item = width_match.group(2).strip()
        
        # What's left should be name(s)
        names = [n.strip() for n in item.split(',')]
        for name in names:
            # Clean any remaining brackets
            name = re.sub(r'\[.*?\]', '', name).strip()
            if name and _is_identifier(name) and name not in seen and direction:
                seen.add(name)
                port = {
                    'name': name,
                    'direction': direction,
                    'type': sig_type,
                    'width': width,
                    'signed': signed
                }
                if width == 0 and width_expr:
                    port['width_expr'] = width_expr
                ports.append(port)
    
    return ports


def _parse_port_declarations(body: str, seen: set) -> List[Dict]:
    """Parse non-ANSI port declarations from body"""
    ports = []
    
    # Pattern: input/output/inout [reg|wire] [signed] [width] name, name, ...;
    pattern = r'(input|output|inout)\s+(reg|wire|logic\s+)?(signed\s+)?(\[[^\]]+\]\s*)?([^;]+);'
    
    for match in re.finditer(pattern, body, re.IGNORECASE):
        direction = match.group(1).lower()
        sig_type = (match.group(2) or 'wire').strip().lower()
        signed = match.group(3) is not None
        width_str = match.group(4)
        names_str = match.group(5)
        
        if width_str:
            width_expr = width_str.strip('[] \t')
            width = _parse_width(width_expr)
        else:
            width = 1
            width_expr = None
        
        for name in names_str.split(','):
            name = re.sub(r'\[.*?\]', '', name).strip()
            if name and _is_identifier(name) and name not in seen:
                seen.add(name)
                port = {
                    'name': name,
                    'direction': direction,
                    'type': sig_type,
                    'width': width,
                    'signed': signed
                }
                if width == 0 and width_expr:
                    port['width_expr'] = width_expr
                ports.append(port)
    
    return ports


# ============================================================
# SIGNAL PARSING
# ============================================================

def _parse_signals(body: str, ports: List[Dict]) -> List[Dict]:
    """Parse internal signal declarations (not ports)"""
    signals = []
    port_names = {p['name'] for p in ports}
    seen = set()
    
    # Pattern: wire/reg/logic [signed] [width] name, name, ...;
    # Must NOT be preceded by input/output/inout
    pattern = r'(?<!\w)(wire|reg|logic)\s+(signed\s+)?(\[[^\]]+\]\s*)?([^;]+);'
    
    for match in re.finditer(pattern, body, re.IGNORECASE):
        # Check this isn't part of a port declaration
        prefix = body[max(0, match.start()-20):match.start()]
        if re.search(r'(input|output|inout)\s*$', prefix, re.IGNORECASE):
            continue
        
        sig_type = match.group(1).lower()
        signed = match.group(2) is not None
        width_str = match.group(3)
        names_str = match.group(4)
        
        if width_str:
            width_expr = width_str.strip('[] \t')
            width = _parse_width(width_expr)
        else:
            width = 1
            width_expr = None
        
        for part in names_str.split(','):
            part = part.strip()
            if not part:
                continue
            
            # Handle arrays: name [size]
            arr_match = re.match(r'(\w+)\s*(\[[^\]]+\])?', part)
            if arr_match:
                name = arr_match.group(1)
                array = arr_match.group(2)
                
                # Skip if it's a port or already seen
                if name in port_names or name in seen:
                    continue
                if not _is_identifier(name):
                    continue
                
                seen.add(name)
                sig = {
                    'name': name,
                    'type': sig_type,
                    'width': width,
                    'signed': signed
                }
                if width == 0 and width_expr:
                    sig['width_expr'] = width_expr
                if array:
                    sig['array'] = array
                signals.append(sig)
    
    # Integer declarations
    for match in re.finditer(r'integer\s+([^;]+);', body, re.IGNORECASE):
        for name in match.group(1).split(','):
            name = name.strip()
            if name and _is_identifier(name) and name not in seen and name not in port_names:
                seen.add(name)
                signals.append({
                    'name': name,
                    'type': 'integer',
                    'width': 32,
                    'signed': True
                })
    
    return signals


# ============================================================
# ASSIGNMENT PARSING
# ============================================================

def _parse_assignments(body: str) -> List[Dict]:
    """Parse assignments to understand signal connections"""
    assignments = []
    seen = set()
    
    # Continuous: assign target = expr;
    for match in re.finditer(r'assign\s+(\w+)\s*(?:\[[^\]]*\])?\s*=\s*([^;]+);', body):
        target = match.group(1)
        expr = match.group(2).strip()
        sources = _extract_signals(expr)
        
        key = (target, expr)
        if key not in seen:
            seen.add(key)
            assignments.append({
                'type': 'continuous',
                'target': target,
                'expression': expr,
                'sources': sources
            })
    
    # Non-blocking: target <= expr;
    for match in re.finditer(r'(\w+)\s*(?:\[[^\]]*\])?\s*<=\s*([^;]+);', body):
        target = match.group(1)
        expr = match.group(2).strip()
        
        if not _is_identifier(target):
            continue
        
        sources = _extract_signals(expr)
        
        key = (target, expr)
        if key not in seen:
            seen.add(key)
            assignments.append({
                'type': 'nonblocking',
                'target': target,
                'expression': expr,
                'sources': sources
            })
    
    return assignments


def _extract_signals(expr: str) -> List[str]:
    """Extract signal names from expression"""
    # Find identifiers
    idents = re.findall(r'\b([a-zA-Z_]\w*)\b', expr)
    
    # Filter out keywords and literals
    keywords = {
        'and', 'or', 'not', 'xor', 'nand', 'nor',
        'if', 'else', 'begin', 'end', 'case',
        'posedge', 'negedge'
    }
    
    signals = []
    for ident in idents:
        # Skip keywords
        if ident.lower() in keywords:
            continue
        # Skip things that look like literals (b0, b1, h0, hFF, etc)
        if re.match(r'^[bodh]\d*$', ident, re.IGNORECASE):
            continue
        # Skip pure numbers
        if ident.isdigit():
            continue
        signals.append(ident)
    
    return list(set(signals))


# ============================================================
# INSTANCE PARSING
# ============================================================

def _parse_instances(body: str) -> List[Dict]:
    """Parse module instantiations"""
    instances = []
    
    keywords = {
        'module', 'endmodule', 'input', 'output', 'inout',
        'wire', 'reg', 'logic', 'integer', 'assign', 'always',
        'initial', 'begin', 'end', 'if', 'else', 'case', 'for',
        'parameter', 'localparam', 'generate', 'endgenerate',
        'function', 'task', 'endfunction', 'endtask'
    }
    
    # Pattern with parameters: type #(...) name (...);
    pattern1 = r'(\w+)\s*#\s*\(([^)]*)\)\s*(\w+)\s*\(([^;]*)\)\s*;'
    for match in re.finditer(pattern1, body, re.DOTALL):
        mod_type = match.group(1)
        params = match.group(2)
        inst_name = match.group(3)
        conns = match.group(4)
        
        if mod_type.lower() in keywords or inst_name.lower() in keywords:
            continue
        
        instances.append({
            'module_type': mod_type,
            'instance_name': inst_name,
            'parameters': _parse_instance_params(params),
            'connections': _parse_instance_connections(conns)
        })
    
    # Pattern without parameters: type name (...);
    # Must not be preceded by # or common keywords
    pattern2 = r'(?<!#\s)(?<!\w)(\w+)\s+(\w+)\s*\(([^;]*)\)\s*;'
    for match in re.finditer(pattern2, body, re.DOTALL):
        mod_type = match.group(1)
        inst_name = match.group(2)
        conns = match.group(3)
        
        if mod_type.lower() in keywords or inst_name.lower() in keywords:
            continue
        
        # Check if already found with parameters
        already = any(i['instance_name'] == inst_name for i in instances)
        if already:
            continue
        
        instances.append({
            'module_type': mod_type,
            'instance_name': inst_name,
            'connections': _parse_instance_connections(conns)
        })
    
    return instances


def _parse_instance_params(params: str) -> List[Dict]:
    """Parse instance parameter overrides"""
    result = []
    
    # Named: .PARAM(value)
    for match in re.finditer(r'\.(\w+)\s*\(\s*([^)]*)\s*\)', params):
        result.append({
            'name': match.group(1),
            'value': match.group(2).strip()
        })
    
    return result


def _parse_instance_connections(conns: str) -> List[Dict]:
    """Parse instance port connections"""
    result = []
    
    # Named: .port(signal)
    named = list(re.finditer(r'\.(\w+)\s*\(\s*([^)]*)\s*\)', conns))
    if named:
        for match in named:
            result.append({
                'style': 'named',
                'port': match.group(1),
                'signal': match.group(2).strip()
            })
    else:
        # Positional
        signals = _smart_split(conns, ',')
        for i, sig in enumerate(signals):
            sig = sig.strip()
            if sig:
                result.append({
                    'style': 'positional',
                    'position': i,
                    'signal': sig
                })
    
    return result


# ============================================================
# ALWAYS BLOCK PARSING
# ============================================================

def _parse_always_blocks(body: str) -> List[Dict]:
    """Parse always blocks"""
    blocks = []
    
    pattern = r'always\s*@\s*\(([^)]+)\)'
    for match in re.finditer(pattern, body, re.IGNORECASE):
        sens = match.group(1).strip()
        
        info = {
            'sensitivity_raw': sens,
            'is_combinational': False,
            'is_sequential': False,
            'clock': None,
            'reset': None
        }
        
        if '*' in sens:
            info['is_combinational'] = True
        elif 'posedge' in sens.lower() or 'negedge' in sens.lower():
            info['is_sequential'] = True
            
            # Find clock
            clk_match = re.search(r'posedge\s+(\w+)', sens, re.IGNORECASE)
            if clk_match:
                info['clock'] = clk_match.group(1)
            
            # Find reset
            rst_match = re.search(r'negedge\s+(\w+)', sens, re.IGNORECASE)
            if rst_match:
                info['reset'] = rst_match.group(1)
        else:
            info['is_combinational'] = True
        
        blocks.append(info)
    
    return blocks


# ============================================================
# UTILITIES
# ============================================================

def _parse_width(width_str: str) -> int:
    """Parse [MSB:LSB] to integer width, 0 if parameterized"""
    if not width_str:
        return 1
    
    width_str = width_str.strip()
    
    # Numeric: 7:0 -> 8
    match = re.match(r'^(\d+)\s*:\s*(\d+)$', width_str)
    if match:
        return abs(int(match.group(1)) - int(match.group(2))) + 1
    
    # Parameterized: WIDTH-1:0 -> 0 (unknown)
    return 0


def _smart_split(text: str, delim: str) -> List[str]:
    """Split by delimiter, respecting brackets"""
    result = []
    current = ""
    depth = 0
    
    for ch in text:
        if ch in '([{':
            depth += 1
            current += ch
        elif ch in ')]}':
            depth -= 1
            current += ch
        elif ch == delim and depth == 0:
            result.append(current)
            current = ""
        else:
            current += ch
    
    if current:
        result.append(current)
    
    return result


def _is_identifier(name: str) -> bool:
    """Check if valid Verilog identifier"""
    if not name:
        return False
    if not re.match(r'^[a-zA-Z_]\w*$', name):
        return False
    
    keywords = {
        'always', 'and', 'assign', 'begin', 'buf', 'case', 'default',
        'else', 'end', 'endcase', 'endmodule', 'endfunction', 'for',
        'function', 'if', 'initial', 'inout', 'input', 'integer',
        'module', 'nand', 'negedge', 'nor', 'not', 'or', 'output',
        'parameter', 'posedge', 'reg', 'task', 'wire', 'while', 'xor',
        'localparam', 'generate', 'endgenerate', 'genvar', 'logic'
    }
    
    return name.lower() not in keywords


# ============================================================
# TEST
# ============================================================

if __name__ == "__main__":
    print("=" * 70)
    print("VERILOG PARSER v3 TEST")
    print("=" * 70)
    
    test_code = """
module counter #(
    parameter WIDTH = 8,
    parameter RESET_VAL = 0
)(
    input wire clk,
    input wire rst_n,
    input wire enable,
    input wire [WIDTH-1:0] load_val,
    input wire load,
    output reg [WIDTH-1:0] count,
    output wire overflow
);

    wire [WIDTH-1:0] next_count;
    reg [WIDTH-1:0] prev_count;
    integer i;
    
    assign next_count = count + 1'b1;
    assign overflow = (count == {WIDTH{1'b1}});
    
    always @(posedge clk or negedge rst_n) begin
        if (!rst_n) begin
            count <= RESET_VAL;
            prev_count <= RESET_VAL;
        end else if (load) begin
            count <= load_val;
            prev_count <= count;
        end else if (enable) begin
            count <= next_count;
            prev_count <= count;
        end
    end

endmodule

module top (
    input clk,
    input reset,
    output [7:0] result
);
    wire [7:0] cnt_out;
    wire ovf;
    
    counter #(
        .WIDTH(8),
        .RESET_VAL(0)
    ) u_counter (
        .clk(clk),
        .rst_n(~reset),
        .enable(1'b1),
        .load_val(8'h00),
        .load(1'b0),
        .count(cnt_out),
        .overflow(ovf)
    );
    
    assign result = cnt_out;
endmodule
"""
    
    modules = extract_modules(test_code)
    
    print(f"\nFound {len(modules)} module(s)\n")
    
    for mod in modules:
        print("=" * 50)
        print(f"MODULE: {mod['name']}")
        print("=" * 50)
        
        if mod['parameters']:
            print(f"\nParameters ({len(mod['parameters'])}):")
            for p in mod['parameters']:
                print(f"  {p['name']} = {p['value']}")
        
        if mod['ports']:
            print(f"\nPorts ({len(mod['ports'])}):")
            for p in mod['ports']:
                w = p.get('width_expr') or (f"{p['width']}-bit" if p['width'] > 0 else "?")
                print(f"  {p['direction']:6} {p['type']:4} [{w}] {p['name']}")
        
        if mod['signals']:
            print(f"\nSignals ({len(mod['signals'])}):")
            for s in mod['signals']:
                w = s.get('width_expr') or (f"{s['width']}-bit" if s['width'] > 0 else "?")
                print(f"  {s['type']:7} [{w}] {s['name']}")
        
        if mod['assignments']:
            print(f"\nAssignments ({len(mod['assignments'])}):")
            for a in mod['assignments'][:5]:
                print(f"  {a['target']} <- {', '.join(a['sources'][:4])}")
            if len(mod['assignments']) > 5:
                print(f"  ... and {len(mod['assignments']) - 5} more")
        
        if mod['instances']:
            print(f"\nInstances ({len(mod['instances'])}):")
            for inst in mod['instances']:
                print(f"  {inst['module_type']} {inst['instance_name']}")
                for c in inst['connections'][:3]:
                    if c['style'] == 'named':
                        print(f"    .{c['port']}({c['signal']})")
                if len(inst['connections']) > 3:
                    print(f"    ... +{len(inst['connections'])-3} more")
        
        if mod['always_blocks']:
            print(f"\nAlways blocks ({len(mod['always_blocks'])}):")
            for ab in mod['always_blocks']:
                if ab['is_sequential']:
                    print(f"  Sequential (clk={ab['clock']}, rst={ab['reset']})")
                else:
                    print(f"  Combinational")
        
        print()
    
    # Test with real file
    print("=" * 70)
    print("REAL FILE TEST")
    print("=" * 70)
    try:
        with open('golden_tests/test_02_undefined_signal/fixed.v') as f:
            code = f.read()
        mods = extract_modules(code)
        print(f"Parsed {len(mods)} module(s)")
        for m in mods:
            print(f"  {m['name']}: {len(m['ports'])} ports, {len(m['signals'])} signals")
        print("✅ PASSED")
    except Exception as e:
        print(f"❌ {e}")
    
    print("\n✅ ALL TESTS COMPLETE")