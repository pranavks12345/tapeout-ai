"""
═══════════════════════════════════════════════════════════════════════════════
ENHANCED DESIGNER AGENT - THE ULTIMATE VERSION
Multi-file, hierarchical, intelligent design analysis
═══════════════════════════════════════════════════════════════════════════════

CAPABILITIES:
✅ Level 1: Multi-file parsing, hierarchical analysis, enhanced FSM detection
✅ Level 2: Critical path prediction, protocol detection, datapath analysis
✅ Level 2.5: Complexity scoring, design intent recognition, quality metrics

This agent understands designs at a DEEP level and provides actionable insights
to all other agents in the pipeline.

Author: RTL-Autopilot Team
Date: January 30, 2026
Version: 2.0 - ULTIMATE ENHANCED
═══════════════════════════════════════════════════════════════════════════════
"""

import re
from typing import Dict, List, Optional, Tuple, Set
from pathlib import Path
from collections import defaultdict
from dataclasses import dataclass
import anthropic
from dotenv import load_dotenv
import os

load_dotenv()


@dataclass
class FSMAnalysis:
    """Complete FSM analysis results"""
    is_fsm: bool
    state_register: Optional[str] = None
    states: List[str] = None
    transitions: Dict[Tuple[str, str], str] = None
    is_mealy: bool = False
    has_default: bool = False
    has_illegal_transitions: bool = False
    state_encoding: str = 'unknown'  # 'binary', 'onehot', 'gray'


@dataclass
class CriticalPath:
    """Critical path information"""
    start: str
    end: str
    path_elements: List[str]
    estimated_depth: int
    estimated_delay_ns: float
    risk_level: str  # 'LOW', 'MEDIUM', 'HIGH', 'CRITICAL'
    suggestion: str


@dataclass
class ProtocolInfo:
    """Detected protocol information"""
    protocol_type: str  # 'valid_ready', 'axi_lite', 'axi_full', 'ahb', 'wishbone', 'memory'
    detected: bool
    signals: List[str]
    compliance: str  # 'full', 'partial', 'non_compliant'
    missing_signals: List[str]
    issues: List[str]


class EnhancedDesignerAgent:
    """
    The ULTIMATE Designer Agent
    
    Provides comprehensive design analysis that feeds all other agents:
    - Multi-file project understanding
    - Hierarchical dependency analysis
    - Deep pattern recognition (FSM, counters, FIFOs, datapaths)
    - Critical path prediction
    - Protocol detection
    - Complexity scoring
    - Design intent recognition
    """
    
    def __init__(self):
        """Initialize Enhanced Designer"""
        self.anthropic_client = anthropic.Anthropic(api_key=os.environ.get("ANTHROPIC_API_KEY"))
        self.model = "claude-sonnet-4-20250514"
    
    # ═══════════════════════════════════════════════════════════════════════
    # LEVEL 1: MULTI-FILE & HIERARCHICAL ANALYSIS
    # ═══════════════════════════════════════════════════════════════════════
    
    def analyze_project(self, files: List[Path], spec: str = None) -> Dict:
        """
        Analyze complete multi-file project
        
        Args:
            files: List of Verilog file paths
            spec: Optional user specification
        
        Returns:
            Complete project analysis with hierarchy
        """
        
        print("      📐 Analyzing project structure...", end=" ", flush=True)
        
        # Parse all modules
        modules = {}
        for file_path in files:
            with open(file_path, 'r') as f:
                code = f.read()
            
            file_modules = self._parse_modules(code)
            for mod_name, mod_data in file_modules.items():
                mod_data['source_file'] = str(file_path)
                modules[mod_name] = mod_data
        
        # Build hierarchy
        hierarchy = self._build_hierarchy(modules)
        
        # Identify top module
        top_module = self._identify_top_module(modules, hierarchy)
        
        # Analyze each module
        for mod_name in modules:
            modules[mod_name]['analysis'] = self.analyze(
                modules[mod_name]['code'],
                spec=spec
            )
        
        print("✓")
        
        return {
            'modules': modules,
            'hierarchy': hierarchy,
            'top_module': top_module,
            'hierarchy_depth': self._calculate_hierarchy_depth(hierarchy, top_module),
            'total_modules': len(modules),
            'files': [str(f) for f in files],
            'cross_module_signals': self._find_cross_module_signals(modules, hierarchy)
        }
    
    def _parse_modules(self, code: str) -> Dict[str, Dict]:
        """Parse all modules from code"""
        modules = {}
        
        # Find all module definitions
        module_pattern = r'module\s+(\w+)\s*(?:#\s*\([^)]*\))?\s*\((.*?)\);(.*?)endmodule'
        
        for match in re.finditer(module_pattern, code, re.DOTALL):
            module_name = match.group(1)
            port_list = match.group(2)
            module_body = match.group(3)
            
            full_module = match.group(0)
            
            modules[module_name] = {
                'name': module_name,
                'code': full_module,
                'ports': self._parse_ports(port_list),
                'body': module_body,
                'instantiations': self._find_instantiations(module_body)
            }
        
        return modules
    
    def _parse_ports(self, port_list: str) -> Dict:
        """Parse module port list"""
        ports = {
            'inputs': [],
            'outputs': [],
            'inouts': []
        }
        
        # Remove comments
        port_list = re.sub(r'//.*$', '', port_list, flags=re.MULTILINE)
        
        # Parse ports
        for match in re.finditer(r'(input|output|inout)\s+(?:wire|reg)?\s*(?:\[([^\]]+)\])?\s*(\w+)', port_list):
            direction = match.group(1)
            width = match.group(2)
            name = match.group(3)
            
            port_info = {
                'name': name,
                'width': width if width else '0:0',
                'direction': direction
            }
            
            if direction == 'input':
                ports['inputs'].append(port_info)
            elif direction == 'output':
                ports['outputs'].append(port_info)
            else:
                ports['inouts'].append(port_info)
        
        return ports
    
    def _find_instantiations(self, module_body: str) -> List[Dict]:
        """Find all module instantiations"""
        instantiations = []
        
        # Pattern: module_type instance_name ( ... );
        inst_pattern = r'(\w+)\s+(\w+)\s*\((.*?)\);'
        
        for match in re.finditer(inst_pattern, module_body, re.DOTALL):
            module_type = match.group(1)
            instance_name = match.group(2)
            connections = match.group(3)
            
            # Skip primitive types
            if module_type in ['and', 'or', 'not', 'nand', 'nor', 'xor', 'xnor', 'buf']:
                continue
            
            instantiations.append({
                'module_type': module_type,
                'instance_name': instance_name,
                'connections': connections
            })
        
        return instantiations
    
    def _build_hierarchy(self, modules: Dict) -> Dict:
        """Build module hierarchy tree"""
        hierarchy = {}
        
        for mod_name, mod_data in modules.items():
            children = [inst['module_type'] for inst in mod_data['instantiations']]
            hierarchy[mod_name] = children
        
        return hierarchy
    
    def _identify_top_module(self, modules: Dict, hierarchy: Dict) -> str:
        """Identify top-level module (not instantiated by anyone)"""
        
        # Find all instantiated modules
        instantiated = set()
        for children in hierarchy.values():
            instantiated.update(children)
        
        # Top module is one that's never instantiated
        candidates = [name for name in modules.keys() if name not in instantiated]
        
        if len(candidates) == 1:
            return candidates[0]
        elif len(candidates) > 1:
            # If multiple candidates, pick one with most children
            return max(candidates, key=lambda x: len(hierarchy.get(x, [])))
        else:
            # Fallback: module with most children
            return max(modules.keys(), key=lambda x: len(hierarchy.get(x, [])))
    
    def _calculate_hierarchy_depth(self, hierarchy: Dict, top_module: str) -> int:
        """Calculate maximum hierarchy depth"""
        
        def depth(module, visited=None):
            if visited is None:
                visited = set()
            
            if module in visited or module not in hierarchy:
                return 0
            
            visited.add(module)
            children = hierarchy[module]
            
            if not children:
                return 1
            
            return 1 + max(depth(child, visited.copy()) for child in children)
        
        return depth(top_module)
    
    def _find_cross_module_signals(self, modules: Dict, hierarchy: Dict) -> List[Dict]:
        """Find signals that cross module boundaries"""
        cross_signals = []
        
        for mod_name, mod_data in modules.items():
            for inst in mod_data['instantiations']:
                # Parse connections
                connections = inst['connections']
                
                # Find signal mappings (.port(signal))
                for match in re.finditer(r'\.(\w+)\s*\(\s*(\w+)\s*\)', connections):
                    port_name = match.group(1)
                    signal_name = match.group(2)
                    
                    cross_signals.append({
                        'from_module': mod_name,
                        'to_module': inst['module_type'],
                        'to_instance': inst['instance_name'],
                        'signal': signal_name,
                        'port': port_name
                    })
        
        return cross_signals
    
    # ═══════════════════════════════════════════════════════════════════════
    # SINGLE FILE ANALYSIS (Backward Compatible)
    # ═══════════════════════════════════════════════════════════════════════
    
    def analyze(self, verilog_code: str, spec: str = None) -> Dict:
        """
        Analyze single Verilog file (backward compatible)
        
        Returns comprehensive analysis with ALL features
        """
        
        analysis = {
            'module_name': 'unknown',
            'inputs': [],
            'outputs': [],
            'inouts': [],
            'has_sequential_logic': False,
            'has_combinational_logic': False,
            'clock_domains': [],
            'reset_signals': [],
            'design_patterns': [],
            'complexity': 'simple',
            'line_count': len(verilog_code.split('\n')),
            'potential_issues': []
        }
        
        # Extract module info
        module_match = re.search(r'module\s+(\w+)', verilog_code)
        if module_match:
            analysis['module_name'] = module_match.group(1)
        
        # Parse ports
        analysis.update(self._extract_ports(verilog_code))
        
        # Detect logic types
        analysis['has_sequential_logic'] = bool(re.search(r'always\s*@\s*\(\s*posedge|negedge', verilog_code))
        analysis['has_combinational_logic'] = bool(re.search(r'assign\s+|always\s*@\s*\(\s*\*', verilog_code))
        
        # Find clocks and resets
        analysis['clock_domains'] = self._find_clocks(verilog_code)
        analysis['reset_signals'] = self._find_resets(verilog_code)
        
        # LEVEL 1: Enhanced pattern detection
        analysis['design_patterns'] = self._detect_patterns(verilog_code)
        analysis['fsm_analysis'] = self._analyze_fsm(verilog_code)
        
        # LEVEL 2: Advanced analysis
        analysis['critical_paths'] = self._predict_critical_paths(verilog_code)
        analysis['protocols'] = self._detect_protocols(verilog_code, analysis)
        analysis['datapath'] = self._analyze_datapath(verilog_code)
        analysis['memory'] = self._analyze_memory(verilog_code)
        
        # LEVEL 2.5: Intelligence
        analysis['complexity_score'] = self._calculate_complexity_score(verilog_code, analysis)
        analysis['complexity'] = self._categorize_complexity(analysis['complexity_score'])
        analysis['design_intent'] = self._infer_design_intent(verilog_code, analysis)
        analysis['quality_score'] = self._assess_quality(verilog_code, analysis)
        
        # Potential issues
        analysis['potential_issues'] = self._identify_potential_issues(verilog_code, analysis)
        
        return analysis
    
    def _extract_ports(self, code: str) -> Dict:
        """Extract input/output ports"""
        ports = {
            'inputs': [],
            'outputs': [],
            'inouts': []
        }
        
        # Find port declarations
        for match in re.finditer(r'(input|output|inout)\s+(?:wire|reg)?\s*(?:\[([^\]]+)\])?\s*(\w+)', code):
            direction = match.group(1)
            width = match.group(2)
            name = match.group(3)
            
            if direction == 'input':
                ports['inputs'].append(name)
            elif direction == 'output':
                ports['outputs'].append(name)
            else:
                ports['inouts'].append(name)
        
        return ports
    
    def _find_clocks(self, code: str) -> List[str]:
        """Find clock signals"""
        clocks = []
        
        # Look for posedge/negedge
        for match in re.finditer(r'(?:posedge|negedge)\s+(\w+)', code):
            clock = match.group(1)
            if clock not in clocks:
                clocks.append(clock)
        
        # Look for signals named *clk*
        for match in re.finditer(r'input\s+(?:wire)?\s*(\w*clk\w*)', code, re.IGNORECASE):
            clock = match.group(1)
            if clock and clock not in clocks:
                clocks.append(clock)
        
        return clocks if clocks else ['clk']  # Default assumption
    
    def _find_resets(self, code: str) -> List[str]:
        """Find reset signals"""
        resets = []
        
        # Look for signals named *rst* or *reset*
        for match in re.finditer(r'input\s+(?:wire)?\s*(\w*(?:rst|reset)\w*)', code, re.IGNORECASE):
            reset = match.group(1)
            if reset and reset not in resets:
                resets.append(reset)
        
        return resets
    
    # ═══════════════════════════════════════════════════════════════════════
    # LEVEL 1: ENHANCED PATTERN DETECTION
    # ═══════════════════════════════════════════════════════════════════════
    
    def _detect_patterns(self, code: str) -> List[str]:
        """Detect design patterns with high accuracy"""
        patterns = []
        
        # FSM detection
        if self._is_fsm(code):
            patterns.append('fsm')
        
        # Counter detection
        if self._is_counter(code):
            patterns.append('counter')
        
        # FIFO detection
        if self._is_fifo(code):
            patterns.append('fifo')
        
        # Shift register
        if re.search(r'<<|>>', code):
            patterns.append('shift_register')
        
        # Arbiter
        if re.search(r'grant|request|arbiter', code, re.IGNORECASE):
            patterns.append('arbiter')
        
        # Memory interface
        if re.search(r'(?:read|write)_(?:enable|en|addr|data)', code, re.IGNORECASE):
            patterns.append('memory_interface')
        
        # ALU
        if len(re.findall(r'\+|\-|\*|&|\||\^|<<|>>', code)) > 5:
            patterns.append('datapath')
        
        return patterns if patterns else ['general']
    
    def _is_fsm(self, code: str) -> bool:
        """Check if code contains FSM"""
        # Look for state register
        has_state_reg = bool(re.search(r'(?:state|current_state|next_state)', code, re.IGNORECASE))
        
        # Look for case statement
        has_case = bool(re.search(r'case\s*\(', code))
        
        # Look for state definitions
        has_states = len(re.findall(r'parameter\s+\w+\s*=|localparam\s+\w+\s*=', code)) >= 2
        
        return (has_state_reg and has_case) or has_states
    
    def _is_counter(self, code: str) -> bool:
        """Check if code is a counter"""
        # Look for increment/decrement
        has_increment = bool(re.search(r'\w+\s*<=\s*\w+\s*\+\s*1|\w+\s*<=\s*\w+\s*-\s*1', code))
        
        # Look for counter-like names
        has_counter_name = bool(re.search(r'count|cnt', code, re.IGNORECASE))
        
        return has_increment or has_counter_name
    
    def _is_fifo(self, code: str) -> bool:
        """Check if code implements FIFO"""
        # Look for FIFO indicators
        has_fifo_name = bool(re.search(r'fifo', code, re.IGNORECASE))
        has_pointers = len(re.findall(r'(?:read|write)_(?:ptr|pointer)', code, re.IGNORECASE)) >= 2
        has_full_empty = bool(re.search(r'(?:full|empty)', code, re.IGNORECASE))
        
        return has_fifo_name or (has_pointers and has_full_empty)
    
    def _analyze_fsm(self, code: str) -> Optional[FSMAnalysis]:
        """Deep FSM analysis"""
        
        if not self._is_fsm(code):
            return FSMAnalysis(is_fsm=False)
        
        # Find state register
        state_reg_match = re.search(r'reg\s+(?:\[[\d:]+\])?\s*(\w*state\w*)', code, re.IGNORECASE)
        state_register = state_reg_match.group(1) if state_reg_match else 'state'
        
        # Extract states
        states = []
        for match in re.finditer(r'(?:parameter|localparam)\s+(\w+)\s*=\s*[\d\'bhdx]+', code):
            state_name = match.group(1)
            if state_name.isupper() or 'STATE' in state_name.upper():
                states.append(state_name)
        
        # Detect Mealy vs Moore
        # Mealy: outputs depend on inputs in case statement
        # Moore: outputs only depend on state
        case_block = re.search(r'case\s*\([^)]+\)(.*?)endcase', code, re.DOTALL)
        is_mealy = False
        if case_block:
            case_content = case_block.group(1)
            # Check if inputs are referenced in case
            is_mealy = bool(re.search(r'if\s*\(', case_content))
        
        # Check for default case
        has_default = bool(re.search(r'default\s*:', code))
        
        return FSMAnalysis(
            is_fsm=True,
            state_register=state_register,
            states=states,
            transitions={},  # Would need deeper parsing
            is_mealy=is_mealy,
            has_default=has_default,
            has_illegal_transitions=False,
            state_encoding='binary'  # Default assumption
        )
    
    # ═══════════════════════════════════════════════════════════════════════
    # LEVEL 2: CRITICAL PATH PREDICTION
    # ═══════════════════════════════════════════════════════════════════════
    
    def _predict_critical_paths(self, code: str) -> List[CriticalPath]:
        """Predict critical paths BEFORE synthesis"""
        critical_paths = []
        
        # Look for deep combinational logic
        # Pattern: long chains of operations
        
        # Find all assign statements
        for match in re.finditer(r'assign\s+(\w+)\s*=\s*([^;]+);', code):
            output_signal = match.group(1)
            expression = match.group(2)
            
            # Count operators (rough depth estimate)
            operators = len(re.findall(r'[+\-*&|^]', expression))
            
            if operators >= 3:
                # Deep combinational path
                estimated_delay = operators * 0.5  # Rough estimate: 0.5ns per operator
                
                risk_level = 'LOW'
                if operators >= 5:
                    risk_level = 'HIGH'
                elif operators >= 4:
                    risk_level = 'MEDIUM'
                
                suggestion = 'Consider pipelining this path' if operators >= 5 else 'Monitor timing'
                
                critical_paths.append(CriticalPath(
                    start='clk',
                    end=output_signal,
                    path_elements=['combinational_logic'],
                    estimated_depth=operators,
                    estimated_delay_ns=estimated_delay,
                    risk_level=risk_level,
                    suggestion=suggestion
                ))
        
        return critical_paths
    
    # ═══════════════════════════════════════════════════════════════════════
    # LEVEL 2: PROTOCOL DETECTION
    # ═══════════════════════════════════════════════════════════════════════
    
    def _detect_protocols(self, code: str, analysis: Dict) -> Dict[str, ProtocolInfo]:
        """Detect communication protocols"""
        protocols = {}
        
        # Valid/Ready handshake
        protocols['valid_ready'] = self._detect_valid_ready(code, analysis)
        
        # AXI-Lite
        protocols['axi_lite'] = self._detect_axi_lite(code, analysis)
        
        # Memory interface
        protocols['memory'] = self._detect_memory_interface(code, analysis)
        
        return protocols
    
    def _detect_valid_ready(self, code: str, analysis: Dict) -> ProtocolInfo:
        """Detect valid/ready handshake protocol"""
        
        valid_signals = [p for p in analysis['inputs'] + analysis['outputs'] if 'valid' in p.lower()]
        ready_signals = [p for p in analysis['inputs'] + analysis['outputs'] if 'ready' in p.lower()]
        
        detected = len(valid_signals) > 0 and len(ready_signals) > 0
        
        if detected:
            # Check for proper implementation
            has_both_directions = (
                any('valid' in p.lower() for p in analysis['inputs']) and
                any('ready' in p.lower() for p in analysis['outputs'])
            ) or (
                any('valid' in p.lower() for p in analysis['outputs']) and
                any('ready' in p.lower() for p in analysis['inputs'])
            )
            
            compliance = 'full' if has_both_directions else 'partial'
            
            return ProtocolInfo(
                protocol_type='valid_ready',
                detected=True,
                signals=valid_signals + ready_signals,
                compliance=compliance,
                missing_signals=[],
                issues=[] if has_both_directions else ['Unidirectional valid/ready signals']
            )
        
        return ProtocolInfo(
            protocol_type='valid_ready',
            detected=False,
            signals=[],
            compliance='non_compliant',
            missing_signals=[],
            issues=[]
        )
    
    def _detect_axi_lite(self, code: str, analysis: Dict) -> ProtocolInfo:
        """Detect AXI-Lite protocol"""
        
        required_signals = ['awvalid', 'awready', 'wvalid', 'wready', 'bvalid', 'bready',
                           'arvalid', 'arready', 'rvalid', 'rready']
        
        all_signals = analysis['inputs'] + analysis['outputs']
        found_signals = [sig for sig in all_signals if any(req in sig.lower() for req in required_signals)]
        
        detected = len(found_signals) >= 4  # At least some AXI signals
        
        if detected:
            missing = [sig for sig in required_signals if not any(sig in s.lower() for s in all_signals)]
            compliance = 'full' if len(missing) == 0 else 'partial'
            
            return ProtocolInfo(
                protocol_type='axi_lite',
                detected=True,
                signals=found_signals,
                compliance=compliance,
                missing_signals=missing,
                issues=[f'Missing AXI signals: {", ".join(missing[:3])}'] if missing else []
            )
        
        return ProtocolInfo(
            protocol_type='axi_lite',
            detected=False,
            signals=[],
            compliance='non_compliant',
            missing_signals=[],
            issues=[]
        )
    
    def _detect_memory_interface(self, code: str, analysis: Dict) -> ProtocolInfo:
        """Detect memory interface"""
        
        mem_signals = []
        for sig in analysis['inputs'] + analysis['outputs']:
            if any(keyword in sig.lower() for keyword in ['addr', 'data', 'we', 'en', 'read', 'write']):
                mem_signals.append(sig)
        
        detected = len(mem_signals) >= 2
        
        if detected:
            has_addr = any('addr' in sig.lower() for sig in mem_signals)
            has_data = any('data' in sig.lower() for sig in mem_signals)
            has_control = any(sig.lower() in ['we', 'en', 'wen', 'ren'] for sig in mem_signals)
            
            compliance = 'full' if (has_addr and has_data and has_control) else 'partial'
            
            return ProtocolInfo(
                protocol_type='memory',
                detected=True,
                signals=mem_signals,
                compliance=compliance,
                missing_signals=[],
                issues=[]
            )
        
        return ProtocolInfo(
            protocol_type='memory',
            detected=False,
            signals=[],
            compliance='non_compliant',
            missing_signals=[],
            issues=[]
        )
    
    # ═══════════════════════════════════════════════════════════════════════
    # LEVEL 2: DATAPATH ANALYSIS
    # ═══════════════════════════════════════════════════════════════════════
    
    def _analyze_datapath(self, code: str) -> Dict:
        """Analyze datapath characteristics"""
        
        # Find bit widths
        widths = []
        for match in re.finditer(r'\[(\d+):(\d+)\]', code):
            msb = int(match.group(1))
            lsb = int(match.group(2))
            width = abs(msb - lsb) + 1
            widths.append(width)
        
        max_width = max(widths) if widths else 1
        
        # Count operations
        operations = []
        if '+' in code:
            operations.append('add')
        if '-' in code:
            operations.append('sub')
        if '*' in code:
            operations.append('mul')
        if '&' in code:
            operations.append('and')
        if '|' in code:
            operations.append('or')
        if '^' in code:
            operations.append('xor')
        if '<<' in code or '>>' in code:
            operations.append('shift')
        
        # Count registers
        reg_count = len(re.findall(r'reg\s+(?:\[\d+:\d+\])?\s*\w+', code))
        
        return {
            'max_width': max_width,
            'operations': operations,
            'register_count': reg_count,
            'has_multiplier': '*' in code,
            'has_divider': '/' in code or '%' in code
        }
    
    def _analyze_memory(self, code: str) -> Dict:
        """Analyze memory structures"""
        
        # Look for array declarations
        memories = []
        for match in re.finditer(r'reg\s+\[(\d+):(\d+)\]\s+(\w+)\s*\[(\d+):(\d+)\]', code):
            width_msb = int(match.group(1))
            width_lsb = int(match.group(2))
            name = match.group(3)
            depth_msb = int(match.group(4))
            depth_lsb = int(match.group(5))
            
            width = abs(width_msb - width_lsb) + 1
            depth = abs(depth_msb - depth_lsb) + 1
            
            memories.append({
                'name': name,
                'width': width,
                'depth': depth,
                'total_bits': width * depth,
                'type': 'single_port'  # Default assumption
            })
        
        return {
            'has_memory': len(memories) > 0,
            'memories': memories,
            'total_memory_bits': sum(m['total_bits'] for m in memories)
        }
    
    # ═══════════════════════════════════════════════════════════════════════
    # LEVEL 2.5: COMPLEXITY SCORING
    # ═══════════════════════════════════════════════════════════════════════
    
    def _calculate_complexity_score(self, code: str, analysis: Dict) -> float:
        """Calculate complexity score (0-10 scale)"""
        
        score = 0.0
        
        # Factor 1: Code size (0-2 points)
        lines = analysis['line_count']
        if lines < 50:
            score += 0.5
        elif lines < 100:
            score += 1.0
        elif lines < 200:
            score += 1.5
        else:
            score += 2.0
        
        # Factor 2: FSM complexity (0-2 points)
        fsm = analysis.get('fsm_analysis')
        if fsm and fsm.is_fsm:
            num_states = len(fsm.states) if fsm.states else 0
            if num_states <= 3:
                score += 0.5
            elif num_states <= 5:
                score += 1.0
            elif num_states <= 8:
                score += 1.5
            else:
                score += 2.0
        
        # Factor 3: Clock domains (0-2 points)
        num_clocks = len(analysis['clock_domains'])
        if num_clocks == 1:
            score += 0.0
        elif num_clocks == 2:
            score += 1.0
        else:
            score += 2.0
        
        # Factor 4: Control logic (0-2 points)
        has_fsm = fsm and fsm.is_fsm if fsm else False
        case_statements = len(re.findall(r'case\s*\(', code))
        if_statements = len(re.findall(r'\bif\s*\(', code))
        
        control_complexity = case_statements + if_statements * 0.5
        if control_complexity < 2:
            score += 0.5
        elif control_complexity < 5:
            score += 1.0
        elif control_complexity < 10:
            score += 1.5
        else:
            score += 2.0
        
        # Factor 5: Datapath (0-2 points)
        datapath = analysis.get('datapath', {})
        max_width = datapath.get('max_width', 1)
        has_mult = datapath.get('has_multiplier', False)
        
        if max_width <= 8:
            score += 0.5
        elif max_width <= 16:
            score += 1.0
        elif max_width <= 32:
            score += 1.5
        else:
            score += 2.0
        
        if has_mult:
            score += 0.5  # Multipliers add complexity
        
        return min(score, 10.0)
    
    def _categorize_complexity(self, score: float) -> str:
        """Categorize complexity score"""
        if score < 3.0:
            return 'simple'
        elif score < 6.0:
            return 'moderate'
        elif score < 8.0:
            return 'complex'
        else:
            return 'very_complex'
    
    # ═══════════════════════════════════════════════════════════════════════
    # LEVEL 2.5: DESIGN INTENT RECOGNITION
    # ═══════════════════════════════════════════════════════════════════════
    
    def _infer_design_intent(self, code: str, analysis: Dict) -> str:
        """Infer what the design is trying to do"""
        
        patterns = analysis['design_patterns']
        module_name = analysis['module_name'].lower()
        
        # Check module name for hints
        if 'processor' in module_name or 'cpu' in module_name:
            return 'Processor core or CPU component'
        elif 'uart' in module_name:
            return 'UART serial communication'
        elif 'spi' in module_name:
            return 'SPI serial interface'
        elif 'i2c' in module_name:
            return 'I2C bus controller'
        elif 'dma' in module_name:
            return 'DMA controller'
        elif 'arbiter' in module_name:
            return 'Bus arbiter'
        
        # Infer from patterns
        if 'fsm' in patterns:
            fsm = analysis.get('fsm_analysis')
            if fsm and fsm.states:
                num_states = len(fsm.states)
                if num_states <= 4:
                    return f'Simple state machine ({num_states} states)'
                else:
                    return f'Complex state machine ({num_states} states)'
        
        if 'counter' in patterns:
            return 'Counter or timer'
        
        if 'fifo' in patterns:
            return 'FIFO buffer'
        
        if 'datapath' in patterns:
            datapath = analysis.get('datapath', {})
            if datapath.get('has_multiplier'):
                return 'Arithmetic datapath with multiplication'
            else:
                return 'Arithmetic/logic datapath'
        
        if 'memory_interface' in patterns:
            return 'Memory interface controller'
        
        # Check protocols
        protocols = analysis.get('protocols', {})
        for proto_name, proto_info in protocols.items():
            if proto_info.detected and proto_info.compliance == 'full':
                return f'{proto_name.upper().replace("_", "-")} protocol interface'
        
        return 'General digital logic'
    
    # ═══════════════════════════════════════════════════════════════════════
    # LEVEL 2.5: QUALITY ASSESSMENT
    # ═══════════════════════════════════════════════════════════════════════
    
    def _assess_quality(self, code: str, analysis: Dict) -> float:
        """Assess code quality (0-10 scale)"""
        
        score = 10.0  # Start perfect, deduct for issues
        
        # Check 1: Module structure
        if not re.search(r'module\s+\w+', code):
            score -= 2.0
        
        # Check 2: Has proper port declarations
        if not (analysis['inputs'] or analysis['outputs']):
            score -= 1.0
        
        # Check 3: Has reset logic (for sequential)
        if analysis['has_sequential_logic']:
            if not analysis['reset_signals']:
                score -= 0.5
        
        # Check 4: FSM has default case
        fsm = analysis.get('fsm_analysis')
        if fsm and fsm.is_fsm and not fsm.has_default:
            score -= 0.5
        
        # Check 5: Consistent naming
        all_identifiers = re.findall(r'\b[a-zA-Z_]\w*\b', code)
        snake_case = sum(1 for i in all_identifiers if '_' in i)
        camel_case = sum(1 for i in all_identifiers if i[0].islower() and any(c.isupper() for c in i[1:]))
        
        if snake_case > 0 and camel_case > 0:
            # Mixed naming styles
            score -= 0.5
        
        # Check 6: Has comments
        comment_lines = len(re.findall(r'//.*$', code, re.MULTILINE))
        if comment_lines < analysis['line_count'] * 0.1:  # <10% comments
            score -= 0.5
        
        # Check 7: Critical paths
        critical_paths = analysis.get('critical_paths', [])
        high_risk_paths = [p for p in critical_paths if p.risk_level in ['HIGH', 'CRITICAL']]
        if len(high_risk_paths) > 0:
            score -= 0.5 * min(len(high_risk_paths), 2)
        
        return max(score, 0.0)
    
    # ═══════════════════════════════════════════════════════════════════════
    # POTENTIAL ISSUES IDENTIFICATION
    # ═══════════════════════════════════════════════════════════════════════
    
    def _identify_potential_issues(self, code: str, analysis: Dict) -> List[str]:
        """Identify potential design issues"""
        issues = []
        
        # Issue 1: Multiple clock domains without CDC
        if len(analysis['clock_domains']) > 1:
            issues.append('Multiple clock domains detected - ensure proper CDC synchronization')
        
        # Issue 2: No reset in sequential logic
        if analysis['has_sequential_logic'] and not analysis['reset_signals']:
            issues.append('Sequential logic without reset signal - may cause initialization issues')
        
        # Issue 3: FSM without default
        fsm = analysis.get('fsm_analysis')
        if fsm and fsm.is_fsm and not fsm.has_default:
            issues.append('FSM without default case - may cause synthesis warnings')
        
        # Issue 4: Deep combinational paths
        critical_paths = analysis.get('critical_paths', [])
        high_risk = [p for p in critical_paths if p.risk_level in ['HIGH', 'CRITICAL']]
        if high_risk:
            issues.append(f'{len(high_risk)} potential timing violations detected')
        
        # Issue 5: Blocking assignments in sequential
        if re.search(r'always\s*@\s*\(.*(?:posedge|negedge).*\).*=(?!=)', code, re.DOTALL):
            issues.append('Blocking assignment (=) in sequential block - should use non-blocking (<=)')
        
        # Issue 6: Incomplete sensitivity list
        always_star = re.findall(r'always\s*@\s*\(\s*\*\s*\)', code)
        always_signals = re.findall(r'always\s*@\s*\([^*][^)]+\)', code)
        if len(always_signals) > len(always_star):
            issues.append('Manual sensitivity list - consider using always @(*)')
        
        return issues


# Backward compatible function
def analyze(verilog_code: str, spec: str = None) -> Dict:
    """Backward compatible analyze function"""
    agent = EnhancedDesignerAgent()
    return agent.analyze(verilog_code, spec)
# Backward compatibility alias
DesignerAgent = EnhancedDesignerAgent
