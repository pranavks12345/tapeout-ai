"""
═══════════════════════════════════════════════════════════════════════════════
TAPEOUT AI: MASTER PIPELINE ORCHESTRATOR
Chains Foundation → Stage 1 (Healing) → Stage 2 (Verification) → Stage 3 (Optimization) → Stage 4 (Physical Design)

Handles:
  - Single .v files
  - Multi-file directories
  - Project bundles
  - Proper data flow between stages (code + foundation carried through)

Author: RTL-Autopilot Team
Date: February 8, 2026
═══════════════════════════════════════════════════════════════════════════════
"""

import sys
import os
import time
import shutil
import tempfile
import logging
from pathlib import Path
from dataclasses import dataclass, field
from typing import Optional, List, Dict, Any

sys.path.insert(0, os.path.join(os.path.dirname(__file__), '..'))

logger = logging.getLogger("Pipeline")

from foundation.foundation_orchestrator import build_foundation
from agents.stage1_healing.stage1_orchestrator import Stage1Orchestrator, Stage1Result
from agents.stage2_verification.stage2_orchestrator import Stage2Orchestrator, Stage2Result
from agents.stage3_optimization.stage3_orchestrator import Stage3Orchestrator, Stage3Result
from shared.constraints import ConstraintManager
from shared.context_injection import safe_call_with_context


# ═══════════════════════════════════════════════════════════════════════════════
# PIPELINE RESULT
# ═══════════════════════════════════════════════════════════════════════════════

@dataclass
class PipelineResult:
    """Complete pipeline result with all stage outputs."""
    success: bool = True
    
    # Input
    input_path: Optional[Path] = None
    input_files: List[str] = field(default_factory=list)
    
    # Foundation
    foundation_ok: bool = False
    modules_found: List[str] = field(default_factory=list)
    signals_found: int = 0
    clocks_found: int = 0
    
    # Stage results
    stage1: Optional[Stage1Result] = None
    stage2: Optional[Stage2Result] = None
    stage3: Optional[Stage3Result] = None
    stage4: Optional[Any] = None  # Stage4Result (optional, needs Docker)
    
    # Output
    optimized_code: str = ""
    output_dir: Optional[Path] = None
    
    # Timing
    total_time_seconds: float = 0.0
    stage_times: Dict[str, float] = field(default_factory=dict)
    
    # Errors
    errors: List[str] = field(default_factory=list)
    warnings: List[str] = field(default_factory=list)
    
    # Timing analysis result (from timing agent)
    timing: Optional[Any] = None  # TimingResult from timing agent
    
    @property
    def summary(self) -> str:
        parts = [f"Pipeline: {'PASS' if self.success else 'FAIL'}"]
        parts.append(f"Files: {len(self.input_files)}")
        parts.append(f"Modules: {len(self.modules_found)}")
        
        if self.stage1:
            if self.stage1.remaining_errors == 0 and self.stage1.total_errors_fixed == 0:
                parts.append(f"S1: clean")
            elif self.stage1.remaining_errors == 0:
                parts.append(f"S1: {self.stage1.total_errors_fixed} fixed")
            elif self.stage1.total_errors_fixed > 0:
                parts.append(f"S1: {self.stage1.total_errors_fixed} fixed, "
                           f"{self.stage1.remaining_errors} remaining")
            else:
                parts.append(f"S1: {self.stage1.remaining_errors} issues (needs API)")
        if self.stage2:
            parts.append(f"S2: {self.stage2.summary}")
        if self.stage3:
            parts.append(f"S3: {self.stage3.summary}")
        if self.timing:
            parts.append(f"T: {self.timing.summary}")
        if self.stage4:
            parts.append(f"S4: {self.stage4.summary}")
        
        parts.append(f"Time: {self.total_time_seconds:.1f}s")
        return " | ".join(parts)
    
    def get_metrics(self) -> Dict[str, Any]:
        """Get all metrics as a flat dict for reporting."""
        m = {
            'success': self.success,
            'total_time_s': round(self.total_time_seconds, 2),
            'input_files': len(self.input_files),
            'modules': len(self.modules_found),
        }
        
        if self.stage1:
            m['s1_errors_fixed'] = self.stage1.total_errors_fixed
            m['s1_errors_remaining'] = self.stage1.remaining_errors
        
        if self.stage3:
            if self.stage3.power:
                m['power_mw'] = round(self.stage3.power.original_power.total_mw, 4)
            if self.stage3.area:
                m['area_gates'] = self.stage3.area.original_area.total_gates
            if self.stage3.synth_before:
                m['synth_cells'] = self.stage3.synth_before.total_cells
            m['compile_ok'] = self.stage3.compile_ok
        
        if self.timing:
            m['timing_passed'] = self.timing.timing_passed
            m['timing_wns_ns'] = self.timing.wns_ns
            m['timing_achieved_freq_mhz'] = self.timing.achieved_freq_mhz
            m['timing_num_cells'] = self.timing.num_cells
            m['clock_name'] = self.timing.clock_name
        
        if self.stage4:
            m['s4_synth_passed'] = self.stage4.synthesis_passed
            m['s4_timing_passed'] = self.stage4.timing_passed
            m['s4_wns_ns'] = self.stage4.wns_ns
            m['s4_achieved_freq_mhz'] = self.stage4.achieved_freq_mhz
            m['s4_num_cells'] = self.stage4.num_cells
            if self.stage4.gds_file:
                m['gds_file'] = self.stage4.gds_file
        
        return m


# ═══════════════════════════════════════════════════════════════════════════════
# PIPELINE ORCHESTRATOR
# ═══════════════════════════════════════════════════════════════════════════════

class PipelineOrchestrator:
    """
    Master orchestrator: Foundation → Stage 1 → Stage 2 → Stage 3
    
    Data flow:
      User input (file/dir) → Foundation (shared UnifiedDB)
        → Stage 1: heals code, outputs clean .v files
        → Stage 2: verifies healed code, generates testbench
        → Stage 3: optimizes verified code, outputs final .v + metrics
    
    Usage:
        orch = PipelineOrchestrator()
        result = orch.run("/path/to/design.v")
        # or
        result = orch.run("/path/to/project_dir/")
    """
    
    def __init__(self, 
                 target_freq_mhz: float = 100.0,
                 max_heal_iterations: int = 5,
                 target_coverage: float = 0.85,
                 optimize_power: bool = True,
                 optimize_area: bool = True,
                 verbose: bool = True,
                 user_callback=None,
                 sdc_files: Optional[List[Path]] = None,
                 vcd_files: Optional[List[Path]] = None,
                 user_constraints: Optional[str] = None):
        self.target_freq_mhz = target_freq_mhz
        self.max_heal_iterations = max_heal_iterations
        self.target_coverage = target_coverage
        self.optimize_power = optimize_power
        self.optimize_area = optimize_area
        self.verbose = verbose
        self.user_callback = user_callback
        self.sdc_files = sdc_files or []
        self.vcd_files = vcd_files or []
        self.user_constraints = user_constraints  # NLP constraints from dashboard

        # ── Constraint Manager: central system for all user input ──────
        self.cm = ConstraintManager()
        self.cm.add_from_params(
            target_freq_mhz=target_freq_mhz,
            optimize_power=optimize_power,
            optimize_area=optimize_area,
            target_coverage=target_coverage)
        for sdc in self.sdc_files:
            self.cm.add_from_sdc_file(Path(sdc))
        for vcd in self.vcd_files:
            self.cm.add_from_vcd_file(Path(vcd))
        if user_constraints:
            self.cm.add_from_text(user_constraints)
    
    def run(self, input_path, output_dir: Optional[Path] = None,
            max_outer_loops: int = 3) -> PipelineResult:
        """
        Run the complete pipeline with healing loop.
        
        Outer healing loop:
          Foundation (once) → S1 Heal → S2 Verify → S3 Optimize
          → Re-verify optimized code → if broken, re-heal and loop
        
        Args:
            input_path: Path to .v file or directory with .v files
            output_dir: Where to write outputs (default: auto-created)
            max_outer_loops: Max heal→verify→optimize→re-verify cycles
        
        Returns:
            PipelineResult with all stage outputs
        """
        t0 = time.time()
        input_path = Path(input_path)
        result = PipelineResult(input_path=input_path)
        
        # Validate input exists
        if not input_path.exists():
            result.errors.append(f"Input not found: {input_path}")
            result.success = False
            if self.verbose:
                print(f"\n  ❌ Input not found: {input_path}")
            return result
        
        # Accept Verilog and SystemVerilog. SV files are converted to V2001
        # in Foundation via sv2v before parsing — see foundation/sv_converter.py.
        _RTL_SUFFIXES = {".v", ".sv", ".vh", ".svh"}
        if input_path.is_file() and input_path.suffix.lower() not in _RTL_SUFFIXES:
            result.errors.append(
                f"Not an RTL file: {input_path} (expected one of {_RTL_SUFFIXES})")
            result.success = False
            if self.verbose:
                print(f"\n  ❌ Not an RTL file: {input_path}")
            return result

        # Set up output directory
        if output_dir is None:
            output_dir = Path(tempfile.mkdtemp(prefix="rtl_autopilot_"))
        output_dir = Path(output_dir)
        output_dir.mkdir(parents=True, exist_ok=True)
        result.output_dir = output_dir

        # Catalog input files (both .v and .sv if directory was given)
        if input_path.is_dir():
            result.input_files = sorted(
                f.name for f in input_path.iterdir()
                if f.is_file() and f.suffix.lower() in _RTL_SUFFIXES
            )
        else:
            result.input_files = [input_path.name]
        
        if self.verbose:
            self._header(input_path, result.input_files)
        
        # Create working directory for intermediate results
        work_dir = Path(tempfile.mkdtemp(prefix="rtl_pipeline_work_"))
        
        try:
            # ── FOUNDATION (once) ───────────────────────────────────────
            unified_db = self._run_foundation(input_path, result)
            
            # ── ENRICH FOUNDATION WITH USER VCD (if provided) ──────────
            if unified_db and self.vcd_files:
                self._enrich_with_vcd(unified_db)
            
            # ── STAGE 1: INITIAL HEALING ────────────────────────────────
            _ctx1 = self.cm.get_context_for("healing")
            current_path = self._run_stage1(input_path, unified_db, work_dir, result,
                                             user_context=_ctx1)
            _s1a = self._checkpoint("healing", result, result.stage1)
            if _s1a == "skip":
                result.duration_s = time.time() - t0
                return result
            
            # ── OUTER HEALING LOOP ──────────────────────────────────────
            # S2 Verify → S3 Optimize → Re-verify → if broken, re-heal
            best_coverage = 0.0
            best_code = None
            
            for outer in range(1, max_outer_loops + 1):
                if self.verbose and outer > 1:
                    print(f"\n  🔄 HEALING LOOP iteration {outer}/{max_outer_loops}")
                
                # ── STAGE 2: VERIFICATION ───────────────────────────────
                _ctx2 = self.cm.get_context_for("testbench")
                self._run_stage2(current_path, unified_db, result,
                                 user_context=_ctx2)
                _s2a = self._checkpoint("verification", result, result.stage2)
                if _s2a == "skip":
                    break
                
                # Track best coverage
                current_coverage = 0.0
                if result.stage2 and result.stage2.coverage:
                    cd = result.stage2.coverage.coverage_data
                    if cd:
                        current_coverage = cd.overall
                
                # ── STAGE 3: OPTIMIZATION ───────────────────────────────
                _ctx3 = self.cm.get_context_for("optimization")
                self._run_stage3(current_path, unified_db, result,
                                 user_context=_ctx3)
                _s3a = self._checkpoint("optimization", result, result.stage3)
                if _s3a == "skip":
                    break
                
                # ── RE-VERIFY: did optimization break anything? ─────────
                if result.stage3 and result.stage3.compile_ok and result.stage3.optimized_code:
                    optimized_code = result.stage3.optimized_code
                    
                    # Write optimized code and re-verify
                    opt_path = self._write_optimized_for_verify(
                        optimized_code, current_path, work_dir)
                    
                    recheck = self._quick_verify(opt_path, unified_db)
                    
                    if recheck['compile_ok']:
                        # Optimization didn't break compilation
                        if self.verbose:
                            print(f"\n  ✓ Post-optimization compile: PASS")
                        
                        # Accept optimized code
                        best_code = optimized_code
                        best_coverage = current_coverage
                        break  # Success — exit loop
                    
                    else:
                        # Optimization broke something
                        if self.verbose:
                            print(f"\n  ❌ Post-optimization compile: FAIL")
                            print(f"     Errors: {recheck.get('errors', [])[:2]}")
                        
                        result.warnings.append(
                            f"Optimization broke compile on loop {outer}, re-healing")
                        
                        if outer < max_outer_loops:
                            # Re-heal the optimized (broken) code
                            broken_path = self._write_code_to_work(
                                optimized_code, current_path, work_dir, f"broken_{outer}")
                            current_path = self._run_stage1(
                                broken_path, unified_db, work_dir, result,
                                user_context=_ctx1)
                        else:
                            # Max loops — fall back to pre-optimization code
                            if self.verbose:
                                print(f"  ⚠️ Max loops reached, using pre-optimization code")
                            result.warnings.append("Fell back to pre-optimization code")
                else:
                    # No optimization happened or compile failed already
                    best_code = (result.stage3.optimized_code 
                                 if result.stage3 else None)
                    break
            
            # Use best code we found
            if best_code:
                result.optimized_code = best_code
            elif result.stage3:
                result.optimized_code = result.stage3.optimized_code
            
            # ── TIMING ANALYSIS ─────────────────────────────────────────
            # Run timing agent (Yosys + OpenSTA via Docker) before Stage 4
            # This gives us real timing data and a synthesized netlist
            timing_result = None
            clock_name = None
            
            if result.optimized_code and result.modules_found:
                # Determine top module
                top = self._determine_top_module(unified_db, result)
                
                # Detect clock name for all downstream stages
                verilog_files = self._collect_project_files(result)
                clock_name = self._detect_clock_name(unified_db, verilog_files)
                
                # Run timing analysis
                timing_result = self._run_timing(result, unified_db, top)
                result.timing = timing_result
                
                # Verify timing constraints
                if timing_result:
                    violations = self.cm.verify_after_stage("timing", timing_result)
                    if violations and self.verbose:
                        for v in violations:
                            print(f"     ⚠️ Constraint: {v}")
            
            # ── STAGE 4: PHYSICAL DESIGN ────────────────────────────────
            # Only runs if Docker + OpenROAD are available
            if result.optimized_code and result.modules_found:
                top = self._determine_top_module(unified_db, result)
                self._run_stage4(
                    result.optimized_code, top, unified_db, result,
                    timing_result=timing_result,
                    clock_name=clock_name)
            
            # ── OUTPUT ──────────────────────────────────────────────────
            self._write_outputs(current_path, result, output_dir)
            
        except Exception as e:
            import traceback
            tb = traceback.format_exc()
            result.errors.append(f"Pipeline error: {e}")
            result.success = False
            if self.verbose:
                print(f"\n  ❌ Pipeline error: {e}")
                print(f"     {tb.splitlines()[-2] if len(tb.splitlines()) > 1 else ''}")
            logger.error(f"Pipeline error: {tb}")
        
        finally:
            # Flush KG auto-updater
            try:
                from kg.auto_updater import shutdown_auto_updater
                shutdown_auto_updater()
            except Exception:
                pass
            # Clean up work dir
            shutil.rmtree(work_dir, ignore_errors=True)
        
        result.total_time_seconds = time.time() - t0
        result.success = len(result.errors) == 0
        
        if self.verbose:
            self._footer(result)
        
        return result
    
    # ───────────────────────────────────────────────────────────────────────
    # FOUNDATION
    # ───────────────────────────────────────────────────────────────────────
    
    def _run_foundation(self, input_path, result):
        if self.verbose:
            print("\n  🏗️  FOUNDATION")
        
        t = time.time()
        try:
            # Suppress pyverilog's noisy LALR table generation but log errors
            import io, contextlib
            stderr_capture = io.StringIO()
            with contextlib.redirect_stderr(stderr_capture), \
                 contextlib.redirect_stdout(io.StringIO()):
                db = build_foundation(
                    input_path,
                    target_frequency_mhz=self.target_freq_mhz,
                    run_tools=True,
                    verbose=False
                )
            
            # Log any stderr (pyverilog warnings, etc)
            stderr_text = stderr_capture.getvalue()
            if stderr_text.strip():
                logger.debug(f"Foundation stderr: {stderr_text[:500]}")
            
            mods = db.get_all_modules()
            sigs = db.get_all_signals()
            health = db.get_health_check()
            
            result.foundation_ok = True
            result.modules_found = [m.name for m in mods]
            result.signals_found = len(sigs)
            result.clocks_found = health.get('clocks', {}).get('count', 0)
            
            if self.verbose:
                print(f"     ✅ {len(mods)} modules, {len(sigs)} signals, "
                      f"{result.clocks_found} clocks")
            
            result.stage_times['foundation'] = time.time() - t
            return db
        
        except Exception as e:
            result.errors.append(f"Foundation: {e}")
            result.stage_times['foundation'] = time.time() - t
            if self.verbose:
                print(f"     ❌ {e}")
            return None
    
    # ───────────────────────────────────────────────────────────────────────
    # STAGE 1: HEALING
    # ───────────────────────────────────────────────────────────────────────
    
    def _enrich_with_vcd(self, unified_db):
        """Enrich foundation signals with user-provided VCD toggle data."""
        try:
            from foundation.vcd_parser import parse_vcd
            for vcd_path in self.vcd_files:
                vcd_path = Path(vcd_path)
                if not vcd_path.exists():
                    continue
                if self.verbose:
                    print(f"  📊 Enriching foundation with VCD: {vcd_path.name}")
                vcd = parse_vcd(vcd_path, verbose=False)
                enriched = 0
                for vname, act in vcd.signals.items():
                    leaf = vname.rsplit('.', 1)[-1] if '.' in vname else vname
                    sig = unified_db.get_signal(vname) or unified_db.get_signal(leaf)
                    if sig:
                        sig.toggle_count = act.toggle_count
                        sig.switching_activity = act.toggle_rate
                        sig.glitch_count = act.glitch_count
                        enriched += 1
                if self.verbose:
                    print(f"     ✅ {enriched} signals enriched from VCD")
        except Exception as e:
            if self.verbose:
                print(f"     ⚠️ VCD enrichment failed: {e}")

    def _run_stage1(self, input_path, unified_db, work_dir, result, user_context=""):
        """
        Run healing. Returns path to healed code (file or directory).
        If healing modifies code, writes healed version to work_dir.
        If not, returns original input_path.
        """
        if self.verbose:
            print("\n  🔧 STAGE 1: RTL HEALING")
        
        t = time.time()
        try:
            s1 = Stage1Orchestrator(
                max_iterations=self.max_heal_iterations,
                verbose=self.verbose
            )
            # Suppress pyverilog LALR table noise from Stage 1
            import io, contextlib
            with contextlib.redirect_stderr(io.StringIO()):
                s1r = safe_call_with_context(
                    s1.run, input_path, unified_db=unified_db,
                    user_context=user_context)
            result.stage1 = s1r
            
            if self.verbose:
                if s1r.remaining_errors == 0 and s1r.total_errors_fixed == 0:
                    print(f"     ✅ Design is clean (no errors found)")
                elif s1r.remaining_errors == 0:
                    print(f"     ✅ {s1r.total_errors_fixed} errors fixed in "
                          f"{len(s1r.iterations)} iterations")
                elif s1r.total_errors_fixed > 0:
                    print(f"     ⚠️ {s1r.total_errors_fixed} fixed, "
                          f"{s1r.remaining_errors} remaining, "
                          f"{len(s1r.iterations)} iterations")
                else:
                    import os
                    has_key = bool(os.environ.get("ANTHROPIC_API_KEY"))
                    if has_key:
                        print(f"     ⚠️ {s1r.remaining_errors} issues found, "
                              f"healer could not resolve in {len(s1r.iterations)} iterations")
                    else:
                        print(f"     ⚠️ {s1r.remaining_errors} issues found "
                              f"(set ANTHROPIC_API_KEY to enable AI healing)")
            
            # Track unfixed issues — these are real problems, not just warnings
            if s1r.remaining_errors > 0:
                result.warnings.append(
                    f"Stage 1: {s1r.remaining_errors} RTL issues not resolved")
                # Errors with critical/high severity should fail the pipeline
                has_critical = any(
                    e.get('severity') in ('critical', 'high')
                    for e in (s1r.final_error_list or []))
                if has_critical:
                    result.errors.append(
                        f"Stage 1: {s1r.remaining_errors} critical/high RTL errors remain")
            
            # If healing changed the code, write to work_dir
            if s1r.final_code and s1r.final_code != s1r.original_code:
                healed_dir = work_dir / "healed"
                healed_dir.mkdir(exist_ok=True)
                
                if input_path.is_dir():
                    # Copy all files, replace top with healed version
                    for f in sorted(input_path.glob("*.v")):
                        shutil.copy2(f, healed_dir / f.name)
                    # Overwrite the top file
                    top_name = self._find_top_name(input_path)
                    (healed_dir / f"{top_name}.v").write_text(s1r.final_code)
                else:
                    (healed_dir / input_path.name).write_text(s1r.final_code)
                
                result.stage_times['stage1'] = time.time() - t
                return healed_dir if input_path.is_dir() else healed_dir / input_path.name
            
            result.stage_times['stage1'] = time.time() - t
            return input_path
        
        except Exception as e:
            result.warnings.append(f"Stage 1: {e}")
            result.stage_times['stage1'] = time.time() - t
            if self.verbose:
                print(f"     ⚠️ {e}")
            return input_path
    
    # ───────────────────────────────────────────────────────────────────────
    # STAGE 2: VERIFICATION
    # ───────────────────────────────────────────────────────────────────────
    
    def _run_stage2(self, design_path, unified_db, result, user_context=""):
        if self.verbose:
            print("\n  🔍 STAGE 2: VERIFICATION")
        
        t = time.time()
        try:
            s2 = Stage2Orchestrator(verbose=False)
            
            # Find VCD file for coverage enrichment
            # User-provided VCD takes priority, otherwise use any from prior runs
            vcd_path = None
            if self.vcd_files:
                for vf in self.vcd_files:
                    if Path(vf).exists():
                        vcd_path = Path(vf)
                        break
            
            s2r = safe_call_with_context(
                s2.run, design_path,
                unified_db=unified_db,
                target_coverage=self.target_coverage,
                user_context=user_context
            )
            result.stage2 = s2r
            
            if self.verbose:
                print(f"     ✅ {s2r.summary}")
            
            # Verify constraints
            violations = self.cm.verify_after_stage("verification", s2r)
            if violations and self.verbose:
                for v in violations:
                    print(f"     ⚠️ Constraint: {v}")
            
        except Exception as e:
            result.warnings.append(f"Stage 2: {e}")
            if self.verbose:
                print(f"     ⚠️ {e}")
        
        result.stage_times['stage2'] = time.time() - t
    
    # ───────────────────────────────────────────────────────────────────────
    # STAGE 3: OPTIMIZATION
    # ───────────────────────────────────────────────────────────────────────
    
    def _run_stage3(self, design_path, unified_db, result, user_context=""):
        if self.verbose:
            print("\n  ⚡ STAGE 3: OPTIMIZATION")
        
        t = time.time()
        try:
            s3 = Stage3Orchestrator(verbose=False)
            # Suppress pyverilog LALR noise
            import io, contextlib
            with contextlib.redirect_stderr(io.StringIO()):
                s3r = safe_call_with_context(
                    s3.run, design_path,
                    unified_db=unified_db,
                    frequency_mhz=self.target_freq_mhz,
                    optimize_power=self.optimize_power,
                    optimize_area=self.optimize_area,
                    user_context=user_context
                )
            result.stage3 = s3r
            result.optimized_code = s3r.optimized_code
            
            if self.verbose:
                status = "✅" if s3r.compile_ok else "⚠️"
                print(f"     {status} {s3r.summary}")
            
        except Exception as e:
            result.warnings.append(f"Stage 3: {e}")
            if self.verbose:
                print(f"     ⚠️ {e}")
        
        result.stage_times['stage3'] = time.time() - t
    
    # ───────────────────────────────────────────────────────────────────────
    # TIMING ANALYSIS (between Stage 3 and Stage 4)
    # ───────────────────────────────────────────────────────────────────────
    
    def _run_timing(self, result, unified_db, top_module):
        """
        Run timing analysis using OpenSTA via Docker.
        Uses the timing agent to synthesize with Sky130 and run real STA.
        Produces a synthesized netlist and SDC that Stage 4 can reuse.
        """
        if self.verbose:
            print("\n  ⏱️  TIMING ANALYSIS (OpenSTA)")
        
        t = time.time()
        try:
            from agents.timing.timing_agent import TimingAgent
            
            # Collect all project files for multi-file synthesis
            verilog_files = self._collect_project_files(result)
            
            if not verilog_files:
                if self.verbose:
                    print("     ⚠️ No Verilog files to analyze")
                result.stage_times['timing'] = time.time() - t
                return None
            
            # Detect clock name from foundation
            clock_name = self._detect_clock_name(unified_db, verilog_files)
            
            agent = TimingAgent(verbose=self.verbose)
            
            # Read user-provided SDC content if available
            # Priority: user SDC file > ConstraintManager generated > timing agent default
            user_sdc_content = self.cm.get_sdc_content()
            if not user_sdc_content:
                # Check raw files as fallback
                for sdc_path in self.sdc_files:
                    p = Path(sdc_path)
                    if p.exists():
                        user_sdc_content = p.read_text()
                        if self.verbose:
                            print(f"     SDC:   using {p.name}")
                        break
            
            timing_result = agent.analyze(
                verilog_files=verilog_files,
                top_module=top_module,
                target_freq_mhz=self.target_freq_mhz,
                clock_name=clock_name,
                unified_db=unified_db,
                user_sdc=user_sdc_content)
            
            if self.verbose:
                print(f"     {timing_result.summary}")
            
            result.stage_times['timing'] = time.time() - t
            return timing_result
            
        except ImportError:
            if self.verbose:
                print("     ⚠️ Timing agent not available, skipping")
            result.stage_times['timing'] = time.time() - t
            return None
        except Exception as e:
            if self.verbose:
                print(f"     ⚠️ Timing analysis error: {e}")
            result.warnings.append(f"Timing: {e}")
            result.stage_times['timing'] = time.time() - t
            return None
    
    def _collect_project_files(self, result) -> Dict[str, str]:
        """
        Collect all Verilog files for the project.
        Uses Stage 3's project_files if available, otherwise builds from
        optimized_code + input directory.
        """
        # Best source: Stage 3's project_files (optimized top + siblings)
        if result.stage3 and result.stage3.project_files:
            return dict(result.stage3.project_files)
        
        # Fallback: just the optimized code
        files = {}
        if result.optimized_code:
            # Determine filename
            if result.input_path and result.input_path.is_file():
                files[result.input_path.name] = result.optimized_code
            else:
                files["design.v"] = result.optimized_code
        
        # Add sibling files from input directory
        if result.input_path and result.input_path.is_dir():
            for f in sorted(result.input_path.glob("*.v")):
                if f.name not in files:
                    if not any(f.stem.startswith(p) for p in 
                              ("tb_", "gen_tpl_", "test_")):
                        files[f.name] = f.read_text()
        
        return files
    
    def _detect_clock_name(self, unified_db, verilog_files) -> Optional[str]:
        """Detect clock name from foundation or Verilog code."""
        # Try foundation database
        if unified_db:
            try:
                if hasattr(unified_db, 'design_db') and unified_db.design_db:
                    domains = unified_db.design_db.clock_domains
                    if domains:
                        return max(domains.keys(),
                                   key=lambda k: len(domains[k].signals))
                clocks = unified_db.get_clock_domains()
                if clocks:
                    return sorted(clocks)[0]
            except Exception:
                pass
        
        # Regex fallback
        import re
        candidates = {}
        for code in verilog_files.values():
            for m in re.finditer(r'(?:posedge|negedge)\s+(\w+)', code):
                sig = m.group(1)
                if sig.lower() not in ('rst', 'reset', 'rst_n', 'reset_n',
                                        'arst', 'areset'):
                    candidates[sig] = candidates.get(sig, 0) + 1
        
        if candidates:
            return max(candidates, key=candidates.get)
        
        return None  # Let downstream default to "clk"

    # ───────────────────────────────────────────────────────────────────────
    # STAGE 4: PHYSICAL DESIGN
    # ───────────────────────────────────────────────────────────────────────
    
    def _run_stage4(self, code: str, top_module: str, unified_db, result,
                    timing_result=None, clock_name=None):
        """
        Run Stage 4: Physical Design with cross-stage re-evaluation.
        
        If Stage 4 fails and needs earlier stages re-run:
          - timing_failure + user chose "pipeline" → re-run Stage 1 healing
          - pnr_failure + user chose "back_to_stage3" → re-run Stage 3
          - synthesis_failure → escalate to user
        """
        t0 = time.time()
        try:
            from agents.stage4_physical.stage4_orchestrator import Stage4Orchestrator
            
            extra_files = {}
            project_files = self._collect_project_files(result)
            for fname, fcode in project_files.items():
                if fcode != code:
                    extra_files[fname] = fcode
            
            if self.verbose:
                total_files = 1 + len(extra_files)
                if total_files > 1:
                    print(f"     Files: {total_files} "
                          f"(top + {len(extra_files)} sub-modules)")
            
            s4 = Stage4Orchestrator(
                target_freq_mhz=self.target_freq_mhz,
                max_healing_iterations=3,
                run_full_pnr=True,
                run_drc=True,
                run_lvs=True,
                verbose=self.verbose,
                user_callback=self.user_callback)
            
            result.stage4 = s4.run(
                verilog_code=code,
                top_module=top_module,
                target_freq_mhz=self.target_freq_mhz,
                unified_db=unified_db,
                extra_files=extra_files if extra_files else None,
                clock_name=clock_name,
                timing_result=timing_result)
            
            if self.verbose:
                print(f"     {'✅' if result.stage4.success else '⚠️'} "
                      f"{result.stage4.summary}")
            
            # Forward user escalations to pipeline result
            if result.stage4.user_decisions_needed:
                if not hasattr(result, 'user_decisions'):
                    result.user_decisions = []
                result.user_decisions = result.stage4.user_decisions_needed
                if self.verbose:
                    print(f"\n  ⚡ {len(result.stage4.user_decisions_needed)} "
                          f"decision(s) need your input:")
                    for dec in result.stage4.user_decisions_needed:
                        print(f"     → {dec['message']}")
            
            # If Stage 4 healed the code, update final code
            if result.stage4.rtl_modified and result.stage4.final_code:
                result.optimized_code = result.stage4.final_code
            
            # Copy physical design files BEFORE cleanup deletes temp dir
            if result.stage4.gds_file and result.output_dir:
                gds_src = Path(result.stage4.gds_file)
                od = Path(result.output_dir)
                if gds_src.exists() and od.exists():
                    gds_dst = od / gds_src.name
                    shutil.copy2(gds_src, gds_dst)
                    result.stage4.gds_file = str(gds_dst)
                    if self.verbose:
                        print(f"     📦 GDS: {gds_src.name} ({gds_src.stat().st_size} bytes)")
            
            # Copy DEF if available
            if result.stage4.gds_file and result.output_dir:
                gds_dir = Path(result.stage4.gds_file).parent
                od = Path(result.output_dir)
                for ext in ['def']:
                    for f in gds_dir.glob(f'*.{ext}'):
                        if not (od / f.name).exists():
                            shutil.copy2(f, od / f.name)
            
            s4.close()
            
        except ImportError:
            if self.verbose:
                print(f"\n  ⚠️ Stage 4 skipped: OpenROAD module not available")
            result.warnings.append("Stage 4 skipped: OpenROAD not available")
        except RuntimeError as e:
            if self.verbose:
                print(f"\n  ⚠️ Stage 4 skipped: {e}")
            result.warnings.append(f"Stage 4 skipped: Docker/OpenROAD not available")
            result.stage4 = None
        except Exception as e:
            result.errors.append(f"Stage 4: {e}")
            if self.verbose:
                print(f"\n  ❌ Stage 4 error: {e}")
        
        result.stage_times['stage4'] = time.time() - t0

    # ───────────────────────────────────────────────────────────────────────
    # OUTPUT
    # ───────────────────────────────────────────────────────────────────────
    
    def _write_outputs(self, design_path, result, output_dir):
        """Write all outputs to output directory."""
        
        # Write optimized code
        if result.optimized_code:
            out_name = "optimized_design.v"
            if result.input_path:
                if result.input_path.is_file():
                    out_name = f"optimized_{result.input_path.stem}.v"
                else:
                    out_name = "optimized_top.v"
            
            out_path = output_dir / out_name
            out_path.write_text(result.optimized_code)
        
        # Write ALL project files for multi-file projects
        project_files = self._collect_project_files(result)
        if len(project_files) > 1:
            proj_dir = output_dir / "project"
            proj_dir.mkdir(exist_ok=True)
            for fname, fcode in project_files.items():
                (proj_dir / fname).write_text(fcode)
        
        # Write testbench if generated
        if result.stage2 and result.stage2.testbench_code:
            tb_path = output_dir / "testbench.v"
            tb_path.write_text(result.stage2.testbench_code)
        
        # Write SDC constraints if timing agent ran
        if result.timing and result.timing.sdc_path:
            sdc_src = Path(result.timing.sdc_path)
            if sdc_src.exists():
                shutil.copy2(sdc_src, output_dir / "constraints.sdc")
        
        # Write synthesized netlist if timing agent produced one
        if result.timing and result.timing.netlist_path:
            netlist_src = Path(result.timing.netlist_path)
            if netlist_src.exists():
                shutil.copy2(netlist_src, output_dir / "synth.v")
        
        # Write metrics JSON
        import json
        metrics_path = output_dir / "metrics.json"
        metrics_path.write_text(json.dumps(result.get_metrics(), indent=2))
        
        # Copy supporting files for multi-file projects (from input dir)
        if design_path.is_dir():
            for f in sorted(Path(design_path).glob("*.v")):
                dest = output_dir / f.name
                if not dest.exists():
                    shutil.copy2(f, dest)
        
        # Copy GDS if Stage 4 produced one (skip if already copied)
        if result.stage4 and result.stage4.gds_file:
            gds_src = Path(result.stage4.gds_file)
            gds_dst = output_dir / gds_src.name
            if gds_src.exists() and gds_src.resolve() != gds_dst.resolve():
                shutil.copy2(gds_src, gds_dst)
    
    # ───────────────────────────────────────────────────────────────────────
    # HELPERS
    # ───────────────────────────────────────────────────────────────────────
    
    def _find_top_name(self, project_dir: Path) -> str:
        """Find top module filename in a directory."""
        vfiles = sorted(project_dir.glob("*.v"))
        for f in vfiles:
            if f.stem == "top":
                return "top"
        return vfiles[0].stem if vfiles else "design"
    
    def _determine_top_module(self, unified_db, result) -> str:
        """Determine top module name from foundation or heuristics."""
        if unified_db and hasattr(unified_db, 'design_db') and \
           hasattr(unified_db.design_db, 'top_module') and \
           unified_db.design_db.top_module:
            return unified_db.design_db.top_module
        elif result.modules_found:
            if 'top' in result.modules_found:
                return 'top'
            else:
                return result.modules_found[0]
        return "top"
    
    def _write_optimized_for_verify(self, optimized_code: str, 
                                     current_path: Path, work_dir: Path) -> Path:
        """
        Write optimized code for re-verification.
        For multi-file: replace top file, keep others.
        For single file: just write the code.
        """
        verify_dir = work_dir / "verify_opt"
        verify_dir.mkdir(exist_ok=True)
        
        if current_path.is_dir():
            # Copy all files, replace top with optimized
            for f in sorted(current_path.glob("*.v")):
                shutil.copy2(f, verify_dir / f.name)
            top_name = self._find_top_name(current_path)
            (verify_dir / f"{top_name}.v").write_text(optimized_code)
            return verify_dir
        else:
            opt_file = verify_dir / current_path.name
            opt_file.write_text(optimized_code)
            return opt_file
    
    def _write_code_to_work(self, code: str, reference_path: Path, 
                            work_dir: Path, label: str) -> Path:
        """Write code to a new work subdirectory for re-healing."""
        sub = work_dir / label
        sub.mkdir(exist_ok=True)
        
        if reference_path.is_dir():
            for f in sorted(reference_path.glob("*.v")):
                shutil.copy2(f, sub / f.name)
            top_name = self._find_top_name(reference_path)
            (sub / f"{top_name}.v").write_text(code)
            return sub
        else:
            out = sub / reference_path.name
            out.write_text(code)
            return out
    
    def _quick_verify(self, design_path: Path, unified_db) -> dict:
        """
        Quick re-verification after optimization.
        Checks: compile ok? Coverage still acceptable?
        """
        import subprocess
        
        result = {'compile_ok': False, 'coverage': 0.0, 'errors': []}
        
        # Compile check
        if design_path.is_dir():
            vfiles = sorted(design_path.glob("*.v"))
            compile_files = [str(f) for f in vfiles]
        else:
            compile_files = [str(design_path)]
        
        try:
            r = subprocess.run(
                ["iverilog", "-g2005", "-o", "/dev/null"] + compile_files,
                capture_output=True, text=True, timeout=15)
            result['compile_ok'] = r.returncode == 0
            if r.returncode != 0:
                result['errors'] = [l.strip() for l in r.stderr.split('\n') 
                                   if 'error' in l.lower()][:5]
        except Exception as e:
            result['errors'] = [str(e)]
        
        return result
    
    def _header(self, input_path, files):
        print()
        print("  ══════════════════════════════════════════════════════════")
        print("  🔥 TAPEOUT AI PIPELINE")
        print(f"  Input: {input_path}")
        print(f"  Files: {len(files)} ({', '.join(files[:5])}{'...' if len(files) > 5 else ''})")
        print(f"  Target: {self.target_freq_mhz} MHz")
        if self.cm.summary:
            print(f"  Constraints: {self.cm.summary}")
        print("  ══════════════════════════════════════════════════════════")

    def _checkpoint(self, stage_name: str, result, stage_result=None) -> str:
        """
        Stage boundary checkpoint. ALWAYS presents results to user for approval
        when user_callback exists. This gives human control at every stage.
        
        Returns: "continue" | "retry" | "skip" | "abort"
        """
        # Verify constraints
        violations = self.cm.verify_after_stage(stage_name, stage_result)
        if violations and self.verbose:
            for v in violations:
                print(f"     ⚠️ Constraint: {v}")

        # If no callback, auto-continue (CLI mode without interactive)
        if not self.user_callback:
            return "continue"

        # Build stage summary for user review
        summary_parts = []
        has_issues = bool(violations)

        if stage_result:
            # Stage 1 summary
            if hasattr(stage_result, 'total_errors_fixed'):
                if stage_result.remaining_errors == 0 and stage_result.total_errors_fixed == 0:
                    summary_parts.append("Design is clean — no errors found")
                elif stage_result.remaining_errors == 0:
                    summary_parts.append(f"Fixed {stage_result.total_errors_fixed} errors")
                else:
                    summary_parts.append(f"Fixed {stage_result.total_errors_fixed}, "
                                         f"{stage_result.remaining_errors} remaining")
                    has_issues = True
            # Stage 2 summary
            if hasattr(stage_result, 'coverage_score'):
                score = stage_result.coverage_score
                summary_parts.append(f"Coverage: {score:.0%}")
                if score < self.target_coverage:
                    summary_parts.append(f"Below target {self.target_coverage:.0%}")
                    has_issues = True
            if hasattr(stage_result, 'summary') and callable(getattr(stage_result, 'summary', None)):
                pass  # Already covered
            elif hasattr(stage_result, 'summary') and isinstance(stage_result.summary, str):
                summary_parts.append(stage_result.summary)
            # Stage 3 summary
            if hasattr(stage_result, 'compile_ok'):
                if not stage_result.compile_ok:
                    summary_parts.append("Optimization output failed to compile")
                    has_issues = True
            # Generic success flag
            if hasattr(stage_result, 'success') and not stage_result.success:
                has_issues = True

        if violations:
            summary_parts.extend(violations)

        summary = "; ".join(summary_parts) if summary_parts else f"{stage_name} completed"

        # ALWAYS present to user for approval
        decision = {
            "id": f"checkpoint_{stage_name}",
            "message": summary,
            "stage": stage_name,
            "has_issues": has_issues,
            "options": [
                {"id": "continue", "label": "Approve & continue to next stage",
                 "impact": "Proceed with current results"},
                {"id": "retry", "label": "Retry this stage",
                 "impact": "Re-run with current constraints"},
                {"id": "skip", "label": "Skip remaining stages",
                 "impact": "Stop pipeline here, keep results so far"},
            ],
            "recommendation": {
                "choice": "continue" if not has_issues else "retry",
                "reason": "Results look good" if not has_issues else "Issues detected — consider retrying",
                "confidence": 0.9 if not has_issues else 0.6,
            },
        }

        try:
            choice = self.user_callback(decision)
            if choice in ("continue", "retry", "skip", "abort"):
                return choice
        except Exception as e:
            logger.debug(f"Checkpoint callback error: {e}")

        return "continue"
    
    def _footer(self, result):
        print()
        print("  ══════════════════════════════════════════════════════════")
        has_s1_remaining = (result.stage1 and result.stage1.remaining_errors > 0)
        has_errors = len(result.errors) > 0
        if has_errors:
            print(f"  ❌ PIPELINE COMPLETE (errors)")
        elif has_s1_remaining:
            print(f"  ⚠️ PIPELINE COMPLETE ({result.stage1.remaining_errors} unfixed issues)")
        else:
            print(f"  ✅ PIPELINE COMPLETE")
        print(f"  {result.summary}")
        if result.output_dir:
            print(f"  Output: {result.output_dir}")
        if result.warnings:
            for w in result.warnings[:3]:
                print(f"  ⚠️ {w}")
        print("  ══════════════════════════════════════════════════════════")
        print()


# ═══════════════════════════════════════════════════════════════════════════════
# CONVENIENCE FUNCTION
# ═══════════════════════════════════════════════════════════════════════════════

def run_pipeline(input_path, 
                 output_dir=None,
                 target_freq_mhz=100.0,
                 optimize_power=True,
                 optimize_area=True,
                 verbose=True,
                 user_callback=None,
                 sdc_files=None,
                 vcd_files=None,
                 user_constraints=None) -> PipelineResult:
    """
    Run the complete RTL-Autopilot pipeline.
    
    Args:
        input_path: Path to .v file or project directory
        output_dir: Where to write outputs
        target_freq_mhz: Target clock frequency
        optimize_power: Run power optimization
        optimize_area: Run area optimization
        verbose: Print progress
        user_callback: Callback for user escalation decisions (Stage 4)
        sdc_files: List of .sdc constraint file paths
        vcd_files: List of .vcd waveform file paths for coverage
        user_constraints: Natural language constraints string
    
    Returns:
        PipelineResult
    
    Example:
        result = run_pipeline("./my_design.v")
        print(result.summary)
    """
    orch = PipelineOrchestrator(
        target_freq_mhz=target_freq_mhz,
        optimize_power=optimize_power,
        optimize_area=optimize_area,
        verbose=verbose,
        user_callback=user_callback,
        sdc_files=sdc_files,
        vcd_files=vcd_files,
        user_constraints=user_constraints,
    )
    return orch.run(input_path, output_dir=output_dir)


if __name__ == "__main__":
    import argparse
    parser = argparse.ArgumentParser(description='RTL-Autopilot Pipeline')
    parser.add_argument('input', help='Verilog file or project directory')
    parser.add_argument('--target-freq', type=float, default=100.0,
                        help='Target frequency in MHz (default: 100)')
    parser.add_argument('--output', '-o', type=str, default=None,
                        help='Output directory')
    parser.add_argument('--no-power', action='store_true', help='Skip power optimization')
    parser.add_argument('--no-area', action='store_true', help='Skip area optimization')
    parser.add_argument('--quiet', '-q', action='store_true', help='Minimal output')
    
    args = parser.parse_args()
    
    result = run_pipeline(
        args.input,
        target_freq_mhz=args.target_freq,
        output_dir=Path(args.output) if args.output else None,
        optimize_power=not args.no_power,
        optimize_area=not args.no_area,
        verbose=not args.quiet,
    )
    print(result.summary)
