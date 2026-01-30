"""
RTL-Autopilot Core Module
"""

from .project_context import (
    Project, 
    ProjectRequirements, 
    TestRequirements, 
    Constraints,
    Technology,
    CoverageTarget,
    create_simple_project,
    create_multi_file_project
)

from .project_manager import ProjectManager

from .orchestrator_perfect import PerfectOrchestrator

from .design_state import DesignState, Stage, FixStatus

from .metrics import MetricsCollector

__all__ = [
    # Project management
    'Project',
    'ProjectManager',
    'ProjectRequirements',
    'TestRequirements',
    'Constraints',
    'Technology',
    'CoverageTarget',
    'create_simple_project',
    'create_multi_file_project',
    
    # Orchestration
    'PerfectOrchestrator',
    'DesignState',
    'Stage',
    'FixStatus',
    
    # Metrics
    'MetricsCollector'
]