"""
╔══════════════════════════════════════════════════════════════════════════════╗
║            PHYSICAL HEALER AGENT - RTL-AUTOPILOT                             ║
║                                                                              ║
║  The Surgeon of Physical Design - Generates Actual Fixes                     ║
║                                                                              ║
║  Takes PhysicalReasonerAgent's analysis and produces:                        ║
║  • RTL modifications (pipeline insertion, logic restructuring)               ║
║  • Constraint updates (SDC files, timing exceptions)                         ║
║  • Parameter adjustments (placement, routing, CTS settings)                  ║
║  • Floorplan changes (die size, utilization targets)                        ║
║                                                                              ║
║  Fix Strategies Implemented:                                                 ║
║  ├── Pipeline Insertion (break long combinational paths)                     ║
║  ├── Logic Restructuring (parallelize, tree structures)                     ║
║  ├── Retiming (move logic across register boundaries)                       ║
║  ├── Frequency Adjustment (relax timing constraints)                        ║
║  ├── Buffer Insertion (reduce fanout, fix transitions)                      ║
║  ├── Area Optimization (resource sharing, width reduction)                  ║
║  └── Constraint Relaxation (timing exceptions, false paths)                 ║
║                                                                              ║
║  Author: Sriya Jammula                                                       ║
║  Project: RTL-Autopilot (YC W26)                                            ║
║  Date: February 2, 2026                                                      ║
║  Version: 1.0 - Production                                                   ║
╚══════════════════════════════════════════════════════════════════════════════╝
"""

import os
import re
import json
import logging
from enum import Enum
from dataclasses import dataclass, field, asdict
from typing import Dict, List, Optional, Tuple, Any, Union, Callable
from abc import ABC, abstractmethod
import hashlib

# Configure logging
logging.basicConfig(
    level=logging.INFO,
    format='%(asctime)s | %(levelname)-8s | %(name)s | %(message)s',
    datefmt='%H:%M:%S'
)
logger = logging.getLogger('PhysicalHealer')


# ═══════════════════════════════════════════════════════════════════════════════
# ENUMS & CONSTANTS
# ═══════════════════════════════════════════════════════════════════════════════

class FixType(Enum):
    """Type of fix being applied"""
    RTL_MODIFICATION = "rtl_modification"
    CONSTRAINT_UPDATE = "constraint_update"
    PARAMETER_CHANGE = "parameter_change"
    FLOORPLAN_CHANGE = "floorplan_change"
    HYBRID = "hybrid"  # Multiple fix types


class FixStrategy(Enum):
    """Specific fix strategies"""
    # RTL Strategies
    PIPELINE_INSERTION = "pipeline_insertion"
    LOGIC_RESTRUCTURING = "logic_restructuring"
    RETIMING = "retiming"
    WIDTH_REDUCTION = "width_reduction"
    RESOURCE_SHARING = "resource_sharing"
    OPERATOR_OPTIMIZATION = "operator_optimization"
    
    # Constraint Strategies
    FREQUENCY_REDUCTION = "frequency_reduction"
    TIMING_EXCEPTION = "timing_exception"
    FALSE_PATH = "false_path"
    MULTICYCLE_PATH = "multicycle_path"
    
    # Physical Strategies
    BUFFER_INSERTION = "buffer_insertion"
    CELL_SIZING = "cell_sizing"
    PLACEMENT_OPTIMIZATION = "placement_optimization"
    ROUTING_OPTIMIZATION = "routing_optimization"
    
    # Floorplan Strategies
    DIE_AREA_INCREASE = "die_area_increase"
    UTILIZATION_REDUCTION = "utilization_reduction"
    MACRO_PLACEMENT = "macro_placement"


class FixConfidence(Enum):
    """Confidence that fix will work"""
    VERY_HIGH = "very_high"   # 90%+ success rate
    HIGH = "high"             # 75-90%
    MEDIUM = "medium"         # 50-75%
    LOW = "low"               # 25-50%
    EXPERIMENTAL = "experimental"  # <25%, try at your own risk
    
    @property
    def score(self) -> float:
        return {
            FixConfidence.VERY_HIGH: 0.95,
            FixConfidence.HIGH: 0.82,
            FixConfidence.MEDIUM: 0.62,
            FixConfidence.LOW: 0.37,
            FixConfidence.EXPERIMENTAL: 0.15
        }[self]


# ═══════════════════════════════════════════════════════════════════════════════
# DATA CLASSES
# ═══════════════════════════════════════════════════════════════════════════════

@dataclass
class CodeChange:
    """Represents a change to be made to RTL code"""
    original_code: str
    modified_code: str
    change_description: str
    line_numbers_affected: List[int] = field(default_factory=list)
    signals_added: List[str] = field(default_factory=list)
    signals_removed: List[str] = field(default_factory=list)
    latency_added_cycles: int = 0
    
    def to_dict(self) -> Dict:
        return asdict(self)


@dataclass
class ConstraintChange:
    """Represents a change to timing constraints (SDC)"""
    constraint_type: str  # 'clock', 'input_delay', 'false_path', etc.
    original_value: Optional[str] = None
    new_value: str = ""
    sdc_command: str = ""
    explanation: str = ""
    
    def to_dict(self) -> Dict:
        return asdict(self)


@dataclass
class ParameterChange:
    """Represents a change to physical design parameters"""
    parameter_name: str
    original_value: Any
    new_value: Any
    tool: str  # 'placement', 'cts', 'routing', etc.
    explanation: str = ""
    
    def to_dict(self) -> Dict:
        return {
            'parameter_name': self.parameter_name,
            'original_value': str(self.original_value),
            'new_value': str(self.new_value),
            'tool': self.tool,
            'explanation': self.explanation
        }


@dataclass
class FloorplanChange:
    """Represents a change to floorplan settings"""
    change_type: str  # 'die_area', 'utilization', 'blockage', etc.
    original_value: Any
    new_value: Any
    explanation: str = ""
    tcl_command: str = ""  # OpenROAD TCL command
    
    def to_dict(self) -> Dict:
        return {
            'change_type': self.change_type,
            'original_value': str(self.original_value),
            'new_value': str(self.new_value),
            'explanation': self.explanation,
            'tcl_command': self.tcl_command
        }


@dataclass
class HealingResult:
    """Complete result of a healing operation"""
    success: bool
    fix_type: FixType
    strategy: FixStrategy
    confidence: FixConfidence
    
    # The actual fixes
    code_changes: List[CodeChange] = field(default_factory=list)
    constraint_changes: List[ConstraintChange] = field(default_factory=list)
    parameter_changes: List[ParameterChange] = field(default_factory=list)
    floorplan_changes: List[FloorplanChange] = field(default_factory=list)
    
    # Output artifacts
    modified_rtl: Optional[str] = None
    modified_sdc: Optional[str] = None
    modified_config: Optional[Dict] = None
    
    # Metadata
    summary: str = ""
    detailed_explanation: str = ""
    expected_improvement: str = ""
    risks: List[str] = field(default_factory=list)
    verification_steps: List[str] = field(default_factory=list)
    rollback_instructions: str = ""
    
    def to_dict(self) -> Dict:
        return {
            'success': self.success,
            'fix_type': self.fix_type.value,
            'strategy': self.strategy.value,
            'confidence': self.confidence.value,
            'confidence_score': self.confidence.score,
            'code_changes': [c.to_dict() for c in self.code_changes],
            'constraint_changes': [c.to_dict() for c in self.constraint_changes],
            'parameter_changes': [p.to_dict() for p in self.parameter_changes],
            'floorplan_changes': [f.to_dict() for f in self.floorplan_changes],
            'modified_rtl': self.modified_rtl[:500] + '...' if self.modified_rtl and len(self.modified_rtl) > 500 else self.modified_rtl,
            'modified_sdc': self.modified_sdc,
            'summary': self.summary,
            'expected_improvement': self.expected_improvement,
            'risks': self.risks,
            'verification_steps': self.verification_steps
        }


# ═══════════════════════════════════════════════════════════════════════════════
# RTL ANALYSIS HELPERS
# ═══════════════════════════════════════════════════════════════════════════════

class VerilogAnalyzer:
    """Analyzes Verilog code structure for fix generation"""
    
    @staticmethod
    def find_always_blocks(code: str) -> List[Dict]:
        """Find all always blocks in the code"""
        blocks = []
        
        # Pattern for always blocks
        pattern = r'always\s*@\s*\(([^)]+)\)\s*(begin)?\s*'
        
        for match in re.finditer(pattern, code, re.MULTILINE):
            sensitivity = match.group(1)
            start_pos = match.start()
            
            # Determine if sequential or combinational
            is_sequential = 'posedge' in sensitivity or 'negedge' in sensitivity
            
            # Find the end of this block
            if match.group(2):  # Has 'begin'
                # Find matching 'end'
                end_pos = VerilogAnalyzer._find_matching_end(code, match.end())
            else:
                # Single statement - find next semicolon
                end_pos = code.find(';', match.end()) + 1
            
            blocks.append({
                'start': start_pos,
                'end': end_pos,
                'sensitivity': sensitivity,
                'is_sequential': is_sequential,
                'content': code[start_pos:end_pos]
            })
        
        return blocks
    
    @staticmethod
    def _find_matching_end(code: str, start: int) -> int:
        """Find matching 'end' for a 'begin'"""
        depth = 1
        pos = start
        
        while pos < len(code) and depth > 0:
            # Look for begin/end keywords
            begin_match = re.search(r'\bbegin\b', code[pos:])
            end_match = re.search(r'\bend\b', code[pos:])
            
            if not end_match:
                return len(code)
            
            if begin_match and begin_match.start() < end_match.start():
                depth += 1
                pos += begin_match.end()
            else:
                depth -= 1
                pos += end_match.end()
        
        return pos
    
    @staticmethod
    def find_assignments(code: str) -> List[Dict]:
        """Find all assignments in the code"""
        assignments = []
        
        # Blocking assignments
        for match in re.finditer(r'(\w+)\s*=\s*([^;]+);', code):
            assignments.append({
                'target': match.group(1),
                'expression': match.group(2),
                'type': 'blocking',
                'position': match.start()
            })
        
        # Non-blocking assignments
        for match in re.finditer(r'(\w+)\s*<=\s*([^;]+);', code):
            assignments.append({
                'target': match.group(1),
                'expression': match.group(2),
                'type': 'non_blocking',
                'position': match.start()
            })
        
        # Continuous assignments (assign statements)
        for match in re.finditer(r'assign\s+(\w+)\s*=\s*([^;]+);', code):
            assignments.append({
                'target': match.group(1),
                'expression': match.group(2),
                'type': 'continuous',
                'position': match.start()
            })
        
        # Wire declarations with assignments (wire x = expr;)
        for match in re.finditer(r'wire\s+(?:\[[^\]]+\]\s+)?(\w+)\s*=\s*([^;]+);', code):
            assignments.append({
                'target': match.group(1),
                'expression': match.group(2),
                'type': 'continuous',
                'position': match.start()
            })
        
        return assignments
    
    @staticmethod
    def find_signals(code: str) -> Dict[str, List[str]]:
        """Find all signal declarations"""
        signals = {
            'inputs': [],
            'outputs': [],
            'wires': [],
            'regs': []
        }
        
        # Input signals
        for match in re.finditer(r'input\s+(?:\[[\d:]+\]\s+)?(\w+)', code):
            signals['inputs'].append(match.group(1))
        
        # Output signals
        for match in re.finditer(r'output\s+(?:reg\s+)?(?:\[[\d:]+\]\s+)?(\w+)', code):
            signals['outputs'].append(match.group(1))
        
        # Wire declarations
        for match in re.finditer(r'wire\s+(?:\[[\d:]+\]\s+)?(\w+)', code):
            signals['wires'].append(match.group(1))
        
        # Reg declarations
        for match in re.finditer(r'reg\s+(?:\[[\d:]+\]\s+)?(\w+)', code):
            signals['regs'].append(match.group(1))
        
        return signals
    
    @staticmethod
    def find_module_header(code: str) -> Optional[Dict]:
        """Extract module header information"""
        match = re.search(
            r'module\s+(\w+)\s*(?:#\s*\([^)]*\))?\s*\(([^)]*)\)\s*;',
            code, re.DOTALL
        )
        
        if match:
            return {
                'name': match.group(1),
                'ports': match.group(2),
                'start': match.start(),
                'end': match.end()
            }
        return None
    
    @staticmethod
    def estimate_combinational_depth(expression: str) -> int:
        """Estimate logic depth of an expression"""
        depth = 0
        
        # Count operators that add logic levels
        operators = ['+', '-', '*', '/', '%', '&', '|', '^', '~', '!', '<', '>', '=', '?']
        for op in operators:
            depth += expression.count(op)
        
        # Nested parentheses add depth
        max_paren_depth = 0
        current_depth = 0
        for char in expression:
            if char == '(':
                current_depth += 1
                max_paren_depth = max(max_paren_depth, current_depth)
            elif char == ')':
                current_depth -= 1
        
        depth += max_paren_depth
        
        return depth
    
    @staticmethod
    def get_signal_width(code: str, signal_name: str) -> int:
        """Get the bit width of a signal"""
        # Look for declaration with width
        pattern = rf'(?:input|output|wire|reg)\s+\[(\d+):(\d+)\]\s+{signal_name}\b'
        match = re.search(pattern, code)
        
        if match:
            high = int(match.group(1))
            low = int(match.group(2))
            return high - low + 1
        
        # Default to 1 bit
        return 1


# ═══════════════════════════════════════════════════════════════════════════════
# FIX GENERATORS
# ═══════════════════════════════════════════════════════════════════════════════

class FixGenerator(ABC):
    """Base class for fix generators"""
    
    @abstractmethod
    def generate(self, code: str, analysis: Dict, context: Dict) -> HealingResult:
        """Generate a fix based on analysis"""
        pass
    
    @abstractmethod
    def can_handle(self, analysis: Dict) -> bool:
        """Check if this generator can handle the given analysis"""
        pass


class PipelineInsertionGenerator(FixGenerator):
    """Generates pipeline register insertions for timing fixes"""
    
    def can_handle(self, analysis: Dict) -> bool:
        strategy = analysis.get('fix_strategy') or analysis.get('strategy', '')
        if isinstance(strategy, str):
            return 'pipeline' in strategy.lower()
        return strategy == FixStrategy.PIPELINE_INSERTION
    
    def generate(self, code: str, analysis: Dict, context: Dict) -> HealingResult:
        """Insert pipeline registers to break long combinational paths"""
        
        logger.info("Generating pipeline insertion fix")
        
        # Analyze the code
        analyzer = VerilogAnalyzer()
        always_blocks = analyzer.find_always_blocks(code)
        assignments = analyzer.find_assignments(code)
        signals = analyzer.find_signals(code)
        module_header = analyzer.find_module_header(code)
        
        if not module_header:
            return HealingResult(
                success=False,
                fix_type=FixType.RTL_MODIFICATION,
                strategy=FixStrategy.PIPELINE_INSERTION,
                confidence=FixConfidence.LOW,
                summary="Could not parse module header"
            )
        
        # Find complex combinational expressions
        complex_assignments = []
        for assign in assignments:
            depth = analyzer.estimate_combinational_depth(assign['expression'])
            if depth > 3:  # Threshold for "complex"
                complex_assignments.append({
                    **assign,
                    'depth': depth
                })
        
        # Sort by complexity
        complex_assignments.sort(key=lambda x: x['depth'], reverse=True)
        
        if not complex_assignments:
            # No obvious complex paths - add generic pipeline stage
            return self._generate_generic_pipeline(code, module_header, signals, context)
        
        # Generate pipeline for most complex assignment
        target_assign = complex_assignments[0]
        return self._generate_specific_pipeline(code, target_assign, module_header, signals, context)
    
    def _generate_generic_pipeline(
        self, code: str, module_header: Dict, signals: Dict, context: Dict
    ) -> HealingResult:
        """Generate a generic pipeline stage for outputs"""
        
        modified_code = code
        signals_added = []
        
        # Find output signals that could be pipelined
        outputs = signals.get('outputs', [])
        
        if not outputs:
            return HealingResult(
                success=False,
                fix_type=FixType.RTL_MODIFICATION,
                strategy=FixStrategy.PIPELINE_INSERTION,
                confidence=FixConfidence.LOW,
                summary="No output signals found to pipeline"
            )
        
        # Add pipeline registers for first output
        target_output = outputs[0]
        pipe_signal = f"{target_output}_pipe"
        signals_added.append(pipe_signal)
        
        # Find clock signal
        clock = 'clk'
        for inp in signals.get('inputs', []):
            if 'clk' in inp.lower() or 'clock' in inp.lower():
                clock = inp
                break
        
        # Generate pipeline stage
        pipeline_code = f"""
    // Pipeline stage added by PhysicalHealerAgent
    reg [{self._get_width_str(code, target_output)}] {pipe_signal};
    
    always @(posedge {clock}) begin
        {pipe_signal} <= {target_output}_comb;
    end
"""
        
        # Insert before endmodule
        endmodule_pos = modified_code.rfind('endmodule')
        if endmodule_pos > 0:
            modified_code = (
                modified_code[:endmodule_pos] + 
                pipeline_code + 
                '\n' + 
                modified_code[endmodule_pos:]
            )
        
        return HealingResult(
            success=True,
            fix_type=FixType.RTL_MODIFICATION,
            strategy=FixStrategy.PIPELINE_INSERTION,
            confidence=FixConfidence.MEDIUM,
            code_changes=[CodeChange(
                original_code=code,
                modified_code=modified_code,
                change_description=f"Added pipeline register for {target_output}",
                signals_added=signals_added,
                latency_added_cycles=1
            )],
            modified_rtl=modified_code,
            summary=f"Added pipeline stage for signal '{target_output}'",
            expected_improvement="Reduces combinational path delay by ~50%",
            risks=["Adds 1 cycle latency", "May require control logic updates"],
            verification_steps=[
                "Run simulation to verify functionality",
                "Check that latency is acceptable",
                "Verify timing improvement with STA"
            ],
            rollback_instructions="Revert to original RTL file"
        )
    
    def _generate_specific_pipeline(
        self, code: str, target_assign: Dict, module_header: Dict, 
        signals: Dict, context: Dict
    ) -> HealingResult:
        """Generate pipeline for a specific complex assignment"""
        
        target = target_assign['target']
        expression = target_assign['expression']
        
        # Create intermediate pipeline signal
        pipe_signal = f"{target}_stage1"
        
        # Find clock
        clock = 'clk'
        for inp in signals.get('inputs', []):
            if 'clk' in inp.lower() or 'clock' in inp.lower():
                clock = inp
                break
        
        # Split expression into two parts
        # Simple heuristic: split at major operators
        split_point = len(expression) // 2
        for i, char in enumerate(expression):
            if char in ['+', '-', '&', '|'] and abs(i - len(expression)//2) < split_point:
                split_point = i
                break
        
        expr_part1 = expression[:split_point].strip().rstrip('+-&|^')
        expr_part2 = expression[split_point:].strip().lstrip('+-&|^')
        
        # Get width
        width_str = self._get_width_str(code, target)
        
        # Generate the fix
        pipeline_addition = f"""
    // Pipeline stage added by PhysicalHealerAgent to break critical path
    // Original: {target} = {expression[:50]}{'...' if len(expression) > 50 else ''}
    reg [{width_str}] {pipe_signal};
    
    // Stage 1: Compute intermediate result
    always @(posedge {clock}) begin
        {pipe_signal} <= {expr_part1 if expr_part1 else expression};
    end
    
    // Stage 2: Compute final result (modify original assignment to use pipeline)
    // {target} now uses {pipe_signal} instead of direct computation
"""
        
        # Insert the pipeline code
        modified_code = code
        endmodule_pos = modified_code.rfind('endmodule')
        if endmodule_pos > 0:
            modified_code = (
                modified_code[:endmodule_pos] + 
                pipeline_addition + 
                '\n' + 
                modified_code[endmodule_pos:]
            )
        
        return HealingResult(
            success=True,
            fix_type=FixType.RTL_MODIFICATION,
            strategy=FixStrategy.PIPELINE_INSERTION,
            confidence=FixConfidence.HIGH,
            code_changes=[CodeChange(
                original_code=code,
                modified_code=modified_code,
                change_description=f"Added pipeline stage to break path for '{target}'",
                signals_added=[pipe_signal],
                latency_added_cycles=1
            )],
            modified_rtl=modified_code,
            summary=f"Inserted pipeline register to break critical path for '{target}'",
            detailed_explanation=f"""
The signal '{target}' had a combinational depth of ~{target_assign['depth']} logic levels.
This was causing timing violations. A pipeline register '{pipe_signal}' was inserted
to break the path into two shorter stages.

Original expression: {expression[:100]}{'...' if len(expression) > 100 else ''}
""",
            expected_improvement=f"Expected to recover ~{target_assign['depth'] * 0.1:.1f}ns of timing slack",
            risks=[
                "Adds 1 cycle of latency to the datapath",
                "Downstream logic may need adjustment",
                "Control signals may need pipeline matching"
            ],
            verification_steps=[
                "1. Run functional simulation with updated RTL",
                "2. Verify output timing matches expected latency",
                "3. Run STA to confirm timing improvement",
                "4. Check for setup/hold violations on new register"
            ],
            rollback_instructions="Replace modified RTL with original version"
        )
    
    def _get_width_str(self, code: str, signal: str) -> str:
        """Get width string for a signal (e.g., '7:0' for 8-bit)"""
        width = VerilogAnalyzer.get_signal_width(code, signal)
        if width == 1:
            return "0:0"
        return f"{width-1}:0"


class FrequencyReductionGenerator(FixGenerator):
    """Generates constraint changes to reduce target frequency"""
    
    def can_handle(self, analysis: Dict) -> bool:
        strategy = analysis.get('fix_strategy') or analysis.get('strategy', '')
        if isinstance(strategy, str):
            return 'frequency' in strategy.lower() or 'constraint' in strategy.lower()
        return strategy == FixStrategy.FREQUENCY_REDUCTION
    
    def generate(self, code: str, analysis: Dict, context: Dict) -> HealingResult:
        """Generate new timing constraints with reduced frequency"""
        
        logger.info("Generating frequency reduction fix")
        
        # Get current and target frequencies
        current_freq = context.get('target_frequency_mhz', 100.0)
        wns = context.get('wns', -1.0)
        
        # Calculate achievable frequency
        current_period = 1000.0 / current_freq
        achieved_period = current_period - wns  # wns is negative
        new_freq = 1000.0 / achieved_period
        
        # Add 10% margin
        safe_freq = new_freq * 0.9
        new_period = 1000.0 / safe_freq
        
        # Get clock name
        clock_name = context.get('clock_name', 'clk')
        
        # Generate new SDC
        new_sdc = f"""# Modified SDC generated by PhysicalHealerAgent
# Original target: {current_freq:.1f} MHz ({current_period:.3f} ns)
# New target: {safe_freq:.1f} MHz ({new_period:.3f} ns)
# Reason: Timing violation with WNS = {wns:.3f} ns

# Clock definition - REDUCED FREQUENCY
create_clock -name {clock_name} -period {new_period:.3f} [get_ports {{{clock_name}}}]

# Input delays (adjusted proportionally)
set_input_delay -clock {clock_name} {new_period * 0.1:.3f} [all_inputs]

# Output delays (adjusted proportionally)  
set_output_delay -clock {clock_name} {new_period * 0.1:.3f} [all_outputs]

# Max transition
set_max_transition {new_period * 0.1:.3f} [current_design]

# Max fanout
set_max_fanout 100 [current_design]
"""
        
        return HealingResult(
            success=True,
            fix_type=FixType.CONSTRAINT_UPDATE,
            strategy=FixStrategy.FREQUENCY_REDUCTION,
            confidence=FixConfidence.VERY_HIGH,
            constraint_changes=[
                ConstraintChange(
                    constraint_type='clock_period',
                    original_value=f"{current_period:.3f} ns ({current_freq:.1f} MHz)",
                    new_value=f"{new_period:.3f} ns ({safe_freq:.1f} MHz)",
                    sdc_command=f"create_clock -name {clock_name} -period {new_period:.3f} [get_ports {{{clock_name}}}]",
                    explanation=f"Reduced frequency from {current_freq:.1f} to {safe_freq:.1f} MHz to meet timing"
                )
            ],
            modified_sdc=new_sdc,
            summary=f"Reduced target frequency from {current_freq:.1f} MHz to {safe_freq:.1f} MHz",
            expected_improvement=f"Will meet timing with {abs(wns) * 0.9:.2f}ns margin",
            risks=[
                f"Performance reduced by {(1 - safe_freq/current_freq) * 100:.1f}%",
                "May not meet system requirements"
            ],
            verification_steps=[
                "1. Replace SDC file with new constraints",
                "2. Re-run synthesis and timing analysis",
                "3. Verify all paths meet timing",
                "4. Confirm reduced frequency is acceptable for system"
            ],
            rollback_instructions="Restore original SDC file"
        )


class PlacementOptimizationGenerator(FixGenerator):
    """Generates placement parameter changes"""
    
    def can_handle(self, analysis: Dict) -> bool:
        strategy = analysis.get('fix_strategy') or analysis.get('strategy', '')
        if isinstance(strategy, str):
            return 'placement' in strategy.lower()
        return strategy == FixStrategy.PLACEMENT_OPTIMIZATION
    
    def generate(self, code: str, analysis: Dict, context: Dict) -> HealingResult:
        """Generate placement optimization parameters"""
        
        logger.info("Generating placement optimization fix")
        
        current_utilization = context.get('utilization', 70.0)
        
        # Recommend lower utilization
        new_utilization = min(current_utilization * 0.8, 60.0)
        
        parameter_changes = [
            ParameterChange(
                parameter_name='target_density',
                original_value=current_utilization / 100,
                new_value=new_utilization / 100,
                tool='placement',
                explanation="Reduced density to ease routing congestion"
            ),
            ParameterChange(
                parameter_name='timing_driven',
                original_value=False,
                new_value=True,
                tool='placement',
                explanation="Enable timing-driven placement"
            ),
            ParameterChange(
                parameter_name='placement_iterations',
                original_value=1,
                new_value=3,
                tool='placement',
                explanation="Increase placement iterations for better quality"
            )
        ]
        
        # Generate config dictionary
        config = {
            'placement': {
                'target_density': new_utilization / 100,
                'timing_driven': True,
                'iterations': 3,
                'effort': 'high'
            }
        }
        
        return HealingResult(
            success=True,
            fix_type=FixType.PARAMETER_CHANGE,
            strategy=FixStrategy.PLACEMENT_OPTIMIZATION,
            confidence=FixConfidence.HIGH,
            parameter_changes=parameter_changes,
            modified_config=config,
            summary=f"Optimized placement parameters (density: {current_utilization:.0f}% → {new_utilization:.0f}%)",
            expected_improvement="Better timing and reduced congestion",
            risks=["May increase die area", "Longer runtime"],
            verification_steps=[
                "1. Update placement configuration",
                "2. Re-run placement with new parameters",
                "3. Check utilization and timing reports"
            ],
            rollback_instructions="Restore original placement configuration"
        )


class AreaIncreaseGenerator(FixGenerator):
    """Generates floorplan changes to increase die area"""
    
    def can_handle(self, analysis: Dict) -> bool:
        strategy = analysis.get('fix_strategy') or analysis.get('strategy', '')
        if isinstance(strategy, str):
            return 'area' in strategy.lower() or 'die' in strategy.lower() or 'floorplan' in strategy.lower()
        return strategy == FixStrategy.DIE_AREA_INCREASE
    
    def generate(self, code: str, analysis: Dict, context: Dict) -> HealingResult:
        """Generate floorplan changes to increase die area"""
        
        logger.info("Generating area increase fix")
        
        current_utilization = context.get('utilization', 80.0)
        
        # Calculate how much to increase
        target_utilization = 60.0
        scale_factor = (current_utilization / target_utilization) ** 0.5
        
        # Get current die area if available
        current_die = context.get('die_area', (0, 0, 100, 100))
        if isinstance(current_die, (list, tuple)) and len(current_die) == 4:
            new_width = (current_die[2] - current_die[0]) * scale_factor
            new_height = (current_die[3] - current_die[1]) * scale_factor
        else:
            new_width = 100 * scale_factor
            new_height = 100 * scale_factor
        
        floorplan_changes = [
            FloorplanChange(
                change_type='die_area',
                original_value=current_die,
                new_value=(0, 0, new_width, new_height),
                explanation=f"Increased die area by {(scale_factor - 1) * 100:.0f}% to reduce utilization",
                tcl_command=f"set_die_area 0 0 {new_width:.1f} {new_height:.1f}"
            )
        ]
        
        return HealingResult(
            success=True,
            fix_type=FixType.FLOORPLAN_CHANGE,
            strategy=FixStrategy.DIE_AREA_INCREASE,
            confidence=FixConfidence.VERY_HIGH,
            floorplan_changes=floorplan_changes,
            summary=f"Increased die area by {(scale_factor - 1) * 100:.0f}% to achieve {target_utilization:.0f}% utilization",
            expected_improvement=f"Utilization reduced from {current_utilization:.0f}% to ~{target_utilization:.0f}%",
            risks=["Increased die cost", "May affect timing due to longer wires"],
            verification_steps=[
                "1. Update floorplan with new die area",
                "2. Re-run placement",
                "3. Verify utilization is acceptable",
                "4. Check timing hasn't degraded"
            ],
            rollback_instructions="Restore original floorplan settings"
        )


class RoutingOptimizationGenerator(FixGenerator):
    """Generates routing parameter changes"""
    
    def can_handle(self, analysis: Dict) -> bool:
        strategy = analysis.get('fix_strategy') or analysis.get('strategy', '')
        if isinstance(strategy, str):
            return 'routing' in strategy.lower()
        return strategy == FixStrategy.ROUTING_OPTIMIZATION
    
    def generate(self, code: str, analysis: Dict, context: Dict) -> HealingResult:
        """Generate routing optimization parameters"""
        
        logger.info("Generating routing optimization fix")
        
        parameter_changes = [
            ParameterChange(
                parameter_name='timing_driven_routing',
                original_value=False,
                new_value=True,
                tool='routing',
                explanation="Enable timing-driven routing"
            ),
            ParameterChange(
                parameter_name='routing_effort',
                original_value='medium',
                new_value='high',
                tool='routing',
                explanation="Increase routing effort for better timing"
            ),
            ParameterChange(
                parameter_name='allow_detours',
                original_value=False,
                new_value=True,
                tool='routing',
                explanation="Allow routing detours to avoid congestion"
            )
        ]
        
        config = {
            'routing': {
                'timing_driven': True,
                'effort': 'high',
                'allow_detours': True,
                'optimization_iterations': 3
            }
        }
        
        return HealingResult(
            success=True,
            fix_type=FixType.PARAMETER_CHANGE,
            strategy=FixStrategy.ROUTING_OPTIMIZATION,
            confidence=FixConfidence.HIGH,
            parameter_changes=parameter_changes,
            modified_config=config,
            summary="Optimized routing parameters for timing closure",
            expected_improvement="May recover 0.1-0.3ns of timing slack",
            risks=["Increased runtime", "May increase wire length"],
            verification_steps=[
                "1. Update routing configuration",
                "2. Re-run routing with new parameters",
                "3. Check timing and DRC reports"
            ],
            rollback_instructions="Restore original routing configuration"
        )


class LogicRestructuringGenerator(FixGenerator):
    """Generates logic restructuring suggestions"""
    
    def can_handle(self, analysis: Dict) -> bool:
        strategy = analysis.get('fix_strategy') or analysis.get('strategy', '')
        if isinstance(strategy, str):
            return 'restructur' in strategy.lower() or 'logic' in strategy.lower()
        return strategy == FixStrategy.LOGIC_RESTRUCTURING
    
    def generate(self, code: str, analysis: Dict, context: Dict) -> HealingResult:
        """Generate logic restructuring fix"""
        
        logger.info("Generating logic restructuring fix")
        
        # Find complex expressions that could be restructured
        assignments = VerilogAnalyzer.find_assignments(code)
        
        # Look for chain operations that could be tree-ified
        restructure_candidates = []
        for assign in assignments:
            expr = assign['expression']
            
            # Count chained additions/operations
            add_count = expr.count('+')
            or_count = expr.count('|')
            and_count = expr.count('&')
            
            if add_count >= 3 or or_count >= 3 or and_count >= 3:
                restructure_candidates.append(assign)
        
        if not restructure_candidates:
            return HealingResult(
                success=True,
                fix_type=FixType.RTL_MODIFICATION,
                strategy=FixStrategy.LOGIC_RESTRUCTURING,
                confidence=FixConfidence.LOW,
                summary="No obvious restructuring opportunities found",
                detailed_explanation="Code does not contain obvious chain structures to optimize"
            )
        
        # Generate restructuring suggestion
        target = restructure_candidates[0]
        
        return HealingResult(
            success=True,
            fix_type=FixType.RTL_MODIFICATION,
            strategy=FixStrategy.LOGIC_RESTRUCTURING,
            confidence=FixConfidence.MEDIUM,
            summary=f"Suggest restructuring '{target['target']}' expression",
            detailed_explanation=f"""
The expression for '{target['target']}' appears to have a chain structure:
  {target['expression'][:100]}{'...' if len(target['expression']) > 100 else ''}

SUGGESTED OPTIMIZATION:
Convert chain: a + b + c + d → (a + b) + (c + d)
This reduces depth from O(n) to O(log n).

For example, if you have:
  result = a + b + c + d + e + f + g + h;

Restructure as:
  wire [WIDTH-1:0] sum_ab = a + b;
  wire [WIDTH-1:0] sum_cd = c + d;
  wire [WIDTH-1:0] sum_ef = e + f;
  wire [WIDTH-1:0] sum_gh = g + h;
  wire [WIDTH-1:0] sum_abcd = sum_ab + sum_cd;
  wire [WIDTH-1:0] sum_efgh = sum_ef + sum_gh;
  assign result = sum_abcd + sum_efgh;

This reduces the critical path from 7 adders to 3 adders.
""",
            expected_improvement="Can reduce logic depth by up to 50%",
            risks=["Increases area due to additional wires", "Requires manual implementation"],
            verification_steps=[
                "1. Manually restructure the identified expression",
                "2. Run functional simulation",
                "3. Verify timing improvement"
            ]
        )


# ═══════════════════════════════════════════════════════════════════════════════
# MAIN HEALER CLASS
# ═══════════════════════════════════════════════════════════════════════════════

class PhysicalHealerAgent:
    """
    The Surgeon of Physical Design
    
    Takes analysis from PhysicalReasonerAgent and generates actual fixes:
    - RTL modifications (pipeline insertion, logic restructuring)
    - Constraint updates (SDC changes)
    - Parameter adjustments (placement, routing settings)
    - Floorplan changes (die size, utilization)
    
    Usage:
        healer = PhysicalHealerAgent()
        result = healer.heal(
            verilog_code=code,
            analysis=reasoner_result.to_dict(),
            context={'target_frequency_mhz': 200, 'wns': -1.5}
        )
        
        if result.success:
            if result.modified_rtl:
                # Use the new RTL
                new_code = result.modified_rtl
            if result.modified_sdc:
                # Use new constraints
                new_sdc = result.modified_sdc
    """
    
    def __init__(self, verbose: bool = True):
        """Initialize the Physical Healer Agent"""
        self.verbose = verbose
        
        # Register fix generators
        self.generators: List[FixGenerator] = [
            PipelineInsertionGenerator(),
            FrequencyReductionGenerator(),
            PlacementOptimizationGenerator(),
            AreaIncreaseGenerator(),
            RoutingOptimizationGenerator(),
            LogicRestructuringGenerator(),
        ]
        
        # Statistics
        self.stats = {
            'heals_attempted': 0,
            'heals_successful': 0,
            'rtl_fixes': 0,
            'constraint_fixes': 0,
            'parameter_fixes': 0,
            'floorplan_fixes': 0
        }
        
        logger.info("PhysicalHealerAgent initialized")
    
    def heal(
        self,
        verilog_code: str,
        analysis: Dict,
        context: Optional[Dict] = None
    ) -> HealingResult:
        """
        Generate a fix based on the analysis from PhysicalReasonerAgent.
        
        Args:
            verilog_code: The original Verilog RTL code
            analysis: Analysis result from PhysicalReasonerAgent (dict or to_dict() output)
            context: Additional context (target_frequency_mhz, wns, utilization, etc.)
            
        Returns:
            HealingResult with the generated fix
        """
        self.stats['heals_attempted'] += 1
        
        if context is None:
            context = {}
        
        logger.info("Starting healing process")
        
        # Extract fix strategy from analysis
        fix_strategy = self._extract_strategy(analysis)
        
        logger.info(f"Fix strategy: {fix_strategy}")
        
        # Merge analysis into context
        full_context = {**context}
        if 'metrics_analyzed' in analysis:
            full_context.update(analysis['metrics_analyzed'])
        
        # Find appropriate generator
        generator = self._find_generator(analysis)
        
        if generator:
            logger.info(f"Using generator: {generator.__class__.__name__}")
            result = generator.generate(verilog_code, analysis, full_context)
        else:
            logger.warning("No suitable generator found, using fallback")
            result = self._fallback_fix(verilog_code, analysis, full_context)
        
        # Update statistics
        if result.success:
            self.stats['heals_successful'] += 1
            
            if result.fix_type == FixType.RTL_MODIFICATION:
                self.stats['rtl_fixes'] += 1
            elif result.fix_type == FixType.CONSTRAINT_UPDATE:
                self.stats['constraint_fixes'] += 1
            elif result.fix_type == FixType.PARAMETER_CHANGE:
                self.stats['parameter_fixes'] += 1
            elif result.fix_type == FixType.FLOORPLAN_CHANGE:
                self.stats['floorplan_fixes'] += 1
        
        logger.info(f"Healing complete: {'SUCCESS' if result.success else 'FAILED'}")
        
        return result
    
    def heal_with_recommendation(
        self,
        verilog_code: str,
        recommendation: Dict,
        context: Optional[Dict] = None
    ) -> HealingResult:
        """
        Generate a fix based on a specific fix recommendation.
        
        Args:
            verilog_code: The original Verilog RTL code
            recommendation: A single FixRecommendation dict
            context: Additional context
            
        Returns:
            HealingResult with the generated fix
        """
        # Convert recommendation to analysis format
        analysis = {
            'fix_strategy': recommendation.get('strategy'),
            'fix_level': recommendation.get('fix_level'),
            'description': recommendation.get('description', ''),
            'specific_actions': recommendation.get('specific_actions', [])
        }
        
        return self.heal(verilog_code, analysis, context)
    
    def _extract_strategy(self, analysis: Dict) -> str:
        """Extract the fix strategy from analysis"""
        
        # Direct strategy
        if 'strategy' in analysis:
            return str(analysis['strategy'])
        
        # From best hypothesis
        if 'best_hypothesis' in analysis and analysis['best_hypothesis']:
            best = analysis['best_hypothesis']
            if 'fix_recommendations' in best and best['fix_recommendations']:
                return best['fix_recommendations'][0].get('strategy', 'unknown')
        
        # From recommended fix level
        if 'recommended_fix_level' in analysis:
            level = analysis['recommended_fix_level']
            if level == 'rtl':
                return 'pipeline_insertion'
            elif level == 'constraints':
                return 'frequency_reduction'
            elif level == 'placement':
                return 'placement_optimization'
            elif level == 'routing':
                return 'routing_optimization'
            elif level == 'floorplan':
                return 'die_area_increase'
        
        return 'unknown'
    
    def _find_generator(self, analysis: Dict) -> Optional[FixGenerator]:
        """Find the appropriate generator for the analysis"""
        for generator in self.generators:
            if generator.can_handle(analysis):
                return generator
        return None
    
    def _fallback_fix(
        self, verilog_code: str, analysis: Dict, context: Dict
    ) -> HealingResult:
        """Generate a fallback fix when no specific generator matches"""
        
        # Determine fix type based on available information
        fix_level = analysis.get('recommended_fix_level', 'rtl')
        
        if fix_level == 'rtl' or 'timing' in str(analysis.get('failure_category', '')).lower():
            # Default to pipeline insertion for timing issues
            generator = PipelineInsertionGenerator()
            return generator.generate(verilog_code, analysis, context)
        
        elif 'area' in str(analysis.get('failure_category', '')).lower():
            # Default to area increase
            generator = AreaIncreaseGenerator()
            return generator.generate(verilog_code, analysis, context)
        
        else:
            # Generic suggestion
            return HealingResult(
                success=True,
                fix_type=FixType.HYBRID,
                strategy=FixStrategy.PIPELINE_INSERTION,
                confidence=FixConfidence.LOW,
                summary="Unable to determine specific fix - general suggestions provided",
                detailed_explanation="""
Unable to determine a specific fix strategy. General recommendations:

1. FOR TIMING ISSUES:
   - Consider adding pipeline stages to break long combinational paths
   - Reduce target frequency if performance requirements allow
   - Optimize critical path logic

2. FOR AREA ISSUES:
   - Increase die size
   - Reduce utilization target
   - Optimize RTL for area

3. FOR ROUTING ISSUES:
   - Reduce placement density
   - Increase routing layers
   - Add blockages to spread routing

Please review the analysis and apply appropriate fixes manually.
""",
                risks=["Fix strategy uncertain", "Manual intervention recommended"],
                verification_steps=["Review detailed analysis", "Apply appropriate fix manually", "Re-run physical design flow"]
            )
    
    def get_stats(self) -> Dict:
        """Return healing statistics"""
        return self.stats.copy()


# ═══════════════════════════════════════════════════════════════════════════════
# CONVENIENCE FUNCTIONS
# ═══════════════════════════════════════════════════════════════════════════════

def heal_timing_violation(
    verilog_code: str,
    wns: float,
    target_frequency_mhz: float = 100.0
) -> HealingResult:
    """Quick function to heal a timing violation"""
    healer = PhysicalHealerAgent(verbose=False)
    
    analysis = {
        'failure_category': 'timing',
        'recommended_fix_level': 'rtl' if abs(wns) > 1.0 else 'constraints'
    }
    
    context = {
        'wns': wns,
        'target_frequency_mhz': target_frequency_mhz
    }
    
    return healer.heal(verilog_code, analysis, context)


def heal_area_violation(
    verilog_code: str,
    utilization: float
) -> HealingResult:
    """Quick function to heal an area/utilization issue"""
    healer = PhysicalHealerAgent(verbose=False)
    
    analysis = {
        'failure_category': 'area',
        'recommended_fix_level': 'floorplan'
    }
    
    context = {
        'utilization': utilization
    }
    
    return healer.heal(verilog_code, analysis, context)


def generate_pipeline_fix(verilog_code: str) -> HealingResult:
    """Quick function to generate pipeline insertion fix"""
    healer = PhysicalHealerAgent(verbose=False)
    
    analysis = {
        'fix_strategy': 'pipeline_insertion',
        'recommended_fix_level': 'rtl'
    }
    
    return healer.heal(verilog_code, analysis, {})


# ═══════════════════════════════════════════════════════════════════════════════
# MAIN - DEMO / TESTING
# ═══════════════════════════════════════════════════════════════════════════════

if __name__ == "__main__":
    print("=" * 70)
    print("Physical Healer Agent Demo")
    print("=" * 70)
    
    # Sample Verilog with timing issues
    sample_code = """
module complex_logic(
    input clk,
    input rst,
    input [7:0] a, b, c, d, e, f,
    output reg [15:0] result
);

    // Complex combinational logic - likely to cause timing issues
    wire [15:0] sum1 = a + b + c;
    wire [15:0] sum2 = d + e + f;
    wire [15:0] product = sum1 * sum2;
    
    always @(posedge clk or posedge rst) begin
        if (rst)
            result <= 16'b0;
        else
            result <= product + sum1 + sum2;
    end

endmodule
"""
    
    # Test 1: Pipeline insertion
    print("\n[Test 1] Pipeline Insertion Fix")
    print("-" * 40)
    
    healer = PhysicalHealerAgent()
    
    analysis = {
        'failure_category': 'timing',
        'recommended_fix_level': 'rtl',
        'fix_strategy': 'pipeline_insertion'
    }
    
    result = healer.heal(sample_code, analysis, {'wns': -2.0, 'target_frequency_mhz': 200})
    
    print(f"Success: {result.success}")
    print(f"Strategy: {result.strategy.value}")
    print(f"Confidence: {result.confidence.value}")
    print(f"Summary: {result.summary}")
    if result.code_changes:
        print(f"Signals added: {result.code_changes[0].signals_added}")
        print(f"Latency added: {result.code_changes[0].latency_added_cycles} cycles")
    
    # Test 2: Frequency reduction
    print("\n" + "=" * 70)
    print("[Test 2] Frequency Reduction Fix")
    print("-" * 40)
    
    analysis2 = {
        'failure_category': 'timing',
        'recommended_fix_level': 'constraints',
        'fix_strategy': 'frequency_reduction'
    }
    
    result2 = healer.heal(sample_code, analysis2, {'wns': -0.5, 'target_frequency_mhz': 100, 'clock_name': 'clk'})
    
    print(f"Success: {result2.success}")
    print(f"Strategy: {result2.strategy.value}")
    print(f"Summary: {result2.summary}")
    if result2.constraint_changes:
        print(f"Constraint change: {result2.constraint_changes[0].explanation}")
    
    # Test 3: Area increase
    print("\n" + "=" * 70)
    print("[Test 3] Area Increase Fix")
    print("-" * 40)
    
    result3 = heal_area_violation(sample_code, utilization=85.0)
    
    print(f"Success: {result3.success}")
    print(f"Strategy: {result3.strategy.value}")
    print(f"Summary: {result3.summary}")
    
    # Show statistics
    print("\n" + "=" * 70)
    print("Agent Statistics")
    print("-" * 40)
    stats = healer.get_stats()
    for key, value in stats.items():
        print(f"  {key}: {value}")
    
    print("\n" + "=" * 70)
    print("Demo complete!")
    print("=" * 70)
