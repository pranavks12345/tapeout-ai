"""
Physical Design Knowledge Graph Package

A complete system for mining OpenROAD logs and building a
Knowledge Graph for autonomous physical design healing.

Components:
- openroad_log_parser: Parses logs from all P&R stages
- pd_knowledge_graph: Neo4j client for storing/querying patterns
- mining_runner: Executes P&R flows and mines logs

Author: Sriya
Date: February 3, 2026
"""

from .openroad_log_parser import (
    OpenROADLogMiner,
    ParsedRunResult,
    ParsedError,
    TimingMetrics,
    TimingPath,
    TimingPathCell,
    SynthesisMetrics,
    PlacementMetrics,
    RoutingMetrics,
    PDStage,
    ErrorCategory,
    ErrorSeverity,
    FixLevel,
    parse_openroad_run,
    extract_timing_paths,
    extract_errors,
)

from .pd_knowledge_graph import (
    PhysicalDesignKnowledgeGraph,
    FixRecommendation,
    QueryResult,
    create_pd_knowledge_graph,
)

from .mining_runner import (
    PhysicalDesignMiner,
    MiningConfig,
    MiningRunResult,
    TestDesign,
    TEST_DESIGNS,
)

__all__ = [
    # Log Parser
    'OpenROADLogMiner',
    'ParsedRunResult',
    'ParsedError',
    'TimingMetrics',
    'TimingPath',
    'TimingPathCell',
    'SynthesisMetrics',
    'PlacementMetrics',
    'RoutingMetrics',
    'PDStage',
    'ErrorCategory',
    'ErrorSeverity',
    'FixLevel',
    'parse_openroad_run',
    'extract_timing_paths',
    'extract_errors',
    
    # Knowledge Graph
    'PhysicalDesignKnowledgeGraph',
    'FixRecommendation',
    'QueryResult',
    'create_pd_knowledge_graph',
    
    # Mining Runner
    'PhysicalDesignMiner',
    'MiningConfig',
    'MiningRunResult',
    'TestDesign',
    'TEST_DESIGNS',
]

__version__ = '1.0.0'
