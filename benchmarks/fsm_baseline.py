"""
===============================================================================
100-FSM BASELINE — TapeOut AI

Runs every FSM in benchmarks/designs/fsms/ through our existing pipeline
(Foundation + Healing only, no API spend on testbench/optimization for
100 designs) and reports per-stage pass rate.

This is a measurement script. It deliberately does NOT add new features —
the goal is to know what our baseline is on the FSM TB Gen dataset before
investing in any optimizations.

Output:
  - One JSON file per FSM under benchmarks/results/fsm_baseline/
  - A summary CSV of (fsm_id, stage, status, time_s, errors)
  - Console summary of pass rate per stage

Usage:
    python -m benchmarks.fsm_baseline             # Run all 100 FSMs
    python -m benchmarks.fsm_baseline --limit 10   # First 10 only
    python -m benchmarks.fsm_baseline --start 50 --limit 25  # 50..74
    python -m benchmarks.fsm_baseline --skip-healing  # Foundation only

Author: TapeOut AI
===============================================================================
"""

import argparse
import csv
import json
import re
import sys
import time
import traceback
from contextlib import redirect_stderr, redirect_stdout
from io import StringIO
from pathlib import Path
from typing import Optional

_PROJECT_ROOT = Path(__file__).resolve().parent.parent
if str(_PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(_PROJECT_ROOT))


# =============================================================================
# DESIGN COLLECTION
# =============================================================================

def collect_fsms(fsms_root: Path):
    """Yield (fsm_id, fsm_dir, primary_file) tuples in numeric order."""
    if not fsms_root.exists():
        return

    items = []
    for d in sorted(fsms_root.iterdir()):
        if not d.is_dir() or not d.name.startswith("FSM"):
            continue
        m = re.match(r"FSM(\d+)$", d.name)
        if not m:
            continue
        idx = int(m.group(1))
        files = sorted([f for f in d.iterdir() if f.suffix in (".v", ".sv")])
        if not files:
            continue
        # Primary file = the largest (or only) one
        primary = max(files, key=lambda f: f.stat().st_size)
        items.append((idx, d.name, d, primary))

    items.sort(key=lambda t: t[0])
    for _, name, d, primary in items:
        yield name, d, primary


# =============================================================================
# PER-FSM RUNNER
# =============================================================================

def _quiet():
    """Context manager helper to silence stage spam."""
    return redirect_stderr(StringIO()), redirect_stdout(StringIO())


def run_one_fsm(fsm_id: str, design_file: Path, skip_healing: bool = False,
                timeout_s: int = 45) -> dict:
    """
    Run Foundation (and optionally Healing) on one FSM in an isolated
    subprocess so we can hard-timeout hangs. Returns a result dict.
    """
    import subprocess, json as _json

    timeout_marker_signal = -9   # SIGKILL

    out = {
        "fsm_id": fsm_id,
        "file": str(design_file.name),
        "language": "systemverilog" if design_file.suffix == ".sv" else "verilog",
        "lines": 0,
        "stages": {},
        "errors": [],
    }
    try:
        out["lines"] = sum(1 for _ in design_file.open())
    except Exception:
        pass

    # The worker script runs Foundation (+ optional Healing) and prints a
    # single JSON line we parse back. Hangs are handled at the subprocess level.
    worker_code = '''
import sys, json, time, os
from contextlib import redirect_stderr, redirect_stdout
from io import StringIO
from pathlib import Path

design_file = Path(sys.argv[1])
skip_healing = sys.argv[2] == "1"

result = {"stages": {}}
silence = (redirect_stderr(StringIO()), redirect_stdout(StringIO()))

# Foundation
t0 = time.time()
try:
    from foundation.foundation_orchestrator import build_foundation
    with silence[0], silence[1]:
        db = build_foundation(design_file, run_tools=True, verbose=False)
    if db is not None:
        result["stages"]["foundation"] = {
            "status": "pass",
            "duration_s": round(time.time() - t0, 2),
            "signals": len(db.get_all_signals()),
            "modules": len(db.enriched.db.modules),
            "fsms": len(getattr(db.enriched, "fsms", [])),
            "clocks": len(db.get_clock_domains()),
        }
    else:
        result["stages"]["foundation"] = {
            "status": "fail",
            "duration_s": round(time.time() - t0, 2),
            "error": "build_foundation returned None",
        }
except Exception as e:
    result["stages"]["foundation"] = {
        "status": "fail",
        "duration_s": round(time.time() - t0, 2),
        "error": str(e)[:200],
    }
    print("__TAPEOUT_AI_RESULT__" + json.dumps(result), flush=True)
    sys.exit(0)

if skip_healing or result["stages"]["foundation"]["status"] != "pass":
    print("__TAPEOUT_AI_RESULT__" + json.dumps(result), flush=True)
    sys.exit(0)

# Healing
t1 = time.time()
try:
    from agents.stage1_healing.stage1_orchestrator import Stage1Orchestrator
    s1 = Stage1Orchestrator(verbose=False)
    with redirect_stderr(StringIO()), redirect_stdout(StringIO()):
        s1_result = s1.run(design_file, unified_db=db)
    result["stages"]["healing"] = {
        "status": "pass",
        "duration_s": round(time.time() - t1, 2),
        "errors_found": (getattr(s1_result, "total_errors_fixed", 0)
                         + getattr(s1_result, "remaining_errors", 0)),
        "errors_fixed": getattr(s1_result, "total_errors_fixed", 0),
        "errors_remaining": getattr(s1_result, "remaining_errors", 0),
        "iterations": len(getattr(s1_result, "iterations", [])),
    }
except Exception as e:
    result["stages"]["healing"] = {
        "status": "fail",
        "duration_s": round(time.time() - t1, 2),
        "error": str(e)[:200],
    }

print("__TAPEOUT_AI_RESULT__" + json.dumps(result), flush=True)
'''

    project_root = str(_PROJECT_ROOT)
    cmd = ["python", "-c", worker_code, str(design_file), "1" if skip_healing else "0"]
    try:
        proc = subprocess.run(
            cmd,
            cwd=project_root,
            capture_output=True,
            text=True,
            timeout=timeout_s,
            env={**__import__('os').environ, "PYTHONPATH": project_root},
        )
        # Find our marker line in stdout
        result_line = None
        for line in proc.stdout.splitlines():
            if line.startswith("__TAPEOUT_AI_RESULT__"):
                result_line = line[len("__TAPEOUT_AI_RESULT__"):]
                break
        if result_line:
            data = _json.loads(result_line)
            out["stages"] = data.get("stages", {})
        else:
            out["stages"]["foundation"] = {
                "status": "fail",
                "duration_s": 0.0,
                "error": f"worker produced no result (rc={proc.returncode})",
            }
            out["errors"].append(
                f"foundation: no result. stderr tail: {proc.stderr[-200:] if proc.stderr else ''}"
            )
    except subprocess.TimeoutExpired:
        out["stages"]["foundation"] = {
            "status": "fail",
            "duration_s": float(timeout_s),
            "error": f"timeout after {timeout_s}s",
        }
        out["errors"].append(f"foundation: timeout after {timeout_s}s")
    except Exception as e:
        out["stages"]["foundation"] = {
            "status": "fail",
            "duration_s": 0.0,
            "error": f"subprocess error: {str(e)[:200]}",
        }

    return out


# =============================================================================
# SUMMARY
# =============================================================================

def print_summary(results: list):
    """Print pass-rate summary per stage."""
    print()
    print("=" * 70)
    print(f"  100-FSM BASELINE SUMMARY ({len(results)} FSMs)")
    print("=" * 70)

    # Pass rate per stage
    by_stage = {}
    for r in results:
        for stage_name, sd in r["stages"].items():
            if stage_name not in by_stage:
                by_stage[stage_name] = {"pass": 0, "fail": 0, "skip": 0}
            by_stage[stage_name][sd["status"]] += 1

    print(f"\n  {'Stage':<15s} {'Pass':>6s} {'Fail':>6s} {'Skip':>6s} {'Pass rate':>12s}")
    print(f"  {'-'*55}")
    for stage_name in ["foundation", "healing"]:
        if stage_name not in by_stage:
            continue
        s = by_stage[stage_name]
        total = s["pass"] + s["fail"] + s["skip"]
        rate = (s["pass"] / total * 100) if total > 0 else 0
        print(f"  {stage_name:<15s} {s['pass']:>6} {s['fail']:>6} {s['skip']:>6} "
              f"{rate:>11.1f}%")

    # Language breakdown
    sv_count = sum(1 for r in results if r["language"] == "systemverilog")
    v_count = sum(1 for r in results if r["language"] == "verilog")
    print(f"\n  By language:")
    print(f"    Verilog (.v):       {v_count}")
    print(f"    SystemVerilog (.sv): {sv_count}")

    # Foundation failures: top error reasons
    print(f"\n  Foundation failures (top reasons):")
    fail_reasons = {}
    for r in results:
        s = r["stages"].get("foundation", {})
        if s.get("status") == "fail":
            err = s.get("error", "unknown")[:80]
            fail_reasons[err] = fail_reasons.get(err, 0) + 1
    for err, count in sorted(fail_reasons.items(), key=lambda x: -x[1])[:10]:
        print(f"    {count:>3}  {err}")

    # Healing failures: top error reasons
    healing_fails = [r for r in results if r["stages"].get("healing", {}).get("status") == "fail"]
    if healing_fails:
        print(f"\n  Healing failures (top reasons):")
        fail_reasons = {}
        for r in healing_fails:
            err = r["stages"]["healing"].get("error", "unknown")[:80]
            fail_reasons[err] = fail_reasons.get(err, 0) + 1
        for err, count in sorted(fail_reasons.items(), key=lambda x: -x[1])[:10]:
            print(f"    {count:>3}  {err}")

    # Healing fix counts (when it ran)
    healing_passed = [r for r in results if r["stages"].get("healing", {}).get("status") == "pass"]
    if healing_passed:
        clean = sum(1 for r in healing_passed
                    if r["stages"]["healing"].get("errors_found", 0) == 0)
        with_errors = sum(1 for r in healing_passed
                          if r["stages"]["healing"].get("errors_remaining", 0) > 0)
        print(f"\n  Healing breakdown ({len(healing_passed)} ran):")
        print(f"    Clean (no errors found):       {clean}")
        print(f"    Errors found and fixed:        "
              f"{len(healing_passed) - clean - with_errors}")
        print(f"    Errors remaining (needs work): {with_errors}")

    # Average runtime
    foundation_times = [r["stages"]["foundation"]["duration_s"] for r in results
                        if r["stages"].get("foundation")]
    healing_times = [r["stages"]["healing"]["duration_s"] for r in results
                     if r["stages"].get("healing")]
    if foundation_times:
        print(f"\n  Foundation runtime: avg {sum(foundation_times)/len(foundation_times):.2f}s, "
              f"max {max(foundation_times):.2f}s")
    if healing_times:
        print(f"  Healing runtime:    avg {sum(healing_times)/len(healing_times):.2f}s, "
              f"max {max(healing_times):.2f}s")

    print()


# =============================================================================
# CLI
# =============================================================================

def main():
    parser = argparse.ArgumentParser(description="100-FSM baseline runner")
    parser.add_argument("--start", type=int, default=1,
                        help="Start FSM index (1-indexed). Default: 1")
    parser.add_argument("--limit", type=int, default=None,
                        help="Run at most N FSMs. Default: all")
    parser.add_argument("--skip-healing", action="store_true",
                        help="Skip Stage 1 (Foundation only). Saves API.")
    parser.add_argument("--quiet", action="store_true",
                        help="Suppress per-FSM progress prints")
    parser.add_argument("--results-dir", type=str, default=None,
                        help="Output directory (default: benchmarks/results/fsm_baseline)")
    parser.add_argument("--timeout", type=int, default=45,
                        help="Per-FSM hard timeout in seconds (default: 45)")
    args = parser.parse_args()

    fsms_root = _PROJECT_ROOT / "benchmarks" / "designs" / "fsms"
    if not fsms_root.exists():
        print(f"ERROR: {fsms_root} does not exist")
        sys.exit(1)

    results_dir = Path(args.results_dir) if args.results_dir else (
        _PROJECT_ROOT / "benchmarks" / "results" / "fsm_baseline")
    results_dir.mkdir(parents=True, exist_ok=True)

    # Collect FSMs
    all_fsms = list(collect_fsms(fsms_root))
    if not all_fsms:
        print(f"ERROR: no FSM dirs found under {fsms_root}")
        sys.exit(1)

    # Filter by start/limit
    selected = [f for f in all_fsms if int(f[0][3:]) >= args.start]
    if args.limit is not None:
        selected = selected[:args.limit]

    print(f"Running {len(selected)} FSMs through "
          f"{'Foundation only' if args.skip_healing else 'Foundation + Healing'}")
    print(f"Results dir: {results_dir}")
    print()

    results = []
    t0 = time.time()
    for i, (fsm_id, fsm_dir, primary_file) in enumerate(selected, 1):
        if not args.quiet:
            print(f"[{i:>3}/{len(selected)}] {fsm_id} ({primary_file.name})...",
                  end=" ", flush=True)
        result = run_one_fsm(fsm_id, primary_file, skip_healing=args.skip_healing,
                              timeout_s=args.timeout)
        results.append(result)

        # Save individual result
        out_file = results_dir / f"{fsm_id}.json"
        out_file.write_text(json.dumps(result, indent=2, default=str))

        if not args.quiet:
            f_status = result["stages"].get("foundation", {}).get("status", "?")
            h_status = result["stages"].get("healing", {}).get("status", "skip")
            duration = sum(s.get("duration_s", 0) for s in result["stages"].values())
            print(f"F:{f_status} H:{h_status} ({duration:.1f}s)")

    total_time = time.time() - t0
    print(f"\nTotal time: {total_time:.1f}s")

    # Write summary CSV
    csv_path = results_dir / "summary.csv"
    with csv_path.open("w", newline="") as f:
        w = csv.writer(f)
        w.writerow([
            "fsm_id", "language", "lines",
            "foundation_status", "foundation_time_s",
            "foundation_signals", "foundation_modules", "foundation_fsms",
            "healing_status", "healing_time_s",
            "healing_errors_found", "healing_errors_fixed", "healing_errors_remaining",
        ])
        for r in results:
            f_s = r["stages"].get("foundation", {})
            h_s = r["stages"].get("healing", {})
            w.writerow([
                r["fsm_id"], r["language"], r["lines"],
                f_s.get("status", ""), f_s.get("duration_s", ""),
                f_s.get("signals", ""), f_s.get("modules", ""), f_s.get("fsms", ""),
                h_s.get("status", ""), h_s.get("duration_s", ""),
                h_s.get("errors_found", ""), h_s.get("errors_fixed", ""),
                h_s.get("errors_remaining", ""),
            ])
    print(f"Summary CSV: {csv_path}")

    # Print summary
    print_summary(results)


if __name__ == "__main__":
    main()
