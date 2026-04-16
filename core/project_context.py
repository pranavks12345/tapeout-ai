"""
═══════════════════════════════════════════════════════════════════════════════
PROJECT CONTEXT - Data Models for RTL-Autopilot
Clean data structures for project, requirements, and constraints
═══════════════════════════════════════════════════════════════════════════════

Author: RTL-Autopilot Team
Date: January 29, 2026
Version: 1.0
"""

from dataclasses import dataclass, field
from typing import List, Dict, Optional, Any
from pathlib import Path
from enum import Enum


class Technology(Enum):
    """Target technology node"""
    SKY130 = "sky130hd"     # SkyWater 130nm High-Density
    GF180 = "gf180mcu"      # GlobalFoundries 180nm MCU
    ASAP7 = "asap7"         # ASAP 7nm (academic)
    IHP_SG13G2 = "ihp_sg13g2"  # IHP 130nm SiGe BiCMOS
    FREEPDK45 = "freepdk45"    # FreePDK 45nm / NanGate
    GENERIC = "generic"     # Technology-independent


class CoverageTarget(Enum):
    """Coverage levels"""
    BASIC = 0.70      # 70% - Quick smoke test
    STANDARD = 0.85   # 85% - Normal verification
    THOROUGH = 0.95   # 95% - Production quality
    EXHAUSTIVE = 0.99 # 99% - Critical systems


@dataclass
class TestRequirements:
    """
    Test generation and verification requirements
    
    Tells TestbenchAgent and SimulationAgent what to do
    """
    
    # Coverage targets
    coverage_target: float = 0.95                 # Target coverage (0.0-1.0)
    line_coverage_required: bool = True           # Require line coverage
    branch_coverage_required: bool = True         # Require branch coverage
    fsm_coverage_required: bool = True            # Require FSM state coverage
    toggle_coverage_required: bool = False        # Require toggle coverage
    
    # Test generation strategy
    generate_corner_cases: bool = True            # Generate edge cases
    generate_random_tests: bool = True            # Generate random stimuli
    constrained_random: bool = True               # Use constrained random
    protocol_compliance_tests: bool = True        # Test protocol adherence
    
    # Test execution
    max_simulation_time: int = 10000              # Max cycles per test
    timeout_seconds: int = 60                     # Timeout per simulation
    
    # Regression testing
    save_test_vectors: bool = True                # Save for regression
    compare_golden: bool = False                  # Compare to golden output
    golden_output_file: Optional[Path] = None
    
    def to_dict(self) -> Dict:
        """Serialize to dict"""
        return {
            'coverage_target': self.coverage_target,
            'line_coverage_required': self.line_coverage_required,
            'branch_coverage_required': self.branch_coverage_required,
            'fsm_coverage_required': self.fsm_coverage_required,
            'toggle_coverage_required': self.toggle_coverage_required,
            'generate_corner_cases': self.generate_corner_cases,
            'generate_random_tests': self.generate_random_tests,
            'constrained_random': self.constrained_random,
            'protocol_compliance_tests': self.protocol_compliance_tests,
            'max_simulation_time': self.max_simulation_time,
            'timeout_seconds': self.timeout_seconds
        }


@dataclass
class Constraints:
    """
    Design constraints and optimization targets
    
    Tells optimizers what to optimize for
    """
    
    # Timing constraints
    target_freq_mhz: Optional[float] = None       # Target clock frequency
    max_path_delay_ns: Optional[float] = None     # Max combinational delay
    setup_margin_ps: float = 100.0                # Setup timing margin (ps)
    hold_margin_ps: float = 50.0                  # Hold timing margin (ps)
    
    # Area constraints
    max_cell_count: Optional[int] = None          # Max gate count
    max_area_um2: Optional[float] = None          # Max area (μm²)
    area_target: str = 'balanced'                 # 'minimal', 'balanced', 'relaxed'
    
    # Power constraints
    max_power_mw: Optional[float] = None          # Max power (mW)
    power_target: str = 'balanced'                # 'minimal', 'balanced', 'relaxed'
    
    # Technology
    technology: Technology = Technology.GENERIC
    standard_cell_library: Optional[str] = None   # Path to .lib file
    
    # Optimization priorities
    optimize_for: str = 'balanced'                # 'speed', 'area', 'power', 'balanced'
    
    def to_dict(self) -> Dict:
        """Serialize to dict"""
        return {
            'target_freq_mhz': self.target_freq_mhz,
            'max_path_delay_ns': self.max_path_delay_ns,
            'technology': self.technology.value,
            'optimize_for': self.optimize_for,
            'area_target': self.area_target,
            'power_target': self.power_target
        }


@dataclass
class ProjectRequirements:
    """
    Complete user requirements for a project
    
    Everything the user tells us about what they want
    """
    
    # High-level description
    specification: Optional[str] = None           # User's description
    design_intent: Optional[str] = None           # What it's supposed to do
    
    # Requirements
    test_requirements: TestRequirements = field(default_factory=TestRequirements)
    constraints: Constraints = field(default_factory=Constraints)
    
    # Verification requirements
    require_equivalence_check: bool = False       # Formal verification
    require_coverage_report: bool = True          # Generate coverage HTML
    require_timing_report: bool = False           # Generate timing report
    require_ppa_report: bool = False              # Power/Performance/Area
    
    # Quality gates (must pass before accepting)
    min_coverage: float = 0.95                    # Minimum coverage to pass
    must_meet_timing: bool = False                # Must meet timing constraints
    max_lint_warnings: int = 10                   # Max acceptable warnings
    
    def to_dict(self) -> Dict:
        """Serialize to dict"""
        return {
            'specification': self.specification,
            'design_intent': self.design_intent,
            'test_requirements': self.test_requirements.to_dict(),
            'constraints': self.constraints.to_dict(),
            'require_equivalence_check': self.require_equivalence_check,
            'require_coverage_report': self.require_coverage_report,
            'require_timing_report': self.require_timing_report,
            'require_ppa_report': self.require_ppa_report,
            'min_coverage': self.min_coverage,
            'must_meet_timing': self.must_meet_timing,
            'max_lint_warnings': self.max_lint_warnings
        }


@dataclass
class Project:
    """
    Complete project context
    
    Everything about a project - files, requirements, intermediate results
    """
    
    # Project identity
    name: str = "untitled_project"
    description: Optional[str] = None
    
    # Source files
    files: List[Path] = field(default_factory=list)      # All .v files
    primary_file: Optional[Path] = None                  # Main file (if single-file)
    
    # Requirements
    requirements: ProjectRequirements = field(default_factory=ProjectRequirements)
    
    # Analysis results (filled in by agents)
    design_analysis: Dict[str, Any] = field(default_factory=dict)
    
    # Generated artifacts
    generated_testbench: Optional[Path] = None
    generated_constraints: Optional[Path] = None          # SDC file
    coverage_report: Optional[Path] = None
    timing_report: Optional[Path] = None
    ppa_report: Optional[Path] = None
    
    # Workspace paths
    workspace_dir: Optional[Path] = None
    output_dir: Optional[Path] = None
    checkpoint_dir: Optional[Path] = None
    
    # Metadata
    created_at: Optional[str] = None
    last_modified: Optional[str] = None
    
    def get_all_verilog_code(self) -> str:
        """Read and concatenate all Verilog files"""
        code_parts = []
        for file in self.files:
            with open(file, 'r') as f:
                code_parts.append(f.read())
        return '\n\n'.join(code_parts)
    
    def get_top_module(self) -> Optional[str]:
        """Get top module name from design analysis"""
        return self.design_analysis.get('top_module')
    
    def get_target_frequency(self) -> Optional[float]:
        """Get target frequency from constraints"""
        return self.requirements.constraints.target_freq_mhz
    
    def to_dict(self) -> Dict:
        """Serialize to dict"""
        return {
            'name': self.name,
            'description': self.description,
            'files': [str(f) for f in self.files],
            'primary_file': str(self.primary_file) if self.primary_file else None,
            'requirements': self.requirements.to_dict(),
            'design_analysis': self.design_analysis,
            'workspace_dir': str(self.workspace_dir) if self.workspace_dir else None,
            'created_at': self.created_at,
            'last_modified': self.last_modified
        }
    
    @classmethod
    def from_dict(cls, data: Dict) -> 'Project':
        """Deserialize from dict"""
        project = cls(
            name=data.get('name', 'untitled_project'),
            description=data.get('description')
        )
        
        # Restore files
        if data.get('files'):
            project.files = [Path(f) for f in data['files']]
        
        if data.get('primary_file'):
            project.primary_file = Path(data['primary_file'])
        
        # Restore design analysis
        project.design_analysis = data.get('design_analysis', {})
        
        return project


# Convenience functions for common use cases

def create_simple_project(verilog_file: Path, spec: str = None, 
                         target_freq_mhz: float = None) -> Project:
    """
    Create project from single Verilog file
    
    Backward compatible with old interface
    """
    project = Project(name=verilog_file.stem)
    project.files = [verilog_file]
    project.primary_file = verilog_file
    
    if spec:
        project.requirements.specification = spec
        project.requirements.design_intent = spec
    
    if target_freq_mhz:
        project.requirements.constraints.target_freq_mhz = target_freq_mhz
    
    return project


def create_multi_file_project(files: List[Path], name: str = None,
                              requirements: ProjectRequirements = None) -> Project:
    """
    Create project from multiple files
    
    For hierarchical designs
    """
    project = Project(
        name=name or "multi_file_project",
        files=files
    )
    
    if requirements:
        project.requirements = requirements
    
    return project
