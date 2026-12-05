#!/usr/bin/env python3
"""
RTL-Autopilot Batch Test Runner

Usage:
    python3 legacy/run_tests.py                          # Stages 1-3 + timing
    python3 legacy/run_tests.py --full                   # All stages including P&R
    python3 legacy/run_tests.py --only-stage1            # Just healing
    python3 legacy/run_tests.py --stages 12              # Custom
    python3 legacy/run_tests.py test_suite/t05_spi_bugs.v  # Specific file
"""

import sys, os, time, json, argparse, shutil, tempfile, io, contextlib
from pathlib import Path
from dataclasses import dataclass, field
from typing import List, Optional, Dict

HERE = Path(__file__).resolve().parent          # legacy/
sys.path.insert(0, str(HERE.parent))             # repo root, for agents/ foundation/ ...


@dataclass
class TestResult:
    name: str
    file: str
    s1_errors_found: int = 0
    s1_errors_fixed: int = 0
    s1_remaining: int = 0
    s1_iterations: int = 0
    s1_time: float = 0
    s1_pass: bool = False
    s2_tb_quality: str = ""
    s2_sim_pass: int = 0
    s2_sim_fail: int = 0
    s2_coverage: float = 0
    s2_fsm_cov: str = ""
    s2_time: float = 0
    s2_pass: bool = False
    s3_power_mw: str = ""
    s3_area: str = ""
    s3_compile_ok: bool = False
    s3_time: float = 0
    s3_pass: bool = False
    t_cells: int = 0
    t_wns: float = 0
    t_freq: float = 0
    t_pass: bool = False
    t_time: float = 0
    s4_synth: bool = False
    s4_pnr: bool = False
    s4_gds: bool = False
    s4_time: float = 0
    s4_pass: bool = False
    total_time: float = 0
    error: str = ""


def get_top_module(unified_db) -> str:
    """Extract top module name from foundation."""
    try:
        if hasattr(unified_db, 'enriched') and hasattr(unified_db.enriched, 'db'):
            top = unified_db.enriched.db.top_module
            if top:
                return top.name if hasattr(top, "name") else str(top)
        if hasattr(unified_db, 'design_db') and hasattr(unified_db.design_db, 'top_module'):
            if unified_db.design_db.top_module:
                t = unified_db.design_db.top_module; return t.name if hasattr(t, "name") else str(t)
    except:
        pass
    return "top"


def run_single(test_file: Path, stages: str = "123t",
               target_freq: float = 100.0, output_base: Path = None) -> TestResult:

    name = test_file.stem
    result = TestResult(name=name, file=str(test_file))
    t0 = time.time()

    output_dir = (output_base or HERE / "test_output") / name
    output_dir.mkdir(parents=True, exist_ok=True)

    try:
        from foundation.foundation_orchestrator import build_foundation

        # Build foundation
        with contextlib.redirect_stderr(io.StringIO()), \
             contextlib.redirect_stdout(io.StringIO()):
            unified_db = build_foundation(test_file, run_tools=True, verbose=False)

        code = test_file.read_text()
        current_file = test_file

        # ── STAGE 1 ──
        # Signature: run(self, design_path: Path, unified_db=None) -> Stage1Result
        if "1" in stages:
            t1 = time.time()
            try:
                from agents.stage1_healing.stage1_orchestrator import Stage1Orchestrator
                s1 = Stage1Orchestrator(verbose=False)
                s1r = s1.run(design_path=test_file, unified_db=unified_db)

                result.s1_errors_found = s1r.total_errors_fixed + s1r.remaining_errors
                result.s1_errors_fixed = s1r.total_errors_fixed
                result.s1_remaining = s1r.remaining_errors
                result.s1_iterations = len(s1r.iterations)
                result.s1_pass = s1r.success

                if s1r.final_code and s1r.final_code != code:
                    code = s1r.final_code
                    healed = output_dir / f"healed_{test_file.name}"
                    healed.write_text(code)
                    current_file = healed

                    # Rebuild foundation from healed code
                    with contextlib.redirect_stderr(io.StringIO()), \
                         contextlib.redirect_stdout(io.StringIO()):
                        unified_db = build_foundation(current_file, run_tools=True, verbose=False)

            except Exception as e:
                result.error += f"S1: {e}; "
            result.s1_time = time.time() - t1

        # ── STAGE 2 ──
        # Signature: run(self, design_path, verilog_code=None, testbench_path=None,
        #                unified_db=None, target_coverage=0.85, max_iterations=3)
        if "2" in stages:
            t2 = time.time()
            try:
                from agents.stage2_verification.stage2_orchestrator import Stage2Orchestrator
                s2 = Stage2Orchestrator(verbose=False)

                # Write current code to temp file for stage2
                tmp = Path(tempfile.mktemp(suffix='.v', prefix='s2_'))
                tmp.write_text(code)

                s2r = s2.run(design_path=tmp, unified_db=unified_db, max_iterations=2)

                if s2r.cdc:
                    pass  # CDC info available
                if s2r.testbench:
                    result.s2_tb_quality = s2r.testbench.quality.value
                if s2r.simulation:
                    result.s2_sim_pass = s2r.simulation.tests_passed
                    result.s2_sim_fail = s2r.simulation.tests_failed
                if s2r.coverage and s2r.coverage.coverage_data:
                    cd = s2r.coverage.coverage_data
                    result.s2_coverage = cd.overall
                    if cd.fsm_state_coverage is not None:
                        result.s2_fsm_cov = f"{cd.fsm_state_coverage:.0%}"
                result.s2_pass = s2r.success

                try: tmp.unlink()
                except: pass

            except Exception as e:
                result.error += f"S2: {e}; "
            result.s2_time = time.time() - t2

        # ── STAGE 3 ──
        # Signature: run(self, design_path, unified_db=None,
        #                frequency_mhz=100.0, optimize_power=True, optimize_area=True)
        if "3" in stages:
            t3 = time.time()
            try:
                from agents.stage3_optimization.stage3_orchestrator import Stage3Orchestrator
                s3 = Stage3Orchestrator(verbose=False)

                tmp = Path(tempfile.mktemp(suffix='.v', prefix='s3_'))
                tmp.write_text(code)

                s3r = s3.run(design_path=tmp, unified_db=unified_db,
                             frequency_mhz=target_freq)

                if s3r.power:
                    pb = s3r.power.original_power.total_mw
                    pa = s3r.power.optimized_power.total_mw
                    result.s3_power_mw = f"{pb:.3f}→{pa:.3f}"
                if s3r.area:
                    ab = s3r.area.original_area.total_gates
                    aa = s3r.area.optimized_area.total_gates
                    result.s3_area = f"{ab}→{aa}"
                result.s3_compile_ok = s3r.compile_ok
                result.s3_pass = s3r.success and s3r.compile_ok

                if s3r.optimized_code and s3r.compile_ok:
                    code = s3r.optimized_code

                try: tmp.unlink()
                except: pass

            except Exception as e:
                result.error += f"S3: {e}; "
            result.s3_time = time.time() - t3

        # ── TIMING ──
        # Signature: analyze(self, verilog_files: Dict[str, str], top_module: str,
        #                     target_freq_mhz=100.0, clock_name=None, ...)
        if "t" in stages:
            tt = time.time()
            try:
                from agents.timing.timing_agent import TimingAgent
                ta = TimingAgent(verbose=False)

                top = get_top_module(unified_db)
                verilog_files = {f"{top}.v": code}

                tr = ta.analyze(
                    verilog_files=verilog_files,
                    top_module=top,
                    target_freq_mhz=target_freq,
                    unified_db=unified_db)

                # Handle both old and new field names
                result.t_cells = getattr(tr, 'num_cells', 0) or getattr(tr, 'cell_count', 0) or 0
                wns = getattr(tr, 'wns_ns', None)
                result.t_wns = wns if wns is not None else 0.0
                result.t_freq = getattr(tr, 'achieved_freq_mhz', 0) or 0
                result.t_pass = getattr(tr, 'timing_passed', False) or getattr(tr, 'timing_met', False)

            except Exception as e:
                result.error += f"T: {e}; "
            result.t_time = time.time() - tt

        # ── STAGE 4 ──
        # Signature: run(self, verilog_code: str, top_module: str,
        #                target_freq_mhz=None, unified_db=None, ...)
        if "4" in stages:
            t4 = time.time()
            try:
                from agents.stage4_physical.stage4_orchestrator import Stage4Orchestrator
                s4 = Stage4Orchestrator(verbose=False)

                top = get_top_module(unified_db)
                s4r = s4.run(
                    verilog_code=code,
                    top_module=top,
                    target_freq_mhz=target_freq,
                    unified_db=unified_db)

                result.s4_synth = s4r.synthesis_passed
                result.s4_pnr = s4r.routing_passed
                result.s4_gds = bool(s4r.gds_file)
                result.s4_pass = s4r.synthesis_passed and s4r.routing_passed

                s4.close()

            except Exception as e:
                result.error += f"S4: {e}; "
            result.s4_time = time.time() - t4

    except Exception as e:
        result.error = f"INIT: {e}"

    result.total_time = time.time() - t0
    return result


def print_report(results: List[TestResult], stages: str):
    print("\n" + "=" * 110)
    print("  RTL-AUTOPILOT TEST REPORT")
    print("=" * 110)

    # Build header
    hdr = f"{'TEST':>24}"
    if "1" in stages: hdr += "  FIX REM ITER  S1"
    if "2" in stages: hdr += "         TB    SIM   COV  S2"
    if "3" in stages: hdr += "           PWR         AREA  S3"
    if "t" in stages: hdr += "  CELLS     WNS  FREQ   T"
    if "4" in stages: hdr += "  SYN P&R GDS  S4"
    hdr += "  TIME  ERRORS"
    print(hdr)
    print("-" * 110)

    counts = {}
    total = len(results)

    for r in results:
        line = f"{r.name[:24]:>24}"

        if "1" in stages:
            icon = "✅" if r.s1_pass else "❌"
            line += f"  {r.s1_errors_fixed:>3} {r.s1_remaining:>3} {r.s1_iterations:>4}  {icon}"
            counts.setdefault("S1", 0)
            if r.s1_pass: counts["S1"] += 1

        if "2" in stages:
            icon = "✅" if r.s2_pass else "❌"
            tb = r.s2_tb_quality[:9] if r.s2_tb_quality else "n/a"
            sim = f"{r.s2_sim_pass}P/{r.s2_sim_fail}F"
            cov = f"{r.s2_coverage*100:.0f}%"
            line += f"  {tb:>9} {sim:>6} {cov:>5}  {icon}"
            counts.setdefault("S2", 0)
            if r.s2_pass: counts["S2"] += 1

        if "3" in stages:
            icon = "✅" if r.s3_pass else "❌"
            pwr = r.s3_power_mw if r.s3_power_mw else "n/a"
            area = r.s3_area if r.s3_area else "n/a"
            line += f"  {pwr:>13} {area:>12}  {icon}"
            counts.setdefault("S3", 0)
            if r.s3_pass: counts["S3"] += 1

        if "t" in stages:
            icon = "✅" if r.t_pass else "❌"
            wns_str = f"+{r.t_wns:.2f}" if r.t_wns >= 0 else f"{r.t_wns:.2f}"
            line += f"  {r.t_cells:>5} {wns_str:>7} {r.t_freq:>5.0f}  {icon}"
            counts.setdefault("T", 0)
            if r.t_pass: counts["T"] += 1

        if "4" in stages:
            syn = "✅" if r.s4_synth else "❌"
            pnr = "✅" if r.s4_pnr else "❌"
            gds = "✅" if r.s4_gds else "❌"
            icon = "✅" if r.s4_pass else "❌"
            line += f"  {syn}  {pnr}  {gds}  {icon}"
            counts.setdefault("S4", 0)
            if r.s4_pass: counts["S4"] += 1

        err = r.error[:35] if r.error else ""
        line += f"  {r.total_time:>4.0f}s  {err}"
        print(line)

    print("-" * 110)
    summary = f"{'PASS RATE':>24}"
    for stage, count in counts.items():
        pct = count / total * 100
        summary += f"  {stage}: {count}/{total} ({pct:.0f}%)"
    print(summary)
    print("=" * 110)

    # Save JSON
    report_path = HERE / "test_output" / "report.json"
    report_path.parent.mkdir(exist_ok=True)
    json_data = [r.__dict__ for r in results]
    report_path.write_text(json.dumps(json_data, indent=2, default=str))
    print(f"\nJSON report: {report_path}")


def main():
    parser = argparse.ArgumentParser(description="RTL-Autopilot Batch Tester")
    parser.add_argument("files", nargs="*", help="Test files (default: test_suite/*.v)")
    parser.add_argument("--full", action="store_true", help="Include Stage 4")
    parser.add_argument("--only-stage1", action="store_true", help="Stage 1 only")
    parser.add_argument("--only-stage2", action="store_true", help="Stages 1-2")
    parser.add_argument("--stages", type=str, default=None, help="e.g. '12t'")
    parser.add_argument("--freq", type=float, default=100.0)
    parser.add_argument("-o", "--output", type=str, default=str(HERE / "test_output"))
    args = parser.parse_args()

    if args.stages:
        stages = args.stages
    elif args.only_stage1:
        stages = "1"
    elif args.only_stage2:
        stages = "12"
    elif args.full:
        stages = "123t4"
    else:
        stages = "123t"

    if args.files:
        test_files = [Path(f) for f in args.files if Path(f).exists()]
    else:
        test_dir = HERE / "test_suite"
        if not test_dir.exists():
            print("No test_suite/ directory. Pass files as arguments.")
            sys.exit(1)
        test_files = sorted(test_dir.glob("*.v"))

    if not test_files:
        print("No test files found.")
        sys.exit(1)

    print(f"\n🔥 RTL-Autopilot Batch Tester")
    print(f"   Tests: {len(test_files)}")
    print(f"   Stages: {stages}")
    print(f"   Freq: {args.freq} MHz\n")

    output_base = Path(args.output)
    if output_base.exists():
        shutil.rmtree(output_base)
    output_base.mkdir(parents=True)

    results = []
    for i, tf in enumerate(test_files):
        print(f"[{i+1}/{len(test_files)}] {tf.name}...", end=" ", flush=True)
        r = run_single(tf, stages=stages, target_freq=args.freq, output_base=output_base)
        if r.error:
            print(f"⚠️ ({r.total_time:.0f}s) {r.error[:50]}")
        elif "1" in stages and r.s1_pass:
            print(f"✅ ({r.total_time:.0f}s)")
        elif "1" in stages:
            print(f"❌ ({r.total_time:.0f}s) {r.s1_remaining} remaining")
        else:
            print(f"done ({r.total_time:.0f}s)")
        results.append(r)

    print_report(results, stages)


if __name__ == "__main__":
    main()