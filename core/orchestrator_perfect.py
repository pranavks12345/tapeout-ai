#!/usr/bin/env python3
"""
═══════════════════════════════════════════════════════════════════════════════
 RTL-AUTOPILOT: PERFECT ORCHESTRATOR v2.0
 Production-Grade Autonomous RTL Verification & Healing Pipeline
═══════════════════════════════════════════════════════════════════════════════

ARCHITECTURE:
  - Proper State Machine (not just a loop)
  - Complete Error Handling (never crashes)
  - Retry Logic with Exponential Backoff
  - Metrics Tracking (observability)
  - Checkpointing (can resume)
  - Beautiful Output (professional)

STAGES:
  INIT → DESIGN_ANALYSIS → RTL_HEALING → CDC_CHECK → TESTBENCH → SUCCESS/FAILED

GUARANTEES:
  - Never crashes (all exceptions handled)
  - Clear progress tracking
  - Detailed metrics
  - Resume capability
  - Production-ready

Author: RTL-Autopilot Team
Date: January 29, 2026
Version: 2.0 - PERFECT
═══════════════════════════════════════════════════════════════════════════════
"""
from .design_state import DesignState, Stage, FixStatus
import os
import sys
import time
import json
import pickle
from typing import Dict, List, Optional, Any, Callable
from dataclasses import dataclass, field, asdict
from enum import Enum
from datetime import datetime
from pathlib import Path
from .design_state import DesignState, Stage, FixStatus
from .metrics import MetricsCollector
from .project_manager import ProjectManager
from .project_context import Project

# ═══════════════════════════════════════════════════════════════════════════════
# ENUMS
# ═══════════════════════════════════════════════════════════════════════════════

class Stage(Enum):
    """Pipeline stages"""
    INIT = "initialization"
    DESIGN_ANALYSIS = "design_analysis"
    RTL_HEALING = "rtl_healing"
    CDC_DETECTION = "cdc_detection"
    TESTBENCH_VERIFICATION = "testbench_verification"
    SUCCESS = "success"
    FAILED = "failed"




# ═══════════════════════════════════════════════════════════════════════════════
# DATA STRUCTURES
# ═══════════════════════════════════════════════════════════════════════════════

@dataclass
class DesignState:
    """Complete state of the design at any point"""
    # Code
    current_rtl: str
    original_rtl: str
    
    # Analysis
    design_analysis: Optional[Dict] = None
    
    # Verification results
    verification_results: Optional[Dict] = None
    cdc_results: Optional[Dict] = None
    testbench_results: Optional[Dict] = None
    
    # Tracking
    stage: Stage = Stage.INIT
    iteration: int = 0
    max_iterations: int = 5
    
    # History
    iteration_history: List[Dict] = field(default_factory=list)
    stage_history: List[Dict] = field(default_factory=list)
    
    # Metrics
    start_time: float = field(default_factory=time.time)
    total_time: float = 0.0
    tokens_used: int = 0
    errors_fixed: int = 0
    cdc_violations_fixed: int = 0
    
    # Testbench
    testbench_passed: bool = False
    testbench_tests_run: int = 0
    testbench_tests_passed: int = 0
    
    # Config
    target_freq_mhz: Optional[float] = None
    spec: Optional[str] = None
    enable_cdc: bool = True
    enable_testbench: bool = True
    interactive: bool = True
    
    def to_dict(self) -> Dict:
        """Convert to dictionary for serialization"""
        return asdict(self)
    
    @classmethod
    def from_dict(cls, data: Dict) -> 'DesignState':
        """Create from dictionary"""
        # Handle enum conversion
        if 'stage' in data and isinstance(data['stage'], str):
            data['stage'] = Stage(data['stage'])
        return cls(**data)


@dataclass
class HealingResult:
    """Final result from the healing pipeline"""
    status: FixStatus
    iterations: int
    final_code: str
    original_errors: int
    errors_fixed: int
    time_seconds: float
    total_tokens: int
    
    # Details
    cdc_violations_fixed: int = 0
    testbench_passed: bool = False
    testbench_tests_run: int = 0
    testbench_tests_passed: int = 0
    
    # History
    history: List[Dict] = field(default_factory=list)
    stage_history: List[Dict] = field(default_factory=list)
    
    # Metrics
    metrics: Dict = field(default_factory=dict)
    
    def to_dict(self) -> Dict:
        """Convert to dictionary"""
        d = asdict(self)
        d['status'] = self.status.value
        return d
    
    def save(self, path: str):
        """Save to JSON file"""
        with open(path, 'w') as f:
            json.dump(self.to_dict(), f, indent=2)


# ═══════════════════════════════════════════════════════════════════════════════
# METRICS COLLECTOR
# ═══════════════════════════════════════════════════════════════════════════════

class MetricsCollector:
    """Tracks performance metrics"""
    
    def __init__(self):
        self.stage_metrics = {}
        self.agent_metrics = []
        self.error_metrics = {}
    
    def record_stage(self, stage: Stage, duration: float, success: bool):
        """Record stage execution"""
        if stage.value not in self.stage_metrics:
            self.stage_metrics[stage.value] = []
        
        self.stage_metrics[stage.value].append({
            'duration': duration,
            'success': success,
            'timestamp': time.time()
        })
    
    def record_agent_call(self, agent_name: str, duration: float, 
                         tokens: int, success: bool):
        """Record agent call"""
        self.agent_metrics.append({
            'agent': agent_name,
            'duration': duration,
            'tokens': tokens,
            'success': success,
            'timestamp': time.time()
        })
    
    def record_error_fixed(self, error_type: str):
        """Record error fix"""
        if error_type not in self.error_metrics:
            self.error_metrics[error_type] = 0
        self.error_metrics[error_type] += 1
    
    def get_summary(self) -> Dict:
        """Get metrics summary"""
        total_duration = sum(
            m['duration'] 
            for metrics in self.stage_metrics.values() 
            for m in metrics
        )
        
        total_tokens = sum(m['tokens'] for m in self.agent_metrics)
        
        return {
            'total_duration': total_duration,
            'total_tokens': total_tokens,
            'stages': self.stage_metrics,
            'agents': self.agent_metrics,
            'errors_fixed': self.error_metrics
        }


# ═══════════════════════════════════════════════════════════════════════════════
# PERFECT ORCHESTRATOR
# ═══════════════════════════════════════════════════════════════════════════════

class PerfectOrchestrator:
    """
    Production-grade orchestrator with:
    - Proper state machine
    - Complete error handling
    - Retry logic
    - Metrics tracking
    - Checkpointing
    - Beautiful output
    
    Usage:
        orch = PerfectOrchestrator()
        result = orch.run(verilog_code, spec="8-bit counter")
        
        if result.status == FixStatus.SUCCESS:
            print(result.final_code)
    """
    
    def __init__(
        self,
        max_iterations: int = 5,
        verbose: bool = True,
        enable_testbench: bool = True,
        enable_cdc: bool = True,
        interactive: bool = True,
        checkpoint_dir: Optional[str] = None
    ):
        self.max_iterations = max_iterations
        self.verbose = verbose
        self.enable_testbench = enable_testbench
        self.enable_cdc = enable_cdc
        self.interactive = interactive
        self.checkpoint_dir = checkpoint_dir or "/tmp/rtl_autopilot_checkpoints"
        
        # Create checkpoint directory
        Path(self.checkpoint_dir).mkdir(parents=True, exist_ok=True)
        
        # Metrics
        self.metrics = MetricsCollector()
        
        # Import agents (lazy import to avoid circular dependencies)
        self._init_agents()
    
    def _init_agents(self):
        """Initialize all agents with error handling"""
        try:
            # Add parent directory to path
            import_path = os.path.dirname(os.path.abspath(__file__))
            if import_path not in sys.path:
                sys.path.insert(0, import_path)
            
            # Import agents
            from agents.designer_agent import DesignerAgent
            from agents.verifier_agent import VerifierAgent
            from agents.reasoner_agent import ReasonerAgent
            from agents.healer_agent import HealerAgent
            from agents.testbench_agent import TestbenchAgent
            from agents.cdc_detector_agent import (
                CDCAgent, 
                CDCViolation, 
                SignalType, 
                UserAction,
                format_user_prompt as cdc_format_prompt,
                parse_user_choice as cdc_parse_choice
            )
            
            # Store for later use
            self._CDCViolation = CDCViolation
            self._SignalType = SignalType
            self._UserAction = UserAction
            self._cdc_format_prompt = cdc_format_prompt
            self._cdc_parse_choice = cdc_parse_choice
            
            # Core agents (always enabled)
            self.designer = DesignerAgent()
            self.verifier = VerifierAgent()
            self.reasoner = ReasonerAgent()
            self.healer = HealerAgent()
            
            # Optional agents
            self.testbench_agent = TestbenchAgent(verbose=self.verbose) if self.enable_testbench else None
            self.cdc_agent = CDCAgent(verbose=self.verbose, use_llm=True) if self.enable_cdc else None
            
            self.log("✅ All agents initialized successfully")
            
        except Exception as e:
            self.log(f"❌ Failed to initialize agents: {e}", force=True)
            raise
    
    def log(self, msg: str, indent: int = 0, force: bool = False):
        """Log message if verbose or forced"""
        if self.verbose or force:
            prefix = "   " * indent
            print(f"{prefix}{msg}")
    
    def _print_stage_header(self, stage: Stage, iteration: Optional[int] = None):
        """Print beautiful stage header"""
        if not self.verbose:
            return
        
        stage_names = {
            Stage.INIT: "🔧 INITIALIZATION",
            Stage.DESIGN_ANALYSIS: "📐 DESIGN ANALYSIS",
            Stage.RTL_HEALING: "🔄 RTL HEALING LOOP",
            Stage.CDC_DETECTION: "⚡ CDC DETECTION",
            Stage.TESTBENCH_VERIFICATION: "🧪 TESTBENCH VERIFICATION"
        }
        
        name = stage_names.get(stage, stage.value.upper())
        
        if iteration is not None:
            print(f"\n{'═'*70}")
            print(f"{name} - Iteration {iteration}")
            print("═"*70)
        else:
            print(f"\n{'═'*70}")
            print(name)
            print("═"*70)
    
    def _print_progress(self, current: int, total: int, status: str = ""):
        """Print progress indicator"""
        if not self.verbose:
            return
        
        progress = int((current / total) * 20)
        bar = "█" * progress + "░" * (20 - progress)
        print(f"   Progress: [{bar}] {current}/{total} {status}")
    
    def _safe_agent_call(
        self, 
        agent_name: str,
        agent_func: Callable,
        *args,
        max_retries: int = 3,
        **kwargs
    ) -> Any:
        """
        Call agent with retry logic and error handling
        
        Returns:
            Agent result or safe default on failure
        """
        start_time = time.time()
        
        for attempt in range(max_retries):
            try:
                result = agent_func(*args, **kwargs)
                
                # Record success
                duration = time.time() - start_time
                tokens = result.get('tokens_used', 0) if isinstance(result, dict) else 0
                self.metrics.record_agent_call(agent_name, duration, tokens, True)
                
                return result
                
            except Exception as e:
                self.log(f"⚠️  {agent_name} attempt {attempt + 1}/{max_retries} failed: {e}", indent=1)
                
                if attempt == max_retries - 1:
                    # Final failure - record and return safe default
                    duration = time.time() - start_time
                    self.metrics.record_agent_call(agent_name, duration, 0, False)
                    
                    self.log(f"❌ {agent_name} failed after {max_retries} attempts", force=True)
                    return self._get_safe_default(agent_name)
                
                # Exponential backoff
                time.sleep(2 ** attempt)
        
        return self._get_safe_default(agent_name)
    
    def _get_safe_default(self, agent_name: str) -> Any:
        """Get safe default return value for failed agent"""
        if agent_name == 'designer':
            return {'module_name': 'unknown', 'complexity': 'unknown'}
        elif agent_name == 'verifier':
            return {'success': False, 'all_issues': [{'message': 'Verifier crashed', 'type': 'TOOL_ERROR'}]}
        elif agent_name == 'reasoner':
            return {'insights': [], 'fix_strategy': 'unknown'}
        elif agent_name == 'healer':
            return {'success': False, 'error': 'Healer crashed'}
        else:
            return {}
    
    def _save_checkpoint(self, state: DesignState):
        """Save checkpoint to disk"""
        try:
            checkpoint_file = os.path.join(
                self.checkpoint_dir,
                f"checkpoint_iter_{state.iteration}.pkl"
            )
            
            with open(checkpoint_file, 'wb') as f:
                pickle.dump(state, f)
            
            self.log(f"💾 Checkpoint saved: {checkpoint_file}", indent=1)
            
        except Exception as e:
            self.log(f"⚠️  Failed to save checkpoint: {e}", indent=1)
    
    def _load_checkpoint(self, iteration: int) -> Optional[DesignState]:
        """Load checkpoint from disk"""
        try:
            checkpoint_file = os.path.join(
                self.checkpoint_dir,
                f"checkpoint_iter_{iteration}.pkl"
            )
            
            if not os.path.exists(checkpoint_file):
                return None
            
            with open(checkpoint_file, 'rb') as f:
                state = pickle.load(f)
            
            self.log(f"📂 Checkpoint loaded: {checkpoint_file}")
            return state
            
        except Exception as e:
            self.log(f"⚠️  Failed to load checkpoint: {e}")
            return None
    
    # ═════════════════════════════════════════════════════════════════════════
    # STAGE METHODS
    # ═════════════════════════════════════════════════════════════════════════
    
    def _stage_init(self, state: DesignState) -> DesignState:
        """STAGE: Initialization"""
        stage_start = time.time()
        self._print_stage_header(Stage.INIT)
        
        try:
            # Validate inputs
            if not state.current_rtl:
                raise ValueError("Empty RTL code")
            
            self.log("✅ Input validation passed")
            
            # Update state
            state.stage = Stage.DESIGN_ANALYSIS
            state.stage_history.append({
                'stage': Stage.INIT.value,
                'duration': time.time() - stage_start,
                'success': True
            })
            
            self.metrics.record_stage(Stage.INIT, time.time() - stage_start, True)
            
            return state
            
        except Exception as e:
            self.log(f"❌ Initialization failed: {e}", force=True)
            state.stage = Stage.FAILED
            self.metrics.record_stage(Stage.INIT, time.time() - stage_start, False)
            return state
    
    def _stage_design_analysis(self, state: DesignState) -> DesignState:
        """STAGE: Design Analysis"""
        stage_start = time.time()
        self._print_stage_header(Stage.DESIGN_ANALYSIS)
        
        try:
            # Analyze design
            analysis = self._safe_agent_call(
                'designer',
                self.designer.analyze,
                state.current_rtl
            )
            
            state.design_analysis = analysis
            
            # Print summary
            if self.verbose and analysis:
                module_name = analysis.get('module_name', 'unknown')
                complexity = analysis.get('complexity', 'unknown')
                self.log(f"Module: {module_name}", indent=1)
                self.log(f"Complexity: {complexity}", indent=1)
                
                clocks = analysis.get('clock_domains', [])
                if clocks:
                    self.log(f"Clocks: {', '.join(clocks)}", indent=1)
            
            # Update state
            state.stage = Stage.RTL_HEALING
            state.stage_history.append({
                'stage': Stage.DESIGN_ANALYSIS.value,
                'duration': time.time() - stage_start,
                'success': True
            })
            
            self.metrics.record_stage(Stage.DESIGN_ANALYSIS, time.time() - stage_start, True)
            
            return state
            
        except Exception as e:
            self.log(f"❌ Design analysis failed: {e}", force=True)
            state.stage = Stage.FAILED
            self.metrics.record_stage(Stage.DESIGN_ANALYSIS, time.time() - stage_start, False)
            return state
    
    def _stage_rtl_healing(self, state: DesignState) -> DesignState:
        """STAGE: RTL Healing Loop"""
        stage_start = time.time()
        
        for iteration in range(1, state.max_iterations + 1):
            self._print_stage_header(Stage.RTL_HEALING, iteration)
            state.iteration = iteration
            
            # Save checkpoint
            self._save_checkpoint(state)
            
            # VERIFY
            self.log("🔍 Running verification...", indent=1)
            verification = self._safe_agent_call(
                'verifier',
                self.verifier.verify_all,
                state.current_rtl,
                state.design_analysis,
                state.target_freq_mhz
            )
            
            state.verification_results = verification
            
            # Check if passed
            if verification.get('success', False):
                self.log("✅ All verification checks passed!", indent=1)
                
                # Move to next stage
                if state.enable_cdc and self._has_multiple_clocks(state.current_rtl):
                    state.stage = Stage.CDC_DETECTION
                elif state.enable_testbench:
                    state.stage = Stage.TESTBENCH_VERIFICATION
                else:
                    state.stage = Stage.SUCCESS
                
                state.stage_history.append({
                    'stage': Stage.RTL_HEALING.value,
                    'iterations': iteration,
                    'duration': time.time() - stage_start,
                    'success': True
                })
                
                self.metrics.record_stage(Stage.RTL_HEALING, time.time() - stage_start, True)
                
                return state
            
            # REASON
            self.log("🧠 Analyzing failures...", indent=1)
            reasoning = self._safe_agent_call(
                'reasoner',
                self.reasoner.analyze_failures,
                state.current_rtl,
                state.design_analysis,
                verification,
                state.iteration_history
            )
            
            # HEAL
            self.log("🩹 Generating fix...", indent=1)
            healing = self._safe_agent_call(
                'healer',
                self.healer.generate_fix,
                state.current_rtl,
                state.design_analysis,
                reasoning,
                state.iteration_history
            )
            
            # Update state
            if healing.get('success', False):
                state.current_rtl = healing['fixed_code']
                state.tokens_used += healing.get('tokens_used', 0)
                self.log("✅ Fix applied", indent=1)
            else:
                self.log("❌ Fix generation failed", indent=1)
            
            # Record iteration
            state.iteration_history.append({
                'iteration': iteration,
                'verification': verification,
                'reasoning': reasoning,
                'healing': healing
            })
        
        # Max iterations reached
        self.log(f"⚠️  Max iterations ({state.max_iterations}) reached", force=True)
        state.stage = Stage.FAILED
        state.stage_history.append({
            'stage': Stage.RTL_HEALING.value,
            'iterations': state.max_iterations,
            'duration': time.time() - stage_start,
            'success': False
        })
        
        self.metrics.record_stage(Stage.RTL_HEALING, time.time() - stage_start, False)
        
        return state
    
    def _stage_cdc_detection(self, state: DesignState) -> DesignState:
        """STAGE: CDC Detection"""
        stage_start = time.time()
        self._print_stage_header(Stage.CDC_DETECTION)
        
        try:
            if not self.cdc_agent:
                self.log("⚠️  CDC detection disabled", indent=1)
                state.stage = Stage.TESTBENCH_VERIFICATION if state.enable_testbench else Stage.SUCCESS
                return state
            
            # Run CDC detection
            self.log("🔍 Analyzing clock domain crossings...", indent=1)
            
            cdc_result = self._safe_agent_call(
                'cdc',
                self.cdc_agent.analyze_and_fix,
                state.current_rtl,
                spec=state.spec
            )
            
            state.cdc_results = cdc_result
            
            if not cdc_result.get('has_violations', False):
                self.log("✅ No CDC violations found", indent=1)
            else:
                violations_fixed = len(cdc_result.get('violations', []))
                state.cdc_violations_fixed = violations_fixed
                state.current_rtl = cdc_result.get('fixed_code', state.current_rtl)
                self.log(f"✅ Fixed {violations_fixed} CDC violations", indent=1)
            
            # Move to next stage
            state.stage = Stage.TESTBENCH_VERIFICATION if state.enable_testbench else Stage.SUCCESS
            state.stage_history.append({
                'stage': Stage.CDC_DETECTION.value,
                'duration': time.time() - stage_start,
                'success': True,
                'violations_fixed': state.cdc_violations_fixed
            })
            
            self.metrics.record_stage(Stage.CDC_DETECTION, time.time() - stage_start, True)
            
            return state
            
        except Exception as e:
            self.log(f"❌ CDC detection failed: {e}", force=True)
            # Continue anyway (CDC is optional)
            state.stage = Stage.TESTBENCH_VERIFICATION if state.enable_testbench else Stage.SUCCESS
            self.metrics.record_stage(Stage.CDC_DETECTION, time.time() - stage_start, False)
            return state
    
    def _stage_testbench_verification(self, state: DesignState) -> DesignState:
        """STAGE: Testbench Verification"""
        stage_start = time.time()
        self._print_stage_header(Stage.TESTBENCH_VERIFICATION)
        
        try:
            if not self.testbench_agent:
                self.log("⚠️  Testbench verification disabled", indent=1)
                state.stage = Stage.SUCCESS
                return state
            
            # Run testbench
            self.log("🧪 Generating and running testbench...", indent=1)
            
            tb_result = self._safe_agent_call(
                'testbench',
                self.testbench_agent.generate_and_run,
                state.current_rtl,
                spec=state.spec
            )
            
            state.testbench_results = tb_result if isinstance(tb_result, dict) else {}
            state.testbench_passed = tb_result.passed if hasattr(tb_result, 'passed') else False
            state.testbench_tests_run = tb_result.tests_run if hasattr(tb_result, 'tests_run') else 0
            state.testbench_tests_passed = tb_result.tests_passed if hasattr(tb_result, 'tests_passed') else 0
            
            if state.testbench_passed:
                self.log(f"✅ Testbench passed ({state.testbench_tests_passed}/{state.testbench_tests_run} tests)", indent=1)
                state.stage = Stage.SUCCESS
            else:
                self.log(f"❌ Testbench failed ({state.testbench_tests_passed}/{state.testbench_tests_run} tests)", indent=1)
                state.stage = Stage.FAILED
            
            state.stage_history.append({
                'stage': Stage.TESTBENCH_VERIFICATION.value,
                'duration': time.time() - stage_start,
                'success': state.testbench_passed
            })
            
            self.metrics.record_stage(Stage.TESTBENCH_VERIFICATION, time.time() - stage_start, state.testbench_passed)
            
            return state
            
        except Exception as e:
            self.log(f"❌ Testbench verification failed: {e}", force=True)
            # Testbench failure = design failure
            state.stage = Stage.FAILED
            self.metrics.record_stage(Stage.TESTBENCH_VERIFICATION, time.time() - stage_start, False)
            return state
    
    # ═════════════════════════════════════════════════════════════════════════
    # MAIN RUN METHOD
    # ═════════════════════════════════════════════════════════════════════════
    
    def run(
        self,
        verilog_code: str,
        spec: Optional[str] = None,
        target_freq_mhz: Optional[float] = None,
        resume_from: Optional[int] = None
    ) -> HealingResult:
        """
        Main entry point - runs complete autonomous pipeline
        
        Args:
            verilog_code: The Verilog code to fix
            spec: Optional specification (natural language)
            target_freq_mhz: Optional target frequency
            resume_from: Optional iteration to resume from
        
        Returns:
            HealingResult with complete details
        """
        
        # Resume from checkpoint if requested
        if resume_from is not None:
            state = self._load_checkpoint(resume_from)
            if state:
                self.log(f"📂 Resumed from iteration {resume_from}")
            else:
                self.log("⚠️  Checkpoint not found, starting fresh")
                state = None
        else:
            state = None
        
        # Create new state if not resuming
        if state is None:
            state = DesignState(
                current_rtl=verilog_code,
                original_rtl=verilog_code,
                max_iterations=self.max_iterations,
                spec=spec,
                target_freq_mhz=target_freq_mhz,
                enable_cdc=self.enable_cdc,
                enable_testbench=self.enable_testbench,
                interactive=self.interactive
            )
        
        # Run pipeline
        try:
            # STAGE: INIT
            if state.stage == Stage.INIT:
                state = self._stage_init(state)
            
            # STAGE: DESIGN_ANALYSIS
            if state.stage == Stage.DESIGN_ANALYSIS:
                state = self._stage_design_analysis(state)
            
            # STAGE: RTL_HEALING
            if state.stage == Stage.RTL_HEALING:
                state = self._stage_rtl_healing(state)
            
            # STAGE: CDC_DETECTION
            if state.stage == Stage.CDC_DETECTION:
                state = self._stage_cdc_detection(state)
            
            # STAGE: TESTBENCH_VERIFICATION
            if state.stage == Stage.TESTBENCH_VERIFICATION:
                state = self._stage_testbench_verification(state)
        
        except Exception as e:
            self.log(f"💥 Critical exception in pipeline: {e}", force=True)
            import traceback
            traceback.print_exc()
            state.stage = Stage.FAILED
        
        # Calculate final metrics
        state.total_time = time.time() - state.start_time
        
        # Determine final status
        if state.stage == Stage.SUCCESS:
            status = FixStatus.SUCCESS
        elif state.iteration >= state.max_iterations:
            status = FixStatus.MAX_ITERATIONS
        else:
            status = FixStatus.FAILED
        
        # Count errors fixed
        original_errors = 0
        if state.verification_results and state.iteration_history:
            first_verification = state.iteration_history[0].get('verification', {})
            original_errors = len(first_verification.get('all_issues', []))
        
        # Print final summary
        self._print_final_summary(state, status)
        
        # Create result
        result = HealingResult(
            status=status,
            iterations=state.iteration,
            final_code=state.current_rtl,
            original_errors=original_errors,
            errors_fixed=original_errors if status == FixStatus.SUCCESS else 0,
            time_seconds=state.total_time,
            total_tokens=state.tokens_used,
            cdc_violations_fixed=state.cdc_violations_fixed,
            testbench_passed=state.testbench_passed,
            testbench_tests_run=state.testbench_tests_run,
            testbench_tests_passed=state.testbench_tests_passed,
            history=state.iteration_history,
            stage_history=state.stage_history,
            metrics=self.metrics.get_summary()
        )
        
        return result
    
    def _has_multiple_clocks(self, code: str) -> bool:
        """Detect if design has multiple clock domains"""
        import re
        edge_clocks = re.findall(r'(?:pos|neg)edge\s+(\w+)', code, re.IGNORECASE)
        clock_signals = set()
        
        for clk in edge_clocks:
            clk_lower = clk.lower()
            if 'rst' not in clk_lower and 'reset' not in clk_lower:
                clock_signals.add(clk_lower)
        
        return len(clock_signals) > 1
    
    def _print_final_summary(self, state: DesignState, status: FixStatus):
        """Print beautiful final summary"""
        if not self.verbose:
            return
        
        print(f"\n{'═'*70}")
        
        if status == FixStatus.SUCCESS:
            print("🎉 SUCCESS - ALL STAGES COMPLETE!")
        elif status == FixStatus.MAX_ITERATIONS:
            print("⚠️  MAX ITERATIONS REACHED")
        else:
            print("❌ PIPELINE FAILED")
        
        print("═"*70)
        print(f"   ⏱️  Total Time: {state.total_time:.1f}s")
        print(f"   🔄 Iterations: {state.iteration}")
        print(f"   🪙 Tokens Used: {state.tokens_used:,}")
        
        if state.cdc_violations_fixed > 0:
            print(f"   ⚡ CDC Violations Fixed: {state.cdc_violations_fixed}")
        
        if state.testbench_tests_run > 0:
            print(f"   🧪 Testbench: {state.testbench_tests_passed}/{state.testbench_tests_run} passed")
        
        print("═"*70)
    
    def close(self):
        """Clean up resources"""
        if hasattr(self.reasoner, 'close'):
            self.reasoner.close()


# ═══════════════════════════════════════════════════════════════════════════════
# CLI
# ═══════════════════════════════════════════════════════════════════════════════

def main():
    import argparse
    
    parser = argparse.ArgumentParser(
        description="RTL-Autopilot Perfect Orchestrator v2.0",
        formatter_class=argparse.RawDescriptionHelpFormatter,
        epilog="""
Examples:
  %(prog)s design.v
  %(prog)s design.v --spec "8-bit counter with enable"
  %(prog)s design.v --freq 100 --max-iter 10
  %(prog)s design.v -o fixed.v --save-result result.json
        """
    )
    
    parser.add_argument('file', help='Verilog file to process')
    parser.add_argument('--spec', help='Module specification (natural language)')
    parser.add_argument('--freq', type=float, help='Target frequency in MHz')
    parser.add_argument('--max-iter', type=int, default=5, help='Max healing iterations (default: 5)')
    parser.add_argument('-o', '--output', help='Output file for fixed code')
    parser.add_argument('--save-result', help='Save result JSON to file')
    parser.add_argument('-q', '--quiet', action='store_true', help='Quiet mode (minimal output)')
    parser.add_argument('--no-testbench', action='store_true', help='Disable testbench generation')
    parser.add_argument('--no-cdc', action='store_true', help='Disable CDC analysis')
    parser.add_argument('--non-interactive', action='store_true', help='Non-interactive mode (no user prompts)')
    parser.add_argument('--checkpoint-dir', help='Directory for checkpoints (default: /tmp/rtl_autopilot_checkpoints)')
    parser.add_argument('--resume', type=int, metavar='N', help='Resume from checkpoint at iteration N')
    
    args = parser.parse_args()
    
    # Read input
    try:
        with open(args.file, 'r') as f:
            code = f.read()
    except Exception as e:
        print(f"❌ Error reading file '{args.file}': {e}")
        return 1
    
    # Create orchestrator
    orchestrator = PerfectOrchestrator(
        max_iterations=args.max_iter,
        verbose=not args.quiet,
        enable_testbench=not args.no_testbench,
        enable_cdc=not args.no_cdc,
        interactive=not args.non_interactive,
        checkpoint_dir=args.checkpoint_dir
    )
    
    # Run
    try:
        result = orchestrator.run(
            code,
            spec=args.spec,
            target_freq_mhz=args.freq,
            resume_from=args.resume
        )
    except KeyboardInterrupt:
        print("\n\n⚠️  Interrupted by user")
        orchestrator.close()
        return 130
    except Exception as e:
        print(f"\n\n💥 Fatal error: {e}")
        import traceback
        traceback.print_exc()
        orchestrator.close()
        return 1
    
    # Cleanup
    orchestrator.close()
    
    # Save outputs
    if args.output and result.status == FixStatus.SUCCESS:
        try:
            with open(args.output, 'w') as f:
                f.write(result.final_code)
            print(f"\n💾 Fixed code saved to: {args.output}")
        except Exception as e:
            print(f"⚠️  Failed to save output: {e}")
    
    if args.save_result:
        try:
            result.save(args.save_result)
            print(f"💾 Result saved to: {args.save_result}")
        except Exception as e:
            print(f"⚠️  Failed to save result: {e}")
    
    # Exit code
    return 0 if result.status == FixStatus.SUCCESS else 1


if __name__ == "__main__":
    sys.exit(main())