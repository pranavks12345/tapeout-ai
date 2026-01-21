"""
Yosys Synthesis Parser - Production Grade

Handles:
- Synthesis errors (structural issues)
- Module instantiation errors
- Port connection errors
- Type mismatches
- Elaboration errors
- Extract synthesis statistics

Author: Pranav
Date: January 21, 2026
"""

import subprocess
import re
import tempfile
from typing import List, Dict, Optional
from dataclasses import dataclass
from pathlib import Path


@dataclass
class YosysIssue:
    """Structured Yosys issue"""
    file: str
    line: Optional[int]
    severity: str  # ERROR, WARNING
    category: str  # Our taxonomy
    message: str
    
    def to_dict(self) -> Dict:
        return {
            'file': self.file,
            'line': self.line,
            'type': self.category,
            'severity': self.severity,
            'message': self.message
        }


class YosysParser:
    """Production-grade Yosys synthesis parser"""
    
    # Error classification patterns
    ERROR_PATTERNS = {
        'MODULE_NOT_FOUND': [
            r"Module `(\w+)' not found",
            r"Cannot find module `(\w+)'",
            r"Instantiation of unknown module"
        ],
        'PORT_ERROR': [
            r"Port `(\w+)' not found",
            r"No port named `(\w+)'",
            r"Port connection mismatch"
        ],
        'WIDTH_MISMATCH': [
            r"Width mismatch",
            r"size mismatch",
            r"different widths"
        ],
        'SYNTAX': [
            r"syntax error",
            r"Parse error",
            r"unexpected token"
        ],
        'UNDEFINED_SIGNAL': [
            r"signal `(\w+)' is not defined",
            r"Unknown identifier"
        ],
        'TYPE_ERROR': [
            r"type mismatch",
            r"incompatible types"
        ]
    }
    
    def __init__(self):
        """Initialize parser"""
        self.yosys_path = self._find_yosys()
    
    def _find_yosys(self) -> str:
        """Find yosys executable"""
        try:
            result = subprocess.run(['which', 'yosys'], 
                                  capture_output=True, text=True, check=True)
            return result.stdout.strip()
        except:
            return 'yosys'
    
    def analyze_verilog_synthesis(self, verilog_file: str, top_module: Optional[str] = None) -> Dict:
        """
        Run full Yosys synthesis analysis
        
        Args:
            verilog_file: Path to Verilog file
            top_module: Optional top module name
        
        Returns:
            Comprehensive synthesis results
        """
        
        # Auto-detect top module if not provided
        if not top_module:
            top_module = self._detect_top_module(verilog_file)
        
        # Create Yosys script
        script = self._generate_yosys_script(verilog_file, top_module)
        
        # Write to temp file
        with tempfile.NamedTemporaryFile(mode='w', suffix='.ys', delete=False) as f:
            f.write(script)
            script_file = f.name
        
        try:
            # Run Yosys
            result = subprocess.run(
                [self.yosys_path, '-s', script_file],
                capture_output=True,
                text=True,
                timeout=60
            )
            
            # Parse output
            issues = self._parse_output(result.stdout + result.stderr, verilog_file)
            stats = self._extract_stats(result.stdout)
            
            # Check for errors
            errors = [i for i in issues if i.severity == 'ERROR']
            warnings = [i for i in issues if i.severity == 'WARNING']
            
            success = (result.returncode == 0 and len(errors) == 0)
            
            return {
                'success': success,
                'errors': [e.to_dict() for e in errors],
                'warnings': [w.to_dict() for w in warnings],
                'all_issues': [i.to_dict() for i in issues],
                'stats': stats,
                'top_module': top_module,
                'raw_output': result.stdout + result.stderr
            }
            
        except subprocess.TimeoutExpired:
            return {
                'success': False,
                'errors': [{'message': 'Yosys synthesis timeout (60s)', 'type': 'TIMEOUT', 'line': 0}],
                'warnings': [],
                'all_issues': [],
                'stats': {},
                'raw_output': ''
            }
        except FileNotFoundError:
            return {
                'success': False,
                'errors': [{'message': 'Yosys not found. Install: brew install yosys', 'type': 'TOOL_MISSING', 'line': 0}],
                'warnings': [],
                'all_issues': [],
                'stats': {},
                'raw_output': ''
            }
        finally:
            Path(script_file).unlink(missing_ok=True)
    
    def _detect_top_module(self, verilog_file: str) -> Optional[str]:
        """Auto-detect top module from file"""
        try:
            with open(verilog_file, 'r') as f:
                content = f.read()
            
            # Find first module declaration
            match = re.search(r'module\s+(\w+)', content)
            if match:
                return match.group(1)
        except:
            pass
        
        return None
    
    def _generate_yosys_script(self, verilog_file: str, top_module: Optional[str]) -> str:
        """Generate Yosys synthesis script"""
        
        script = f"""
# Read Verilog
read_verilog {verilog_file}

# Hierarchy check
"""
        
        if top_module:
            script += f"hierarchy -check -top {top_module}\n"
        else:
            script += "hierarchy -check -auto-top\n"
        
        script += """
# Process and optimize
proc
opt

# Technology mapping (generic)
techmap

# Final optimization
opt

# Statistics
stat

# Write output (for netlist)
write_verilog -noattr synth_output.v
"""
        
        return script
    
    def _parse_output(self, output: str, verilog_file: str) -> List[YosysIssue]:
        """Parse Yosys output for issues"""
        
        issues = []
        
        for line in output.split('\n'):
            if not line.strip():
                continue
            
            # Pattern 1: "ERROR: message at file:line"
            error_match = re.search(
                r'ERROR:\s+(.+?)\s+at\s+([^:]+):(\d+)',
                line
            )
            if error_match:
                message = error_match.group(1).strip()
                file = error_match.group(2)
                line_num = int(error_match.group(3))
                category = self._classify_error(message)
                
                issues.append(YosysIssue(
                    file=file,
                    line=line_num,
                    severity='ERROR',
                    category=category,
                    message=message
                ))
                continue
            
            # Pattern 2: "ERROR: message" (no location)
            if line.startswith('ERROR:'):
                message = line.replace('ERROR:', '').strip()
                category = self._classify_error(message)
                
                issues.append(YosysIssue(
                    file=verilog_file,
                    line=None,
                    severity='ERROR',
                    category=category,
                    message=message
                ))
                continue
            
            # Pattern 3: "Warning: message"
            if 'Warning:' in line:
                message = line.split('Warning:')[1].strip()
                category = self._classify_warning(message)
                
                issues.append(YosysIssue(
                    file=verilog_file,
                    line=None,
                    severity='WARNING',
                    category=category,
                    message=message
                ))
        
        return issues
    
    def _classify_error(self, message: str) -> str:
        """Classify error into our taxonomy"""
        
        msg_lower = message.lower()
        
        # Check each pattern category
        for category, patterns in self.ERROR_PATTERNS.items():
            for pattern in patterns:
                if re.search(pattern, message, re.IGNORECASE):
                    return category
        
        # Fallback classification by keywords
        if 'module' in msg_lower:
            return 'MODULE_ERROR'
        elif 'port' in msg_lower:
            return 'PORT_ERROR'
        elif 'width' in msg_lower or 'size' in msg_lower:
            return 'WIDTH_MISMATCH'
        elif 'syntax' in msg_lower:
            return 'SYNTAX'
        elif 'signal' in msg_lower or 'wire' in msg_lower or 'reg' in msg_lower:
            return 'UNDEFINED_SIGNAL'
        else:
            return 'SYNTHESIS_ERROR'
    
    def _classify_warning(self, message: str) -> str:
        """Classify warning"""
        
        msg_lower = message.lower()
        
        if 'unused' in msg_lower:
            return 'UNUSED'
        elif 'latch' in msg_lower:
            return 'LATCH'
        elif 'width' in msg_lower:
            return 'WIDTH_MISMATCH'
        else:
            return 'LINT'
    
    def _extract_stats(self, output: str) -> Dict:
        """Extract synthesis statistics"""
        
        stats = {
            'cells': 0,
            'wires': 0,
            'processes': 0,
            'cell_types': {}
        }
        
        # Look for statistics section
        in_stats_section = False
        
        for line in output.split('\n'):
            if 'Number of cells:' in line or 'Printing statistics' in line:
                in_stats_section = True
            
            if in_stats_section:
                # "Number of cells:     42"
                cells_match = re.search(r'Number of cells:\s+(\d+)', line)
                if cells_match:
                    stats['cells'] = int(cells_match.group(1))
                
                # "Number of wires:     56"
                wires_match = re.search(r'Number of wires:\s+(\d+)', line)
                if wires_match:
                    stats['wires'] = int(wires_match.group(1))
                
                # Cell type breakdown: "  $_DFF_P_    : 8"
                cell_type_match = re.search(r'\s+(\$?\w+)\s*:\s+(\d+)', line)
                if cell_type_match:
                    cell_type = cell_type_match.group(1)
                    count = int(cell_type_match.group(2))
                    stats['cell_types'][cell_type] = count
        
        return stats
    
    def get_error_summary(self, result: Dict) -> str:
        """Human-readable summary"""
        
        if result['success']:
            stats = result.get('stats', {})
            lines = ["✅ Synthesis successful"]
            if stats.get('cells'):
                lines.append(f"   Cells: {stats['cells']}")
            if stats.get('wires'):
                lines.append(f"   Wires: {stats['wires']}")
            return '\n'.join(lines)
        
        error_count = len(result['errors'])
        warning_count = len(result['warnings'])
        
        parts = []
        if error_count > 0:
            parts.append(f"{error_count} error(s)")
        if warning_count > 0:
            parts.append(f"{warning_count} warning(s)")
        
        return f"❌ Synthesis failed: {', '.join(parts)}"


# Convenience function
def analyze_verilog_synthesis(verilog_file: str, top_module: Optional[str] = None) -> Dict:
    """Main entry point for synthesis analysis"""
    parser = YosysParser()
    return parser.analyze_verilog_synthesis(verilog_file, top_module)


if __name__ == "__main__":
    import sys
    
    if len(sys.argv) < 2:
        print("Usage: python yosys_parser.py <verilog_file> [top_module]")
        sys.exit(1)
    
    verilog_file = sys.argv[1]
    top_module = sys.argv[2] if len(sys.argv) > 2 else None
    
    print(f"⚙️  Analyzing synthesis: {verilog_file}")
    if top_module:
        print(f"   Top module: {top_module}")
    print()
    
    result = analyze_verilog_synthesis(verilog_file, top_module)
    
    parser = YosysParser()
    print(parser.get_error_summary(result))
    
    if not result['success'] and result['all_issues']:
        print("\n📋 Issues:")
        for i, issue in enumerate(result['all_issues'][:10], 1):
            print(f"\n{i}. [{issue['severity']}] {issue['type']}")
            if issue.get('line'):
                print(f"   Line {issue['line']}: {issue['message']}")
            else:
                print(f"   {issue['message']}")
    
    if result['success'] and result['stats']['cell_types']:
        print("\n📊 Cell breakdown:")
        for cell_type, count in sorted(result['stats']['cell_types'].items(), 
                                      key=lambda x: -x[1])[:10]:
            print(f"   {cell_type}: {count}")