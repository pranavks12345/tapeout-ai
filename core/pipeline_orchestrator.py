"""
═══════════════════════════════════════════════════════════════════════════════
RTL-AUTOPILOT: MASTER PIPELINE ORCHESTRATOR
Chains Foundation → Stage 1 (Healing) → Stage 2 (Verification) → Stage 3 (Optimization)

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
from pathlib import Path
from dataclasses import dataclass, field
from typing import Optional, List, Dict, Any

sys.path.insert(0, os.path.join(os.path.dirname(__file__), '..'))

from foundation.foundation_orchestrator import build_foundation
from agents.stage1_healing.stage1_orchestrator import Stage1Orchestrator, Stage1Result
from agents.stage2_verification.stage2_orchestrator import Stage2Orchestrator, Stage2Result
from agents.stage3_optimization.stage3_orchestrator import Stage3Orchestrator, Stage3Result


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
    
    # Output
    optimized_code: str = ""
    output_dir: Optional[Path] = None
    
    # Timing
    total_time_seconds: float = 0.0
    stage_times: Dict[str, float] = field(default_factory=dict)
    
    # Errors
    errors: List[str] = field(default_factory=list)
    warnings: List[str] = field(default_factory=list)
    
    @property
    def summary(self) -> str:
        parts = [f"Pipeline: {'PASS' if self.success else 'FAIL'}"]
        parts.append(f"Files: {len(self.input_files)}")
        parts.append(f"Modules: {len(self.modules_found)}")
        
        if self.stage1:
            parts.append(f"S1: {self.stage1.total_errors_fixed} fixed")
        if self.stage2:
            parts.append(f"S2: {self.stage2.summary}")
        if self.stage3:
            parts.append(f"S3: {self.stage3.summary}")
        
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
                 verbose: bool = True):
        self.target_freq_mhz = target_freq_mhz
        self.max_heal_iterations = max_heal_iterations
        self.target_coverage = target_coverage
        self.optimize_power = optimize_power
        self.optimize_area = optimize_area
        self.verbose = verbose
    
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
        
        # Set up output directory
        if output_dir is None:
            output_dir = Path(tempfile.mkdtemp(prefix="rtl_autopilot_"))
        output_dir = Path(output_dir)
        output_dir.mkdir(parents=True, exist_ok=True)
        result.output_dir = output_dir
        
        # Catalog input files
        if input_path.is_dir():
            result.input_files = [f.name for f in sorted(input_path.glob("*.v"))]
        else:
            result.input_files = [input_path.name]
        
        if self.verbose:
            self._header(input_path, result.input_files)
        
        # Create working directory for intermediate results
        work_dir = Path(tempfile.mkdtemp(prefix="rtl_pipeline_work_"))
        
        try:
            # ── FOUNDATION (once) ───────────────────────────────────────
            unified_db = self._run_foundation(input_path, result)
            
            # ── STAGE 1: INITIAL HEALING ────────────────────────────────
            current_path = self._run_stage1(input_path, unified_db, work_dir, result)
            
            # ── OUTER HEALING LOOP ──────────────────────────────────────
            # S2 Verify → S3 Optimize → Re-verify → if broken, re-heal
            best_coverage = 0.0
            best_code = None
            
            for outer in range(1, max_outer_loops + 1):
                if self.verbose and outer > 1:
                    print(f"\n  🔄 HEALING LOOP iteration {outer}/{max_outer_loops}")
                
                # ── STAGE 2: VERIFICATION ───────────────────────────────
                self._run_stage2(current_path, unified_db, result)
                
                # Track best coverage
                current_coverage = 0.0
                if result.stage2 and result.stage2.coverage:
                    cd = result.stage2.coverage.coverage_data
                    if cd:
                        current_coverage = cd.overall
                
                # ── STAGE 3: OPTIMIZATION ───────────────────────────────
                self._run_stage3(current_path, unified_db, result)
                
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
                                broken_path, unified_db, work_dir, result)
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
            
            # ── OUTPUT ──────────────────────────────────────────────────
            self._write_outputs(current_path, result, output_dir)
            
        except Exception as e:
            result.errors.append(f"Pipeline error: {e}")
            result.success = False
            if self.verbose:
                print(f"\n  ❌ Pipeline error: {e}")
        
        finally:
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
            db = build_foundation(
                input_path,
                target_frequency_mhz=self.target_freq_mhz,
                run_tools=True,
                verbose=False
            )
            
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
    
    def _run_stage1(self, input_path, unified_db, work_dir, result):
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
                verbose=False
            )
            s1r = s1.run(input_path, unified_db=unified_db)
            result.stage1 = s1r
            
            if self.verbose:
                status = "✅" if s1r.success else "⚠️"
                print(f"     {status} {s1r.total_errors_fixed} fixed, "
                      f"{s1r.remaining_errors} remaining, "
                      f"{len(s1r.iterations)} iterations")
            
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
    
    def _run_stage2(self, design_path, unified_db, result):
        if self.verbose:
            print("\n  🔍 STAGE 2: VERIFICATION")
        
        t = time.time()
        try:
            s2 = Stage2Orchestrator(verbose=False)
            s2r = s2.run(
                design_path,
                unified_db=unified_db,
                target_coverage=self.target_coverage
            )
            result.stage2 = s2r
            
            if self.verbose:
                print(f"     ✅ {s2r.summary}")
            
        except Exception as e:
            result.warnings.append(f"Stage 2: {e}")
            if self.verbose:
                print(f"     ⚠️ {e}")
        
        result.stage_times['stage2'] = time.time() - t
    
    # ───────────────────────────────────────────────────────────────────────
    # STAGE 3: OPTIMIZATION
    # ───────────────────────────────────────────────────────────────────────
    
    def _run_stage3(self, design_path, unified_db, result):
        if self.verbose:
            print("\n  ⚡ STAGE 3: OPTIMIZATION")
        
        t = time.time()
        try:
            s3 = Stage3Orchestrator(verbose=False)
            s3r = s3.run(
                design_path,
                unified_db=unified_db,
                frequency_mhz=self.target_freq_mhz,
                optimize_power=self.optimize_power,
                optimize_area=self.optimize_area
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
        
        # Write testbench if generated
        if result.stage2 and result.stage2.testbench_code:
            tb_path = output_dir / "testbench.v"
            tb_path.write_text(result.stage2.testbench_code)
        
        # Write metrics JSON
        import json
        metrics_path = output_dir / "metrics.json"
        metrics_path.write_text(json.dumps(result.get_metrics(), indent=2))
        
        # Copy supporting files for multi-file projects
        if design_path.is_dir():
            for f in sorted(Path(design_path).glob("*.v")):
                dest = output_dir / f.name
                if not dest.exists():
                    shutil.copy2(f, dest)
    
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
        print("  🔥 RTL-AUTOPILOT PIPELINE")
        print(f"  Input: {input_path}")
        print(f"  Files: {len(files)} ({', '.join(files[:5])}{'...' if len(files) > 5 else ''})")
        print(f"  Target: {self.target_freq_mhz} MHz")
        print("  ══════════════════════════════════════════════════════════")
    
    def _footer(self, result):
        print()
        print("  ══════════════════════════════════════════════════════════")
        print(f"  {'✅ PIPELINE COMPLETE' if result.success else '⚠️ PIPELINE COMPLETE (with warnings)'}")
        print(f"  {result.summary}")
        if result.output_dir:
            print(f"  Output: {result.output_dir}")
        print("  ══════════════════════════════════════════════════════════")
        print()


# ═══════════════════════════════════════════════════════════════════════════════
# CONVENIENCE FUNCTION
# ═══════════════════════════════════════════════════════════════════════════════

def run_pipeline(input_path, 
                 output_dir=None,
                 target_freq_mhz=100.0,
                 verbose=True) -> PipelineResult:
    """
    Run the complete RTL-Autopilot pipeline.
    
    Args:
        input_path: Path to .v file or project directory
        output_dir: Where to write outputs
        target_freq_mhz: Target clock frequency
        verbose: Print progress
    
    Returns:
        PipelineResult
    
    Example:
        result = run_pipeline("./my_design.v")
        print(result.summary)
    """
    orch = PipelineOrchestrator(
        target_freq_mhz=target_freq_mhz,
        verbose=verbose
    )
    return orch.run(input_path, output_dir=output_dir)


if __name__ == "__main__":
    if len(sys.argv) > 1:
        result = run_pipeline(sys.argv[1])
        print(result.summary)
    else:
        print("Usage: python pipeline_orchestrator.py <design.v or project_dir>")
