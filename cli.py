#!/usr/bin/env python3
"""
═══════════════════════════════════════════════════════════════════════════════
TapeOut AI CLI — TapeOut AI

Usage:
  python3 cli.py run design.v [OPTIONS]
  python3 cli.py run project_dir/ [OPTIONS]

Options:
  --freq MHz         Target frequency (default: 100)
  --output DIR       Output directory (default: ./output)
  --sdc FILE         SDC constraint file
  --vcd FILE         VCD waveform file for toggle analysis
  --constraints TEXT  Natural language constraints
  --priority PRIO    Optimization priority: power|area|balanced|speed
  --no-stage4        Skip physical design
  --no-report        Skip HTML report generation
  --quiet            Minimal output

Examples:
  python3 cli.py run counter.v --freq 200
  python3 cli.py run counter.v --freq 200 --sdc timing.sdc --priority power
  python3 cli.py run project/ --constraints "active-low reset, test overflow"
═══════════════════════════════════════════════════════════════════════════════
"""

import sys
import os
import argparse
import time
from pathlib import Path

try:
    from dotenv import load_dotenv
    load_dotenv()
except ImportError:
    pass


def print_banner():
    print("""
╔══════════════════════════════════════════════════════════════╗
║                      TapeOut AI                                ║
║              TapeOut AI — Autonomous Chip Design             ║
║                                                              ║
║    RTL → Verification → Optimization → Timing → GDS         ║
╚══════════════════════════════════════════════════════════════╝
""")


def print_result_summary(result):
    """Print clean result summary to terminal."""
    print("\n" + "═" * 60)
    print("  RESULTS")
    print("═" * 60)

    if result.foundation_ok:
        print(f"  Foundation    ✅  {len(result.modules_found)} modules, "
              f"{result.signals_found} signals")

    if result.stage1:
        fixed = result.stage1.total_errors_fixed
        remaining = result.stage1.remaining_errors
        icon = "✅" if remaining == 0 else "⚠️"
        print(f"  Healing       {icon}  {fixed} fixed, {remaining} remaining")

    if result.stage2:
        parts = []
        if result.stage2.cdc:
            v = result.stage2.cdc.violations_found
            parts.append(f"CDC: {v} violations")
        if result.stage2.coverage:
            cd = result.stage2.coverage.coverage_data
            if cd:
                parts.append(f"Coverage: {cd.overall:.0f}%")
        print(f"  Verification  ✅  {', '.join(parts) if parts else 'complete'}")

    if result.stage3:
        parts = []
        if result.stage3.power and result.stage3.power.reduction_pct:
            parts.append(f"Power: -{result.stage3.power.reduction_pct:.0f}%")
        if result.stage3.area and result.stage3.area.reduction_pct:
            parts.append(f"Area: -{result.stage3.area.reduction_pct:.0f}%")
        icon = "✅" if result.stage3.compile_ok else "⚠️"
        print(f"  Optimization  {icon}  {', '.join(parts) if parts else 'complete'}")

    if result.timing:
        icon = "✅" if result.timing.timing_passed else "❌"
        print(f"  Timing        {icon}  WNS={result.timing.wns_ns:.2f}ns, "
              f"{result.timing.achieved_freq_mhz:.0f}MHz, "
              f"{result.timing.num_cells} cells")

    if result.stage4:
        icon = "✅" if result.stage4.success else "⚠️"
        print(f"  Physical      {icon}  {result.stage4.summary}")
        if result.stage4.user_decisions_needed:
            print(f"\n  ⚡ DECISIONS NEEDED:")
            for dec in result.stage4.user_decisions_needed:
                print(f"     {dec['message']}")
                for opt in dec.get('options', []):
                    print(f"       [{opt['id']}] {opt['label']}")

    print(f"\n  Total time: {result.total_time_seconds:.1f}s")
    print("═" * 60)


def run_pipeline(args):
    """Run the full pipeline."""
    from orchestrator.pipeline_orchestrator import PipelineOrchestrator

    input_path = Path(args.input)
    if not input_path.exists():
        print(f"❌ Input not found: {input_path}")
        sys.exit(1)

    output_dir = Path(args.output)
    output_dir.mkdir(parents=True, exist_ok=True)

    if not args.quiet:
        print_banner()
        print(f"  Input:       {input_path}")
        print(f"  Output:      {output_dir}")
        print(f"  Freq:        {args.freq} MHz")
        if args.sdc:
            print(f"  SDC:         {args.sdc}")
        if args.vcd:
            print(f"  VCD:         {args.vcd}")
        if args.constraints:
            print(f"  Constraints: {args.constraints}")
        if args.priority != "balanced":
            print(f"  Priority:    {args.priority}")
        print()

    # Build pipeline with all user inputs
    sdc_files = [Path(args.sdc)] if args.sdc else None
    vcd_files = [Path(args.vcd)] if args.vcd else None

    orch = PipelineOrchestrator(
        target_freq_mhz=args.freq,
        verbose=not args.quiet,
        sdc_files=sdc_files,
        vcd_files=vcd_files,
        user_constraints=args.constraints,
    )

    result = orch.run(
        str(input_path),
        output_dir=str(output_dir),
    )

    if not args.quiet:
        print_result_summary(result)

    # Generate HTML report
    if not args.no_report:
        try:
            from report_generator import generate_report
            report_path = output_dir / "report.html"
            generate_report(result, str(report_path))
            if not args.quiet:
                print(f"\n  📄 Report: {report_path}")
        except Exception as e:
            if not args.quiet:
                print(f"\n  ⚠️ Report generation failed: {e}")

    # List output files
    if not args.quiet:
        print(f"\n  📁 Output files:")
        for f in sorted(output_dir.iterdir()):
            if f.is_file():
                size = f.stat().st_size
                if size > 1024:
                    print(f"     {f.name} ({size/1024:.1f}KB)")
                else:
                    print(f"     {f.name} ({size}B)")
        print()

    sys.exit(0 if result.success else 1)


def main():
    parser = argparse.ArgumentParser(
        prog="tapeout_ai",
        description="TapeOut AI — TapeOut AI: Autonomous Chip Design")

    subparsers = parser.add_subparsers(dest="command")

    run_parser = subparsers.add_parser("run", help="Run full pipeline")
    run_parser.add_argument("input", help="Verilog file or project directory")
    run_parser.add_argument("--freq", type=float, default=100.0,
                           help="Target frequency in MHz (default: 100)")
    run_parser.add_argument("--output", "-o", default="output",
                           help="Output directory (default: ./output)")
    run_parser.add_argument("--sdc", help="SDC constraint file (.sdc)")
    run_parser.add_argument("--vcd", help="VCD waveform file (.vcd)")
    run_parser.add_argument("--constraints", "-c",
                           help="Natural language constraints (e.g. 'active-low reset, test overflow')")
    run_parser.add_argument("--priority", choices=["power", "area", "balanced", "speed"],
                           default="balanced", help="Optimization priority")
    run_parser.add_argument("--no-stage4", action="store_true",
                           help="Skip physical design stage")
    run_parser.add_argument("--no-report", action="store_true",
                           help="Skip HTML report generation")
    run_parser.add_argument("--quiet", "-q", action="store_true",
                           help="Minimal output")

    args = parser.parse_args()

    if args.command == "run":
        run_pipeline(args)
    else:
        parser.print_help()
        sys.exit(1)


if __name__ == "__main__":
    main()
