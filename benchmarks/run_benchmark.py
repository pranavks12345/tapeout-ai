"""
===============================================================================
BENCHMARK RUNNER — TapeOut AI

Runs real-world RTL designs through the full pipeline and collects QoR metrics.
Produces a standardized results table for comparison against baseline tools.

Usage:
    python -m benchmarks.run_benchmark picorv32          # Run single design
    python -m benchmarks.run_benchmark --all              # Run all benchmarks
    python -m benchmarks.run_benchmark --list             # List available designs
    python -m benchmarks.run_benchmark picorv32 --stages foundation,healing
                                                          # Run specific stages

Author: TapeOut AI
===============================================================================
"""

import argparse
import json
import sys
import time
import traceback
from dataclasses import dataclass, field, asdict
from datetime import datetime
from pathlib import Path
from typing import Dict, List, Optional

_PROJECT_ROOT = Path(__file__).resolve().parent.parent
if str(_PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(_PROJECT_ROOT))


# =============================================================================
# BENCHMARK DESIGN REGISTRY
# =============================================================================

@dataclass
class BenchmarkDesign:
    """Definition of a benchmark design."""
    name: str
    description: str
    top_module: str
    rtl_files: List[str]            # Relative to design directory
    design_dir: str                 # Relative to benchmarks/designs/
    language: str = "verilog"       # "verilog" or "systemverilog"
    target_freq_mhz: float = 100.0
    expected_gates: int = 0         # Approximate, for sanity checking
    pdk: str = "sky130hd"
    notes: str = ""


BENCHMARK_DESIGNS = {
    "picorv32": BenchmarkDesign(
        name="picorv32",
        description="PicoRV32 — compact RISC-V CPU core (single file, pure Verilog)",
        top_module="picorv32",
        rtl_files=["picorv32.v"],
        design_dir="picorv32",
        language="verilog",
        target_freq_mhz=50.0,
        expected_gates=8000,
        notes="Clean design, no errors expected. Tests optimization + P&R flow.",
    ),
    "picorv32_axi": BenchmarkDesign(
        name="picorv32_axi",
        description="PicoRV32 with AXI4 interface wrapper",
        top_module="picorv32_axi",
        rtl_files=["picorv32.v"],
        design_dir="picorv32",
        language="verilog",
        target_freq_mhz=50.0,
        expected_gates=10000,
        notes="Slightly larger — includes AXI adapter logic.",
    ),
}


# =============================================================================
# RESULTS DATA MODEL
# =============================================================================

@dataclass
class StageResult:
    """Result from a single pipeline stage."""
    stage: str
    passed: bool = False
    duration_s: float = 0.0
    metrics: Dict = field(default_factory=dict)
    errors: List[str] = field(default_factory=list)
    warnings: List[str] = field(default_factory=list)
    skipped: bool = False
    skip_reason: str = ""


@dataclass
class BenchmarkResult:
    """Full benchmark run result."""
    design_name: str
    timestamp: str = ""
    total_duration_s: float = 0.0
    success: bool = False
    stages: Dict[str, StageResult] = field(default_factory=dict)
    qor: Dict = field(default_factory=dict)   # Quality of Results
    errors: List[str] = field(default_factory=list)
    pipeline_summary: str = ""

    def __post_init__(self):
        if not self.timestamp:
            self.timestamp = datetime.utcnow().isoformat()

    def print_report(self):
        """Print a formatted benchmark report."""
        print()
        print("=" * 70)
        print(f"  BENCHMARK REPORT: {self.design_name}")
        print(f"  {'PASS' if self.success else 'FAIL'} | {self.total_duration_s:.1f}s total")
        print("=" * 70)

        # Stage results
        print(f"\n  {'Stage':<25s} {'Status':<10s} {'Time':>8s}  Details")
        print(f"  {'-'*65}")
        for stage_name, sr in self.stages.items():
            if sr.skipped:
                status = "SKIP"
            elif sr.passed:
                status = "PASS"
            else:
                status = "FAIL"
            details = ""
            if sr.metrics:
                detail_parts = []
                for k, v in list(sr.metrics.items())[:3]:
                    if isinstance(v, float):
                        detail_parts.append(f"{k}={v:.2f}")
                    else:
                        detail_parts.append(f"{k}={v}")
                details = ", ".join(detail_parts)
            if sr.errors:
                details = sr.errors[0][:50]
            print(f"  {stage_name:<25s} {status:<10s} {sr.duration_s:>7.1f}s  {details}")

        # QoR
        if self.qor:
            print(f"\n  {'QoR Metric':<30s} {'Value':>15s}")
            print(f"  {'-'*50}")
            for k, v in self.qor.items():
                if isinstance(v, float):
                    print(f"  {k:<30s} {v:>15.4f}")
                else:
                    print(f"  {k:<30s} {str(v):>15s}")

        # Cost (per-stage + total)
        try:
            from shared.cost_tracker import get_stage_cost_report
            cost = get_stage_cost_report()
            if cost.get("total_calls", 0) > 0:
                print(f"\n  {'Stage':<25s} {'Calls':>6s} {'In tokens':>10s} {'Out tokens':>10s} {'Cost (USD)':>11s}")
                print(f"  {'-'*65}")
                for stage_name, s in cost.get("by_stage", {}).items():
                    print(f"  {stage_name:<25s} {s['calls']:>6} {s['input_tokens']:>10} {s['output_tokens']:>10} {s['cost_usd']:>11.6f}")
                print(f"  {'-'*65}")
                print(f"  {'TOTAL':<25s} {cost['total_calls']:>6} {'':>10s} {'':>10s} {cost['total_cost_usd']:>11.6f}")
        except Exception:
            pass

        # Errors
        if self.errors:
            print(f"\n  Errors:")
            for e in self.errors[:5]:
                print(f"    - {e[:80]}")

        if self.pipeline_summary:
            print(f"\n  Pipeline: {self.pipeline_summary}")
        print()


# =============================================================================
# BENCHMARK RUNNER
# =============================================================================

class BenchmarkRunner:
    """Runs a benchmark design through the pipeline and collects metrics."""

    def __init__(self, verbose: bool = True):
        self.verbose = verbose
        self.designs_dir = Path(__file__).parent / "designs"
        self.results_dir = Path(__file__).parent / "results"
        self.results_dir.mkdir(exist_ok=True)

    def run(self, design_name: str,
            stages: Optional[List[str]] = None) -> BenchmarkResult:
        """
        Run a benchmark design through the pipeline.

        Args:
            design_name: Name from BENCHMARK_DESIGNS registry
            stages: Optional list of stages to run. None = all.
                    Options: foundation, healing, verification, optimization, timing, physical

        Returns:
            BenchmarkResult with all metrics
        """
        if design_name not in BENCHMARK_DESIGNS:
            available = ", ".join(sorted(BENCHMARK_DESIGNS.keys()))
            raise ValueError(f"Unknown design: '{design_name}'. Available: {available}")

        design = BENCHMARK_DESIGNS[design_name]
        result = BenchmarkResult(design_name=design_name)
        t0 = time.time()

        if self.verbose:
            print(f"\n{'='*70}")
            print(f"  BENCHMARK: {design.name}")
            print(f"  {design.description}")
            print(f"  Top: {design.top_module} | Freq: {design.target_freq_mhz}MHz | PDK: {design.pdk}")
            print(f"{'='*70}")

        # Resolve input path
        design_dir = self.designs_dir / design.design_dir
        if not design_dir.exists():
            result.errors.append(f"Design directory not found: {design_dir}")
            return result

        # Check RTL files exist
        rtl_paths = []
        for f in design.rtl_files:
            p = design_dir / f
            if not p.exists():
                result.errors.append(f"RTL file not found: {p}")
                return result
            rtl_paths.append(p)

        # For single-file designs, use the file path directly
        if len(rtl_paths) == 1:
            input_path = rtl_paths[0]
        else:
            input_path = design_dir

        run_all = stages is None
        stages_set = set(stages) if stages else set()

        # Reset cost tracker for this benchmark run so counts are isolated
        from shared.cost_tracker import reset_cost_tracker, set_active_stage
        reset_cost_tracker()

        # ── FOUNDATION ──
        unified_db = None
        if run_all or "foundation" in stages_set:
            set_active_stage("foundation")
            unified_db = self._run_foundation(input_path, result)

        # ── STAGE 1: HEALING ──
        current_path = input_path
        if run_all or "healing" in stages_set:
            set_active_stage("stage1_healing")
            current_path = self._run_healing(
                input_path, unified_db, result)

        # ── STAGE 2: VERIFICATION ──
        if run_all or "verification" in stages_set:
            set_active_stage("stage2_verification")
            self._run_verification(current_path, unified_db, result)

        # ── STAGE 3: OPTIMIZATION ──
        if run_all or "optimization" in stages_set:
            set_active_stage("stage3_optimization")
            self._run_optimization(
                current_path, unified_db, design, result)

        # ── TIMING ──
        if run_all or "timing" in stages_set:
            set_active_stage("timing")
            self._run_timing(result, unified_db, design)

        # ── STAGE 4: PHYSICAL ──
        if run_all or "physical" in stages_set:
            set_active_stage("stage4_physical")
            self._run_physical(result, design)

        # ── COMPILE QoR SUMMARY ──
        self._compile_qor(result, design)

        result.total_duration_s = time.time() - t0
        result.success = all(
            sr.passed or sr.skipped
            for sr in result.stages.values()
        )

        # Save results
        self._save_results(result)

        if self.verbose:
            result.print_report()

        return result

    # ─── Individual Stage Runners ─────────────────────────────────────

    def _run_foundation(self, input_path, result) -> Optional[object]:
        """Run Foundation (Stage 0)."""
        sr = StageResult(stage="foundation")
        t0 = time.time()
        try:
            if self.verbose:
                print(f"\n  [Foundation] Building unified DB...", end=" ", flush=True)
            from foundation.foundation_orchestrator import build_foundation
            import io, contextlib
            with contextlib.redirect_stderr(io.StringIO()), \
                 contextlib.redirect_stdout(io.StringIO()):
                unified_db = build_foundation(input_path, run_tools=True, verbose=False)

            sr.passed = unified_db is not None
            if unified_db:
                sr.metrics["signals"] = len(unified_db.get_all_signals())
                sr.metrics["modules"] = len(unified_db.enriched.db.modules)
                sr.metrics["clocks"] = len(unified_db.get_clock_domains())
                sr.metrics["fsms"] = len(unified_db.enriched.fsms)
                if self.verbose:
                    print(f"OK ({sr.metrics['signals']} signals, "
                          f"{sr.metrics['modules']} modules, "
                          f"{sr.metrics['clocks']} clocks)")
            else:
                sr.errors.append("Foundation returned None")
                if self.verbose:
                    print("FAIL")

        except Exception as e:
            sr.passed = False
            sr.errors.append(str(e)[:200])
            if self.verbose:
                print(f"ERROR: {e}")

        sr.duration_s = time.time() - t0
        result.stages["foundation"] = sr
        return unified_db if sr.passed else None

    def _run_healing(self, input_path, unified_db, result) -> Path:
        """Run Stage 1 healing."""
        sr = StageResult(stage="healing")
        t0 = time.time()
        try:
            if self.verbose:
                print(f"\n  [Stage 1] Healing...", end=" ", flush=True)

            from agents.stage1_healing.stage1_orchestrator import Stage1Orchestrator
            s1 = Stage1Orchestrator(verbose=False)
            s1_result = s1.run(input_path, unified_db=unified_db)

            sr.passed = True  # Healing "passes" even if it finds no errors
            sr.metrics["errors_found"] = s1_result.total_errors_fixed + s1_result.remaining_errors
            sr.metrics["errors_fixed"] = s1_result.total_errors_fixed
            sr.metrics["errors_remaining"] = s1_result.remaining_errors
            sr.metrics["iterations"] = len(s1_result.iterations)

            if s1_result.remaining_errors > 0:
                sr.warnings.append(f"{s1_result.remaining_errors} errors remaining")

            if self.verbose:
                if s1_result.total_errors_fixed == 0 and s1_result.remaining_errors == 0:
                    print(f"CLEAN (no errors)")
                else:
                    print(f"{s1_result.total_errors_fixed} fixed, "
                          f"{s1_result.remaining_errors} remaining")

            # Return healed file path
            if s1_result.final_code:
                import tempfile as _tf
                tmp = Path(_tf.mkdtemp(prefix="bench_s1_"))
                healed_path = tmp / input_path.name
                healed_path.write_text(s1_result.final_code)
                return healed_path

        except Exception as e:
            sr.passed = False
            sr.errors.append(str(e)[:200])
            if self.verbose:
                print(f"ERROR: {e}")

        sr.duration_s = time.time() - t0
        result.stages["healing"] = sr
        return input_path

    def _run_verification(self, current_path, unified_db, result):
        """Run Stage 2 verification."""
        sr = StageResult(stage="verification")
        t0 = time.time()
        try:
            if self.verbose:
                print(f"\n  [Stage 2] Verification...", end=" ", flush=True)

            from agents.stage2_verification.stage2_orchestrator import Stage2Orchestrator
            s2 = Stage2Orchestrator(verbose=False)
            s2_result = s2.run(current_path, unified_db=unified_db)

            sr.passed = s2_result.success if hasattr(s2_result, 'success') else True
            if hasattr(s2_result, 'coverage') and s2_result.coverage:
                cd = s2_result.coverage.coverage_data
                if cd:
                    sr.metrics["coverage"] = cd.overall
            if hasattr(s2_result, 'cdc') and s2_result.cdc:
                sr.metrics["cdc_violations"] = getattr(s2_result.cdc, 'violations_found', 0)

            if self.verbose:
                parts = []
                if "coverage" in sr.metrics:
                    parts.append(f"coverage={sr.metrics['coverage']:.0%}")
                if "cdc_violations" in sr.metrics:
                    parts.append(f"CDC={sr.metrics['cdc_violations']} violations")
                print(f"{'PASS' if sr.passed else 'FAIL'} ({', '.join(parts) if parts else 'done'})")

        except Exception as e:
            sr.passed = False
            sr.errors.append(str(e)[:200])
            if self.verbose:
                print(f"ERROR: {e}")

        sr.duration_s = time.time() - t0
        result.stages["verification"] = sr

    def _run_optimization(self, current_path, unified_db, design, result):
        """Run Stage 3 optimization."""
        sr = StageResult(stage="optimization")
        t0 = time.time()
        try:
            if self.verbose:
                print(f"\n  [Stage 3] Optimization...", flush=True)

            from agents.stage3_optimization.stage3_orchestrator import Stage3Orchestrator
            s3 = Stage3Orchestrator(verbose=self.verbose)
            s3_result = s3.run(
                current_path, unified_db=unified_db,
                frequency_mhz=design.target_freq_mhz)

            sr.passed = s3_result.compile_ok
            if s3_result.power:
                sr.metrics["power_original_mw"] = s3_result.power.original_power.total_mw
                sr.metrics["power_optimized_mw"] = s3_result.power.optimized_power.total_mw
                sr.metrics["power_reduction_pct"] = s3_result.power.reduction_pct
            if s3_result.area:
                sr.metrics["area_original_gates"] = s3_result.area.original_area.total_gates
                sr.metrics["area_optimized_gates"] = s3_result.area.optimized_area.total_gates
                sr.metrics["area_reduction_pct"] = s3_result.area.reduction_pct
            if s3_result.synth_before:
                sr.metrics["synth_cells"] = s3_result.synth_before.total_cells
            sr.metrics["fec_passed"] = s3_result.fec_passed
            sr.errors.extend(s3_result.errors)

            # Store optimized code for downstream stages
            result.stages["_optimized_code"] = StageResult(
                stage="_internal", passed=True,
                metrics={"code": s3_result.optimized_code or ""})

        except Exception as e:
            sr.passed = False
            sr.errors.append(str(e)[:200])
            if self.verbose:
                print(f"  ERROR: {e}")

        sr.duration_s = time.time() - t0
        result.stages["optimization"] = sr

    def _run_timing(self, result, unified_db, design):
        """Run timing analysis."""
        sr = StageResult(stage="timing")
        t0 = time.time()
        try:
            # Check if Docker is available
            import shutil
            if not shutil.which("docker"):
                sr.skipped = True
                sr.skip_reason = "Docker not available"
                if self.verbose:
                    print(f"\n  [Timing] SKIPPED (no Docker)")
                result.stages["timing"] = sr
                return

            if self.verbose:
                print(f"\n  [Timing] Running STA...", end=" ", flush=True)

            optimized_code = ""
            if "_optimized_code" in result.stages:
                optimized_code = result.stages["_optimized_code"].metrics.get("code", "")

            if not optimized_code:
                sr.skipped = True
                sr.skip_reason = "No optimized code available"
                if self.verbose:
                    print("SKIPPED (no code)")
                result.stages["timing"] = sr
                return

            from agents.stage4_physical.openroad_client import OpenROADClient
            client = OpenROADClient(verbose=False, pdk_name=design.pdk)
            timing = client.synthesize_and_analyze(
                optimized_code, design.top_module,
                target_freq_mhz=design.target_freq_mhz)

            sr.passed = timing.timing.met if hasattr(timing, 'timing') else False
            if hasattr(timing, 'timing'):
                t = timing.timing
                sr.metrics["wns_ns"] = getattr(t, 'wns', 0)
                sr.metrics["tns_ns"] = getattr(t, 'tns', 0)
                sr.metrics["freq_mhz"] = getattr(t, 'achieved_freq_mhz', 0)
            if hasattr(timing, 'synthesis'):
                sr.metrics["synth_cells"] = getattr(timing.synthesis, 'num_cells', 0)

            if self.verbose:
                wns = sr.metrics.get("wns_ns", "?")
                print(f"WNS={wns}ns")

        except Exception as e:
            sr.passed = False
            sr.errors.append(str(e)[:200])
            if self.verbose:
                print(f"ERROR: {e}")

        sr.duration_s = time.time() - t0
        result.stages["timing"] = sr

    def _run_physical(self, result, design):
        """Run Stage 4 physical design."""
        sr = StageResult(stage="physical")
        t0 = time.time()
        try:
            import shutil
            if not shutil.which("docker"):
                sr.skipped = True
                sr.skip_reason = "Docker not available"
                if self.verbose:
                    print(f"\n  [Stage 4] SKIPPED (no Docker)")
                result.stages["physical"] = sr
                return

            if self.verbose:
                print(f"\n  [Stage 4] Physical design...", end=" ", flush=True)

            optimized_code = ""
            if "_optimized_code" in result.stages:
                optimized_code = result.stages["_optimized_code"].metrics.get("code", "")

            if not optimized_code:
                sr.skipped = True
                sr.skip_reason = "No optimized code available"
                result.stages["physical"] = sr
                return

            from agents.stage4_physical.openroad_client import OpenROADClient, DesignConstraints
            client = OpenROADClient(verbose=False, pdk_name=design.pdk)
            constraints = DesignConstraints(
                target_frequency_mhz=design.target_freq_mhz)
            pd_result = client.run_full_flow(
                optimized_code, design.top_module, constraints)

            sr.passed = pd_result.success
            sr.metrics["has_def"] = bool(pd_result.def_file)
            sr.metrics["has_gds"] = bool(pd_result.gds_file)
            sr.errors.extend(getattr(pd_result, 'errors', []))

            if self.verbose:
                print(f"{'PASS' if sr.passed else 'FAIL'}")

        except Exception as e:
            sr.passed = False
            sr.errors.append(str(e)[:200])
            if self.verbose:
                print(f"ERROR: {e}")

        sr.duration_s = time.time() - t0
        result.stages["physical"] = sr

    # ─── Helpers ──────────────────────────────────────────────────────

    def _compile_qor(self, result, design):
        """Compile QoR metrics from all stages."""
        qor = {"design": design.name, "pdk": design.pdk,
               "target_freq_mhz": design.target_freq_mhz}

        for stage_name, sr in result.stages.items():
            if stage_name.startswith("_"):
                continue
            for k, v in sr.metrics.items():
                qor[f"{stage_name}_{k}"] = v

        result.qor = qor

    def _save_results(self, result):
        """Save results to JSON."""
        out = self.results_dir / f"{result.design_name}_{datetime.now().strftime('%Y%m%d_%H%M%S')}.json"

        # Pull cost report from tracker (per-stage tokens + USD)
        try:
            from shared.cost_tracker import get_stage_cost_report
            cost_report = get_stage_cost_report()
        except Exception:
            cost_report = {"total_cost_usd": 0.0, "total_calls": 0, "by_stage": {}}

        # Remove internal stages and non-serializable data
        data = {
            "design": result.design_name,
            "timestamp": result.timestamp,
            "success": result.success,
            "total_duration_s": round(result.total_duration_s, 2),
            "qor": result.qor,
            "stages": {},
            "errors": result.errors,
            "cost": cost_report,
        }
        for name, sr in result.stages.items():
            if name.startswith("_"):
                continue
            stage_cost = cost_report.get("by_stage", {}).get(
                f"stage{name[0]}_{name}" if name in {"healing", "verification", "optimization", "physical"} else name,
                {},
            )
            # Map our stage label → cost tracker key (they differ by prefix)
            cost_key_map = {
                "foundation": "foundation",
                "healing": "stage1_healing",
                "verification": "stage2_verification",
                "optimization": "stage3_optimization",
                "timing": "timing",
                "physical": "stage4_physical",
            }
            cost_key = cost_key_map.get(name, name)
            stage_cost = cost_report.get("by_stage", {}).get(cost_key, {})
            data["stages"][name] = {
                "passed": sr.passed,
                "skipped": sr.skipped,
                "duration_s": round(sr.duration_s, 2),
                "metrics": {k: v for k, v in sr.metrics.items()
                            if not isinstance(v, (bytes, type))},
                "errors": sr.errors[:5],
                "warnings": sr.warnings[:5],
                "cost": stage_cost,
            }

        out.write_text(json.dumps(data, indent=2, default=str))
        if self.verbose:
            print(f"  Results saved: {out}")


# =============================================================================
# CLI
# =============================================================================

def main():
    parser = argparse.ArgumentParser(
        description="Run RTL benchmarks through TapeOut AI pipeline")
    parser.add_argument("design", nargs="?",
                        help="Design name (e.g., picorv32)")
    parser.add_argument("--all", action="store_true",
                        help="Run all registered benchmarks")
    parser.add_argument("--list", action="store_true",
                        help="List available benchmark designs")
    parser.add_argument("--stages", type=str, default=None,
                        help="Comma-separated stages to run (e.g., foundation,healing,optimization)")
    parser.add_argument("--quiet", action="store_true",
                        help="Minimal output")
    args = parser.parse_args()

    if args.list:
        print(f"\n{'Name':<20s} {'Top':<20s} {'Lang':<8s} {'Freq':>8s}  Description")
        print("-" * 80)
        for name, d in sorted(BENCHMARK_DESIGNS.items()):
            print(f"  {name:<18s} {d.top_module:<18s} {d.language:<8s} "
                  f"{d.target_freq_mhz:>6.0f}MHz  {d.description[:40]}")
        return

    stages = args.stages.split(",") if args.stages else None
    runner = BenchmarkRunner(verbose=not args.quiet)

    if args.all:
        results = {}
        for name in sorted(BENCHMARK_DESIGNS.keys()):
            try:
                results[name] = runner.run(name, stages=stages)
            except Exception as e:
                print(f"\n  FATAL ERROR on {name}: {e}")
                traceback.print_exc()

        # Summary table
        print(f"\n{'='*70}")
        print(f"  BENCHMARK SUMMARY")
        print(f"{'='*70}")
        print(f"  {'Design':<20s} {'Status':<8s} {'Time':>8s}  QoR Highlights")
        print(f"  {'-'*60}")
        for name, r in results.items():
            status = "PASS" if r.success else "FAIL"
            highlights = []
            if "optimization_synth_cells" in r.qor:
                highlights.append(f"{r.qor['optimization_synth_cells']} cells")
            if "optimization_fec_passed" in r.qor:
                highlights.append(f"FEC={'PASS' if r.qor['optimization_fec_passed'] else 'FAIL'}")
            print(f"  {name:<20s} {status:<8s} {r.total_duration_s:>7.1f}s  "
                  f"{', '.join(highlights)}")

    elif args.design:
        runner.run(args.design, stages=stages)

    else:
        parser.print_help()


if __name__ == "__main__":
    main()
