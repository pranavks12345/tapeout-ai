"""
═══════════════════════════════════════════════════════════════════════════════
 RTL-AUTOPILOT: DESIGN STATE
 Complete state management for the healing pipeline
═══════════════════════════════════════════════════════════════════════════════

This module defines the complete state of a design as it flows through
the autonomous healing pipeline.

Author: RTL-Autopilot
Date: January 29, 2026
"""

from dataclasses import dataclass, field
from typing import Dict, List, Optional, Any
from enum import Enum
from datetime import datetime


class Stage(Enum):
    """Pipeline stages"""
    INIT = "initialization"
    DESIGN_ANALYSIS = "design_analysis"
    RTL_HEALING = "rtl_healing"
    CDC_DETECTION = "cdc_detection"
    TESTBENCH_VERIFICATION = "testbench_verification"
    SUCCESS = "success"
    FAILED = "failed"


class FixStatus(Enum):
    """Final status of healing attempt"""
    SUCCESS = "success"
    FAILED = "failed"
    MAX_ITERATIONS = "max_iterations"
    USER_ABORT = "user_abort"


@dataclass
class DesignState:
    """
    Complete state of design through healing pipeline
    
    This tracks EVERYTHING - code, results, metrics, history.
    Can be serialized to disk for checkpointing/resume.
    """
    
    # ═══════════════════════════════════════════════════════════════════════
    # CODE
    # ═══════════════════════════════════════════════════════════════════════
    current_rtl: str
    original_rtl: str
    
    # ═══════════════════════════════════════════════════════════════════════
    # METADATA
    # ═══════════════════════════════════════════════════════════════════════
    spec: Optional[str] = None
    target_freq_mhz: Optional[float] = None
    source_file: Optional[str] = None
    
    # ═══════════════════════════════════════════════════════════════════════
    # ANALYSIS RESULTS
    # ═══════════════════════════════════════════════════════════════════════
    design_analysis: Optional[Dict] = None
    
    # ═══════════════════════════════════════════════════════════════════════
    # VERIFICATION RESULTS (per stage)
    # ═══════════════════════════════════════════════════════════════════════
    verification_results: Optional[Dict] = None
    cdc_results: Optional[Dict] = None
    testbench_results: Optional[Dict] = None
    
    # ═══════════════════════════════════════════════════════════════════════
    # STATE TRACKING
    # ═══════════════════════════════════════════════════════════════════════
    stage: Stage = Stage.INIT
    iteration: int = 0
    max_iterations: int = 5
    
    # ═══════════════════════════════════════════════════════════════════════
    # HISTORY (what was tried)
    # ═══════════════════════════════════════════════════════════════════════
    iteration_history: List[Dict] = field(default_factory=list)
    stage_history: List[Dict] = field(default_factory=list)
    
    # ═══════════════════════════════════════════════════════════════════════
    # METRICS
    # ═══════════════════════════════════════════════════════════════════════
    start_time: datetime = field(default_factory=datetime.now)
    total_time: float = 0.0
    tokens_used: int = 0
    
    # Error tracking
    original_error_count: int = 0
    errors_fixed: int = 0
    errors_remaining: int = 0
    
    # Stage-specific
    cdc_violations_fixed: int = 0
    testbench_passed: bool = False
    testbench_tests_run: int = 0
    testbench_tests_passed: int = 0
    
    # ═══════════════════════════════════════════════════════════════════════
    # FINAL RESULT
    # ═══════════════════════════════════════════════════════════════════════
    final_status: Optional[FixStatus] = None
    
    def update_stage(self, new_stage: Stage):
        """Update current stage and record in history"""
        old_stage = self.stage
        self.stage = new_stage
        
        self.stage_history.append({
            'from': old_stage.value,
            'to': new_stage.value,
            'timestamp': datetime.now().isoformat(),
            'iteration': self.iteration
        })
    
    def record_iteration(self, iteration_data: Dict):
        """Record an iteration attempt"""
        self.iteration_history.append({
            **iteration_data,
            'iteration': self.iteration,
            'timestamp': datetime.now().isoformat()
        })
    
    def to_dict(self) -> Dict:
        """Serialize to dictionary (for checkpointing)"""
        return {
            'current_rtl': self.current_rtl,
            'original_rtl': self.original_rtl,
            'spec': self.spec,
            'target_freq_mhz': self.target_freq_mhz,
            'source_file': self.source_file,
            'design_analysis': self.design_analysis,
            'verification_results': self.verification_results,
            'cdc_results': self.cdc_results,
            'testbench_results': self.testbench_results,
            'stage': self.stage.value,
            'iteration': self.iteration,
            'max_iterations': self.max_iterations,
            'iteration_history': self.iteration_history,
            'stage_history': self.stage_history,
            'start_time': self.start_time.isoformat(),
            'total_time': self.total_time,
            'tokens_used': self.tokens_used,
            'original_error_count': self.original_error_count,
            'errors_fixed': self.errors_fixed,
            'errors_remaining': self.errors_remaining,
            'cdc_violations_fixed': self.cdc_violations_fixed,
            'testbench_passed': self.testbench_passed,
            'testbench_tests_run': self.testbench_tests_run,
            'testbench_tests_passed': self.testbench_tests_passed,
            'final_status': self.final_status.value if self.final_status else None
        }
    
    @classmethod
    def from_dict(cls, data: Dict) -> 'DesignState':
        """Deserialize from dictionary (for resume)"""
        state = cls(
            current_rtl=data['current_rtl'],
            original_rtl=data['original_rtl'],
            spec=data.get('spec'),
            target_freq_mhz=data.get('target_freq_mhz'),
            source_file=data.get('source_file')
        )
        
        state.design_analysis = data.get('design_analysis')
        state.verification_results = data.get('verification_results')
        state.cdc_results = data.get('cdc_results')
        state.testbench_results = data.get('testbench_results')
        state.stage = Stage(data['stage'])
        state.iteration = data['iteration']
        state.max_iterations = data['max_iterations']
        state.iteration_history = data.get('iteration_history', [])
        state.stage_history = data.get('stage_history', [])
        state.start_time = datetime.fromisoformat(data['start_time'])
        state.total_time = data['total_time']
        state.tokens_used = data['tokens_used']
        state.original_error_count = data['original_error_count']
        state.errors_fixed = data['errors_fixed']
        state.errors_remaining = data['errors_remaining']
        state.cdc_violations_fixed = data['cdc_violations_fixed']
        state.testbench_passed = data['testbench_passed']
        state.testbench_tests_run = data['testbench_tests_run']
        state.testbench_tests_passed = data['testbench_tests_passed']
        
        if data.get('final_status'):
            state.final_status = FixStatus(data['final_status'])
        
        return state


@dataclass
class HealingResult:
    """Final result from healing pipeline (returned to caller)"""
    status: FixStatus
    iterations: int
    final_code: str
    original_errors: int
    errors_fixed: int
    history: List[Dict]
    time_seconds: float
    total_tokens: int
    cdc_violations_fixed: int = 0
    testbench_passed: bool = False
    testbench_tests_run: int = 0
    testbench_tests_passed: int = 0
    
    def to_dict(self) -> Dict:
        """Convert to dictionary"""
        return {
            'status': self.status.value,
            'iterations': self.iterations,
            'final_code': self.final_code,
            'original_errors': self.original_errors,
            'errors_fixed': self.errors_fixed,
            'history': self.history,
            'time_seconds': self.time_seconds,
            'total_tokens': self.total_tokens,
            'cdc_violations_fixed': self.cdc_violations_fixed,
            'testbench_passed': self.testbench_passed,
            'testbench_tests_run': self.testbench_tests_run,
            'testbench_tests_passed': self.testbench_tests_passed
        }
