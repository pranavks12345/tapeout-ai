"""
Stage 3 Orchestrator — TapeOut AI. Perfected.
Runs power + area optimization with real tech library,
Yosys synthesis validation, formal equivalence checking, and before/after metrics.

FEC Integration:
  After each optimization pass (power, area) and at final validation,
  formal equivalence checking (FEC) is run as a HARD GATE to prove that
  the optimization preserved functional behavior. If FEC fails, the
  optimization is reverted.
"""

from typing import Optional, List, Any
from pathlib import Path
from dataclasses import dataclass, field
import sys, time, shutil, tempfile, logging

_PROJECT_ROOT = Path(__file__).resolve().parent.parent.parent
if str(_PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(_PROJECT_ROOT))

from shared.validation import compile_check
from shared.formal_equivalence import (
    formal_equivalence_check, assert_equivalent,
    FECResult, FECStatus, yosys_available,
)

from agents.stage3_optimization.tech_library import TechNode
from agents.stage3_optimization.synthesis import run_synthesis, SynthResult
from agents.stage3_optimization.power_optimizer import PowerOptimizer, PowerResult
from agents.stage3_optimization.area_optimizer import AreaOptimizer, AreaResult

logger = logging.getLogger("tapeout_ai.stage3")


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
    # Multi-file support
    project_files: dict = field(default_factory=dict)
    top_module_name: str = ""
    # Formal Equivalence Checking
    fec_result: Optional[Any] = None       # FECResult from formal_equivalence
    fec_passed: bool = False               # Hard gate: did FEC prove equivalence?
    fec_power_result: Optional[Any] = None # FEC after power optimization
    fec_area_result: Optional[Any] = None  # FEC after area optimization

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
        if self.fec_result:
            parts.append(f"FEC: {'PASS' if self.fec_passed else 'FAIL'}")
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
            print("\n   ═══════════════════════════════════════════")
            print("   🔧 STAGE 3: OPTIMIZATION")
            print("   ═══════════════════════════════════════════\n")

        result = Stage3Result()
        self._work_dir = None

        # Handle directory or single file
        design_path = Path(design_path) if not isinstance(design_path, Path) else design_path
        if design_path.is_dir():
            vfiles = sorted(design_path.glob("*.v"))
            if not vfiles:
                result.errors.append(f"No .v files in {design_path}")
                return result
            # Create work dir with copies of all non-testbench files
            self._work_dir = Path(tempfile.mkdtemp(prefix="s3_work_"))
            for vf in vfiles:
                if not any(vf.stem.startswith(p) for p in ("tb_", "gen_tpl_", "test_")):
                    shutil.copy2(vf, self._work_dir / vf.name)
            top_file = next((f for f in vfiles if f.stem == "top"), vfiles[0])
            self._top_name = top_file.stem
            result.original_code = top_file.read_text()
            synth_input = self._work_dir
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
        if design_path.is_dir() and self._work_dir:
            top_name = next(
                (f.stem for f in sorted(design_path.glob("*.v")) if f.stem == "top"),
                sorted(design_path.glob("*.v"))[0].stem)
            current_path = self._work_dir / f"{top_name}.v"
        else:
            current_path = design_path

        # ── Power Optimization ──────────────────────────────────────────
        pre_power_code = current_code
        if optimize_power:
            try:
                result.power = self.power_opt.optimize(
                    current_path, unified_db=unified_db,
                    frequency_mhz=frequency_mhz)
                if result.power.compile_ok and result.power.optimized_code != current_code:
                    # ── FEC HARD GATE: verify power optimization preserved behavior ──
                    fec = self._run_fec(
                        result.original_code, result.power.optimized_code,
                        "power_optimization")
                    result.fec_power_result = fec
                    if fec and fec.status == FECStatus.EQUIVALENT:
                        current_code = result.power.optimized_code
                        current_path = self._write_temp(current_code)
                        if self.verbose:
                            print(f"      FEC: power optimization verified equivalent")
                    elif fec and fec.status != FECStatus.EQUIVALENT:
                        # HARD GATE FAIL: revert power optimization
                        if self.verbose:
                            print(f"      FEC FAIL: power optimization changed behavior — reverting")
                            print(f"           {fec.message}")
                        result.errors.append(f"Power FEC: {fec.summary}")
                        result.power.applied = []
                        # Record failure to KG as negative training signal
                        try:
                            from kg.auto_updater import record_fec_failure
                            record_fec_failure(
                                original_code=result.original_code,
                                attempted_code=result.power.optimized_code,
                                transformation="power_opt",
                                error_type="power_optimization",
                                error_message=fec.message,
                                counterexample=str(fec.counterexample) if fec.counterexample else "",
                                yosys_log=fec.yosys_log,
                                stage="stage3",
                                module_name=getattr(self, '_top_name', '') or '',
                                fec_method=fec.method.value if fec.method else "",
                                fec_runtime_s=fec.runtime_seconds,
                            )
                        except Exception:
                            pass
                    else:
                        # FEC unavailable (no Yosys) — HARD GATE: reject unverified optimization
                        if self.verbose:
                            print(f"      FEC UNAVAILABLE: cannot verify power optimization — reverting")
                        result.errors.append("Power FEC: Yosys not available, optimization rejected")
                        result.power.applied = []
            except Exception as e:
                result.errors.append(f"Power: {e}")
                if self.verbose:
                    print(f"      ⚠️ Power error: {e}")

        # ── Area Optimization ───────────────────────────────────────────
        pre_area_code = current_code
        if optimize_area:
            try:
                synth_input_area = (run_synthesis(current_path)
                                    if current_path != design_path
                                    else result.synth_before)
                result.area = self.area_opt.optimize(
                    current_path, unified_db=unified_db, synth=synth_input_area)
                if result.area.compile_ok and result.area.optimized_code != current_code:
                    # ── FEC HARD GATE: verify area optimization preserved behavior ──
                    fec = self._run_fec(
                        result.original_code, result.area.optimized_code,
                        "area_optimization")
                    result.fec_area_result = fec
                    if fec and fec.status == FECStatus.EQUIVALENT:
                        current_code = result.area.optimized_code
                        current_path = self._write_temp(current_code)
                        if self.verbose:
                            print(f"      FEC: area optimization verified equivalent")
                    elif fec and fec.status != FECStatus.EQUIVALENT:
                        # HARD GATE FAIL: revert area optimization
                        if self.verbose:
                            print(f"      FEC FAIL: area optimization changed behavior — reverting")
                            print(f"           {fec.message}")
                        result.errors.append(f"Area FEC: {fec.summary}")
                        result.area.applied = []
                        current_code = pre_area_code
                        current_path = self._write_temp(current_code)
                        # Record failure to KG as negative training signal
                        try:
                            from kg.auto_updater import record_fec_failure
                            record_fec_failure(
                                original_code=result.original_code,
                                attempted_code=result.area.optimized_code,
                                transformation="area_opt",
                                error_type="area_optimization",
                                error_message=fec.message,
                                counterexample=str(fec.counterexample) if fec.counterexample else "",
                                yosys_log=fec.yosys_log,
                                stage="stage3",
                                module_name=getattr(self, '_top_name', '') or '',
                                fec_method=fec.method.value if fec.method else "",
                                fec_runtime_s=fec.runtime_seconds,
                            )
                        except Exception:
                            pass
                    else:
                        # FEC unavailable (no Yosys) — HARD GATE: reject unverified optimization
                        if self.verbose:
                            print(f"      FEC UNAVAILABLE: cannot verify area optimization — reverting")
                        result.errors.append("Area FEC: Yosys not available, optimization rejected")
                        result.area.applied = []
                        current_code = pre_area_code
                        current_path = self._write_temp(current_code)
            except Exception as e:
                result.errors.append(f"Area: {e}")
                if self.verbose:
                    print(f"      ⚠️ Area error: {e}")

        result.optimized_code = current_code
        final_path = self._write_temp(current_code)

        # ── Final Compile Validation ────────────────────────────────────
        # For multi-file: compile optimized top + all siblings
        compile_code = current_code
        compile_dir = self._work_dir if self._work_dir else (
            design_path if design_path.is_dir() else None)
        top_name = getattr(self, '_top_name', None)

        if compile_dir and compile_dir.is_dir():
            # Gather sibling code (excluding testbenches, original top)
            for f in sorted(compile_dir.glob("*.v")):
                if str(f) == str(final_path):
                    continue
                if any(f.stem.startswith(p) for p in ("tb_", "gen_tpl_", "test_", "optimized_")):
                    continue
                if top_name and f.stem == top_name:
                    continue
                compile_code += "\n\n" + f.read_text()

        ok, errors = compile_check(compile_code)
        result.compile_ok = ok

        if ok and current_code != result.original_code:
            result.synth_after = run_synthesis(final_path)

            # ── FINAL FEC HARD GATE ─────────────────────────────────────
            # Prove the complete optimized design is equivalent to original
            if self.verbose:
                print("   FEC: running final formal equivalence check...",
                      end=" ", flush=True)
            fec = self._run_fec(
                result.original_code, current_code, "stage3_final")
            result.fec_result = fec
            if fec and fec.status == FECStatus.EQUIVALENT:
                result.fec_passed = True
                if self.verbose:
                    print(f"PASS ({fec.runtime_seconds:.1f}s)")
            elif fec and fec.status != FECStatus.EQUIVALENT:
                result.fec_passed = False
                attempted = current_code  # capture before revert
                result.optimized_code = result.original_code
                result.compile_ok = False
                if self.verbose:
                    print(f"FAIL — reverting to original")
                    print(f"      {fec.message}")
                result.errors.append(f"Final FEC: {fec.summary}")
                # Record failure to KG as negative training signal
                try:
                    from kg.auto_updater import record_fec_failure
                    record_fec_failure(
                        original_code=result.original_code,
                        attempted_code=attempted,
                        transformation="stage3_final",
                        error_type="optimization_combined",
                        error_message=fec.message,
                        counterexample=str(fec.counterexample) if fec.counterexample else "",
                        yosys_log=fec.yosys_log,
                        stage="stage3",
                        module_name=getattr(self, '_top_name', '') or '',
                        fec_method=fec.method.value if fec.method else "",
                        fec_runtime_s=fec.runtime_seconds,
                    )
                except Exception:
                    pass
            else:
                # FEC unavailable (no Yosys)
                result.fec_passed = False
                if self.verbose:
                    print("SKIPPED (Yosys not available)")

        elif not ok:
            result.optimized_code = result.original_code
            result.compile_ok = False
            if self.verbose:
                print("      ⚠️ Final validation failed — reverting")

        result.total_time_seconds = time.time() - t0
        result.success = len(result.errors) == 0

        # ── Populate project_files for downstream stages ────────────────
        top_name = getattr(self, '_top_name', None)
        result.top_module_name = top_name or ""

        if result.optimized_code:
            top_filename = f"{top_name}.v" if top_name else "design.v"
            result.project_files[top_filename] = result.optimized_code

        work = getattr(self, '_work_dir', None)
        if work and work.is_dir():
            for f in sorted(work.glob("*.v")):
                if f.name not in result.project_files:
                    if not any(f.stem.startswith(p) for p in
                              ("tb_", "gen_tpl_", "test_", "optimized_")):
                        result.project_files[f.name] = f.read_text()
        elif design_path.is_dir():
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

    def _run_fec(
        self, gold_code: str, gate_code: str, context: str,
    ) -> Optional[FECResult]:
        """
        Run formal equivalence check between gold and gate designs.
        Returns FECResult, or None if Yosys is not available.
        """
        if not yosys_available():
            logger.warning("FEC skipped: Yosys not installed")
            return None
        try:
            return assert_equivalent(
                gold_code=gold_code,
                gate_code=gate_code,
                context=context,
                timeout_seconds=120,
            )
        except Exception as e:
            logger.error(f"FEC error ({context}): {e}")
            return FECResult(
                status=FECStatus.ERROR,
                message=str(e),
            )

    def _write_temp(self, code: str) -> Path:
        if hasattr(self, '_work_dir') and self._work_dir and hasattr(self, '_top_name'):
            out = self._work_dir / f"{self._top_name}.v"
            out.write_text(code)
            return out
        with tempfile.NamedTemporaryFile(
                suffix='.v', mode='w', delete=False, prefix='s3_') as f:
            f.write(code)
            return Path(f.name)
