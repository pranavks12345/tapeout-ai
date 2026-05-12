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
    'DesignState',
    'Stage',
    'FixStatus',

    # Metrics
    'MetricsCollector'
]