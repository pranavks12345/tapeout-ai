"""
Designer Agent - Analyzes Verilog code structure

This agent understands WHAT the code is trying to do before verification.
It provides context to other agents for smarter fixing.

Role:
- Parse structure (modules, ports, signals, always blocks)
- Detect design patterns (counter, FSM, FIFO, arbiter, pipeline, CDC)
- Assess complexity (simple/moderate/complex)
- Identify clock domains
- Spot potential issues before verification

Author: Pranav
Date: January 21, 2026
"""

from typing import Dict, List, Optional
import re
import sys
import os

# Add parent directory to path
sys.path.insert(0, os.path.join(os.path.dirname(__file__), '..'))

try:
    from src.verilog_parser import parse_verilog_file
    HAS_VERILOG_PARSER = True
except:
    HAS_VERILOG_PARSER = False


class DesignerAgent:
    """Analyzes Verilog code structure and design patterns"""
    
    def __init__(self):
        """Initialize Designer Agent"""
        
        # Design pattern detection keywords
        self.pattern_keywords = {
            'counter': ['count', 'counter', 'increment', 'decrement', '++', '--'],
            'fsm': ['state', 'next_state', 'STATE_', 'current_state', 'case'],
            'fifo': ['fifo', 'write_ptr', 'read_ptr', 'full', 'empty', 'wr_en', 'rd_en'],
            'arbiter': ['grant', 'request', 'req', 'gnt', 'priority', 'arbiter', 'rr'],
            'mux': ['mux', 'select', 'sel', '? :', 'case'],
            'decoder': ['decode', 'decoder', 'enable', 'en'],
            'register_file': ['regfile', 'registers', 'read_addr', 'write_addr', 'write_enable', 'we'],
            'pipeline': ['stage', 'pipeline', 'pipe', 'valid', 'ready', 'stall'],
            'memory': ['memory', 'mem', 'ram', 'rom', 'addr', 'data'],
            'cdc': ['async', 'sync', 'metastability', 'synchronizer', 'clock_domain']
        }
        
        # Complexity indicators
        self.complexity_indicators = {
            'simple': {
                'max_lines': 100,
                'max_modules': 1,
                'max_always_blocks': 3,
                'max_states': 5
            },
            'moderate': {
                'max_lines': 300,
                'max_modules': 3,
                'max_always_blocks': 8,
                'max_states': 15
            },
            # Anything beyond moderate = complex
        }
    
    def analyze(self, verilog_code: str, spec: Optional[str] = None) -> Dict:
        """
        Comprehensive analysis of Verilog code structure
        
        This is called ONCE at the start, before any verification.
        Results guide all other agents.
        
        Args:
            verilog_code: The Verilog code to analyze
            spec: Optional user-provided description
        
        Returns:
            Rich analysis dict with everything other agents need
        """
        
        # Basic metrics
        line_count = len(verilog_code.split('\n'))
        
        # Try structured parsing first (if parser available)
        parsed_structure = None
        if HAS_VERILOG_PARSER:
            try:
                temp_file = "/tmp/designer_analysis.v"
                with open(temp_file, 'w') as f:
                    f.write(verilog_code)
                parsed_structure = parse_verilog_file(temp_file)
            except Exception as e:
                # Parser failed, will use regex fallback
                parsed_structure = None
        
        # Build analysis (use parser if available, else regex)
        if parsed_structure:
            analysis = self._analyze_from_parser(parsed_structure, verilog_code)
        else:
            analysis = self._analyze_from_regex(verilog_code)
        
        # Add metadata
        analysis['line_count'] = line_count
        analysis['has_parser_data'] = parsed_structure is not None
        analysis['user_spec'] = spec
        
        # Enrich with pattern detection
        analysis['design_patterns'] = self._detect_patterns(verilog_code)
        analysis['complexity'] = self._assess_complexity(analysis, verilog_code)
        analysis['potential_issues'] = self._identify_issues(analysis, verilog_code)
        
        return analysis
    
    def _analyze_from_parser(self, parsed: Dict, code: str) -> Dict:
        """Analyze using structured parser output"""
        
        modules = parsed.get('modules', [])
        primary_module = modules[0] if modules else 'unknown'
        
        return {
            'success': True,
            'module_name': primary_module,
            'module_count': len(modules),
            'inputs': self._extract_ports(parsed, 'input'),
            'outputs': self._extract_ports(parsed, 'output'),
            'signals': parsed.get('signals', []),
            'parameters': parsed.get('parameters', []),
            'always_blocks': self._count_always_blocks(code),
            'has_sequential_logic': self._has_sequential(code),
            'has_combinational_logic': self._has_combinational(code),
            'clock_domains': self._detect_clocks(code),
            'reset_signals': self._detect_resets(code),
        }
    
    def _analyze_from_regex(self, code: str) -> Dict:
        """Fallback: analyze using regex patterns"""
        
        # Extract module name
        module_match = re.search(r'module\s+(\w+)', code)
        module_name = module_match.group(1) if module_match else 'unknown'
        
        # Count modules
        module_count = len(re.findall(r'module\s+\w+', code))
        
        # Extract ports
        inputs = re.findall(r'input\s+(?:\[\d+:\d+\]\s+)?(\w+)', code)
        outputs = re.findall(r'output\s+(?:reg\s+)?(?:\[\d+:\d+\]\s+)?(\w+)', code)
        
        # Detect clocks
        clocks = [m.group(1) for m in re.finditer(r'always\s*@\s*\(\s*posedge\s+(\w+)', code)]
        clocks.extend([m.group(1) for m in re.finditer(r'always\s*@\s*\(\s*negedge\s+(\w+)', code)])
        clocks = list(set(clocks))
        
        return {
            'success': True,
            'module_name': module_name,
            'module_count': module_count,
            'inputs': inputs,
            'outputs': outputs,
            'signals': re.findall(r'(?:wire|reg)\s+(?:\[\d+:\d+\]\s+)?(\w+)', code),
            'parameters': re.findall(r'parameter\s+(\w+)', code),
            'always_blocks': len(re.findall(r'always\s*@', code)),
            'has_sequential_logic': 'always @(posedge' in code or 'always @(negedge' in code,
            'has_combinational_logic': 'always @(*)' in code or 'assign' in code,
            'clock_domains': clocks,
            'reset_signals': self._detect_resets(code),
        }
    
    def _extract_ports(self, parsed: Dict, direction: str) -> List[str]:
        """Extract port names from parser output"""
        ports = parsed.get('ports', [])
        return [p['name'] for p in ports if p.get('direction') == direction]
    
    def _count_always_blocks(self, code: str) -> int:
        """Count always blocks"""
        return len(re.findall(r'always\s*@', code))
    
    def _has_sequential(self, code: str) -> bool:
        """Check if has sequential logic (clocked)"""
        return 'always @(posedge' in code or 'always @(negedge' in code
    
    def _has_combinational(self, code: str) -> bool:
        """Check if has combinational logic"""
        return 'always @(*)' in code or 'assign' in code or 'always @(' in code
    
    def _detect_clocks(self, code: str) -> List[str]:
        """Detect all clock signals"""
        clocks = []
        
        # Posedge clocks
        for match in re.finditer(r'always\s*@\s*\(\s*posedge\s+(\w+)', code):
            clocks.append(match.group(1))
        
        # Negedge clocks
        for match in re.finditer(r'always\s*@\s*\(\s*negedge\s+(\w+)', code):
            clocks.append(match.group(1))
        
        return list(set(clocks))
    
    def _detect_resets(self, code: str) -> List[str]:
        """Detect reset signals"""
        resets = []
        
        # Common reset names
        reset_patterns = [r'\brst\b', r'\breset\b', r'\brstn\b', r'\brst_n\b']
        
        for pattern in reset_patterns:
            matches = re.findall(pattern, code, re.IGNORECASE)
            resets.extend(matches)
        
        return list(set(resets))
    
    def _detect_patterns(self, code: str) -> List[str]:
        """
        Detect design patterns in the code
        
        This helps HealerAgent apply pattern-specific fixes
        """
        detected = []
        code_lower = code.lower()
        
        for pattern_name, keywords in self.pattern_keywords.items():
            # Check if multiple keywords from this pattern appear
            matches = sum(1 for kw in keywords if kw.lower() in code_lower)
            
            # Threshold: at least 2 keywords for a match
            if matches >= 2:
                detected.append(pattern_name)
        
        return detected
    
    def _assess_complexity(self, analysis: Dict, code: str) -> str:
        """
        Assess overall complexity: simple, moderate, or complex
        
        This influences model choice and prompting strategy
        """
        line_count = analysis.get('line_count', len(code.split('\n')))
        module_count = analysis.get('module_count', 1)
        always_blocks = analysis.get('always_blocks', 0)
        clock_domains = len(analysis.get('clock_domains', []))
        
        # Count FSM states if FSM pattern detected
        state_count = 0
        if 'fsm' in analysis.get('design_patterns', []):
            state_count = len(re.findall(r'STATE_\w+', code))
        
        # Simple: small, single module, few always blocks
        if (line_count <= self.complexity_indicators['simple']['max_lines'] and
            module_count <= self.complexity_indicators['simple']['max_modules'] and
            always_blocks <= self.complexity_indicators['simple']['max_always_blocks'] and
            (state_count == 0 or state_count <= self.complexity_indicators['simple']['max_states'])):
            return 'simple'
        
        # Moderate: medium size, few modules
        if (line_count <= self.complexity_indicators['moderate']['max_lines'] and
            module_count <= self.complexity_indicators['moderate']['max_modules'] and
            always_blocks <= self.complexity_indicators['moderate']['max_always_blocks'] and
            (state_count == 0 or state_count <= self.complexity_indicators['moderate']['max_states'])):
            return 'moderate'
        
        # Complex: everything else
        return 'complex'
    
    def _identify_issues(self, analysis: Dict, code: str) -> List[str]:
        """
        Identify potential issues BEFORE verification
        
        These are hints that help ReasonerAgent and HealerAgent
        """
        issues = []
        
        # Missing output declaration
        outputs = analysis.get('outputs', [])
        if analysis.get('has_sequential_logic') and outputs:
            for out in outputs:
                if f'output reg {out}' not in code and f'output reg [{out}' not in code:
                    # Sequential logic driving output without 'reg' keyword
                    if 'always @(posedge' in code:
                        issues.append(f"Output '{out}' driven by sequential logic but not declared as 'reg'")
        
        # Multiple clock domains without CDC
        clocks = analysis.get('clock_domains', [])
        if len(clocks) > 1 and 'cdc' not in analysis.get('design_patterns', []):
            issues.append(f"Multiple clock domains detected ({', '.join(clocks)}) - potential CDC issue")
        
        # No reset signal in sequential logic
        if analysis.get('has_sequential_logic') and not analysis.get('reset_signals'):
            issues.append("Sequential logic without reset signal - may cause simulation issues")
        
        # Blocking assignments in always @(posedge)
        if re.search(r'always\s*@\s*\(posedge.*?\n.*?=(?!=)', code, re.DOTALL):
            issues.append("Potential blocking assignment (=) in sequential block - should use non-blocking (<=)")
        
        # Very deep combinational logic (potential timing issue)
        if analysis.get('has_combinational_logic'):
            # Count operators in assign statements
            assigns = re.findall(r'assign.*?;', code, re.DOTALL)
            for assign in assigns:
                op_count = assign.count('+') + assign.count('-') + assign.count('*') + assign.count('&') + assign.count('|')
                if op_count > 10:
                    issues.append("Deep combinational logic detected (10+ operators) - potential timing violation")
        
        return issues
    
    def get_summary(self, analysis: Dict) -> str:
        """
        Get human-readable summary of analysis
        
        Used for logging and debugging
        """
        lines = [
            f"Module: {analysis.get('module_name', 'unknown')}",
            f"Type: {', '.join(analysis.get('design_patterns', ['general']))}",
            f"Complexity: {analysis.get('complexity', 'unknown')}",
            f"Lines: {analysis.get('line_count', 0)}",
            f"Inputs: {len(analysis.get('inputs', []))}",
            f"Outputs: {len(analysis.get('outputs', []))}",
            f"Clocks: {', '.join(analysis.get('clock_domains', ['none']))}",
        ]
        
        if analysis.get('potential_issues'):
            lines.append(f"Potential issues: {len(analysis['potential_issues'])}")
        
        return " | ".join(lines)


# Convenience function
def analyze_design(verilog_code: str, spec: Optional[str] = None) -> Dict:
    """Quick analysis function"""
    agent = DesignerAgent()
    return agent.analyze(verilog_code, spec)