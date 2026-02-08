"""
OpenROAD Log Parser - Comprehensive Mining System

Parses logs from all stages of the physical design flow:
- Yosys synthesis
- OpenSTA timing analysis
- OpenROAD floorplanning
- OpenROAD placement
- OpenROAD clock tree synthesis
- OpenROAD routing
- Magic GDSII generation

Extracts:
- Error messages with codes
- Warning messages
- Metrics (timing, area, utilization, wire length, etc.)
- Critical path information
- Cell usage statistics
- Design characteristics

Author: Sriya
Date: February 3, 2026
"""

import re
from dataclasses import dataclass, field
from typing import List, Dict, Optional, Any, Tuple
from enum import Enum
from datetime import datetime
import json
import hashlib


# ═══════════════════════════════════════════════════════════════════════════════
# ENUMS AND CONSTANTS
# ═══════════════════════════════════════════════════════════════════════════════

class PDStage(Enum):
    """Physical design stages"""
    SYNTHESIS = "synthesis"
    FLOORPLAN = "floorplan"
    PLACEMENT = "placement"
    CTS = "cts"
    ROUTING = "routing"
    TIMING = "timing"
    GDSII = "gdsii"
    UNKNOWN = "unknown"


class ErrorSeverity(Enum):
    """Error severity levels"""
    FATAL = "fatal"
    ERROR = "error"
    WARNING = "warning"
    INFO = "info"


class ErrorCategory(Enum):
    """High-level error categories"""
    TIMING = "timing"
    PLACEMENT = "placement"
    ROUTING = "routing"
    SYNTHESIS = "synthesis"
    CTS = "cts"
    DRC = "drc"
    CONNECTIVITY = "connectivity"
    RESOURCE = "resource"
    CONFIGURATION = "configuration"
    IO = "io"
    UNKNOWN = "unknown"


class FixLevel(Enum):
    """What level of fix is needed"""
    RTL = "rtl"                    # Need to modify Verilog
    CONSTRAINT = "constraint"      # Need to modify SDC
    CONFIG = "config"              # Need to modify tool settings
    FLOORPLAN = "floorplan"        # Need to modify die/core area
    NONE = "none"                  # Informational only
    UNKNOWN = "unknown"            # Not yet classified


# Tool-specific error code prefixes
TOOL_PREFIXES = {
    "SYN": "yosys",
    "STA": "opensta",
    "ODB": "openroad_db",
    "IFP": "floorplan",
    "GPL": "global_placement",
    "DPL": "detailed_placement",
    "GRT": "global_routing",
    "DRT": "detailed_routing",
    "CTS": "clock_tree",
    "RSZ": "resizer",
    "ANT": "antenna",
    "PDN": "power_grid",
    "TAP": "tapcell",
    "PSM": "power_analysis",
    "RCX": "extraction",
    "FIN": "finishing",
    "ORD": "openroad",
    "PAR": "partition",
    "MPL": "macro_placement",
}


# ═══════════════════════════════════════════════════════════════════════════════
# DATA CLASSES
# ═══════════════════════════════════════════════════════════════════════════════

@dataclass
class ParsedError:
    """A single parsed error/warning from logs"""
    # Core fields
    tool: str                           # Which tool generated this
    code: Optional[str]                 # Error code (e.g., GRT-0042)
    severity: ErrorSeverity
    category: ErrorCategory
    message: str                        # Full error message
    description: str                    # Cleaned/normalized description
    
    # Context
    stage: PDStage
    line_number: Optional[int] = None   # Line in source file if applicable
    file_name: Optional[str] = None     # Source file if applicable
    
    # Classification
    fix_level: FixLevel = FixLevel.UNKNOWN
    is_fatal: bool = False              # Does this stop the flow?
    
    # For pattern matching
    pattern_hash: str = ""              # Hash for deduplication
    keywords: List[str] = field(default_factory=list)
    
    # Raw data
    raw_line: str = ""                  # Original log line
    
    def __post_init__(self):
        if not self.pattern_hash:
            # Create hash from normalized message for deduplication
            normalized = re.sub(r'\d+', 'N', self.description.lower())
            normalized = re.sub(r'[^\w\s]', '', normalized)
            self.pattern_hash = hashlib.md5(normalized.encode()).hexdigest()[:12]
        
        if not self.keywords:
            self.keywords = self._extract_keywords()
    
    def _extract_keywords(self) -> List[str]:
        """Extract searchable keywords from message"""
        # Remove numbers and special chars
        text = re.sub(r'[^\w\s]', ' ', self.message.lower())
        # Split and filter
        words = [w for w in text.split() if len(w) > 2 and not w.isdigit()]
        # Remove common words
        stopwords = {'the', 'and', 'for', 'not', 'with', 'from', 'has', 'have', 'are', 'was', 'were', 'been'}
        return list(set(w for w in words if w not in stopwords))
    
    def to_dict(self) -> Dict[str, Any]:
        return {
            'tool': self.tool,
            'code': self.code,
            'severity': self.severity.value,
            'category': self.category.value,
            'message': self.message,
            'description': self.description,
            'stage': self.stage.value,
            'line_number': self.line_number,
            'file_name': self.file_name,
            'fix_level': self.fix_level.value,
            'is_fatal': self.is_fatal,
            'pattern_hash': self.pattern_hash,
            'keywords': self.keywords,
        }


@dataclass
class TimingPathCell:
    """A cell in a timing path"""
    cell_name: str                      # Instance name
    cell_type: str                      # Cell type (e.g., sky130_fd_sc_hd__nand2_1)
    delay: float                        # Delay through this cell (ns)
    arrival_time: float                 # Cumulative arrival time (ns)
    transition: str                     # 'rise' or 'fall'
    pin: str                            # Pin name (e.g., Y, X, A)
    
    def to_dict(self) -> Dict[str, Any]:
        return {
            'cell_name': self.cell_name,
            'cell_type': self.cell_type,
            'delay': self.delay,
            'arrival_time': self.arrival_time,
            'transition': self.transition,
            'pin': self.pin,
        }


@dataclass
class TimingPath:
    """A complete timing path"""
    startpoint: str
    startpoint_type: str               # 'input_port', 'register', etc.
    endpoint: str
    endpoint_type: str
    path_group: str                    # Usually clock name
    path_type: str                     # 'max' (setup) or 'min' (hold)
    
    # Timing values
    data_arrival_time: float
    data_required_time: float
    slack: float
    is_violated: bool
    
    # Path details
    path_depth: int                    # Number of cells
    cells: List[TimingPathCell] = field(default_factory=list)
    
    # Analysis
    has_multiplier: bool = False
    has_adder: bool = False
    has_comparator: bool = False
    has_mux: bool = False
    dominant_cell_type: Optional[str] = None
    
    def __post_init__(self):
        self._analyze_path()
    
    def _analyze_path(self):
        """Analyze path characteristics"""
        cell_types = [c.cell_type.lower() for c in self.cells]
        
        # Check for specific operations
        self.has_multiplier = any('mul' in ct or 'xor3' in ct or 'xnor3' in ct for ct in cell_types)
        self.has_adder = any('add' in ct or 'maj3' in ct or 'fa_' in ct for ct in cell_types)
        self.has_comparator = any('cmp' in ct or 'eq' in ct or 'gt' in ct or 'lt' in ct for ct in cell_types)
        self.has_mux = any('mux' in ct or 'sel' in ct for ct in cell_types)
        
        # Find dominant cell type
        if cell_types:
            type_counts = {}
            for ct in cell_types:
                # Extract base type (remove drive strength)
                base = re.sub(r'_\d+$', '', ct)
                type_counts[base] = type_counts.get(base, 0) + 1
            self.dominant_cell_type = max(type_counts, key=type_counts.get)
    
    def to_dict(self) -> Dict[str, Any]:
        return {
            'startpoint': self.startpoint,
            'startpoint_type': self.startpoint_type,
            'endpoint': self.endpoint,
            'endpoint_type': self.endpoint_type,
            'path_group': self.path_group,
            'path_type': self.path_type,
            'data_arrival_time': self.data_arrival_time,
            'data_required_time': self.data_required_time,
            'slack': self.slack,
            'is_violated': self.is_violated,
            'path_depth': self.path_depth,
            'cells': [c.to_dict() for c in self.cells],
            'has_multiplier': self.has_multiplier,
            'has_adder': self.has_adder,
            'has_comparator': self.has_comparator,
            'has_mux': self.has_mux,
            'dominant_cell_type': self.dominant_cell_type,
        }


@dataclass
class TimingMetrics:
    """Timing analysis metrics"""
    # Worst slack
    wns: float = 0.0                   # Worst Negative Slack
    tns: float = 0.0                   # Total Negative Slack
    whs: float = 0.0                   # Worst Hold Slack
    ths: float = 0.0                   # Total Hold Slack
    
    # Counts
    num_setup_violations: int = 0
    num_hold_violations: int = 0
    num_paths_analyzed: int = 0
    
    # Clock info
    clock_period_ns: float = 0.0
    target_frequency_mhz: float = 0.0
    achieved_frequency_mhz: float = 0.0
    
    # Critical paths
    critical_paths: List[TimingPath] = field(default_factory=list)
    
    # Pass/fail
    timing_passed: bool = True
    
    def to_dict(self) -> Dict[str, Any]:
        return {
            'wns': self.wns,
            'tns': self.tns,
            'whs': self.whs,
            'ths': self.ths,
            'num_setup_violations': self.num_setup_violations,
            'num_hold_violations': self.num_hold_violations,
            'num_paths_analyzed': self.num_paths_analyzed,
            'clock_period_ns': self.clock_period_ns,
            'target_frequency_mhz': self.target_frequency_mhz,
            'achieved_frequency_mhz': self.achieved_frequency_mhz,
            'critical_paths': [p.to_dict() for p in self.critical_paths],
            'timing_passed': self.timing_passed,
        }


@dataclass
class SynthesisMetrics:
    """Synthesis statistics"""
    # Cell counts
    num_cells: int = 0
    num_wires: int = 0
    num_ports: int = 0
    num_registers: int = 0
    num_memories: int = 0
    
    # Cell breakdown by type
    cell_breakdown: Dict[str, int] = field(default_factory=dict)
    
    # Area estimates
    area_um2: float = 0.0
    
    # Complexity indicators
    has_multiplier: bool = False
    has_memory: bool = False
    has_latch: bool = False            # Latches are usually bad
    
    # Pass/fail
    synthesis_passed: bool = True
    
    def to_dict(self) -> Dict[str, Any]:
        return {
            'num_cells': self.num_cells,
            'num_wires': self.num_wires,
            'num_ports': self.num_ports,
            'num_registers': self.num_registers,
            'num_memories': self.num_memories,
            'cell_breakdown': self.cell_breakdown,
            'area_um2': self.area_um2,
            'has_multiplier': self.has_multiplier,
            'has_memory': self.has_memory,
            'has_latch': self.has_latch,
            'synthesis_passed': self.synthesis_passed,
        }


@dataclass
class PlacementMetrics:
    """Placement statistics"""
    # Iterations
    num_iterations: int = 0
    final_overflow: float = 0.0
    
    # Wirelength
    hpwl_um: float = 0.0               # Half-Perimeter Wire Length
    
    # Displacement
    total_displacement_um: float = 0.0
    avg_displacement_um: float = 0.0
    max_displacement_um: float = 0.0
    
    # Area & Utilization
    design_area_um2: float = 0.0
    core_area_um2: float = 0.0
    utilization: float = 0.0
    
    # Cell counts
    num_instances: int = 0
    num_fixed_instances: int = 0
    
    # Pass/fail
    placement_passed: bool = True
    
    def to_dict(self) -> Dict[str, Any]:
        return {
            'num_iterations': self.num_iterations,
            'final_overflow': self.final_overflow,
            'hpwl_um': self.hpwl_um,
            'total_displacement_um': self.total_displacement_um,
            'avg_displacement_um': self.avg_displacement_um,
            'max_displacement_um': self.max_displacement_um,
            'design_area_um2': self.design_area_um2,
            'core_area_um2': self.core_area_um2,
            'utilization': self.utilization,
            'num_instances': self.num_instances,
            'num_fixed_instances': self.num_fixed_instances,
            'placement_passed': self.placement_passed,
        }


@dataclass
class RoutingMetrics:
    """Routing statistics"""
    # Wire lengths by layer
    total_wire_length_um: float = 0.0
    wire_length_by_layer: Dict[str, float] = field(default_factory=dict)
    
    # Vias
    total_vias: int = 0
    vias_by_layer: Dict[str, int] = field(default_factory=dict)
    
    # Congestion
    overflow: float = 0.0
    max_congestion: float = 0.0
    congested_layers: List[str] = field(default_factory=list)
    
    # DRC
    num_drc_violations: int = 0
    drc_violations_by_type: Dict[str, int] = field(default_factory=dict)
    
    # Iterations
    num_iterations: int = 0
    
    # Pass/fail
    routing_passed: bool = True
    
    def to_dict(self) -> Dict[str, Any]:
        return {
            'total_wire_length_um': self.total_wire_length_um,
            'wire_length_by_layer': self.wire_length_by_layer,
            'total_vias': self.total_vias,
            'vias_by_layer': self.vias_by_layer,
            'overflow': self.overflow,
            'max_congestion': self.max_congestion,
            'congested_layers': self.congested_layers,
            'num_drc_violations': self.num_drc_violations,
            'drc_violations_by_type': self.drc_violations_by_type,
            'num_iterations': self.num_iterations,
            'routing_passed': self.routing_passed,
        }


@dataclass
class ParsedRunResult:
    """Complete parsed result from a P&R run"""
    # Identification
    design_name: str
    run_id: str                        # Unique ID for this run
    timestamp: datetime
    
    # Configuration
    target_frequency_mhz: float
    die_area_um2: float = 0.0
    core_area_um2: float = 0.0
    target_utilization: float = 0.0
    
    # Stage results
    synthesis: SynthesisMetrics = field(default_factory=SynthesisMetrics)
    timing: TimingMetrics = field(default_factory=TimingMetrics)
    placement: PlacementMetrics = field(default_factory=PlacementMetrics)
    routing: RoutingMetrics = field(default_factory=RoutingMetrics)
    
    # Errors and warnings
    errors: List[ParsedError] = field(default_factory=list)
    warnings: List[ParsedError] = field(default_factory=list)
    
    # Overall status
    flow_completed: bool = False
    final_stage_reached: PDStage = PDStage.UNKNOWN
    failure_stage: Optional[PDStage] = None
    failure_reason: Optional[str] = None
    
    # Raw logs (optional, for debugging)
    raw_logs: Dict[str, str] = field(default_factory=dict)
    
    def to_dict(self) -> Dict[str, Any]:
        return {
            'design_name': self.design_name,
            'run_id': self.run_id,
            'timestamp': self.timestamp.isoformat(),
            'target_frequency_mhz': self.target_frequency_mhz,
            'die_area_um2': self.die_area_um2,
            'core_area_um2': self.core_area_um2,
            'target_utilization': self.target_utilization,
            'synthesis': self.synthesis.to_dict(),
            'timing': self.timing.to_dict(),
            'placement': self.placement.to_dict(),
            'routing': self.routing.to_dict(),
            'errors': [e.to_dict() for e in self.errors],
            'warnings': [w.to_dict() for w in self.warnings],
            'flow_completed': self.flow_completed,
            'final_stage_reached': self.final_stage_reached.value,
            'failure_stage': self.failure_stage.value if self.failure_stage else None,
            'failure_reason': self.failure_reason,
        }
    
    def to_json(self) -> str:
        return json.dumps(self.to_dict(), indent=2)


# ═══════════════════════════════════════════════════════════════════════════════
# PARSER CLASSES
# ═══════════════════════════════════════════════════════════════════════════════

class ErrorClassifier:
    """Classifies errors by category and determines fix level"""
    
    # Error patterns and their classifications
    ERROR_PATTERNS = [
        # Timing errors
        (r'slack.*\(VIOLATED\)', ErrorCategory.TIMING, FixLevel.RTL, False),
        (r'wns\s+(-[\d.]+)', ErrorCategory.TIMING, FixLevel.RTL, False),
        (r'setup.*violation', ErrorCategory.TIMING, FixLevel.RTL, False),
        (r'hold.*violation', ErrorCategory.TIMING, FixLevel.RTL, False),
        (r'clock.*period.*too.*tight', ErrorCategory.TIMING, FixLevel.CONSTRAINT, False),
        (r'max.*delay.*exceeded', ErrorCategory.TIMING, FixLevel.RTL, False),
        (r'timing.*not.*met', ErrorCategory.TIMING, FixLevel.RTL, False),
        
        # Placement errors
        (r'cannot.*place', ErrorCategory.PLACEMENT, FixLevel.FLOORPLAN, True),
        (r'placement.*failed', ErrorCategory.PLACEMENT, FixLevel.FLOORPLAN, True),
        (r'overflow.*[1-9]', ErrorCategory.PLACEMENT, FixLevel.FLOORPLAN, False),
        (r'utilization.*too.*high', ErrorCategory.PLACEMENT, FixLevel.FLOORPLAN, True),
        (r'cannot.*legalize', ErrorCategory.PLACEMENT, FixLevel.FLOORPLAN, True),
        (r'overlap.*detected', ErrorCategory.PLACEMENT, FixLevel.FLOORPLAN, False),
        (r'cell.*outside.*core', ErrorCategory.PLACEMENT, FixLevel.FLOORPLAN, False),
        
        # Routing errors
        (r'cannot.*route', ErrorCategory.ROUTING, FixLevel.CONFIG, True),
        (r'routing.*failed', ErrorCategory.ROUTING, FixLevel.CONFIG, True),
        (r'congestion', ErrorCategory.ROUTING, FixLevel.CONFIG, False),
        (r'open.*net', ErrorCategory.CONNECTIVITY, FixLevel.RTL, True),
        (r'unconnected.*pin', ErrorCategory.CONNECTIVITY, FixLevel.RTL, False),
        (r'short.*circuit', ErrorCategory.DRC, FixLevel.CONFIG, True),
        (r'antenna.*violation', ErrorCategory.DRC, FixLevel.CONFIG, False),
        (r'drc.*violation', ErrorCategory.DRC, FixLevel.CONFIG, False),
        
        # Synthesis errors
        (r'cannot.*synthesize', ErrorCategory.SYNTHESIS, FixLevel.RTL, True),
        (r'unmapped.*cell', ErrorCategory.SYNTHESIS, FixLevel.CONFIG, True),
        (r'black.*box', ErrorCategory.SYNTHESIS, FixLevel.RTL, False),
        (r'latch.*inferred', ErrorCategory.SYNTHESIS, FixLevel.RTL, False),
        (r'multi.*driven', ErrorCategory.SYNTHESIS, FixLevel.RTL, True),
        (r'undefined.*signal', ErrorCategory.SYNTHESIS, FixLevel.RTL, True),
        (r'width.*mismatch', ErrorCategory.SYNTHESIS, FixLevel.RTL, True),
        (r'syntax.*error', ErrorCategory.SYNTHESIS, FixLevel.RTL, True),
        
        # CTS errors
        (r'clock.*skew', ErrorCategory.CTS, FixLevel.CONFIG, False),
        (r'cannot.*build.*clock.*tree', ErrorCategory.CTS, FixLevel.CONFIG, True),
        (r'clock.*buffer.*overflow', ErrorCategory.CTS, FixLevel.CONFIG, False),
        
        # Resource errors
        (r'memory.*exceeded', ErrorCategory.RESOURCE, FixLevel.CONFIG, True),
        (r'timeout', ErrorCategory.RESOURCE, FixLevel.CONFIG, True),
        (r'out.*of.*memory', ErrorCategory.RESOURCE, FixLevel.CONFIG, True),
        
        # Configuration errors
        (r'file.*not.*found', ErrorCategory.CONFIGURATION, FixLevel.CONFIG, True),
        (r'invalid.*parameter', ErrorCategory.CONFIGURATION, FixLevel.CONFIG, True),
        (r'unknown.*option', ErrorCategory.CONFIGURATION, FixLevel.CONFIG, True),
        (r'missing.*library', ErrorCategory.CONFIGURATION, FixLevel.CONFIG, True),
        
        # I/O errors
        (r'pin.*not.*found', ErrorCategory.IO, FixLevel.RTL, True),
        (r'port.*not.*connected', ErrorCategory.IO, FixLevel.RTL, False),
        (r'io.*placement.*failed', ErrorCategory.IO, FixLevel.FLOORPLAN, True),
        (r'pin.*does.*not.*have.*geometries', ErrorCategory.IO, FixLevel.CONFIG, True),
    ]
    
    @classmethod
    def classify(cls, message: str) -> Tuple[ErrorCategory, FixLevel, bool]:
        """Classify an error message"""
        message_lower = message.lower()
        
        for pattern, category, fix_level, is_fatal in cls.ERROR_PATTERNS:
            if re.search(pattern, message_lower):
                return category, fix_level, is_fatal
        
        return ErrorCategory.UNKNOWN, FixLevel.UNKNOWN, False


class YosysSynthesisParser:
    """Parser for Yosys synthesis logs"""
    
    def parse(self, log_text: str) -> Tuple[SynthesisMetrics, List[ParsedError], List[ParsedError]]:
        """Parse Yosys output"""
        metrics = SynthesisMetrics()
        errors = []
        warnings = []
        
        lines = log_text.split('\n')
        
        for i, line in enumerate(lines):
            line_stripped = line.strip()
            
            # Parse errors
            if 'error:' in line.lower():
                error = self._parse_error_line(line, i+1)
                if error:
                    errors.append(error)
                    metrics.synthesis_passed = False
            
            # Parse warnings
            elif 'warning:' in line.lower():
                warning = self._parse_warning_line(line, i+1)
                if warning:
                    warnings.append(warning)
            
            # Parse statistics
            elif 'Number of cells:' in line:
                match = re.search(r'Number of cells:\s*(\d+)', line)
                if match:
                    metrics.num_cells = int(match.group(1))
            
            elif 'Number of wires:' in line:
                match = re.search(r'Number of wires:\s*(\d+)', line)
                if match:
                    metrics.num_wires = int(match.group(1))
            
            elif 'Number of wire bits:' in line:
                pass  # Skip, we have wires
            
            elif 'Number of public wires:' in line:
                pass  # Skip
            
            elif 'Number of memories:' in line:
                match = re.search(r'Number of memories:\s*(\d+)', line)
                if match:
                    metrics.num_memories = int(match.group(1))
                    if metrics.num_memories > 0:
                        metrics.has_memory = True
            
            # Parse cell breakdown
            elif line_stripped.startswith('$') or line_stripped.startswith('sky130'):
                # Cell type line
                match = re.match(r'(\S+)\s+(\d+)', line_stripped)
                if match:
                    cell_type = match.group(1)
                    count = int(match.group(2))
                    metrics.cell_breakdown[cell_type] = count
                    
                    # Detect special cells
                    if 'mul' in cell_type.lower():
                        metrics.has_multiplier = True
                    if 'latch' in cell_type.lower() or '$dlatch' in cell_type:
                        metrics.has_latch = True
                    if 'dff' in cell_type.lower() or '$dff' in cell_type:
                        metrics.num_registers += count
            
            # Parse area if available
            elif 'area:' in line.lower():
                match = re.search(r'area:\s*([\d.]+)', line.lower())
                if match:
                    metrics.area_um2 = float(match.group(1))
        
        return metrics, errors, warnings
    
    def _parse_error_line(self, line: str, line_num: int) -> Optional[ParsedError]:
        """Parse a single error line"""
        # Try to extract file:line: error: message format
        match = re.match(r'(.+?):(\d+):\s*error:\s*(.+)', line, re.IGNORECASE)
        if match:
            file_name = match.group(1)
            src_line = int(match.group(2))
            message = match.group(3)
        else:
            # Simple error format
            match = re.search(r'error:\s*(.+)', line, re.IGNORECASE)
            if match:
                message = match.group(1)
                file_name = None
                src_line = None
            else:
                return None
        
        category, fix_level, is_fatal = ErrorClassifier.classify(message)
        
        return ParsedError(
            tool='yosys',
            code=None,
            severity=ErrorSeverity.ERROR,
            category=category,
            message=message,
            description=message,
            stage=PDStage.SYNTHESIS,
            line_number=src_line,
            file_name=file_name,
            fix_level=fix_level,
            is_fatal=is_fatal,
            raw_line=line,
        )
    
    def _parse_warning_line(self, line: str, line_num: int) -> Optional[ParsedError]:
        """Parse a single warning line"""
        match = re.search(r'warning:\s*(.+)', line, re.IGNORECASE)
        if match:
            message = match.group(1)
            category, fix_level, _ = ErrorClassifier.classify(message)
            
            return ParsedError(
                tool='yosys',
                code=None,
                severity=ErrorSeverity.WARNING,
                category=category,
                message=message,
                description=message,
                stage=PDStage.SYNTHESIS,
                fix_level=fix_level,
                is_fatal=False,
                raw_line=line,
            )
        return None


class OpenSTATimingParser:
    """Parser for OpenSTA timing reports"""
    
    def parse(self, log_text: str, target_freq_mhz: float = 100.0) -> Tuple[TimingMetrics, List[ParsedError], List[ParsedError]]:
        """Parse OpenSTA output"""
        metrics = TimingMetrics()
        metrics.target_frequency_mhz = target_freq_mhz
        metrics.clock_period_ns = 1000.0 / target_freq_mhz
        errors = []
        warnings = []
        
        # Parse WNS
        wns_match = re.search(r'wns\s+([-\d.]+)', log_text, re.IGNORECASE)
        if wns_match:
            metrics.wns = float(wns_match.group(1))
        
        # Parse TNS
        tns_match = re.search(r'tns\s+([-\d.]+)', log_text, re.IGNORECASE)
        if tns_match:
            metrics.tns = float(tns_match.group(1))
        
        # Parse WHS (worst hold slack)
        whs_match = re.search(r'whs\s+([-\d.]+)', log_text, re.IGNORECASE)
        if whs_match:
            metrics.whs = float(whs_match.group(1))
        
        # Parse THS (total hold slack)
        ths_match = re.search(r'ths\s+([-\d.]+)', log_text, re.IGNORECASE)
        if ths_match:
            metrics.ths = float(ths_match.group(1))
        
        # Determine pass/fail
        metrics.timing_passed = (metrics.wns >= 0 and metrics.tns >= 0)
        
        # Calculate achieved frequency
        if metrics.wns < 0:
            achieved_period = metrics.clock_period_ns - metrics.wns
            metrics.achieved_frequency_mhz = 1000.0 / achieved_period
        else:
            metrics.achieved_frequency_mhz = target_freq_mhz
        
        # Parse timing paths
        metrics.critical_paths = self._parse_timing_paths(log_text)
        metrics.num_paths_analyzed = len(metrics.critical_paths)
        
        # Count violations
        for path in metrics.critical_paths:
            if path.is_violated:
                if path.path_type == 'max':
                    metrics.num_setup_violations += 1
                else:
                    metrics.num_hold_violations += 1
        
        # Create error if timing violated
        if not metrics.timing_passed:
            error = ParsedError(
                tool='opensta',
                code='STA-0001',
                severity=ErrorSeverity.ERROR,
                category=ErrorCategory.TIMING,
                message=f'Timing violated: WNS={metrics.wns:.3f}ns, TNS={metrics.tns:.3f}ns',
                description=f'Setup timing violation with {abs(metrics.wns):.3f}ns slack deficit',
                stage=PDStage.TIMING,
                fix_level=FixLevel.RTL,
                is_fatal=False,
                raw_line=f'wns {metrics.wns}',
            )
            errors.append(error)
        
        # Parse any explicit errors/warnings
        for line in log_text.split('\n'):
            if 'error' in line.lower() and 'wns' not in line.lower():
                match = re.search(r'\[?ERROR[^\]]*\]?\s*(.+)', line, re.IGNORECASE)
                if match:
                    message = match.group(1)
                    category, fix_level, is_fatal = ErrorClassifier.classify(message)
                    errors.append(ParsedError(
                        tool='opensta',
                        code=None,
                        severity=ErrorSeverity.ERROR,
                        category=category,
                        message=message,
                        description=message,
                        stage=PDStage.TIMING,
                        fix_level=fix_level,
                        is_fatal=is_fatal,
                        raw_line=line,
                    ))
            
            elif 'warning' in line.lower():
                match = re.search(r'\[?WARNING[^\]]*\]?\s*(.+)', line, re.IGNORECASE)
                if match:
                    message = match.group(1)
                    category, fix_level, _ = ErrorClassifier.classify(message)
                    warnings.append(ParsedError(
                        tool='opensta',
                        code=None,
                        severity=ErrorSeverity.WARNING,
                        category=category,
                        message=message,
                        description=message,
                        stage=PDStage.TIMING,
                        fix_level=fix_level,
                        is_fatal=False,
                        raw_line=line,
                    ))
        
        return metrics, errors, warnings
    
    def _parse_timing_paths(self, log_text: str) -> List[TimingPath]:
        """Parse individual timing paths from report"""
        paths = []
        
        # Split into path blocks
        path_pattern = r'Startpoint:\s*(\S+).*?Endpoint:\s*(\S+).*?Path Group:\s*(\S+).*?Path Type:\s*(\S+).*?slack\s*\((MET|VIOLATED)\)\s*([-\d.]+)'
        
        for match in re.finditer(path_pattern, log_text, re.DOTALL | re.IGNORECASE):
            startpoint = match.group(1)
            endpoint = match.group(2)
            path_group = match.group(3)
            path_type = match.group(4)
            status = match.group(5)
            slack = float(match.group(6))
            
            # Get the full path block for cell extraction
            block_start = match.start()
            block_end = match.end()
            path_block = log_text[block_start:block_end + 500]  # Include some extra
            
            # Extract cells from the path
            cells = self._parse_path_cells(path_block)
            
            # Determine startpoint/endpoint types
            startpoint_type = 'register' if any(c in startpoint for c in ['dff', 'reg', '_']) else 'input_port'
            endpoint_type = 'register' if any(c in endpoint for c in ['dff', 'reg', '_']) else 'output_port'
            
            # Extract arrival and required times
            arrival_match = re.search(r'([\d.]+)\s+data arrival time', path_block)
            required_match = re.search(r'([\d.]+)\s+data required time', path_block)
            
            arrival = float(arrival_match.group(1)) if arrival_match else 0.0
            required = float(required_match.group(1)) if required_match else 0.0
            
            path = TimingPath(
                startpoint=startpoint,
                startpoint_type=startpoint_type,
                endpoint=endpoint,
                endpoint_type=endpoint_type,
                path_group=path_group,
                path_type=path_type.lower(),
                data_arrival_time=arrival,
                data_required_time=required,
                slack=slack,
                is_violated=(status == 'VIOLATED'),
                path_depth=len(cells),
                cells=cells,
            )
            paths.append(path)
        
        return paths
    
    def _parse_path_cells(self, path_block: str) -> List[TimingPathCell]:
        """Parse cells from a timing path block"""
        cells = []
        
        # Pattern: delay arrival_time transition pin_name (cell_type)
        # Example: 0.06    0.16 ^ _2343_/Y (sky130_fd_sc_hd__nand2_1)
        cell_pattern = r'([\d.]+)\s+([\d.]+)\s+([v^])\s+(\S+)/(\S+)\s+\((\S+)\)'
        
        for match in re.finditer(cell_pattern, path_block):
            delay = float(match.group(1))
            arrival = float(match.group(2))
            transition = 'rise' if match.group(3) == '^' else 'fall'
            cell_name = match.group(4)
            pin = match.group(5)
            cell_type = match.group(6)
            
            cells.append(TimingPathCell(
                cell_name=cell_name,
                cell_type=cell_type,
                delay=delay,
                arrival_time=arrival,
                transition=transition,
                pin=pin,
            ))
        
        return cells


class OpenROADLogParser:
    """Parser for OpenROAD logs (floorplan, placement, routing)"""
    
    def parse(self, log_text: str) -> Tuple[PlacementMetrics, RoutingMetrics, List[ParsedError], List[ParsedError]]:
        """Parse OpenROAD output"""
        placement = PlacementMetrics()
        routing = RoutingMetrics()
        errors = []
        warnings = []
        
        lines = log_text.split('\n')
        
        for i, line in enumerate(lines):
            # Parse errors with codes
            error_match = re.match(r'\[ERROR\s+(\w+-\d+)\]\s*(.+)', line)
            if error_match:
                code = error_match.group(1)
                message = error_match.group(2)
                stage = self._determine_stage_from_code(code)
                category, fix_level, is_fatal = ErrorClassifier.classify(message)
                
                errors.append(ParsedError(
                    tool='openroad',
                    code=code,
                    severity=ErrorSeverity.ERROR,
                    category=category,
                    message=message,
                    description=message,
                    stage=stage,
                    fix_level=fix_level,
                    is_fatal=is_fatal,
                    raw_line=line,
                ))
                
                # Mark appropriate stage as failed
                if stage == PDStage.PLACEMENT:
                    placement.placement_passed = False
                elif stage == PDStage.ROUTING:
                    routing.routing_passed = False
                continue
            
            # Parse warnings with codes
            warn_match = re.match(r'\[WARNING\s+(\w+-\d+)\]\s*(.+)', line)
            if warn_match:
                code = warn_match.group(1)
                message = warn_match.group(2)
                stage = self._determine_stage_from_code(code)
                category, fix_level, _ = ErrorClassifier.classify(message)
                
                warnings.append(ParsedError(
                    tool='openroad',
                    code=code,
                    severity=ErrorSeverity.WARNING,
                    category=category,
                    message=message,
                    description=message,
                    stage=stage,
                    fix_level=fix_level,
                    is_fatal=False,
                    raw_line=line,
                ))
                continue
            
            # Parse INFO messages for metrics
            info_match = re.match(r'\[INFO\s+(\w+-\d+)\]\s*(.+)', line)
            if info_match:
                code = info_match.group(1)
                message = info_match.group(2)
                self._parse_info_line(code, message, placement, routing)
                continue
            
            # Parse placement iterations
            if '[NesterovSolve]' in line:
                iter_match = re.search(r'Iter:\s*(\d+)\s+overflow:\s*([\d.]+)\s+HPWL:\s*([\d.]+)', line)
                if iter_match:
                    placement.num_iterations = int(iter_match.group(1))
                    placement.final_overflow = float(iter_match.group(2))
                    placement.hpwl_um = float(iter_match.group(3)) / 1000  # Convert to um
            
            # Parse placement analysis
            if 'total displacement' in line.lower():
                match = re.search(r'([\d.]+)\s*u', line)
                if match:
                    placement.total_displacement_um = float(match.group(1))
            
            if 'average displacement' in line.lower():
                match = re.search(r'([\d.]+)\s*u', line)
                if match:
                    placement.avg_displacement_um = float(match.group(1))
            
            if 'max displacement' in line.lower():
                match = re.search(r'([\d.]+)\s*u', line)
                if match:
                    placement.max_displacement_um = float(match.group(1))
            
            # Parse design area
            if 'Design area' in line:
                match = re.search(r'([\d.]+)\s*u\^2\s*([\d.]+)%\s*utilization', line)
                if match:
                    placement.design_area_um2 = float(match.group(1))
                    placement.utilization = float(match.group(2)) / 100.0
            
            # Parse routing wire length (total, not per-layer)
            if 'Total wire length =' in line and 'LAYER' not in line:
                match = re.search(r'=\s*([\d.]+)\s*um', line)
                if match:
                    routing.total_wire_length_um = float(match.group(1))
            
            # Parse wire length by layer
            if 'wire length on LAYER' in line:
                match = re.search(r'LAYER\s+(\w+)\s*=\s*([\d.]+)\s*um', line)
                if match:
                    layer = match.group(1)
                    length = float(match.group(2))
                    routing.wire_length_by_layer[layer] = length
            
            # Parse total vias
            if 'Total number of vias' in line:
                match = re.search(r'=\s*(\d+)', line)
                if match:
                    routing.total_vias = int(match.group(1))
            
            # Parse DRC violations
            if 'Number of violations' in line:
                match = re.search(r'=\s*(\d+)', line)
                if match:
                    routing.num_drc_violations = int(match.group(1))
                    if routing.num_drc_violations > 0:
                        routing.routing_passed = False
            
            # Check for Error keyword without code
            if 'Error:' in line and '[ERROR' not in line:
                message = line.split('Error:')[-1].strip()
                category, fix_level, is_fatal = ErrorClassifier.classify(message)
                
                errors.append(ParsedError(
                    tool='openroad',
                    code=None,
                    severity=ErrorSeverity.ERROR,
                    category=category,
                    message=message,
                    description=message,
                    stage=PDStage.UNKNOWN,
                    fix_level=fix_level,
                    is_fatal=is_fatal,
                    raw_line=line,
                ))
        
        return placement, routing, errors, warnings
    
    def _determine_stage_from_code(self, code: str) -> PDStage:
        """Determine which stage an error code belongs to"""
        prefix = code.split('-')[0]
        
        stage_mapping = {
            'IFP': PDStage.FLOORPLAN,
            'GPL': PDStage.PLACEMENT,
            'DPL': PDStage.PLACEMENT,
            'GRT': PDStage.ROUTING,
            'DRT': PDStage.ROUTING,
            'CTS': PDStage.CTS,
            'STA': PDStage.TIMING,
            'RSZ': PDStage.TIMING,
            'ODB': PDStage.UNKNOWN,
            'ANT': PDStage.ROUTING,
            'PDN': PDStage.FLOORPLAN,
        }
        
        return stage_mapping.get(prefix, PDStage.UNKNOWN)
    
    def _parse_info_line(self, code: str, message: str, placement: PlacementMetrics, routing: RoutingMetrics):
        """Parse INFO lines for metrics"""
        prefix = code.split('-')[0]
        
        # Floorplan info
        if prefix == 'IFP':
            if 'rows' in message:
                match = re.search(r'Added\s+(\d+)\s+rows', message)
                if match:
                    pass  # Could track row count
        
        # Placement info
        elif prefix in ['GPL', 'DPL']:
            if 'NumInstances' in message or 'instances' in message.lower():
                match = re.search(r'(?:NumInstances|instances)[:\s]+(\d+)', message, re.IGNORECASE)
                if match:
                    placement.num_instances = int(match.group(1))
        
        # Routing info
        elif prefix in ['GRT', 'DRT']:
            if 'congestion' in message.lower():
                match = re.search(r'([\d.]+)%?\s*congestion', message, re.IGNORECASE)
                if match:
                    routing.max_congestion = float(match.group(1))


class MagicLogParser:
    """Parser for Magic GDSII generation logs"""
    
    def parse(self, log_text: str) -> Tuple[bool, List[ParsedError], List[ParsedError]]:
        """Parse Magic output"""
        errors = []
        warnings = []
        gdsii_success = True
        
        for line in log_text.split('\n'):
            # Check for errors
            if 'Error:' in line or 'error:' in line:
                message = re.split(r'[Ee]rror:\s*', line)[-1].strip()
                category, fix_level, is_fatal = ErrorClassifier.classify(message)
                
                errors.append(ParsedError(
                    tool='magic',
                    code=None,
                    severity=ErrorSeverity.ERROR,
                    category=category,
                    message=message,
                    description=message,
                    stage=PDStage.GDSII,
                    fix_level=fix_level,
                    is_fatal=is_fatal,
                    raw_line=line,
                ))
                
                if is_fatal or 'cannot write' in message.lower():
                    gdsii_success = False
            
            # Check for warnings
            elif 'Warning:' in line or 'warning:' in line:
                message = re.split(r'[Ww]arning:\s*', line)[-1].strip()
                category, fix_level, _ = ErrorClassifier.classify(message)
                
                warnings.append(ParsedError(
                    tool='magic',
                    code=None,
                    severity=ErrorSeverity.WARNING,
                    category=category,
                    message=message,
                    description=message,
                    stage=PDStage.GDSII,
                    fix_level=fix_level,
                    is_fatal=False,
                    raw_line=line,
                ))
            
            # Check for DEF read errors
            if 'DEF Read:' in line and 'error' in line.lower():
                match = re.search(r'encountered\s+(\d+)\s+errors', line)
                if match:
                    num_errors = int(match.group(1))
                    if num_errors > 0:
                        warnings.append(ParsedError(
                            tool='magic',
                            code='DEF-READ',
                            severity=ErrorSeverity.WARNING,
                            category=ErrorCategory.CONFIGURATION,
                            message=f'DEF read encountered {num_errors} errors',
                            description=f'Some DEF elements not parsed correctly',
                            stage=PDStage.GDSII,
                            fix_level=FixLevel.CONFIG,
                            is_fatal=False,
                            raw_line=line,
                        ))
        
        return gdsii_success, errors, warnings


# ═══════════════════════════════════════════════════════════════════════════════
# MAIN PARSER CLASS
# ═══════════════════════════════════════════════════════════════════════════════

class OpenROADLogMiner:
    """
    Main class for mining OpenROAD logs.
    
    Coordinates all sub-parsers and produces a unified ParsedRunResult.
    """
    
    def __init__(self, verbose: bool = True):
        self.verbose = verbose
        self.yosys_parser = YosysSynthesisParser()
        self.sta_parser = OpenSTATimingParser()
        self.openroad_parser = OpenROADLogParser()
        self.magic_parser = MagicLogParser()
    
    def log(self, msg: str):
        if self.verbose:
            print(f"[LogMiner] {msg}")
    
    def parse_run(
        self,
        design_name: str,
        target_freq_mhz: float,
        synthesis_log: str = "",
        timing_log: str = "",
        pnr_log: str = "",
        magic_log: str = "",
        run_id: Optional[str] = None,
    ) -> ParsedRunResult:
        """
        Parse a complete P&R run from its logs.
        
        Args:
            design_name: Name of the design
            target_freq_mhz: Target frequency
            synthesis_log: Yosys output
            timing_log: OpenSTA output
            pnr_log: OpenROAD output (combined floorplan/placement/routing)
            magic_log: Magic output
            run_id: Optional unique ID for this run
        
        Returns:
            ParsedRunResult with all extracted metrics and errors
        """
        if run_id is None:
            run_id = f"{design_name}_{target_freq_mhz}MHz_{datetime.now().strftime('%Y%m%d_%H%M%S')}"
        
        self.log(f"Parsing run: {run_id}")
        
        # Initialize result
        result = ParsedRunResult(
            design_name=design_name,
            run_id=run_id,
            timestamp=datetime.now(),
            target_frequency_mhz=target_freq_mhz,
        )
        
        # Store raw logs
        result.raw_logs = {
            'synthesis': synthesis_log,
            'timing': timing_log,
            'pnr': pnr_log,
            'magic': magic_log,
        }
        
        all_errors = []
        all_warnings = []
        
        # Parse synthesis
        if synthesis_log:
            self.log("Parsing synthesis log...")
            synth_metrics, synth_errors, synth_warnings = self.yosys_parser.parse(synthesis_log)
            result.synthesis = synth_metrics
            all_errors.extend(synth_errors)
            all_warnings.extend(synth_warnings)
            
            if synth_metrics.synthesis_passed:
                result.final_stage_reached = PDStage.SYNTHESIS
            else:
                result.failure_stage = PDStage.SYNTHESIS
                result.failure_reason = "Synthesis failed"
        
        # Parse timing
        if timing_log:
            self.log("Parsing timing log...")
            timing_metrics, timing_errors, timing_warnings = self.sta_parser.parse(
                timing_log, target_freq_mhz
            )
            result.timing = timing_metrics
            all_errors.extend(timing_errors)
            all_warnings.extend(timing_warnings)
            
            if result.failure_stage is None:
                result.final_stage_reached = PDStage.TIMING
                if not timing_metrics.timing_passed:
                    # Timing failure is not fatal - flow can continue
                    pass
        
        # Parse P&R (OpenROAD)
        if pnr_log:
            self.log("Parsing P&R log...")
            placement_metrics, routing_metrics, pnr_errors, pnr_warnings = self.openroad_parser.parse(pnr_log)
            result.placement = placement_metrics
            result.routing = routing_metrics
            all_errors.extend(pnr_errors)
            all_warnings.extend(pnr_warnings)
            
            if result.failure_stage is None:
                if not placement_metrics.placement_passed:
                    result.failure_stage = PDStage.PLACEMENT
                    result.failure_reason = "Placement failed"
                elif not routing_metrics.routing_passed:
                    result.failure_stage = PDStage.ROUTING
                    result.failure_reason = "Routing failed"
                else:
                    result.final_stage_reached = PDStage.ROUTING
        
        # Parse GDSII generation
        if magic_log:
            self.log("Parsing Magic log...")
            gdsii_success, magic_errors, magic_warnings = self.magic_parser.parse(magic_log)
            all_errors.extend(magic_errors)
            all_warnings.extend(magic_warnings)
            
            if result.failure_stage is None:
                if gdsii_success:
                    result.final_stage_reached = PDStage.GDSII
                    result.flow_completed = True
                else:
                    result.failure_stage = PDStage.GDSII
                    result.failure_reason = "GDSII generation failed"
        
        # Deduplicate errors and warnings
        result.errors = self._deduplicate_errors(all_errors)
        result.warnings = self._deduplicate_errors(all_warnings)
        
        # Determine overall failure reason if not set
        if result.failure_stage is None and not result.flow_completed:
            # Check for timing failure
            if not result.timing.timing_passed:
                result.failure_stage = PDStage.TIMING
                result.failure_reason = f"Timing violated: WNS={result.timing.wns:.3f}ns"
        
        self.log(f"Parse complete. Errors: {len(result.errors)}, Warnings: {len(result.warnings)}")
        self.log(f"Final stage: {result.final_stage_reached.value}, Completed: {result.flow_completed}")
        
        return result
    
    def _deduplicate_errors(self, errors: List[ParsedError]) -> List[ParsedError]:
        """Remove duplicate errors based on pattern hash"""
        seen = set()
        unique = []
        for error in errors:
            if error.pattern_hash not in seen:
                seen.add(error.pattern_hash)
                unique.append(error)
        return unique
    
    def parse_combined_log(
        self,
        design_name: str,
        target_freq_mhz: float,
        combined_log: str,
        run_id: Optional[str] = None,
    ) -> ParsedRunResult:
        """
        Parse a combined log (all stages in one string).
        
        Attempts to split the log into sections and parse each.
        """
        # Try to identify sections
        synthesis_log = ""
        timing_log = ""
        pnr_log = ""
        magic_log = ""
        
        lines = combined_log.split('\n')
        current_section = "unknown"
        section_lines = {"synthesis": [], "timing": [], "pnr": [], "magic": []}
        
        for line in lines:
            # Detect section transitions
            if 'yosys' in line.lower() or 'synth' in line.lower():
                current_section = "synthesis"
            elif 'sta' in line.lower() or 'timing' in line.lower() or 'slack' in line.lower():
                current_section = "timing"
            elif 'openroad' in line.lower() or 'placement' in line.lower() or 'routing' in line.lower():
                current_section = "pnr"
            elif 'magic' in line.lower() or 'gds' in line.lower():
                current_section = "magic"
            
            if current_section in section_lines:
                section_lines[current_section].append(line)
        
        synthesis_log = '\n'.join(section_lines["synthesis"])
        timing_log = '\n'.join(section_lines["timing"])
        pnr_log = '\n'.join(section_lines["pnr"])
        magic_log = '\n'.join(section_lines["magic"])
        
        return self.parse_run(
            design_name=design_name,
            target_freq_mhz=target_freq_mhz,
            synthesis_log=synthesis_log,
            timing_log=timing_log,
            pnr_log=pnr_log,
            magic_log=magic_log,
            run_id=run_id,
        )


# ═══════════════════════════════════════════════════════════════════════════════
# CONVENIENCE FUNCTIONS
# ═══════════════════════════════════════════════════════════════════════════════

def parse_openroad_run(
    design_name: str,
    target_freq_mhz: float,
    synthesis_log: str = "",
    timing_log: str = "",
    pnr_log: str = "",
    magic_log: str = "",
) -> ParsedRunResult:
    """Convenience function to parse a P&R run"""
    miner = OpenROADLogMiner(verbose=False)
    return miner.parse_run(
        design_name=design_name,
        target_freq_mhz=target_freq_mhz,
        synthesis_log=synthesis_log,
        timing_log=timing_log,
        pnr_log=pnr_log,
        magic_log=magic_log,
    )


def extract_timing_paths(timing_log: str, target_freq_mhz: float = 100.0) -> List[TimingPath]:
    """Extract timing paths from an OpenSTA log"""
    parser = OpenSTATimingParser()
    metrics, _, _ = parser.parse(timing_log, target_freq_mhz)
    return metrics.critical_paths


def extract_errors(log_text: str) -> List[ParsedError]:
    """Extract all errors from a log"""
    miner = OpenROADLogMiner(verbose=False)
    result = miner.parse_combined_log("unknown", 100.0, log_text)
    return result.errors


# ═══════════════════════════════════════════════════════════════════════════════
# MAIN
# ═══════════════════════════════════════════════════════════════════════════════

if __name__ == "__main__":
    # Example usage
    print("OpenROAD Log Parser")
    print("=" * 60)
    
    # Example timing log
    example_timing = """
    OpenSTA 2.5.0
    Startpoint: a[3] (input port clocked by clk)
    Endpoint: _3245_ (rising edge-triggered flip-flop clocked by clk)
    Path Group: clk
    Path Type: max

      Delay    Time   Description
    ---------------------------------------------------------
       0.00    0.00   clock clk (rise edge)
       0.06    0.16 ^ _2343_/Y (sky130_fd_sc_hd__nand2_1)
       0.42    0.58 v _2389_/X (sky130_fd_sc_hd__xor3_1)
       0.39    0.97 v _2419_/X (sky130_fd_sc_hd__maj3_1)
              8.20   data arrival time

       1.00    1.00   clock clk (rise edge)
              0.88   data required time
    ---------------------------------------------------------
              0.88   data required time
             -8.20   data arrival time
    ---------------------------------------------------------
             -7.32   slack (VIOLATED)

    wns -7.32
    tns -70.70
    """
    
    parser = OpenSTATimingParser()
    metrics, errors, warnings = parser.parse(example_timing, 1000.0)
    
    print(f"WNS: {metrics.wns}")
    print(f"TNS: {metrics.tns}")
    print(f"Timing passed: {metrics.timing_passed}")
    print(f"Critical paths: {len(metrics.critical_paths)}")
    print(f"Errors: {len(errors)}")
    
    if metrics.critical_paths:
        path = metrics.critical_paths[0]
        print(f"\nCritical path analysis:")
        print(f"  Has multiplier: {path.has_multiplier}")
        print(f"  Has adder: {path.has_adder}")
        print(f"  Path depth: {path.path_depth}")
