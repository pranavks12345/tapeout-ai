"""
Verilog Parser - Extract structure for Knowledge Graph
Parses Verilog files to extract modules, ports, and signals
"""

import re
from typing import List, Dict

def extract_modules(verilog_code: str) -> List[Dict]:
    """
    Extract all module definitions from Verilog code
    
    Returns:
        List of dicts with module info (name, line, ports, signals)
    """
    modules = []
    
    # Pattern: module name (ports...);
    # Note: This is simplified - real Verilog can be more complex
    module_pattern = r'module\s+(\w+)\s*\((.*?)\);'
    
    for match in re.finditer(module_pattern, verilog_code, re.DOTALL):
        module_name = match.group(1)
        ports_string = match.group(2)
        
        # Find line number where module starts
        line_num = verilog_code[:match.start()].count('\n') + 1
        
        # Parse ports from the port list
        ports = parse_ports(ports_string)
        
        # Find module body and parse internal signals
        module_body_pattern = rf'module\s+{re.escape(module_name)}\s*\(.*?\);(.*?)endmodule'
        body_match = re.search(module_body_pattern, verilog_code, re.DOTALL | re.IGNORECASE)
        
        signals = []
        if body_match:
            body = body_match.group(1)
            signals = parse_signals(body)
        
        modules.append({
            'name': module_name,
            'line': line_num,
            'ports': ports,
            'signals': signals
        })
    
    return modules


def parse_ports(ports_string: str) -> List[Dict]:
    """
    Parse port declarations from module port list
    
    Example: "input clk, input [7:0] data, output reg valid"
    
    Returns:
        List of port dicts with name, direction, width, type
    """
    ports = []
    
    # Remove comments and normalize whitespace
    ports_string = re.sub(r'//.*', '', ports_string)
    ports_string = re.sub(r'/\*.*?\*/', '', ports_string, flags=re.DOTALL)
    ports_string = re.sub(r'\s+', ' ', ports_string).strip()
    
    if not ports_string:
        return ports
    
    # Split by comma
    port_items = [p.strip() for p in ports_string.split(',')]
    
    current_direction = None
    current_type = 'wire'  # default
    
    for item in port_items:
        item = item.strip()
        if not item:
            continue
        
        # Check for direction keywords
        if 'input' in item:
            current_direction = 'input'
            item = item.replace('input', '').strip()
        elif 'output' in item:
            current_direction = 'output'
            item = item.replace('output', '').strip()
        elif 'inout' in item:
            current_direction = 'inout'
            item = item.replace('inout', '').strip()
        
        # Check for type
        if 'reg' in item:
            current_type = 'reg'
            item = item.replace('reg', '').strip()
        elif 'wire' in item:
            current_type = 'wire'
            item = item.replace('wire', '').strip()
        
        # Extract width if present: [7:0]
        width = 1
        width_match = re.search(r'\[(\d+):(\d+)\]', item)
        if width_match:
            high = int(width_match.group(1))
            low = int(width_match.group(2))
            width = high - low + 1
            item = re.sub(r'\[.*?\]', '', item).strip()
        
        # What remains should be the port name
        name = item.strip()
        
        if name and current_direction:
            ports.append({
                'name': name,
                'direction': current_direction,
                'width': width,
                'type': current_type
            })
    
    return ports


def parse_signals(module_body: str) -> List[Dict]:
    """
    Parse internal signal declarations (wire/reg)
    
    Example: "wire [7:0] temp; reg valid;"
    
    Returns:
        List of signal dicts with name, type, width
    """
    signals = []
    
    # Pattern for wire/reg declarations
    signal_pattern = r'(wire|reg)\s*(?:\[(\d+):(\d+)\])?\s*(\w+)\s*;'
    
    for match in re.finditer(signal_pattern, module_body):
        sig_type = match.group(1)
        name = match.group(4)
        
        # Extract width
        width = 1
        if match.group(2) and match.group(3):
            high = int(match.group(2))
            low = int(match.group(3))
            width = high - low + 1
        
        signals.append({
            'name': name,
            'type': sig_type,
            'width': width
        })
    
    return signals


# Test the parser
if __name__ == "__main__":
    print("Testing Verilog Parser...\n")
    
    # Test on one of your test cases
    test_file = 'golden_tests/test_02_undefined_signal/fixed.v'
    
    try:
        with open(test_file, 'r') as f:
            code = f.read()
        
        modules = extract_modules(code)
        
        print(f"Found {len(modules)} module(s):\n")
        
        for mod in modules:
            print(f"Module: {mod['name']} (line {mod['line']})")
            print(f"  Ports ({len(mod['ports'])}):")
            for port in mod['ports']:
                print(f"    {port['direction']} [{port['width']}-bit] {port['name']} ({port['type']})")
            
            if mod['signals']:
                print(f"  Internal Signals ({len(mod['signals'])}):")
                for sig in mod['signals']:
                    print(f"    {sig['type']} [{sig['width']}-bit] {sig['name']}")
            
            print()
        
        print("✅ Verilog parser test passed!")
        
    except FileNotFoundError:
        print(f"❌ Test file not found: {test_file}")
        print("Make sure you're running from the rtl-autopilot directory")
    except Exception as e:
        print(f"❌ Error: {e}")
