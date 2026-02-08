"""
Physical Design Knowledge Graph - Neo4j Schema and Client

Stores and queries patterns from mined OpenROAD logs:
- Error patterns and their classifications
- Fix patterns with success rates
- Code examples (before/after)
- Design characteristics
- Cell patterns in critical paths

Author: Sriya
Date: February 3, 2026
"""

from neo4j import GraphDatabase
from typing import List, Dict, Optional, Any, Tuple
from dataclasses import dataclass, field
from datetime import datetime
import json
import hashlib


# ═══════════════════════════════════════════════════════════════════════════════
# DATA CLASSES
# ═══════════════════════════════════════════════════════════════════════════════

@dataclass
class FixRecommendation:
    """A recommended fix from the KG"""
    fix_type: str
    fix_level: str
    description: str
    success_rate: float
    confidence: float
    example_before: Optional[str]
    example_after: Optional[str]
    requires_restart_from: str
    latency_impact: int
    area_impact: float
    frequency_impact: float
    
    def to_dict(self) -> Dict[str, Any]:
        return {
            'fix_type': self.fix_type,
            'fix_level': self.fix_level,
            'description': self.description,
            'success_rate': self.success_rate,
            'confidence': self.confidence,
            'example_before': self.example_before,
            'example_after': self.example_after,
            'requires_restart_from': self.requires_restart_from,
            'latency_impact': self.latency_impact,
            'area_impact': self.area_impact,
            'frequency_impact': self.frequency_impact,
        }


@dataclass
class QueryResult:
    """Result from a KG query"""
    error_patterns: List[Dict[str, Any]]
    fix_recommendations: List[FixRecommendation]
    examples: List[Dict[str, str]]
    reasoning: str
    confidence: float


# ═══════════════════════════════════════════════════════════════════════════════
# KNOWLEDGE GRAPH CLIENT
# ═══════════════════════════════════════════════════════════════════════════════

class PhysicalDesignKnowledgeGraph:
    """
    Neo4j client for the Physical Design Knowledge Graph.
    
    Handles:
    - Schema creation
    - Pattern storage from mining
    - Similarity queries for healing
    - Feedback updates for learning
    """
    
    def __init__(
        self,
        uri: str,
        user: str,
        password: str,
        database: str = "neo4j"
    ):
        self.uri = uri
        self.user = user
        self.password = password
        self.database = database
        
        self.driver = GraphDatabase.driver(uri, auth=(user, password))
        self._verify_connection()
    
    def _verify_connection(self):
        """Verify the connection works"""
        with self.driver.session(database=self.database) as session:
            result = session.run("RETURN 1 AS test")
            assert result.single()["test"] == 1
    
    def close(self):
        """Close the connection"""
        self.driver.close()
    
    def __enter__(self):
        return self
    
    def __exit__(self, exc_type, exc_val, exc_tb):
        self.close()
    
    # ═══════════════════════════════════════════════════════════════════════════
    # SCHEMA CREATION
    # ═══════════════════════════════════════════════════════════════════════════
    
    def create_schema(self):
        """Create the KG schema (indexes and constraints)"""
        with self.driver.session(database=self.database) as session:
            # Constraints
            constraints = [
                "CREATE CONSTRAINT error_pattern_id IF NOT EXISTS FOR (e:ErrorPattern) REQUIRE e.pattern_id IS UNIQUE",
                "CREATE CONSTRAINT fix_pattern_id IF NOT EXISTS FOR (f:FixPattern) REQUIRE f.pattern_id IS UNIQUE",
                "CREATE CONSTRAINT stage_name IF NOT EXISTS FOR (s:Stage) REQUIRE s.name IS UNIQUE",
                "CREATE CONSTRAINT cell_pattern_id IF NOT EXISTS FOR (c:CellPattern) REQUIRE c.pattern_id IS UNIQUE",
            ]
            
            for constraint in constraints:
                try:
                    session.run(constraint)
                except Exception:
                    pass  # Constraint might already exist
            
            # Indexes
            indexes = [
                "CREATE INDEX error_type_idx IF NOT EXISTS FOR (e:ErrorPattern) ON (e.error_type)",
                "CREATE INDEX error_subtype_idx IF NOT EXISTS FOR (e:ErrorPattern) ON (e.subtype)",
                "CREATE INDEX error_stage_idx IF NOT EXISTS FOR (e:ErrorPattern) ON (e.stage)",
                "CREATE INDEX fix_type_idx IF NOT EXISTS FOR (f:FixPattern) ON (f.fix_type)",
                "CREATE INDEX fix_success_idx IF NOT EXISTS FOR (f:FixPattern) ON (f.success_rate)",
            ]
            
            for index in indexes:
                try:
                    session.run(index)
                except Exception:
                    pass
            
            # Create Stage nodes
            stages = ['synthesis', 'floorplan', 'placement', 'cts', 'routing', 'timing', 'gdsii']
            for stage in stages:
                session.run("MERGE (s:Stage {name: $name})", name=stage)
            
            print("✅ Schema created successfully")
    
    def initialize_knowledge_base(self):
        """Initialize with domain knowledge (fix patterns + error-fix relationships)"""
        self._create_fix_patterns()
        self._create_error_patterns()
        self._create_error_fix_relationships()
        print("✅ Knowledge base initialized")
    
    def _create_fix_patterns(self):
        """Create initial fix patterns"""
        fix_patterns = [
            # Timing fixes
            {
                'pattern_id': 'FIX_PIPELINE_2STAGE',
                'fix_type': 'pipeline_insertion',
                'fix_level': 'rtl',
                'description': 'Insert 2-stage pipeline to break long combinational path',
                'latency_impact_cycles': 1,
                'area_impact_percent': 5.0,
                'frequency_impact_percent': 0.0,
                'requires_restart_from': 'synthesis',
                'example_before': '''// Long combinational path
assign result = a * b * c * d;''',
                'example_after': '''// 2-stage pipeline
reg [WIDTH-1:0] stage1;
always @(posedge clk) begin
    stage1 <= a * b;
    result <= stage1 * c * d;
end''',
            },
            {
                'pattern_id': 'FIX_PIPELINE_3STAGE',
                'fix_type': 'pipeline_insertion',
                'fix_level': 'rtl',
                'description': 'Insert 3-stage pipeline for very deep combinational paths (>15 levels)',
                'latency_impact_cycles': 2,
                'area_impact_percent': 10.0,
                'frequency_impact_percent': 0.0,
                'requires_restart_from': 'synthesis',
                'example_before': '''// Very deep path
assign result = ((a * b) + (c * d)) * ((e * f) + (g * h));''',
                'example_after': '''// 3-stage pipeline
reg [WIDTH-1:0] stage1_ab, stage1_cd, stage1_ef, stage1_gh;
reg [WIDTH-1:0] stage2_left, stage2_right;
always @(posedge clk) begin
    // Stage 1: multiply
    stage1_ab <= a * b;
    stage1_cd <= c * d;
    stage1_ef <= e * f;
    stage1_gh <= g * h;
    // Stage 2: add
    stage2_left <= stage1_ab + stage1_cd;
    stage2_right <= stage1_ef + stage1_gh;
    // Stage 3: final multiply
    result <= stage2_left * stage2_right;
end''',
            },
            {
                'pattern_id': 'FIX_REGISTER_RETIMING',
                'fix_type': 'register_retiming',
                'fix_level': 'rtl',
                'description': 'Move registers to balance combinational paths',
                'latency_impact_cycles': 0,
                'area_impact_percent': 0.0,
                'frequency_impact_percent': 0.0,
                'requires_restart_from': 'synthesis',
            },
            {
                'pattern_id': 'FIX_FREQ_REDUCE_10',
                'fix_type': 'frequency_reduction',
                'fix_level': 'constraint',
                'description': 'Reduce target frequency by 10%',
                'latency_impact_cycles': 0,
                'area_impact_percent': 0.0,
                'frequency_impact_percent': -10.0,
                'requires_restart_from': 'timing',
            },
            {
                'pattern_id': 'FIX_FREQ_REDUCE_20',
                'fix_type': 'frequency_reduction',
                'fix_level': 'constraint',
                'description': 'Reduce target frequency by 20%',
                'latency_impact_cycles': 0,
                'area_impact_percent': 0.0,
                'frequency_impact_percent': -20.0,
                'requires_restart_from': 'timing',
            },
            {
                'pattern_id': 'FIX_FREQ_REDUCE_50',
                'fix_type': 'frequency_reduction',
                'fix_level': 'constraint',
                'description': 'Reduce target frequency by 50% (for severe violations)',
                'latency_impact_cycles': 0,
                'area_impact_percent': 0.0,
                'frequency_impact_percent': -50.0,
                'requires_restart_from': 'timing',
            },
            
            # Placement fixes
            {
                'pattern_id': 'FIX_AREA_INCREASE_20',
                'fix_type': 'area_increase',
                'fix_level': 'floorplan',
                'description': 'Increase die area by 20% to reduce utilization below 70%',
                'latency_impact_cycles': 0,
                'area_impact_percent': 20.0,
                'frequency_impact_percent': 0.0,
                'requires_restart_from': 'floorplan',
            },
            {
                'pattern_id': 'FIX_AREA_INCREASE_50',
                'fix_type': 'area_increase',
                'fix_level': 'floorplan',
                'description': 'Increase die area by 50% to reduce utilization below 50%',
                'latency_impact_cycles': 0,
                'area_impact_percent': 50.0,
                'frequency_impact_percent': 0.0,
                'requires_restart_from': 'floorplan',
            },
            {
                'pattern_id': 'FIX_AREA_INCREASE_100',
                'fix_type': 'area_increase',
                'fix_level': 'floorplan',
                'description': 'Double die area for very high utilization',
                'latency_impact_cycles': 0,
                'area_impact_percent': 100.0,
                'frequency_impact_percent': 0.0,
                'requires_restart_from': 'floorplan',
            },
            {
                'pattern_id': 'FIX_DENSITY_REDUCE_LOW',
                'fix_type': 'density_reduction',
                'fix_level': 'config',
                'description': 'Reduce placement density to 0.5 to spread cells',
                'latency_impact_cycles': 0,
                'area_impact_percent': 0.0,
                'frequency_impact_percent': 0.0,
                'requires_restart_from': 'placement',
            },
            {
                'pattern_id': 'FIX_DENSITY_REDUCE_VLOW',
                'fix_type': 'density_reduction',
                'fix_level': 'config',
                'description': 'Reduce placement density to 0.3 for difficult designs',
                'latency_impact_cycles': 0,
                'area_impact_percent': 0.0,
                'frequency_impact_percent': 0.0,
                'requires_restart_from': 'placement',
            },
            {
                'pattern_id': 'FIX_PLACEMENT_ITERS',
                'fix_type': 'placement_iterations',
                'fix_level': 'config',
                'description': 'Increase placement iterations for better convergence',
                'latency_impact_cycles': 0,
                'area_impact_percent': 0.0,
                'frequency_impact_percent': 0.0,
                'requires_restart_from': 'placement',
            },
            
            # Routing fixes
            {
                'pattern_id': 'FIX_ROUTE_EFFORT_HIGH',
                'fix_type': 'routing_effort',
                'fix_level': 'config',
                'description': 'Increase routing effort to find better routes',
                'latency_impact_cycles': 0,
                'area_impact_percent': 0.0,
                'frequency_impact_percent': 0.0,
                'requires_restart_from': 'routing',
            },
            {
                'pattern_id': 'FIX_SPREAD_PLACEMENT',
                'fix_type': 'spread_placement',
                'fix_level': 'config',
                'description': 'Spread placement to reduce routing congestion',
                'latency_impact_cycles': 0,
                'area_impact_percent': 0.0,
                'frequency_impact_percent': 0.0,
                'requires_restart_from': 'placement',
            },
            {
                'pattern_id': 'FIX_LAYER_ADJUSTMENT',
                'fix_type': 'layer_adjustment',
                'fix_level': 'config',
                'description': 'Adjust routing layer usage to reduce congestion on specific layers',
                'latency_impact_cycles': 0,
                'area_impact_percent': 0.0,
                'frequency_impact_percent': 0.0,
                'requires_restart_from': 'routing',
            },
            {
                'pattern_id': 'FIX_ANTENNA_DIODES',
                'fix_type': 'antenna_fix',
                'fix_level': 'config',
                'description': 'Add antenna diodes to fix antenna violations',
                'latency_impact_cycles': 0,
                'area_impact_percent': 1.0,
                'frequency_impact_percent': 0.0,
                'requires_restart_from': 'routing',
            },
            
            # I/O fixes
            {
                'pattern_id': 'FIX_PIN_LAYERS',
                'fix_type': 'pin_placement',
                'fix_level': 'config',
                'description': 'Place pins on valid routing layers (met2/met3)',
                'latency_impact_cycles': 0,
                'area_impact_percent': 0.0,
                'frequency_impact_percent': 0.0,
                'requires_restart_from': 'floorplan',
            },
            
            # Synthesis fixes
            {
                'pattern_id': 'FIX_FLATTEN_HIERARCHY',
                'fix_type': 'flatten_hierarchy',
                'fix_level': 'config',
                'description': 'Flatten design hierarchy for better optimization',
                'latency_impact_cycles': 0,
                'area_impact_percent': -5.0,
                'frequency_impact_percent': 0.0,
                'requires_restart_from': 'synthesis',
            },
            {
                'pattern_id': 'FIX_AREA_OPTIMIZE',
                'fix_type': 'area_optimization',
                'fix_level': 'config',
                'description': 'Enable aggressive area optimization in synthesis',
                'latency_impact_cycles': 0,
                'area_impact_percent': -10.0,
                'frequency_impact_percent': 0.0,
                'requires_restart_from': 'synthesis',
            },
        ]
        
        with self.driver.session(database=self.database) as session:
            for fp in fix_patterns:
                session.run("""
                    MERGE (f:FixPattern {pattern_id: $pattern_id})
                    SET f.fix_type = $fix_type,
                        f.fix_level = $fix_level,
                        f.description = $description,
                        f.latency_impact_cycles = $latency_impact_cycles,
                        f.area_impact_percent = $area_impact_percent,
                        f.frequency_impact_percent = $frequency_impact_percent,
                        f.requires_restart_from = $requires_restart_from,
                        f.example_before = $example_before,
                        f.example_after = $example_after,
                        f.total_attempts = 0,
                        f.successful_attempts = 0,
                        f.success_rate = 0.5
                """, 
                    pattern_id=fp['pattern_id'],
                    fix_type=fp['fix_type'],
                    fix_level=fp['fix_level'],
                    description=fp['description'],
                    latency_impact_cycles=fp.get('latency_impact_cycles', 0),
                    area_impact_percent=fp.get('area_impact_percent', 0.0),
                    frequency_impact_percent=fp.get('frequency_impact_percent', 0.0),
                    requires_restart_from=fp.get('requires_restart_from', ''),
                    example_before=fp.get('example_before'),
                    example_after=fp.get('example_after'),
                )
        
        print(f"  Created {len(fix_patterns)} fix patterns")
    
    def _create_error_patterns(self):
        """Create initial error patterns"""
        error_patterns = [
            # Timing errors
            {'pattern_id': 'ERR_TIMING_DEEP_COMB', 'error_type': 'timing', 'subtype': 'TIMING_DEEP_COMB', 
             'description': 'Deep combinational path (>8 logic levels)', 'stage': 'timing', 'severity': 'error',
             'typical_wns_min': -10.0, 'typical_wns_max': -2.0},
            {'pattern_id': 'ERR_TIMING_VERY_DEEP', 'error_type': 'timing', 'subtype': 'TIMING_VERY_DEEP',
             'description': 'Very deep combinational path (>15 logic levels)', 'stage': 'timing', 'severity': 'error',
             'typical_wns_min': -20.0, 'typical_wns_max': -10.0},
            {'pattern_id': 'ERR_TIMING_MILD', 'error_type': 'timing', 'subtype': 'TIMING_MILD',
             'description': 'Mild timing violation (<1ns)', 'stage': 'timing', 'severity': 'warning',
             'typical_wns_min': -1.0, 'typical_wns_max': 0.0},
            {'pattern_id': 'ERR_TIMING_MULTIPLIER', 'error_type': 'timing', 'subtype': 'TIMING_MULTIPLIER',
             'description': 'Timing violation on multiplier path', 'stage': 'timing', 'severity': 'error'},
            {'pattern_id': 'ERR_TIMING_ADDER_CHAIN', 'error_type': 'timing', 'subtype': 'TIMING_ADDER_CHAIN',
             'description': 'Timing violation on adder chain', 'stage': 'timing', 'severity': 'error'},
            {'pattern_id': 'ERR_TIMING_HOLD', 'error_type': 'timing', 'subtype': 'TIMING_HOLD',
             'description': 'Hold timing violation', 'stage': 'timing', 'severity': 'error'},
            
            # Placement errors
            {'pattern_id': 'ERR_PLACEMENT_HIGH_UTIL', 'error_type': 'placement', 'subtype': 'PLACEMENT_HIGH_UTIL',
             'description': 'Placement failed due to high utilization (>80%)', 'stage': 'placement', 'severity': 'error'},
            {'pattern_id': 'ERR_PLACEMENT_OVERFLOW', 'error_type': 'placement', 'subtype': 'PLACEMENT_OVERFLOW',
             'description': 'Placement overflow not converging', 'stage': 'placement', 'severity': 'error'},
            {'pattern_id': 'ERR_PLACEMENT_LEGALIZE', 'error_type': 'placement', 'subtype': 'PLACEMENT_LEGALIZE',
             'description': 'Cannot legalize cell placement', 'stage': 'placement', 'severity': 'error'},
            
            # Routing errors
            {'pattern_id': 'ERR_ROUTING_CONGESTION', 'error_type': 'routing', 'subtype': 'ROUTING_CONGESTION',
             'description': 'Routing congestion preventing completion', 'stage': 'routing', 'severity': 'error'},
            {'pattern_id': 'ERR_ROUTING_DRC', 'error_type': 'routing', 'subtype': 'ROUTING_DRC',
             'description': 'DRC violations after routing', 'stage': 'routing', 'severity': 'error'},
            {'pattern_id': 'ERR_ROUTING_OPEN', 'error_type': 'routing', 'subtype': 'ROUTING_OPEN_NET',
             'description': 'Open net - cannot route connection', 'stage': 'routing', 'severity': 'error'},
            {'pattern_id': 'ERR_ROUTING_SHORT', 'error_type': 'routing', 'subtype': 'ROUTING_SHORT',
             'description': 'Short circuit in routing', 'stage': 'routing', 'severity': 'error'},
            {'pattern_id': 'ERR_ROUTING_ANTENNA', 'error_type': 'routing', 'subtype': 'ROUTING_ANTENNA',
             'description': 'Antenna rule violations', 'stage': 'routing', 'severity': 'warning'},
            
            # I/O errors
            {'pattern_id': 'ERR_IO_PIN_GEOMETRY', 'error_type': 'io', 'subtype': 'IO_PIN_GEOMETRY',
             'description': 'Pin does not have geometries on valid routing layer', 'stage': 'floorplan', 'severity': 'error'},
            {'pattern_id': 'ERR_IO_PIN_MISSING', 'error_type': 'io', 'subtype': 'IO_PIN_MISSING',
             'description': 'Pin not found in design', 'stage': 'floorplan', 'severity': 'error'},
            
            # Synthesis errors
            {'pattern_id': 'ERR_SYNTH_UNMAPPED', 'error_type': 'synthesis', 'subtype': 'SYNTH_UNMAPPED',
             'description': 'Unmapped cell - cannot find in liberty', 'stage': 'synthesis', 'severity': 'error'},
            {'pattern_id': 'ERR_SYNTH_LATCH', 'error_type': 'synthesis', 'subtype': 'SYNTH_LATCH',
             'description': 'Latch inferred (usually unintended)', 'stage': 'synthesis', 'severity': 'warning'},
            {'pattern_id': 'ERR_SYNTH_MULTIDRIVEN', 'error_type': 'synthesis', 'subtype': 'SYNTH_MULTIDRIVEN',
             'description': 'Multi-driven net detected', 'stage': 'synthesis', 'severity': 'error'},
        ]
        
        with self.driver.session(database=self.database) as session:
            for ep in error_patterns:
                session.run("""
                    MERGE (e:ErrorPattern {pattern_id: $pattern_id})
                    SET e.error_type = $error_type,
                        e.subtype = $subtype,
                        e.description = $description,
                        e.stage = $stage,
                        e.severity = $severity,
                        e.typical_wns_min = $typical_wns_min,
                        e.typical_wns_max = $typical_wns_max,
                        e.occurrence_count = 0
                """,
                    pattern_id=ep['pattern_id'],
                    error_type=ep['error_type'],
                    subtype=ep['subtype'],
                    description=ep['description'],
                    stage=ep['stage'],
                    severity=ep['severity'],
                    typical_wns_min=ep.get('typical_wns_min'),
                    typical_wns_max=ep.get('typical_wns_max'),
                )
                
                # Link to stage
                session.run("""
                    MATCH (e:ErrorPattern {pattern_id: $pattern_id})
                    MATCH (s:Stage {name: $stage})
                    MERGE (e)-[:OCCURS_IN]->(s)
                """, pattern_id=ep['pattern_id'], stage=ep['stage'])
        
        print(f"  Created {len(error_patterns)} error patterns")
    
    def _create_error_fix_relationships(self):
        """Create relationships between errors and their fixes"""
        relationships = [
            # Timing: Deep combinational → Pipeline (best), Frequency reduction (fallback)
            ('ERR_TIMING_DEEP_COMB', 'FIX_PIPELINE_2STAGE', 0.92),
            ('ERR_TIMING_DEEP_COMB', 'FIX_FREQ_REDUCE_20', 0.75),
            ('ERR_TIMING_DEEP_COMB', 'FIX_REGISTER_RETIMING', 0.65),
            
            # Timing: Very deep → 3-stage pipeline
            ('ERR_TIMING_VERY_DEEP', 'FIX_PIPELINE_3STAGE', 0.88),
            ('ERR_TIMING_VERY_DEEP', 'FIX_PIPELINE_2STAGE', 0.60),
            ('ERR_TIMING_VERY_DEEP', 'FIX_FREQ_REDUCE_50', 0.70),
            
            # Timing: Mild → Frequency reduction (easiest)
            ('ERR_TIMING_MILD', 'FIX_FREQ_REDUCE_10', 0.95),
            ('ERR_TIMING_MILD', 'FIX_PIPELINE_2STAGE', 0.85),
            
            # Timing: Multiplier path → Pipeline
            ('ERR_TIMING_MULTIPLIER', 'FIX_PIPELINE_2STAGE', 0.90),
            ('ERR_TIMING_MULTIPLIER', 'FIX_PIPELINE_3STAGE', 0.85),
            
            # Timing: Adder chain → Pipeline
            ('ERR_TIMING_ADDER_CHAIN', 'FIX_PIPELINE_2STAGE', 0.88),
            
            # Placement: High utilization → Area increase
            ('ERR_PLACEMENT_HIGH_UTIL', 'FIX_AREA_INCREASE_20', 0.90),
            ('ERR_PLACEMENT_HIGH_UTIL', 'FIX_AREA_INCREASE_50', 0.95),
            ('ERR_PLACEMENT_HIGH_UTIL', 'FIX_DENSITY_REDUCE_LOW', 0.70),
            
            # Placement: Overflow → More aggressive fixes
            ('ERR_PLACEMENT_OVERFLOW', 'FIX_AREA_INCREASE_50', 0.85),
            ('ERR_PLACEMENT_OVERFLOW', 'FIX_AREA_INCREASE_100', 0.95),
            ('ERR_PLACEMENT_OVERFLOW', 'FIX_DENSITY_REDUCE_VLOW', 0.75),
            
            # Placement: Legalize → Density/Area
            ('ERR_PLACEMENT_LEGALIZE', 'FIX_DENSITY_REDUCE_LOW', 0.80),
            ('ERR_PLACEMENT_LEGALIZE', 'FIX_AREA_INCREASE_20', 0.85),
            
            # Routing: Congestion → Spread placement, layer adjustment
            ('ERR_ROUTING_CONGESTION', 'FIX_SPREAD_PLACEMENT', 0.82),
            ('ERR_ROUTING_CONGESTION', 'FIX_LAYER_ADJUSTMENT', 0.70),
            ('ERR_ROUTING_CONGESTION', 'FIX_ROUTE_EFFORT_HIGH', 0.65),
            ('ERR_ROUTING_CONGESTION', 'FIX_AREA_INCREASE_20', 0.60),
            
            # Routing: DRC → Re-route with effort
            ('ERR_ROUTING_DRC', 'FIX_ROUTE_EFFORT_HIGH', 0.75),
            ('ERR_ROUTING_DRC', 'FIX_SPREAD_PLACEMENT', 0.65),
            
            # Routing: Antenna → Diodes
            ('ERR_ROUTING_ANTENNA', 'FIX_ANTENNA_DIODES', 0.95),
            
            # I/O: Pin geometry → Pin layers fix
            ('ERR_IO_PIN_GEOMETRY', 'FIX_PIN_LAYERS', 0.98),
        ]
        
        with self.driver.session(database=self.database) as session:
            for error_id, fix_id, confidence in relationships:
                session.run("""
                    MATCH (e:ErrorPattern {pattern_id: $error_id})
                    MATCH (f:FixPattern {pattern_id: $fix_id})
                    MERGE (e)-[r:FIXED_BY]->(f)
                    SET r.confidence = $confidence,
                        r.attempts = 0,
                        r.successes = 0
                """, error_id=error_id, fix_id=fix_id, confidence=confidence)
        
        print(f"  Created {len(relationships)} error-fix relationships")
    
    # ═══════════════════════════════════════════════════════════════════════════
    # QUERIES (For Healing Agents)
    # ═══════════════════════════════════════════════════════════════════════════
    
    def find_fixes_for_error(
        self,
        error_type: str,
        subtype: str = None,
        wns: float = None,
        utilization: float = None,
        path_depth: int = None,
        has_multiplier: bool = False,
        has_adder: bool = False,
        limit: int = 5
    ) -> QueryResult:
        """
        Find recommended fixes for an error.
        
        Args:
            error_type: Category (timing, placement, routing, etc.)
            subtype: Specific error subtype
            wns: Worst negative slack (for timing errors)
            utilization: Design utilization (for placement errors)
            path_depth: Critical path depth (for timing errors)
            has_multiplier: Whether critical path has multiplier
            has_adder: Whether critical path has adder chain
            limit: Max number of fix recommendations
        
        Returns:
            QueryResult with matched patterns and fix recommendations
        """
        # Determine error pattern to query
        if subtype:
            error_pattern = f"ERR_{subtype}"
        else:
            error_pattern = self._infer_error_pattern(error_type, wns, utilization, path_depth, has_multiplier, has_adder)
        
        with self.driver.session(database=self.database) as session:
            # Find matching error patterns and their fixes
            result = session.run("""
                MATCH (e:ErrorPattern)
                WHERE e.error_type = $error_type
                  AND ($subtype IS NULL OR e.subtype = $subtype)
                MATCH (e)-[r:FIXED_BY]->(f:FixPattern)
                RETURN e, f, r.confidence as confidence
                ORDER BY r.confidence DESC, f.success_rate DESC
                LIMIT $limit
            """,
                error_type=error_type,
                subtype=subtype,
                limit=limit
            )
            
            error_patterns = []
            fix_recommendations = []
            examples = []
            
            for record in result:
                error_node = dict(record['e'])
                fix_node = dict(record['f'])
                confidence = record['confidence']
                
                error_patterns.append(error_node)
                
                fix_rec = FixRecommendation(
                    fix_type=fix_node['fix_type'],
                    fix_level=fix_node['fix_level'],
                    description=fix_node['description'],
                    success_rate=fix_node.get('success_rate', 0.5),
                    confidence=confidence,
                    example_before=fix_node.get('example_before'),
                    example_after=fix_node.get('example_after'),
                    requires_restart_from=fix_node.get('requires_restart_from', ''),
                    latency_impact=fix_node.get('latency_impact_cycles', 0),
                    area_impact=fix_node.get('area_impact_percent', 0.0),
                    frequency_impact=fix_node.get('frequency_impact_percent', 0.0),
                )
                fix_recommendations.append(fix_rec)
                
                if fix_node.get('example_before') and fix_node.get('example_after'):
                    examples.append({
                        'before': fix_node['example_before'],
                        'after': fix_node['example_after'],
                        'fix_type': fix_node['fix_type'],
                    })
            
            # Generate reasoning
            reasoning = self._generate_reasoning(error_type, subtype, fix_recommendations, wns, path_depth)
            
            # Calculate overall confidence
            avg_confidence = sum(f.confidence for f in fix_recommendations) / len(fix_recommendations) if fix_recommendations else 0.0
            
            return QueryResult(
                error_patterns=error_patterns,
                fix_recommendations=fix_recommendations,
                examples=examples,
                reasoning=reasoning,
                confidence=avg_confidence,
            )
    
    def _infer_error_pattern(
        self, error_type: str, wns: float, utilization: float, 
        path_depth: int, has_multiplier: bool, has_adder: bool
    ) -> str:
        """Infer specific error pattern from characteristics"""
        if error_type == 'timing':
            if has_multiplier:
                return 'TIMING_MULTIPLIER'
            elif has_adder:
                return 'TIMING_ADDER_CHAIN'
            elif path_depth and path_depth > 15:
                return 'TIMING_VERY_DEEP'
            elif path_depth and path_depth > 8:
                return 'TIMING_DEEP_COMB'
            elif wns and wns > -1.0:
                return 'TIMING_MILD'
            else:
                return 'TIMING_DEEP_COMB'
        
        elif error_type == 'placement':
            if utilization and utilization > 0.85:
                return 'PLACEMENT_HIGH_UTIL'
            else:
                return 'PLACEMENT_OVERFLOW'
        
        elif error_type == 'routing':
            return 'ROUTING_CONGESTION'
        
        return None
    
    def _generate_reasoning(
        self, error_type: str, subtype: str, 
        fixes: List[FixRecommendation], wns: float, path_depth: int
    ) -> str:
        """Generate human-readable reasoning for the recommendations"""
        if not fixes:
            return "No fixes found in knowledge base."
        
        top_fix = fixes[0]
        
        if error_type == 'timing':
            if wns and path_depth:
                return (
                    f"Timing violation detected (WNS={wns:.2f}ns, path depth={path_depth}). "
                    f"Recommended fix: {top_fix.description} "
                    f"(success rate: {top_fix.success_rate*100:.0f}%, confidence: {top_fix.confidence*100:.0f}%). "
                    f"This will add {top_fix.latency_impact} cycle(s) of latency."
                )
            else:
                return (
                    f"Timing violation detected. "
                    f"Recommended fix: {top_fix.description} "
                    f"(confidence: {top_fix.confidence*100:.0f}%)."
                )
        
        elif error_type == 'placement':
            return (
                f"Placement failure detected. "
                f"Recommended fix: {top_fix.description} "
                f"(confidence: {top_fix.confidence*100:.0f}%). "
                f"Area impact: {top_fix.area_impact:+.0f}%."
            )
        
        elif error_type == 'routing':
            return (
                f"Routing failure detected. "
                f"Recommended fix: {top_fix.description} "
                f"(confidence: {top_fix.confidence*100:.0f}%)."
            )
        
        return f"Recommended fix: {top_fix.description}"
    
    def get_fix_examples(self, fix_type: str, limit: int = 3) -> List[Dict[str, str]]:
        """Get code examples for a specific fix type"""
        with self.driver.session(database=self.database) as session:
            result = session.run("""
                MATCH (f:FixPattern)
                WHERE f.fix_type = $fix_type
                  AND f.example_before IS NOT NULL
                  AND f.example_after IS NOT NULL
                RETURN f.example_before as before, f.example_after as after, f.description as description
                LIMIT $limit
            """, fix_type=fix_type, limit=limit)
            
            return [dict(record) for record in result]
    
    # ═══════════════════════════════════════════════════════════════════════════
    # FEEDBACK (Learning Loop)
    # ═══════════════════════════════════════════════════════════════════════════
    
    def record_fix_attempt(
        self,
        error_pattern_id: str,
        fix_pattern_id: str,
        success: bool,
        details: Dict[str, Any] = None
    ):
        """
        Record the result of a fix attempt for learning.
        
        Args:
            error_pattern_id: ID of the error pattern
            fix_pattern_id: ID of the fix pattern that was tried
            success: Whether the fix worked
            details: Optional details (before/after metrics, etc.)
        """
        with self.driver.session(database=self.database) as session:
            # Update the relationship
            session.run("""
                MATCH (e:ErrorPattern {pattern_id: $error_id})-[r:FIXED_BY]->(f:FixPattern {pattern_id: $fix_id})
                SET r.attempts = COALESCE(r.attempts, 0) + 1,
                    r.successes = COALESCE(r.successes, 0) + CASE WHEN $success THEN 1 ELSE 0 END
            """, error_id=error_pattern_id, fix_id=fix_pattern_id, success=success)
            
            # Update the fix pattern's overall success rate
            session.run("""
                MATCH (f:FixPattern {pattern_id: $fix_id})
                SET f.total_attempts = COALESCE(f.total_attempts, 0) + 1,
                    f.successful_attempts = COALESCE(f.successful_attempts, 0) + CASE WHEN $success THEN 1 ELSE 0 END,
                    f.success_rate = CASE 
                        WHEN COALESCE(f.total_attempts, 0) + 1 > 0 
                        THEN toFloat(COALESCE(f.successful_attempts, 0) + CASE WHEN $success THEN 1 ELSE 0 END) / (COALESCE(f.total_attempts, 0) + 1)
                        ELSE 0.5 
                    END
            """, fix_id=fix_pattern_id, success=success)
            
            # Update the relationship confidence based on success rate
            session.run("""
                MATCH (e:ErrorPattern {pattern_id: $error_id})-[r:FIXED_BY]->(f:FixPattern {pattern_id: $fix_id})
                SET r.confidence = CASE 
                    WHEN r.attempts > 0 THEN toFloat(r.successes) / r.attempts
                    ELSE r.confidence
                END
            """, error_id=error_pattern_id, fix_id=fix_pattern_id)
            
            # Update error pattern occurrence count
            session.run("""
                MATCH (e:ErrorPattern {pattern_id: $error_id})
                SET e.occurrence_count = COALESCE(e.occurrence_count, 0) + 1,
                    e.last_seen = datetime()
            """, error_id=error_pattern_id)
            
            # Store details if provided
            if details:
                session.run("""
                    MATCH (e:ErrorPattern {pattern_id: $error_id})-[r:FIXED_BY]->(f:FixPattern {pattern_id: $fix_id})
                    SET r.last_details = $details
                """, error_id=error_pattern_id, fix_id=fix_pattern_id, details=json.dumps(details))
    
    def add_new_error_pattern(
        self,
        error_type: str,
        subtype: str,
        description: str,
        stage: str,
        severity: str = 'error',
        wns: float = None,
        path_depth: int = None,
        keywords: List[str] = None
    ) -> str:
        """
        Add a new error pattern discovered during mining.
        
        Returns the pattern_id.
        """
        pattern_id = f"ERR_{subtype}"
        
        with self.driver.session(database=self.database) as session:
            session.run("""
                MERGE (e:ErrorPattern {pattern_id: $pattern_id})
                SET e.error_type = $error_type,
                    e.subtype = $subtype,
                    e.description = $description,
                    e.stage = $stage,
                    e.severity = $severity,
                    e.typical_wns_min = $wns,
                    e.typical_path_depth = $path_depth,
                    e.keywords = $keywords,
                    e.occurrence_count = COALESCE(e.occurrence_count, 0) + 1,
                    e.last_seen = datetime()
            """,
                pattern_id=pattern_id,
                error_type=error_type,
                subtype=subtype,
                description=description,
                stage=stage,
                severity=severity,
                wns=wns,
                path_depth=path_depth,
                keywords=keywords or [],
            )
            
            # Link to stage
            session.run("""
                MATCH (e:ErrorPattern {pattern_id: $pattern_id})
                MATCH (s:Stage {name: $stage})
                MERGE (e)-[:OCCURS_IN]->(s)
            """, pattern_id=pattern_id, stage=stage)
        
        return pattern_id
    
    def link_error_to_fix(
        self,
        error_pattern_id: str,
        fix_pattern_id: str,
        initial_confidence: float = 0.5
    ):
        """Create a new error-fix relationship"""
        with self.driver.session(database=self.database) as session:
            session.run("""
                MATCH (e:ErrorPattern {pattern_id: $error_id})
                MATCH (f:FixPattern {pattern_id: $fix_id})
                MERGE (e)-[r:FIXED_BY]->(f)
                ON CREATE SET r.confidence = $confidence, r.attempts = 0, r.successes = 0
            """, error_id=error_pattern_id, fix_id=fix_pattern_id, confidence=initial_confidence)
    
    # ═══════════════════════════════════════════════════════════════════════════
    # ANALYTICS
    # ═══════════════════════════════════════════════════════════════════════════
    
    def get_statistics(self) -> Dict[str, Any]:
        """Get KG statistics"""
        with self.driver.session(database=self.database) as session:
            stats = {}
            
            # Count nodes
            result = session.run("MATCH (e:ErrorPattern) RETURN count(e) as count")
            stats['error_patterns'] = result.single()['count']
            
            result = session.run("MATCH (f:FixPattern) RETURN count(f) as count")
            stats['fix_patterns'] = result.single()['count']
            
            result = session.run("MATCH ()-[r:FIXED_BY]->() RETURN count(r) as count")
            stats['relationships'] = result.single()['count']
            
            # Most common errors
            result = session.run("""
                MATCH (e:ErrorPattern)
                WHERE e.occurrence_count > 0
                RETURN e.subtype as error, e.occurrence_count as count
                ORDER BY e.occurrence_count DESC
                LIMIT 5
            """)
            stats['most_common_errors'] = [dict(r) for r in result]
            
            # Most successful fixes
            result = session.run("""
                MATCH (f:FixPattern)
                WHERE f.total_attempts > 0
                RETURN f.fix_type as fix, f.success_rate as rate, f.total_attempts as attempts
                ORDER BY f.success_rate DESC
                LIMIT 5
            """)
            stats['most_successful_fixes'] = [dict(r) for r in result]
            
            return stats
    
    def get_all_fix_types(self) -> List[str]:
        """Get all available fix types"""
        with self.driver.session(database=self.database) as session:
            result = session.run("MATCH (f:FixPattern) RETURN DISTINCT f.fix_type as fix_type")
            return [r['fix_type'] for r in result]
    
    def get_all_error_types(self) -> List[str]:
        """Get all error types and subtypes"""
        with self.driver.session(database=self.database) as session:
            result = session.run("""
                MATCH (e:ErrorPattern)
                RETURN e.error_type as type, e.subtype as subtype
            """)
            return [{'type': r['type'], 'subtype': r['subtype']} for r in result]


# ═══════════════════════════════════════════════════════════════════════════════
# CONVENIENCE FUNCTIONS
# ═══════════════════════════════════════════════════════════════════════════════

def create_pd_knowledge_graph(uri: str, user: str, password: str) -> PhysicalDesignKnowledgeGraph:
    """Create and initialize a new PD Knowledge Graph"""
    kg = PhysicalDesignKnowledgeGraph(uri, user, password)
    kg.create_schema()
    kg.initialize_knowledge_base()
    return kg


# ═══════════════════════════════════════════════════════════════════════════════
# MAIN
# ═══════════════════════════════════════════════════════════════════════════════

if __name__ == "__main__":
    print("Physical Design Knowledge Graph")
    print("=" * 60)
    print()
    print("To use this module:")
    print()
    print("  from pd_knowledge_graph import PhysicalDesignKnowledgeGraph")
    print()
    print("  kg = PhysicalDesignKnowledgeGraph(")
    print("      uri='neo4j+s://xxx.databases.neo4j.io',")
    print("      user='neo4j',")
    print("      password='your-password'")
    print("  )")
    print()
    print("  # Initialize (run once)")
    print("  kg.create_schema()")
    print("  kg.initialize_knowledge_base()")
    print()
    print("  # Query for fixes")
    print("  result = kg.find_fixes_for_error(")
    print("      error_type='timing',")
    print("      wns=-5.0,")
    print("      path_depth=12")
    print("  )")
    print()
    print("  # Record fix result for learning")
    print("  kg.record_fix_attempt(")
    print("      error_pattern_id='ERR_TIMING_DEEP_COMB',")
    print("      fix_pattern_id='FIX_PIPELINE_2STAGE',")
    print("      success=True")
    print("  )")
