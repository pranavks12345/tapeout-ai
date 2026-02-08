"""
╔══════════════════════════════════════════════════════════════════════════════╗
║            PHYSICAL REASONER AGENT - RTL-AUTOPILOT                           ║
║                                                                              ║
║  The Brain of Physical Design Debugging                                      ║
║                                                                              ║
║  Analyzes physical design failures and determines:                           ║
║  • WHERE the failure occurred (which stage)                                  ║
║  • WHY it failed (root cause analysis)                                       ║
║  • HOW to fix it (RTL change vs physical parameter adjustment)               ║
║  • CONFIDENCE level for each hypothesis                                      ║
║                                                                              ║
║  Failure Categories Handled:                                                 ║
║  ├── Synthesis Failures (logic too complex, unmapped cells)                  ║
║  ├── Timing Violations (setup, hold, clock skew)                            ║
║  ├── Placement Failures (utilization, congestion, legalization)             ║
║  ├── CTS Failures (skew, latency, buffer count)                             ║
║  ├── Routing Failures (DRC, congestion, opens/shorts)                       ║
║  └── Post-Layout Timing (wire delay, crosstalk)                             ║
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
from typing import Dict, List, Optional, Tuple, Any, Union
from abc import ABC, abstractmethod

# Configure logging
logging.basicConfig(
    level=logging.INFO,
    format='%(asctime)s | %(levelname)-8s | %(name)s | %(message)s',
    datefmt='%H:%M:%S'
)
logger = logging.getLogger('PhysicalReasoner')


# ═══════════════════════════════════════════════════════════════════════════════
# ENUMS & CONSTANTS
# ═══════════════════════════════════════════════════════════════════════════════

class FailureStage(Enum):
    """Stage where failure occurred"""
    SYNTHESIS = "synthesis"
    FLOORPLAN = "floorplan"
    PLACEMENT = "placement"
    CTS = "cts"
    ROUTING = "routing"
    POST_LAYOUT_TIMING = "post_layout_timing"
    DRC = "drc"
    LVS = "lvs"
    UNKNOWN = "unknown"


class FailureCategory(Enum):
    """High-level failure categories"""
    TIMING = "timing"
    AREA = "area"
    POWER = "power"
    CONGESTION = "congestion"
    DRC = "drc"
    SYNTHESIS = "synthesis"
    CLOCK = "clock"
    SIGNAL_INTEGRITY = "signal_integrity"
    UNKNOWN = "unknown"


class FixLevel(Enum):
    """Level at which fix should be applied"""
    RTL = "rtl"                    # Change the Verilog code
    CONSTRAINTS = "constraints"    # Change SDC/timing constraints
    FLOORPLAN = "floorplan"       # Change floorplan settings
    PLACEMENT = "placement"        # Change placement parameters
    CTS = "cts"                   # Change clock tree settings
    ROUTING = "routing"           # Change routing parameters
    MULTI_LEVEL = "multi_level"   # Requires fixes at multiple levels


class Confidence(Enum):
    """Confidence level for analysis"""
    VERY_HIGH = "very_high"   # 90-100% confident
    HIGH = "high"             # 75-90% confident
    MEDIUM = "medium"         # 50-75% confident
    LOW = "low"               # 25-50% confident
    VERY_LOW = "very_low"     # 0-25% confident
    
    @property
    def score(self) -> float:
        """Return numeric score"""
        return {
            Confidence.VERY_HIGH: 0.95,
            Confidence.HIGH: 0.82,
            Confidence.MEDIUM: 0.62,
            Confidence.LOW: 0.37,
            Confidence.VERY_LOW: 0.12
        }[self]


class FixUrgency(Enum):
    """How urgent is the fix"""
    CRITICAL = "critical"     # Must fix to proceed
    HIGH = "high"             # Should fix for quality
    MEDIUM = "medium"         # Nice to fix
    LOW = "low"               # Optional optimization


# ═══════════════════════════════════════════════════════════════════════════════
# DATA CLASSES
# ═══════════════════════════════════════════════════════════════════════════════

@dataclass
class FailureSignature:
    """Unique signature for a type of failure"""
    stage: FailureStage
    category: FailureCategory
    pattern: str  # Regex pattern to match
    description: str
    typical_causes: List[str]
    typical_fixes: List[str]
    fix_level: FixLevel
    confidence_when_matched: Confidence


@dataclass
class RootCause:
    """Identified root cause of a failure"""
    description: str
    category: FailureCategory
    evidence: List[str]  # What led to this conclusion
    confidence: Confidence
    affected_signals: List[str] = field(default_factory=list)
    affected_modules: List[str] = field(default_factory=list)
    metrics: Dict[str, Any] = field(default_factory=dict)
    
    def to_dict(self) -> Dict:
        return {
            'description': self.description,
            'category': self.category.value,
            'evidence': self.evidence,
            'confidence': self.confidence.value,
            'confidence_score': self.confidence.score,
            'affected_signals': self.affected_signals,
            'affected_modules': self.affected_modules,
            'metrics': self.metrics
        }


@dataclass
class FixRecommendation:
    """Recommended fix for a failure"""
    fix_level: FixLevel
    strategy: str
    description: str
    specific_actions: List[str]
    expected_improvement: str
    risk: str  # What could go wrong
    confidence: Confidence
    urgency: FixUrgency
    estimated_effort: str  # "trivial", "small", "medium", "large"
    code_changes_required: bool = False
    constraint_changes_required: bool = False
    parameter_changes: Dict[str, Any] = field(default_factory=dict)
    
    def to_dict(self) -> Dict:
        return {
            'fix_level': self.fix_level.value,
            'strategy': self.strategy,
            'description': self.description,
            'specific_actions': self.specific_actions,
            'expected_improvement': self.expected_improvement,
            'risk': self.risk,
            'confidence': self.confidence.value,
            'confidence_score': self.confidence.score,
            'urgency': self.urgency.value,
            'estimated_effort': self.estimated_effort,
            'code_changes_required': self.code_changes_required,
            'constraint_changes_required': self.constraint_changes_required,
            'parameter_changes': self.parameter_changes
        }


@dataclass
class Hypothesis:
    """A hypothesis about what went wrong"""
    root_cause: RootCause
    fix_recommendations: List[FixRecommendation]
    probability: float  # 0.0 to 1.0
    supporting_evidence: List[str]
    contradicting_evidence: List[str] = field(default_factory=list)
    
    def to_dict(self) -> Dict:
        return {
            'root_cause': self.root_cause.to_dict(),
            'fix_recommendations': [f.to_dict() for f in self.fix_recommendations],
            'probability': self.probability,
            'supporting_evidence': self.supporting_evidence,
            'contradicting_evidence': self.contradicting_evidence
        }


@dataclass
class PhysicalReasoningResult:
    """Complete analysis result"""
    success: bool
    failure_stage: FailureStage
    failure_category: FailureCategory
    hypotheses: List[Hypothesis]
    best_hypothesis: Optional[Hypothesis]
    recommended_fix_level: FixLevel
    summary: str
    detailed_analysis: str
    metrics_analyzed: Dict[str, Any] = field(default_factory=dict)
    warnings: List[str] = field(default_factory=list)
    
    def to_dict(self) -> Dict:
        return {
            'success': self.success,
            'failure_stage': self.failure_stage.value,
            'failure_category': self.failure_category.value,
            'hypotheses': [h.to_dict() for h in self.hypotheses],
            'best_hypothesis': self.best_hypothesis.to_dict() if self.best_hypothesis else None,
            'recommended_fix_level': self.recommended_fix_level.value,
            'summary': self.summary,
            'detailed_analysis': self.detailed_analysis,
            'metrics_analyzed': self.metrics_analyzed,
            'warnings': self.warnings
        }


# ═══════════════════════════════════════════════════════════════════════════════
# FAILURE SIGNATURE DATABASE
# ═══════════════════════════════════════════════════════════════════════════════

FAILURE_SIGNATURES: List[FailureSignature] = [
    # ─────────────────────────────────────────────────────────────────────────
    # TIMING FAILURES
    # ─────────────────────────────────────────────────────────────────────────
    FailureSignature(
        stage=FailureStage.POST_LAYOUT_TIMING,
        category=FailureCategory.TIMING,
        pattern=r"slack\s*\(VIOLATED\)\s*([-\d.]+)",
        description="Setup timing violation - data arrives too late",
        typical_causes=[
            "Combinational logic path too deep",
            "High fanout causing delay",
            "Long wire routing",
            "Slow cells in critical path",
            "Clock skew"
        ],
        typical_fixes=[
            "Insert pipeline registers to break long paths",
            "Reduce logic depth in combinational paths",
            "Add buffers to reduce fanout",
            "Use faster cell variants",
            "Optimize placement to reduce wire length"
        ],
        fix_level=FixLevel.RTL,
        confidence_when_matched=Confidence.VERY_HIGH
    ),
    
    FailureSignature(
        stage=FailureStage.POST_LAYOUT_TIMING,
        category=FailureCategory.TIMING,
        pattern=r"hold\s*(?:slack|violation).*?([-\d.]+)",
        description="Hold timing violation - data changes too quickly",
        typical_causes=[
            "Short combinational paths",
            "Clock skew causing early clock arrival",
            "Fast paths between registers",
            "Missing hold buffers"
        ],
        typical_fixes=[
            "Insert delay buffers on short paths",
            "Fix clock tree to reduce skew",
            "Add hold fix cells (buffer insertion)",
            "Adjust routing to increase delay"
        ],
        fix_level=FixLevel.CTS,
        confidence_when_matched=Confidence.HIGH
    ),
    
    FailureSignature(
        stage=FailureStage.POST_LAYOUT_TIMING,
        category=FailureCategory.TIMING,
        pattern=r"(?:critical\s*path|worst\s*path).*?(\d+)\s*(?:levels?|stages?)",
        description="Deep combinational logic causing timing issues",
        typical_causes=[
            "Complex arithmetic operations in single cycle",
            "Large multiplexers or decoders",
            "Unoptimized state machine logic",
            "Missing pipeline stages"
        ],
        typical_fixes=[
            "Break computation into multiple cycles",
            "Add pipeline registers",
            "Restructure logic for parallel computation",
            "Use dedicated hardware blocks (DSP, BRAM)"
        ],
        fix_level=FixLevel.RTL,
        confidence_when_matched=Confidence.VERY_HIGH
    ),
    
    FailureSignature(
        stage=FailureStage.POST_LAYOUT_TIMING,
        category=FailureCategory.TIMING,
        pattern=r"max_transition\s*(?:violation|exceeded)",
        description="Signal transition time too slow",
        typical_causes=[
            "High capacitive load on signal",
            "Weak driver",
            "Long routing wire",
            "Too many fanouts"
        ],
        typical_fixes=[
            "Insert buffers to break long nets",
            "Use stronger driver cells",
            "Reduce fanout with buffer tree",
            "Optimize placement"
        ],
        fix_level=FixLevel.PLACEMENT,
        confidence_when_matched=Confidence.HIGH
    ),
    
    FailureSignature(
        stage=FailureStage.POST_LAYOUT_TIMING,
        category=FailureCategory.TIMING,
        pattern=r"max_capacitance\s*(?:violation|exceeded)",
        description="Net capacitance too high",
        typical_causes=[
            "Too many fanouts on single net",
            "Long routing wires",
            "Dense routing area"
        ],
        typical_fixes=[
            "Add buffer tree to split fanout",
            "Optimize placement to reduce wire length",
            "Use repeater insertion"
        ],
        fix_level=FixLevel.PLACEMENT,
        confidence_when_matched=Confidence.HIGH
    ),
    
    # ─────────────────────────────────────────────────────────────────────────
    # PLACEMENT FAILURES
    # ─────────────────────────────────────────────────────────────────────────
    FailureSignature(
        stage=FailureStage.PLACEMENT,
        category=FailureCategory.AREA,
        pattern=r"utilization.*?(\d+(?:\.\d+)?)\s*%.*?(?:exceed|overflow|fail)",
        description="Die area utilization too high",
        typical_causes=[
            "Design too large for specified die size",
            "Insufficient area allocated",
            "Too many standard cells",
            "Large macro placement issues"
        ],
        typical_fixes=[
            "Increase die area",
            "Reduce design size through RTL optimization",
            "Use smaller standard cell library",
            "Optimize logic synthesis settings"
        ],
        fix_level=FixLevel.FLOORPLAN,
        confidence_when_matched=Confidence.VERY_HIGH
    ),
    
    FailureSignature(
        stage=FailureStage.PLACEMENT,
        category=FailureCategory.CONGESTION,
        pattern=r"(?:placement|cell)\s*(?:overflow|congestion|density)",
        description="Placement congestion - cells cannot be legally placed",
        typical_causes=[
            "Area utilization too high",
            "Blockages restricting placement",
            "Macro placement causing bottlenecks",
            "Uneven cell distribution"
        ],
        typical_fixes=[
            "Reduce target utilization",
            "Adjust floorplan to remove bottlenecks",
            "Spread cells more evenly",
            "Add placement blockages strategically"
        ],
        fix_level=FixLevel.FLOORPLAN,
        confidence_when_matched=Confidence.HIGH
    ),
    
    FailureSignature(
        stage=FailureStage.PLACEMENT,
        category=FailureCategory.AREA,
        pattern=r"legalization\s*(?:fail|error)",
        description="Cannot legalize cell placement",
        typical_causes=[
            "Overlapping cells",
            "Cells outside die boundary",
            "Row alignment issues",
            "Site compatibility problems"
        ],
        typical_fixes=[
            "Increase die area",
            "Reduce placement density",
            "Fix row definitions",
            "Check cell library compatibility"
        ],
        fix_level=FixLevel.FLOORPLAN,
        confidence_when_matched=Confidence.HIGH
    ),
    
    # ─────────────────────────────────────────────────────────────────────────
    # ROUTING FAILURES
    # ─────────────────────────────────────────────────────────────────────────
    FailureSignature(
        stage=FailureStage.ROUTING,
        category=FailureCategory.CONGESTION,
        pattern=r"(?:routing|global\s*route)\s*(?:congestion|overflow)",
        description="Routing congestion - cannot complete all routes",
        typical_causes=[
            "Too many wires in localized area",
            "Insufficient routing resources",
            "Poor placement causing long detours",
            "Pin density too high"
        ],
        typical_fixes=[
            "Improve placement to reduce wirelength",
            "Increase die area for more routing resources",
            "Add routing blockages to spread traffic",
            "Use more routing layers"
        ],
        fix_level=FixLevel.PLACEMENT,
        confidence_when_matched=Confidence.HIGH
    ),
    
    FailureSignature(
        stage=FailureStage.ROUTING,
        category=FailureCategory.DRC,
        pattern=r"DRC\s*(?:violation|error).*?(\d+)",
        description="Design Rule Check violations in routing",
        typical_causes=[
            "Minimum spacing violations",
            "Minimum width violations",
            "Via enclosure violations",
            "Metal density violations"
        ],
        typical_fixes=[
            "Re-route with stricter DRC settings",
            "Reduce routing density",
            "Use different routing layers",
            "Fix specific DRC violations manually"
        ],
        fix_level=FixLevel.ROUTING,
        confidence_when_matched=Confidence.VERY_HIGH
    ),
    
    FailureSignature(
        stage=FailureStage.ROUTING,
        category=FailureCategory.DRC,
        pattern=r"(?:short|open)\s*(?:circuit|net)",
        description="Short circuit or open net in routing",
        typical_causes=[
            "Routing overlap",
            "Unconnected pins",
            "Via failures",
            "Antenna violations causing opens"
        ],
        typical_fixes=[
            "Re-route affected nets",
            "Fix via connections",
            "Add antenna diodes",
            "Check pin connectivity"
        ],
        fix_level=FixLevel.ROUTING,
        confidence_when_matched=Confidence.VERY_HIGH
    ),
    
    # ─────────────────────────────────────────────────────────────────────────
    # CLOCK TREE FAILURES
    # ─────────────────────────────────────────────────────────────────────────
    FailureSignature(
        stage=FailureStage.CTS,
        category=FailureCategory.CLOCK,
        pattern=r"clock\s*skew.*?([\d.]+)\s*(?:ns|ps)",
        description="Excessive clock skew",
        typical_causes=[
            "Unbalanced clock tree",
            "Long clock routes",
            "Insufficient clock buffers",
            "Clock domain issues"
        ],
        typical_fixes=[
            "Rerun CTS with tighter skew target",
            "Add more clock buffers",
            "Optimize clock tree topology",
            "Check clock constraints"
        ],
        fix_level=FixLevel.CTS,
        confidence_when_matched=Confidence.HIGH
    ),
    
    FailureSignature(
        stage=FailureStage.CTS,
        category=FailureCategory.CLOCK,
        pattern=r"clock\s*(?:latency|insertion\s*delay).*?([\d.]+)",
        description="Clock latency too high",
        typical_causes=[
            "Too many buffer stages",
            "Long clock routing",
            "Suboptimal buffer placement"
        ],
        typical_fixes=[
            "Optimize CTS for lower latency",
            "Use faster clock buffers",
            "Improve clock tree placement"
        ],
        fix_level=FixLevel.CTS,
        confidence_when_matched=Confidence.MEDIUM
    ),
    
    # ─────────────────────────────────────────────────────────────────────────
    # SYNTHESIS FAILURES
    # ─────────────────────────────────────────────────────────────────────────
    FailureSignature(
        stage=FailureStage.SYNTHESIS,
        category=FailureCategory.SYNTHESIS,
        pattern=r"(?:unmapped|unresolved)\s*(?:cell|instance)",
        description="Cannot map design to target technology",
        typical_causes=[
            "Using constructs not supported by library",
            "Missing cell definitions",
            "Technology library issues"
        ],
        typical_fixes=[
            "Modify RTL to use supported constructs",
            "Check technology library compatibility",
            "Use different synthesis settings"
        ],
        fix_level=FixLevel.RTL,
        confidence_when_matched=Confidence.HIGH
    ),
    
    FailureSignature(
        stage=FailureStage.SYNTHESIS,
        category=FailureCategory.AREA,
        pattern=r"area.*?exceed|too\s*(?:large|many)\s*(?:gates|cells)",
        description="Synthesized design too large",
        typical_causes=[
            "Inefficient RTL coding",
            "Unnecessary logic duplication",
            "Large memories inferred",
            "Unoptimized arithmetic"
        ],
        typical_fixes=[
            "Optimize RTL for area",
            "Use resource sharing",
            "Replace large memories with generated IPs",
            "Use more efficient arithmetic implementations"
        ],
        fix_level=FixLevel.RTL,
        confidence_when_matched=Confidence.HIGH
    ),
    
    # ─────────────────────────────────────────────────────────────────────────
    # SIGNAL INTEGRITY FAILURES
    # ─────────────────────────────────────────────────────────────────────────
    FailureSignature(
        stage=FailureStage.POST_LAYOUT_TIMING,
        category=FailureCategory.SIGNAL_INTEGRITY,
        pattern=r"crosstalk|coupling|noise\s*(?:violation|margin)",
        description="Signal integrity issues from crosstalk",
        typical_causes=[
            "Long parallel routing",
            "Aggressive timing causing coupling",
            "Insufficient shielding",
            "High activity nets adjacent"
        ],
        typical_fixes=[
            "Add shielding on sensitive nets",
            "Increase spacing between critical nets",
            "Use different routing layers",
            "Add repeaters to break long parallel runs"
        ],
        fix_level=FixLevel.ROUTING,
        confidence_when_matched=Confidence.MEDIUM
    ),
    
    FailureSignature(
        stage=FailureStage.POST_LAYOUT_TIMING,
        category=FailureCategory.POWER,
        pattern=r"IR\s*drop|voltage\s*drop.*?([\d.]+)",
        description="Power grid IR drop too high",
        typical_causes=[
            "Insufficient power grid",
            "High current density",
            "Poor power grid connectivity",
            "Simultaneous switching"
        ],
        typical_fixes=[
            "Strengthen power grid",
            "Add more power straps",
            "Improve power grid mesh density",
            "Spread high-activity cells"
        ],
        fix_level=FixLevel.FLOORPLAN,
        confidence_when_matched=Confidence.HIGH
    ),
]


# ═══════════════════════════════════════════════════════════════════════════════
# ANALYSIS STRATEGIES
# ═══════════════════════════════════════════════════════════════════════════════

class AnalysisStrategy(ABC):
    """Base class for analysis strategies"""
    
    @abstractmethod
    def analyze(self, physical_result: Dict, design_info: Dict) -> List[Hypothesis]:
        pass


class TimingAnalysisStrategy(AnalysisStrategy):
    """Specialized analysis for timing failures"""
    
    def analyze(self, physical_result: Dict, design_info: Dict) -> List[Hypothesis]:
        hypotheses = []
        
        timing = physical_result.get('timing_report') or physical_result.get('timing', {})
        if not timing:
            return hypotheses
        
        wns = timing.get('wns', 0)
        tns = timing.get('tns', 0)
        num_violations = timing.get('num_setup_violations', 0)
        critical_paths = timing.get('critical_paths', [])
        
        if wns >= 0:
            return hypotheses  # No timing violations
        
        # Analyze severity
        slack_deficit = abs(wns)
        
        # HYPOTHESIS 1: Critical timing violation (needs RTL change)
        if slack_deficit > 1.0:
            hypotheses.append(self._create_critical_timing_hypothesis(
                wns, tns, num_violations, critical_paths, design_info
            ))
        
        # HYPOTHESIS 2: Moderate timing violation (optimization may help)
        elif slack_deficit > 0.3:
            hypotheses.append(self._create_moderate_timing_hypothesis(
                wns, tns, num_violations, critical_paths
            ))
        
        # HYPOTHESIS 3: Minor timing violation (physical fixes may help)
        else:
            hypotheses.append(self._create_minor_timing_hypothesis(
                wns, tns, num_violations
            ))
        
        # Sort by probability
        hypotheses.sort(key=lambda h: h.probability, reverse=True)
        return hypotheses
    
    def _create_critical_timing_hypothesis(
        self, wns: float, tns: float, num_violations: int,
        critical_paths: List, design_info: Dict
    ) -> Hypothesis:
        """Create hypothesis for critical timing violation"""
        
        # Analyze critical path characteristics
        path_analysis = self._analyze_critical_paths(critical_paths)
        
        root_cause = RootCause(
            description=f"Critical timing violation: {wns:.3f}ns slack deficit. "
                       f"Design cannot meet target frequency with current architecture.",
            category=FailureCategory.TIMING,
            evidence=[
                f"WNS = {wns:.3f}ns (target: >= 0ns)",
                f"TNS = {tns:.3f}ns across {num_violations} paths",
                f"Slack deficit > 1.0ns indicates architectural issue",
                path_analysis.get('evidence', 'Critical path analysis unavailable')
            ],
            confidence=Confidence.VERY_HIGH,
            affected_signals=path_analysis.get('signals', []),
            metrics={'wns': wns, 'tns': tns, 'num_violations': num_violations}
        )
        
        fixes = [
            FixRecommendation(
                fix_level=FixLevel.RTL,
                strategy="pipeline_insertion",
                description="Insert pipeline registers to break long combinational paths",
                specific_actions=[
                    "Identify the longest combinational path",
                    "Insert a register stage at the midpoint",
                    "Update control logic for additional cycle latency",
                    "Verify functionality with testbench"
                ],
                expected_improvement=f"Expected to recover {abs(wns)*0.6:.2f}ns or more",
                risk="Adds latency, may require control logic changes",
                confidence=Confidence.HIGH,
                urgency=FixUrgency.CRITICAL,
                estimated_effort="medium",
                code_changes_required=True
            ),
            FixRecommendation(
                fix_level=FixLevel.RTL,
                strategy="logic_restructuring",
                description="Restructure combinational logic to reduce depth",
                specific_actions=[
                    "Convert sequential operations to parallel where possible",
                    "Use tree structures instead of chains",
                    "Consider using dedicated hardware blocks",
                    "Simplify complex expressions"
                ],
                expected_improvement=f"Expected to recover {abs(wns)*0.4:.2f}ns",
                risk="May change area/power characteristics",
                confidence=Confidence.MEDIUM,
                urgency=FixUrgency.HIGH,
                estimated_effort="large",
                code_changes_required=True
            ),
            FixRecommendation(
                fix_level=FixLevel.CONSTRAINTS,
                strategy="frequency_reduction",
                description="Reduce target frequency to match design capability",
                specific_actions=[
                    f"Calculate achievable frequency: ~{self._calc_achievable_freq(wns, design_info):.1f} MHz",
                    "Update SDC with new clock period",
                    "Re-run timing analysis to verify"
                ],
                expected_improvement="Will meet timing at lower frequency",
                risk="Reduced performance, may not meet system requirements",
                confidence=Confidence.VERY_HIGH,
                urgency=FixUrgency.MEDIUM,
                estimated_effort="trivial",
                constraint_changes_required=True,
                parameter_changes={'suggested_frequency_mhz': self._calc_achievable_freq(wns, design_info)}
            )
        ]
        
        return Hypothesis(
            root_cause=root_cause,
            fix_recommendations=fixes,
            probability=0.90,
            supporting_evidence=[
                "Large slack deficit indicates fundamental issue",
                "Physical optimizations unlikely to recover >1ns"
            ]
        )
    
    def _create_moderate_timing_hypothesis(
        self, wns: float, tns: float, num_violations: int, critical_paths: List
    ) -> Hypothesis:
        """Create hypothesis for moderate timing violation"""
        
        root_cause = RootCause(
            description=f"Moderate timing violation: {wns:.3f}ns slack deficit. "
                       f"May be fixable with optimization or minor RTL changes.",
            category=FailureCategory.TIMING,
            evidence=[
                f"WNS = {wns:.3f}ns (0.3ns < deficit < 1.0ns)",
                f"TNS = {tns:.3f}ns across {num_violations} paths",
                "Moderate deficit may be recoverable with targeted fixes"
            ],
            confidence=Confidence.HIGH,
            metrics={'wns': wns, 'tns': tns, 'num_violations': num_violations}
        )
        
        fixes = [
            FixRecommendation(
                fix_level=FixLevel.RTL,
                strategy="targeted_optimization",
                description="Optimize specific logic causing violations",
                specific_actions=[
                    "Identify registers on critical path",
                    "Simplify logic between those registers",
                    "Consider retiming (moving logic across register boundaries)",
                    "Use faster operations (shift vs multiply by power of 2)"
                ],
                expected_improvement=f"Expected to recover {abs(wns)*0.7:.2f}ns",
                risk="Minor code changes, low regression risk",
                confidence=Confidence.HIGH,
                urgency=FixUrgency.HIGH,
                estimated_effort="small",
                code_changes_required=True
            ),
            FixRecommendation(
                fix_level=FixLevel.PLACEMENT,
                strategy="placement_optimization",
                description="Optimize placement to reduce wire delays",
                specific_actions=[
                    "Enable timing-driven placement",
                    "Increase placement effort level",
                    "Add placement constraints for critical paths",
                    "Consider manual placement of critical cells"
                ],
                expected_improvement=f"Expected to recover {abs(wns)*0.3:.2f}ns",
                risk="May increase runtime, limited improvement potential",
                confidence=Confidence.MEDIUM,
                urgency=FixUrgency.MEDIUM,
                estimated_effort="small",
                parameter_changes={'placement_effort': 'high', 'timing_driven': True}
            ),
            FixRecommendation(
                fix_level=FixLevel.CTS,
                strategy="clock_optimization",
                description="Optimize clock tree to improve useful skew",
                specific_actions=[
                    "Enable useful skew optimization",
                    "Tighten clock skew targets",
                    "Consider clock tree restructuring"
                ],
                expected_improvement="May recover 0.1-0.3ns through skew optimization",
                risk="May affect hold timing",
                confidence=Confidence.MEDIUM,
                urgency=FixUrgency.MEDIUM,
                estimated_effort="small",
                parameter_changes={'useful_skew': True, 'skew_target_ns': 0.05}
            )
        ]
        
        return Hypothesis(
            root_cause=root_cause,
            fix_recommendations=fixes,
            probability=0.75,
            supporting_evidence=[
                "Moderate slack deficit",
                "Multiple fix strategies available"
            ]
        )
    
    def _create_minor_timing_hypothesis(
        self, wns: float, tns: float, num_violations: int
    ) -> Hypothesis:
        """Create hypothesis for minor timing violation"""
        
        root_cause = RootCause(
            description=f"Minor timing violation: {wns:.3f}ns slack deficit. "
                       f"Likely fixable with physical design optimization.",
            category=FailureCategory.TIMING,
            evidence=[
                f"WNS = {wns:.3f}ns (deficit < 0.3ns)",
                f"TNS = {tns:.3f}ns across {num_violations} paths",
                "Small deficit typically recoverable with physical optimization"
            ],
            confidence=Confidence.HIGH,
            metrics={'wns': wns, 'tns': tns, 'num_violations': num_violations}
        )
        
        fixes = [
            FixRecommendation(
                fix_level=FixLevel.ROUTING,
                strategy="routing_optimization",
                description="Optimize routing for critical paths",
                specific_actions=[
                    "Enable timing-driven routing",
                    "Increase routing effort",
                    "Allow detour routing for critical nets",
                    "Use higher metal layers for critical paths"
                ],
                expected_improvement=f"Expected to recover {abs(wns):.2f}ns or more",
                risk="May increase routing runtime",
                confidence=Confidence.HIGH,
                urgency=FixUrgency.HIGH,
                estimated_effort="trivial",
                parameter_changes={'routing_effort': 'high', 'timing_driven_routing': True}
            ),
            FixRecommendation(
                fix_level=FixLevel.PLACEMENT,
                strategy="incremental_optimization",
                description="Run incremental timing optimization",
                specific_actions=[
                    "Enable post-route optimization",
                    "Allow cell sizing",
                    "Enable buffer insertion",
                    "Run timing recovery"
                ],
                expected_improvement="Typically recovers 0.1-0.5ns",
                risk="May slightly increase area",
                confidence=Confidence.HIGH,
                urgency=FixUrgency.HIGH,
                estimated_effort="trivial",
                parameter_changes={'post_route_opt': True, 'sizing': True}
            )
        ]
        
        return Hypothesis(
            root_cause=root_cause,
            fix_recommendations=fixes,
            probability=0.85,
            supporting_evidence=[
                "Small slack deficit",
                "Physical optimization usually sufficient"
            ]
        )
    
    def _analyze_critical_paths(self, critical_paths: List) -> Dict:
        """Analyze critical path characteristics"""
        if not critical_paths:
            return {'evidence': 'No critical path data available', 'signals': []}
        
        signals = []
        for path in critical_paths[:5]:
            if isinstance(path, dict):
                signals.append(path.get('startpoint', ''))
                signals.append(path.get('endpoint', ''))
        
        return {
            'evidence': f"Analyzed {len(critical_paths)} critical paths",
            'signals': list(set([s for s in signals if s]))
        }
    
    def _calc_achievable_freq(self, wns: float, design_info: Dict) -> float:
        """Calculate achievable frequency based on WNS"""
        target_freq = design_info.get('target_frequency_mhz', 100.0)
        target_period = 1000.0 / target_freq
        achieved_period = target_period - wns  # wns is negative
        return 1000.0 / achieved_period


class CongestionAnalysisStrategy(AnalysisStrategy):
    """Specialized analysis for congestion failures"""
    
    def analyze(self, physical_result: Dict, design_info: Dict) -> List[Hypothesis]:
        hypotheses = []
        
        placement = physical_result.get('placement_report') or physical_result.get('placement', {})
        routing = physical_result.get('routing_report') or physical_result.get('routing', {})
        
        utilization = placement.get('utilization', 0)
        
        # High utilization causing congestion
        if utilization > 80:
            hypotheses.append(self._create_high_utilization_hypothesis(utilization, design_info))
        
        # Routing congestion
        if routing.get('congestion_hotspots'):
            hypotheses.append(self._create_routing_congestion_hypothesis(routing))
        
        return hypotheses
    
    def _create_high_utilization_hypothesis(
        self, utilization: float, design_info: Dict
    ) -> Hypothesis:
        """Create hypothesis for high utilization issues"""
        
        root_cause = RootCause(
            description=f"High utilization ({utilization:.1f}%) causing placement/routing difficulties",
            category=FailureCategory.CONGESTION,
            evidence=[
                f"Utilization = {utilization:.1f}% (recommended < 70%)",
                "High utilization reduces routing resources",
                "May cause timing degradation"
            ],
            confidence=Confidence.HIGH,
            metrics={'utilization': utilization}
        )
        
        fixes = [
            FixRecommendation(
                fix_level=FixLevel.FLOORPLAN,
                strategy="increase_die_area",
                description="Increase die area to reduce utilization",
                specific_actions=[
                    f"Increase die dimensions by {((utilization/60)**0.5 - 1)*100:.0f}%",
                    "Re-run floorplanning",
                    "Verify timing with new area"
                ],
                expected_improvement=f"Reduce utilization to ~60%",
                risk="Increases cost, may affect timing",
                confidence=Confidence.VERY_HIGH,
                urgency=FixUrgency.HIGH,
                estimated_effort="trivial",
                parameter_changes={'target_utilization': 0.6}
            ),
            FixRecommendation(
                fix_level=FixLevel.RTL,
                strategy="area_optimization",
                description="Optimize RTL to reduce gate count",
                specific_actions=[
                    "Remove redundant logic",
                    "Use resource sharing",
                    "Optimize state machines",
                    "Consider architectural changes"
                ],
                expected_improvement="May reduce area by 10-30%",
                risk="Requires RTL changes and re-verification",
                confidence=Confidence.MEDIUM,
                urgency=FixUrgency.MEDIUM,
                estimated_effort="large",
                code_changes_required=True
            )
        ]
        
        return Hypothesis(
            root_cause=root_cause,
            fix_recommendations=fixes,
            probability=0.85,
            supporting_evidence=[f"Utilization {utilization:.1f}% exceeds 70% threshold"]
        )
    
    def _create_routing_congestion_hypothesis(self, routing: Dict) -> Hypothesis:
        """Create hypothesis for routing congestion"""
        
        hotspots = routing.get('congestion_hotspots', [])
        
        root_cause = RootCause(
            description=f"Routing congestion with {len(hotspots)} hotspot(s)",
            category=FailureCategory.CONGESTION,
            evidence=[
                f"Found {len(hotspots)} congestion hotspots",
                "Local routing resources exhausted"
            ],
            confidence=Confidence.HIGH,
            metrics={'num_hotspots': len(hotspots)}
        )
        
        fixes = [
            FixRecommendation(
                fix_level=FixLevel.PLACEMENT,
                strategy="spread_cells",
                description="Improve cell distribution to reduce local congestion",
                specific_actions=[
                    "Enable congestion-aware placement",
                    "Add placement density constraints",
                    "Spread cells near hotspots"
                ],
                expected_improvement="Reduce local congestion",
                risk="May increase wirelength",
                confidence=Confidence.HIGH,
                urgency=FixUrgency.HIGH,
                estimated_effort="small"
            ),
            FixRecommendation(
                fix_level=FixLevel.ROUTING,
                strategy="layer_optimization",
                description="Optimize routing layer usage",
                specific_actions=[
                    "Use more routing layers",
                    "Adjust track density",
                    "Enable non-default rules for wide buses"
                ],
                expected_improvement="Better routing resource utilization",
                risk="May increase routing runtime",
                confidence=Confidence.MEDIUM,
                urgency=FixUrgency.MEDIUM,
                estimated_effort="small"
            )
        ]
        
        return Hypothesis(
            root_cause=root_cause,
            fix_recommendations=fixes,
            probability=0.75,
            supporting_evidence=hotspots[:3]
        )


class SynthesisAnalysisStrategy(AnalysisStrategy):
    """Specialized analysis for synthesis failures"""
    
    def analyze(self, physical_result: Dict, design_info: Dict) -> List[Hypothesis]:
        hypotheses = []
        
        synthesis = physical_result.get('synthesis_report') or physical_result.get('synthesis', {})
        if not synthesis:
            return hypotheses
        
        errors = synthesis.get('errors', [])
        warnings = synthesis.get('warnings', [])
        
        for error in errors:
            error_lower = error.lower()
            
            if 'unmapped' in error_lower or 'unresolved' in error_lower:
                hypotheses.append(self._create_unmapped_cell_hypothesis(error))
            elif 'area' in error_lower or 'size' in error_lower:
                hypotheses.append(self._create_area_hypothesis(synthesis))
            elif 'memory' in error_lower or 'ram' in error_lower:
                hypotheses.append(self._create_memory_hypothesis(error))
        
        return hypotheses
    
    def _create_unmapped_cell_hypothesis(self, error: str) -> Hypothesis:
        """Create hypothesis for unmapped cells"""
        
        root_cause = RootCause(
            description="Synthesis cannot map design to target technology",
            category=FailureCategory.SYNTHESIS,
            evidence=[error, "Check RTL for unsupported constructs"],
            confidence=Confidence.HIGH
        )
        
        fixes = [
            FixRecommendation(
                fix_level=FixLevel.RTL,
                strategy="modify_constructs",
                description="Modify RTL to use supported constructs",
                specific_actions=[
                    "Replace unsupported operators",
                    "Use explicit instantiation for complex cells",
                    "Check technology library compatibility"
                ],
                expected_improvement="Design will synthesize correctly",
                risk="Requires RTL changes",
                confidence=Confidence.HIGH,
                urgency=FixUrgency.CRITICAL,
                estimated_effort="medium",
                code_changes_required=True
            )
        ]
        
        return Hypothesis(
            root_cause=root_cause,
            fix_recommendations=fixes,
            probability=0.90,
            supporting_evidence=[error]
        )
    
    def _create_area_hypothesis(self, synthesis: Dict) -> Hypothesis:
        """Create hypothesis for area issues"""
        
        num_cells = synthesis.get('num_cells', 0)
        
        root_cause = RootCause(
            description=f"Synthesized design too large ({num_cells} cells)",
            category=FailureCategory.AREA,
            evidence=[f"Cell count: {num_cells}", "Design exceeds area budget"],
            confidence=Confidence.HIGH,
            metrics={'num_cells': num_cells}
        )
        
        fixes = [
            FixRecommendation(
                fix_level=FixLevel.RTL,
                strategy="area_reduction",
                description="Reduce design size through RTL optimization",
                specific_actions=[
                    "Enable resource sharing in synthesis",
                    "Remove redundant logic",
                    "Use smaller data widths where possible",
                    "Consider algorithmic optimizations"
                ],
                expected_improvement="May reduce area by 10-40%",
                risk="May impact timing or functionality",
                confidence=Confidence.MEDIUM,
                urgency=FixUrgency.HIGH,
                estimated_effort="large",
                code_changes_required=True
            )
        ]
        
        return Hypothesis(
            root_cause=root_cause,
            fix_recommendations=fixes,
            probability=0.80,
            supporting_evidence=[f"Cell count: {num_cells}"]
        )
    
    def _create_memory_hypothesis(self, error: str) -> Hypothesis:
        """Create hypothesis for memory inference issues"""
        
        root_cause = RootCause(
            description="Large memory inferred from RTL",
            category=FailureCategory.AREA,
            evidence=[error, "Memory should use generated IP or SRAM macros"],
            confidence=Confidence.HIGH
        )
        
        fixes = [
            FixRecommendation(
                fix_level=FixLevel.RTL,
                strategy="use_memory_macro",
                description="Replace inferred memory with IP or macro",
                specific_actions=[
                    "Generate memory IP for large arrays",
                    "Use SRAM compiler",
                    "Instantiate memory macro explicitly"
                ],
                expected_improvement="Significant area reduction",
                risk="Requires IP generation and integration",
                confidence=Confidence.HIGH,
                urgency=FixUrgency.HIGH,
                estimated_effort="medium",
                code_changes_required=True
            )
        ]
        
        return Hypothesis(
            root_cause=root_cause,
            fix_recommendations=fixes,
            probability=0.85,
            supporting_evidence=[error]
        )


# ═══════════════════════════════════════════════════════════════════════════════
# MAIN REASONER CLASS
# ═══════════════════════════════════════════════════════════════════════════════

class PhysicalReasonerAgent:
    """
    The Brain of Physical Design Debugging
    
    Analyzes physical design failures and provides:
    1. Root cause identification with confidence scoring
    2. Multiple hypotheses ranked by probability
    3. Specific fix recommendations at appropriate level
    4. Detailed evidence and analysis
    
    Usage:
        reasoner = PhysicalReasonerAgent()
        result = reasoner.analyze(physical_result, design_info)
        
        if result.best_hypothesis:
            print(f"Root cause: {result.best_hypothesis.root_cause.description}")
            for fix in result.best_hypothesis.fix_recommendations:
                print(f"Fix: {fix.description}")
    """
    
    def __init__(self, verbose: bool = True):
        """Initialize the Physical Reasoner Agent"""
        self.verbose = verbose
        self.failure_signatures = FAILURE_SIGNATURES
        
        # Analysis strategies
        self.strategies = {
            FailureCategory.TIMING: TimingAnalysisStrategy(),
            FailureCategory.CONGESTION: CongestionAnalysisStrategy(),
            FailureCategory.AREA: CongestionAnalysisStrategy(),  # Uses same strategy
            FailureCategory.SYNTHESIS: SynthesisAnalysisStrategy(),
        }
        
        # Statistics
        self.stats = {
            'analyses_performed': 0,
            'hypotheses_generated': 0,
            'rtl_fixes_recommended': 0,
            'physical_fixes_recommended': 0
        }
        
        logger.info("PhysicalReasonerAgent initialized")
    
    def analyze(
        self,
        physical_result: Dict,
        design_info: Optional[Dict] = None,
        verilog_code: Optional[str] = None
    ) -> PhysicalReasoningResult:
        """
        Analyze physical design failure and determine root cause.
        
        Args:
            physical_result: Result from OpenROAD client (PhysicalDesignResult.to_dict())
            design_info: Optional design context (target frequency, constraints, etc.)
            verilog_code: Optional original Verilog code for deeper analysis
            
        Returns:
            PhysicalReasoningResult with hypotheses and recommendations
        """
        self.stats['analyses_performed'] += 1
        
        if design_info is None:
            design_info = {}
        
        logger.info("Starting physical design failure analysis")
        
        # Step 1: Determine failure stage
        failure_stage = self._identify_failure_stage(physical_result)
        logger.info(f"Identified failure stage: {failure_stage.value}")
        
        # Step 2: Categorize failure
        failure_category = self._categorize_failure(physical_result, failure_stage)
        logger.info(f"Failure category: {failure_category.value}")
        
        # Step 3: Match against known failure signatures
        signature_matches = self._match_signatures(physical_result, failure_stage)
        
        # Step 4: Run specialized analysis strategies
        hypotheses = []
        
        # Strategy-based analysis
        strategy = self.strategies.get(failure_category)
        if strategy:
            strategy_hypotheses = strategy.analyze(physical_result, design_info)
            hypotheses.extend(strategy_hypotheses)
        
        # Signature-based hypotheses
        for sig, match_data in signature_matches:
            sig_hypothesis = self._create_hypothesis_from_signature(sig, match_data, physical_result)
            hypotheses.append(sig_hypothesis)
        
        # Step 5: If no hypotheses, create generic one
        if not hypotheses:
            hypotheses.append(self._create_generic_hypothesis(physical_result, failure_stage))
        
        # Step 6: Rank hypotheses
        hypotheses.sort(key=lambda h: h.probability, reverse=True)
        
        # Step 7: Determine overall recommended fix level
        best_hypothesis = hypotheses[0] if hypotheses else None
        recommended_level = self._determine_recommended_fix_level(hypotheses)
        
        # Update statistics
        self.stats['hypotheses_generated'] += len(hypotheses)
        for h in hypotheses:
            for fix in h.fix_recommendations:
                if fix.fix_level == FixLevel.RTL:
                    self.stats['rtl_fixes_recommended'] += 1
                else:
                    self.stats['physical_fixes_recommended'] += 1
        
        # Build result
        result = PhysicalReasoningResult(
            success=True,
            failure_stage=failure_stage,
            failure_category=failure_category,
            hypotheses=hypotheses,
            best_hypothesis=best_hypothesis,
            recommended_fix_level=recommended_level,
            summary=self._generate_summary(best_hypothesis, failure_stage),
            detailed_analysis=self._generate_detailed_analysis(hypotheses, physical_result),
            metrics_analyzed=self._extract_metrics(physical_result),
            warnings=self._generate_warnings(hypotheses)
        )
        
        logger.info(f"Analysis complete: {len(hypotheses)} hypotheses generated")
        
        return result
    
    def _identify_failure_stage(self, physical_result: Dict) -> FailureStage:
        """Identify which stage of physical design failed"""
        
        # Check stopped_at_stage
        stopped_at = physical_result.get('stopped_at_stage')
        if stopped_at:
            try:
                return FailureStage(stopped_at)
            except ValueError:
                pass
        
        # Check individual stage results
        stages = physical_result.get('stages', {})
        for stage_name in ['synthesis', 'floorplan', 'placement', 'cts', 'routing', 'finishing']:
            stage_data = stages.get(stage_name, {})
            if stage_data.get('status') == 'failed':
                try:
                    return FailureStage(stage_name)
                except ValueError:
                    pass
        
        # Check timing
        timing = physical_result.get('timing') or physical_result.get('timing_report', {})
        if timing and not timing.get('passed', True):
            return FailureStage.POST_LAYOUT_TIMING
        
        # Check synthesis
        synthesis = physical_result.get('synthesis') or physical_result.get('synthesis_report', {})
        if synthesis and not synthesis.get('passed', True):
            return FailureStage.SYNTHESIS
        
        return FailureStage.UNKNOWN
    
    def _categorize_failure(self, physical_result: Dict, stage: FailureStage) -> FailureCategory:
        """Categorize the type of failure"""
        
        # Check timing
        timing = physical_result.get('timing') or physical_result.get('timing_report', {})
        if timing:
            wns = timing.get('wns', 0)
            if wns < 0:
                return FailureCategory.TIMING
        
        # Check placement
        placement = physical_result.get('placement') or physical_result.get('placement_report', {})
        if placement:
            utilization = placement.get('utilization', 0)
            if utilization > 80:
                return FailureCategory.AREA
        
        # Check routing
        routing = physical_result.get('routing') or physical_result.get('routing_report', {})
        if routing:
            drc = routing.get('num_drc_violations', 0)
            if drc > 0:
                return FailureCategory.DRC
            if routing.get('congestion_hotspots'):
                return FailureCategory.CONGESTION
        
        # Stage-based defaults
        stage_to_category = {
            FailureStage.SYNTHESIS: FailureCategory.SYNTHESIS,
            FailureStage.FLOORPLAN: FailureCategory.AREA,
            FailureStage.PLACEMENT: FailureCategory.CONGESTION,
            FailureStage.CTS: FailureCategory.CLOCK,
            FailureStage.ROUTING: FailureCategory.CONGESTION,
            FailureStage.POST_LAYOUT_TIMING: FailureCategory.TIMING,
        }
        
        return stage_to_category.get(stage, FailureCategory.UNKNOWN)
    
    def _match_signatures(
        self, physical_result: Dict, stage: FailureStage
    ) -> List[Tuple[FailureSignature, Dict]]:
        """Match against known failure signatures"""
        matches = []
        
        # Collect all text to search
        error_texts = []
        
        # Add error summary
        error_texts.append(physical_result.get('error_summary', ''))
        
        # Add stage errors
        for stage_name, stage_data in physical_result.get('stages', {}).items():
            if isinstance(stage_data, dict):
                error_texts.extend(stage_data.get('errors', []))
                error_texts.extend(stage_data.get('warnings', []))
        
        # Add synthesis errors
        synthesis = physical_result.get('synthesis') or physical_result.get('synthesis_report', {})
        if synthesis:
            error_texts.extend(synthesis.get('errors', []))
        
        combined_text = '\n'.join(str(e) for e in error_texts)
        
        # Match signatures
        for sig in self.failure_signatures:
            if sig.stage == stage or sig.stage == FailureStage.UNKNOWN:
                match = re.search(sig.pattern, combined_text, re.IGNORECASE)
                if match:
                    matches.append((sig, {'match': match, 'text': combined_text}))
        
        return matches
    
    def _create_hypothesis_from_signature(
        self, sig: FailureSignature, match_data: Dict, physical_result: Dict
    ) -> Hypothesis:
        """Create hypothesis from matched signature"""
        
        root_cause = RootCause(
            description=sig.description,
            category=sig.category,
            evidence=[
                f"Matched pattern: {sig.pattern}",
                f"Typical causes: {', '.join(sig.typical_causes[:2])}"
            ],
            confidence=sig.confidence_when_matched
        )
        
        fixes = []
        for i, fix_desc in enumerate(sig.typical_fixes[:3]):
            fixes.append(FixRecommendation(
                fix_level=sig.fix_level,
                strategy=f"signature_fix_{i+1}",
                description=fix_desc,
                specific_actions=[fix_desc],
                expected_improvement="Based on similar failures",
                risk="Standard fix approach",
                confidence=Confidence.MEDIUM,
                urgency=FixUrgency.HIGH,
                estimated_effort="medium",
                code_changes_required=(sig.fix_level == FixLevel.RTL)
            ))
        
        return Hypothesis(
            root_cause=root_cause,
            fix_recommendations=fixes,
            probability=sig.confidence_when_matched.score,
            supporting_evidence=[f"Matched known failure pattern: {sig.description}"]
        )
    
    def _create_generic_hypothesis(
        self, physical_result: Dict, stage: FailureStage
    ) -> Hypothesis:
        """Create generic hypothesis when no specific match found"""
        
        error_summary = physical_result.get('error_summary', 'Unknown error')
        
        root_cause = RootCause(
            description=f"Physical design failure at {stage.value} stage: {error_summary}",
            category=FailureCategory.UNKNOWN,
            evidence=[error_summary],
            confidence=Confidence.LOW
        )
        
        fixes = [
            FixRecommendation(
                fix_level=FixLevel.MULTI_LEVEL,
                strategy="investigation",
                description="Further investigation needed",
                specific_actions=[
                    "Review detailed log files",
                    "Check tool-specific documentation",
                    "Consult with physical design expert"
                ],
                expected_improvement="Depends on investigation",
                risk="Unknown",
                confidence=Confidence.LOW,
                urgency=FixUrgency.HIGH,
                estimated_effort="medium"
            )
        ]
        
        return Hypothesis(
            root_cause=root_cause,
            fix_recommendations=fixes,
            probability=0.3,
            supporting_evidence=["No specific pattern matched"]
        )
    
    def _determine_recommended_fix_level(self, hypotheses: List[Hypothesis]) -> FixLevel:
        """Determine overall recommended fix level from all hypotheses"""
        if not hypotheses:
            return FixLevel.MULTI_LEVEL
        
        # Count fix levels across all recommendations
        level_scores = {}
        for h in hypotheses:
            for fix in h.fix_recommendations:
                level = fix.fix_level
                score = h.probability * fix.confidence.score
                level_scores[level] = level_scores.get(level, 0) + score
        
        if not level_scores:
            return FixLevel.MULTI_LEVEL
        
        return max(level_scores, key=level_scores.get)
    
    def _generate_summary(self, best_hypothesis: Optional[Hypothesis], stage: FailureStage) -> str:
        """Generate human-readable summary"""
        if not best_hypothesis:
            return f"Physical design failed at {stage.value} stage. Unable to determine specific cause."
        
        cause = best_hypothesis.root_cause
        top_fix = best_hypothesis.fix_recommendations[0] if best_hypothesis.fix_recommendations else None
        
        summary = f"Failure at {stage.value}: {cause.description}"
        if top_fix:
            summary += f" Recommended fix: {top_fix.description} (confidence: {top_fix.confidence.value})"
        
        return summary
    
    def _generate_detailed_analysis(
        self, hypotheses: List[Hypothesis], physical_result: Dict
    ) -> str:
        """Generate detailed analysis text"""
        lines = ["=" * 70, "PHYSICAL DESIGN FAILURE ANALYSIS", "=" * 70, ""]
        
        for i, h in enumerate(hypotheses[:3], 1):
            lines.append(f"HYPOTHESIS {i} (probability: {h.probability:.0%})")
            lines.append("-" * 40)
            lines.append(f"Root Cause: {h.root_cause.description}")
            lines.append(f"Category: {h.root_cause.category.value}")
            lines.append(f"Confidence: {h.root_cause.confidence.value}")
            lines.append("")
            lines.append("Evidence:")
            for e in h.root_cause.evidence[:3]:
                lines.append(f"  • {e}")
            lines.append("")
            lines.append("Recommended Fixes:")
            for j, fix in enumerate(h.fix_recommendations[:2], 1):
                lines.append(f"  {j}. [{fix.fix_level.value.upper()}] {fix.description}")
                lines.append(f"     Effort: {fix.estimated_effort}, Urgency: {fix.urgency.value}")
            lines.append("")
        
        return "\n".join(lines)
    
    def _extract_metrics(self, physical_result: Dict) -> Dict[str, Any]:
        """Extract relevant metrics from physical result"""
        metrics = {}
        
        timing = physical_result.get('timing') or physical_result.get('timing_report', {})
        if timing:
            metrics['wns'] = timing.get('wns')
            metrics['tns'] = timing.get('tns')
            metrics['num_violations'] = timing.get('num_setup_violations', 0)
        
        synthesis = physical_result.get('synthesis') or physical_result.get('synthesis_report', {})
        if synthesis:
            metrics['num_cells'] = synthesis.get('num_cells')
        
        placement = physical_result.get('placement') or physical_result.get('placement_report', {})
        if placement:
            metrics['utilization'] = placement.get('utilization')
        
        return {k: v for k, v in metrics.items() if v is not None}
    
    def _generate_warnings(self, hypotheses: List[Hypothesis]) -> List[str]:
        """Generate warnings based on analysis"""
        warnings = []
        
        for h in hypotheses:
            if h.root_cause.confidence == Confidence.LOW:
                warnings.append("Low confidence in root cause identification - consider manual review")
            
            for fix in h.fix_recommendations:
                if fix.fix_level == FixLevel.RTL and fix.urgency == FixUrgency.CRITICAL:
                    warnings.append(f"Critical RTL change required: {fix.description}")
        
        return list(set(warnings))[:5]
    
    def get_stats(self) -> Dict:
        """Return analysis statistics"""
        return self.stats.copy()


# ═══════════════════════════════════════════════════════════════════════════════
# CONVENIENCE FUNCTIONS
# ═══════════════════════════════════════════════════════════════════════════════

def analyze_physical_failure(
    physical_result: Dict,
    design_info: Optional[Dict] = None
) -> PhysicalReasoningResult:
    """Convenience function for quick analysis"""
    reasoner = PhysicalReasonerAgent(verbose=False)
    return reasoner.analyze(physical_result, design_info)


def get_recommended_fix(
    physical_result: Dict,
    design_info: Optional[Dict] = None
) -> Optional[FixRecommendation]:
    """Get the single best fix recommendation"""
    result = analyze_physical_failure(physical_result, design_info)
    if result.best_hypothesis and result.best_hypothesis.fix_recommendations:
        return result.best_hypothesis.fix_recommendations[0]
    return None


def needs_rtl_change(physical_result: Dict) -> bool:
    """Quick check if RTL changes are needed"""
    result = analyze_physical_failure(physical_result)
    return result.recommended_fix_level == FixLevel.RTL


# ═══════════════════════════════════════════════════════════════════════════════
# MAIN - DEMO / TESTING
# ═══════════════════════════════════════════════════════════════════════════════

if __name__ == "__main__":
    # Demo with simulated failure data
    print("=" * 70)
    print("Physical Reasoner Agent Demo")
    print("=" * 70)
    
    # Simulate timing failure
    timing_failure = {
        'success': False,
        'design_name': 'test_design',
        'stopped_at_stage': 'post_layout_timing',
        'timing': {
            'passed': False,
            'wns': -1.5,
            'tns': -25.3,
            'num_setup_violations': 15,
            'target_frequency_mhz': 100.0
        },
        'synthesis': {
            'passed': True,
            'num_cells': 5000
        },
        'error_summary': 'Timing analysis failed with WNS=-1.5ns'
    }
    
    print("\n[Test 1] Critical Timing Failure")
    print("-" * 40)
    reasoner = PhysicalReasonerAgent()
    result = reasoner.analyze(timing_failure, {'target_frequency_mhz': 100.0})
    
    print(f"Summary: {result.summary}")
    print(f"Recommended Fix Level: {result.recommended_fix_level.value}")
    print(f"Number of Hypotheses: {len(result.hypotheses)}")
    
    if result.best_hypothesis:
        print(f"\nBest Hypothesis:")
        print(f"  Root Cause: {result.best_hypothesis.root_cause.description}")
        print(f"  Confidence: {result.best_hypothesis.root_cause.confidence.value}")
        print(f"  Top Fix: {result.best_hypothesis.fix_recommendations[0].description}")
    
    # Simulate congestion failure
    congestion_failure = {
        'success': False,
        'design_name': 'test_design',
        'stopped_at_stage': 'routing',
        'placement': {
            'passed': True,
            'utilization': 85.0
        },
        'routing': {
            'passed': False,
            'congestion_hotspots': ['region_1', 'region_2']
        },
        'error_summary': 'Routing congestion overflow'
    }
    
    print("\n" + "=" * 70)
    print("[Test 2] Routing Congestion Failure")
    print("-" * 40)
    result2 = reasoner.analyze(congestion_failure)
    
    print(f"Summary: {result2.summary}")
    print(f"Recommended Fix Level: {result2.recommended_fix_level.value}")
    
    # Show stats
    print("\n" + "=" * 70)
    print("Agent Statistics")
    print("-" * 40)
    stats = reasoner.get_stats()
    for key, value in stats.items():
        print(f"  {key}: {value}")
    
    print("\n" + "=" * 70)
    print("Demo complete!")
    print("=" * 70)
