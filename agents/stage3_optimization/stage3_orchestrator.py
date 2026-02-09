"""
Stage 3 Orchestrator — Optimization Pipeline.
Runs power + area optimization with real tech library,
Yosys synthesis validation, and before/after metrics.
"""

from typing import Optional
from pathlib import Path
from dataclasses import dataclass, field
import sys, time, subprocess, tempfile

project_root = Path(__file__).parent.parent.parent
sys.path.insert(0, str(project_root))

from agents.stage3_optimization.tech_library import TechNode
from agents.stage3_optimization.synthesis import run_synthesis, SynthResult
from agents.stage3_optimization.power_optimizer import PowerOptimizer, PowerResult
from agents.stage3_optimization.area_optimizer import AreaOptimizer, AreaResult


@dataclass
class Stage3Result:
    success: bool = True
    power: Optional[PowerResult] = None
    area: Optional[AreaResult] = None
    original_code: str = ""
    optimized_code: str = ""
    synth_before: Optional[SynthResult] = None
    synth_after: Optional[SynthResult] = None
    compile_ok: bool = False
    total_time_seconds: float = 0.0
    errors: list = field(default_factory=list)
    # Multi-file support: all project files after optimization
    # Dict of {filename: code} — includes optimized top + untouched sub-modules
    project_files: dict = field(default_factory=dict)
    top_module_name: str = ""

    @property
    def summary(self) -> str:
        parts = []
        if self.power:
            if self.power.applied:
                parts.append(f"Power: {self.power.original_power.total_mw:.4f}->"
                             f"{self.power.optimized_power.total_mw:.4f}mW "
                             f"(-{self.power.reduction_pct:.0f}%)")
            else:
                parts.append(f"Power: {self.power.original_power.total_mw:.4f}mW")
        if self.area:
            if self.area.applied:
                parts.append(f"Area: {self.area.original_area.total_gates}->"
                             f"{self.area.optimized_area.total_gates} gates "
                             f"(-{self.area.reduction_pct:.0f}%)")
            else:
                parts.append(f"Area: {self.area.original_area.total_gates} gates")
        if self.synth_before:
            parts.append(f"Synth: {self.synth_before.total_cells} cells")
        return " | ".join(parts) if parts else "No results"


class Stage3Orchestrator:

    def __init__(self, tech_node: TechNode = TechNode.NM_45, verbose=True):
        self.verbose = verbose
        self.tech_node = tech_node
        self.power_opt = PowerOptimizer(tech_node, verbose)
        self.area_opt = AreaOptimizer(tech_node, verbose)

    def run(self, design_path, unified_db=None,
            frequency_mhz: float = 100.0,
            optimize_power: bool = True,
            optimize_area: bool = True) -> Stage3Result:

        t0 = time.time()
        if self.verbose:
            print("\n   ══════════════════════════════════════════")
            print("   🔧 STAGE 3: OPTIMIZATION")
            print("   ══════════════════════════════════════════\n")

        result = Stage3Result()
        self._work_dir = None
        
        # Handle directory or list of files
        design_path = Path(design_path) if not isinstance(design_path, Path) else design_path
        if design_path.is_dir():
            vfiles = sorted(design_path.glob("*.v"))
            if not vfiles:
                result.errors.append(f"No .v files in {design_path}")
                return result
            # Create work dir with copies of all files
            import shutil
            self._work_dir = Path(tempfile.mkdtemp(prefix="s3_work_"))
            for vf in vfiles:
                if not any(vf.stem.startswith(p) for p in ("tb_", "gen_tpl_", "test_")):
                    shutil.copy2(vf, self._work_dir / vf.name)
            # Use top-level file (heuristic: file named top.v, or first file)
            top_file = next((f for f in vfiles if f.stem == "top"), vfiles[0])
            self._top_name = top_file.stem
            result.original_code = top_file.read_text()
            synth_input = self._work_dir  # pass work directory to synthesis
        else:
            result.original_code = design_path.read_text()
            synth_input = design_path

        if unified_db is None:
            from foundation.foundation_orchestrator import build_foundation
            if self.verbose:
                print("   📊 Building foundation...", flush=True)
            import io, contextlib
            with contextlib.redirect_stderr(io.StringIO()), \
                 contextlib.redirect_stdout(io.StringIO()):
                unified_db = build_foundation(design_path, run_tools=True, verbose=False)

        if self.verbose:
            print("   🔨 Synthesizing...", end=" ", flush=True)
        result.synth_before = run_synthesis(synth_input)
        if self.verbose:
            if result.synth_before.success:
                print(f"✅ {result.synth_before.total_cells} cells "
                      f"({result.synth_before.total_dff} DFF, "
                      f"{result.synth_before.total_comb} comb)")
            else:
                print(f"⚠️ {result.synth_before.errors[:1]}")
        if self.verbose:
            print()

        current_code = result.original_code
        # For multi-file: optimizers work on the top file in work dir, synthesis uses all files
        if design_path.is_dir() and self._work_dir:
            top_name = next((f.stem for f in sorted(design_path.glob("*.v")) if f.stem == "top"), 
                           sorted(design_path.glob("*.v"))[0].stem)
            current_path = self._work_dir / f"{top_name}.v"
        else:
            current_path = design_path

        if optimize_power:
            try:
                result.power = self.power_opt.optimize(
                    current_path, unified_db=unified_db,
                    frequency_mhz=frequency_mhz)
                if result.power.compile_ok and result.power.optimized_code != current_code:
                    current_code = result.power.optimized_code
                    current_path = self._write_temp(current_code)
            except Exception as e:
                result.errors.append(f"Power: {e}")
                if self.verbose:
                    print(f"      ⚠️ Power error: {e}")

        if optimize_area:
            try:
                synth_input = (run_synthesis(current_path)
                               if current_path != design_path
                               else result.synth_before)
                result.area = self.area_opt.optimize(
                    current_path, unified_db=unified_db, synth=synth_input)
                if result.area.compile_ok and result.area.optimized_code != current_code:
                    current_code = result.area.optimized_code
                    current_path = self._write_temp(current_code)
            except Exception as e:
                result.errors.append(f"Area: {e}")
                if self.verbose:
                    print(f"      ⚠️ Area error: {e}")

        result.optimized_code = current_code
        final_path = self._write_temp(current_code)
        
        # For multi-file: compile with all sibling .v files
        # Exclude: testbenches, temp files, AND the original top file (replaced by final_path)
        compile_files = [str(final_path)]
        compile_dir = self._work_dir if self._work_dir else (design_path if design_path.is_dir() else None)
        top_name = getattr(self, '_top_name', None)
        if compile_dir and compile_dir.is_dir():
            for f in sorted(compile_dir.glob("*.v")):
                if str(f) == str(final_path):
                    continue
                if any(f.stem.startswith(p) for p in ("tb_", "gen_tpl_", "test_", "optimized_")):
                    continue
                # Skip the original top file — it's replaced by final_path
                if top_name and f.stem == top_name:
                    continue
                compile_files.append(str(f))
        
        comp = subprocess.run(
            ["iverilog", "-g2005", "-o", "/dev/null"] + compile_files,
            capture_output=True, text=True, timeout=10)
        result.compile_ok = comp.returncode == 0
        if result.compile_ok and current_code != result.original_code:
            result.synth_after = run_synthesis(final_path)
        elif not result.compile_ok:
            result.optimized_code = result.original_code
            result.compile_ok = False
            if self.verbose:
                print("      ⚠️ Final validation failed — reverting")

        result.total_time_seconds = time.time() - t0
        result.success = len(result.errors) == 0

        # Populate project_files for downstream stages (timing agent, Stage 4)
        # This includes the optimized top file + all untouched sub-modules
        top_name = getattr(self, '_top_name', None)
        result.top_module_name = top_name or ""
        
        if result.optimized_code:
            # Add optimized top file
            top_filename = f"{top_name}.v" if top_name else "design.v"
            result.project_files[top_filename] = result.optimized_code
        
        # Add sibling files from work dir
        work = getattr(self, '_work_dir', None)
        if work and work.is_dir():
            for f in sorted(work.glob("*.v")):
                if f.name not in result.project_files:
                    # Skip testbenches and temp files
                    if not any(f.stem.startswith(p) for p in 
                              ("tb_", "gen_tpl_", "test_", "optimized_")):
                        result.project_files[f.name] = f.read_text()
        elif design_path.is_dir():
            # Fallback: read from original directory
            for f in sorted(design_path.glob("*.v")):
                if f.name not in result.project_files:
                    if not any(f.stem.startswith(p) for p in 
                              ("tb_", "gen_tpl_", "test_", "optimized_")):
                        result.project_files[f.name] = f.read_text()

        if self.verbose:
            print(f"\n   ── Stage 3 Complete ({result.total_time_seconds:.1f}s) ──")
            print(f"   {result.summary}")
            if result.synth_after and result.synth_before:
                delta = result.synth_before.total_cells - result.synth_after.total_cells
                if delta > 0:
                    print(f"   📉 Yosys: {result.synth_before.total_cells}->"
                          f"{result.synth_after.total_cells} cells ({delta} saved)")
            if result.errors:
                for e in result.errors:
                    print(f"   ⚠️ {e}")
            print()

        return result

    def _write_temp(self, code: str) -> Path:
        # Write to the work directory, overwriting the original top file
        if hasattr(self, '_work_dir') and self._work_dir and hasattr(self, '_top_name'):
            out = self._work_dir / f"{self._top_name}.v"
            out.write_text(code)
            return out
        with tempfile.NamedTemporaryFile(
            suffix='.v', mode='w', delete=False, dir='/tmp', prefix='s3_') as f:
            f.write(code)
            return Path(f.name)
