"""
RTL-AUTOPILOT FOUNDATION LAYER
"""

__version__ = "1.0.0"

try:
    from .sdc_parser import parse_sdc_file
    from .design_database import DesignDatabase
    from .project_bundle import load_project
    from .vcd_parser import parse_vcd
    from .fsm_extractor import extract_fsms
    from .design_metrics import calculate_metrics
    from .design_enricher import DesignEnricher
    from .query_interface import UnifiedDatabase
    from .foundation_orchestrator import build_foundation
    
    __all__ = [
        'parse_sdc_file', 'DesignDatabase', 'load_project', 'parse_vcd',
        'extract_fsms', 'calculate_metrics', 'DesignEnricher',
        'UnifiedDatabase', 'build_foundation',
    ]
except ImportError:
    # When running files directly (not as package), relative imports fail.
    # That's fine - direct imports work instead.
    __all__ = []
