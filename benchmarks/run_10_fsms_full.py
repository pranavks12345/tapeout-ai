"""
Full-pipeline runner for an arbitrary list of FSM directories.
No registration needed — auto-detects top module and invokes the
pipeline orchestrator end-to-end (Foundation → Healing → Verification →
Optimization → Timing → Stage 4).

Usage:
    python -m benchmarks.run_10_fsms_full
    python -m benchmarks.run_10_fsms_full FSM1 FSM5 FSM10
"""
import json
import re
import subprocess
import sys
import time
from contextlib import redirect_stderr, redirect_stdout
from io import StringIO
from pathlib import Path
from typing import List

_PROJECT_ROOT = Path(__file__).resolve().parent.parent
if str(_PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(_PROJECT_ROOT))


# Default 10 random FSMs (seed 42, excluding FSM64 which hangs Foundation)
DEFAULT_FSMS = ["FSM4", "FSM14", "FSM15", "FSM18", "FSM29",
                "FSM32", "FSM36", "FSM83", "FSM88", "FSM96"]

# Per-FSM hard timeout for the full pipeline (seconds)
PER_FSM_TIMEOUT_S = 600  # 10 min — generous since Stage 4 is Docker-bound


def detect_top_module(verilog_path: Path) -> str:
    """Pull the first 'module <name>' from the file."""
    text = verilog_path.read_text(errors="ignore")
    m = re.search(r"^\s*module\s+(\w+)", text, re.MULTILINE)
    return m.group(1) if m else verilog_path.stem


def run_one_fsm(fsm_id: str, fsm_dir: Path) -> dict:
    """
    Run the full pipeline on one FSM as a subprocess so we can
    hard-timeout hangs. Returns a result dict.
    """
    files = sorted([f for f in fsm_dir.iterdir() if f.suffix in (".v", ".sv")])
    if not files:
        return {"fsm_id": fsm_id, "error": "no .v or .sv files"}

    primary = max(files, key=lambda f: f.stat().st_size)
    top_module = detect_top_module(primary)

    # Worker script runs the pipeline orchestrator end-to-end and
    # prints a single JSON line we parse back.
    worker = '''
import sys, json, time, os
from contextlib import redirect_stderr, redirect_stdout
from io import StringIO
from pathlib import Path

design_path = Path(sys.argv[1])
top_module  = sys.argv[2]
out_dir     = Path(sys.argv[3])
out_dir.mkdir(parents=True, exist_ok=True)

result = {
    "design": design_path.name,
    "top_module": top_module,
    "stages": {},
    "errors": [],
    "warnings": [],
    "cost": {},
    "duration_s": 0.0,
}

try:
    from orchestrator.pipeline_orchestrator import PipelineOrchestrator
    from shared.cost_tracker import reset_cost_tracker, get_stage_cost_report

    reset_cost_tracker()

    orch = PipelineOrchestrator(verbose=False)
    t0 = time.time()
    with redirect_stderr(StringIO()), redirect_stdout(StringIO()):
        pipeline_result = orch.run(design_path, output_dir=out_dir)
    result["duration_s"] = round(time.time() - t0, 2)
    result["success"] = bool(getattr(pipeline_result, "success", False))
    err = getattr(pipeline_result, "errors", []) or []
    if not isinstance(err, list): err = [str(err)]
    result["errors"] = [str(e) for e in err][:10]
    warn = getattr(pipeline_result, "warnings", []) or []
    if not isinstance(warn, list): warn = [str(warn)]
    result["warnings"] = [str(w) for w in warn][:10]
    result["cost"] = get_stage_cost_report()

    # Foundation
    s = {}
    s["foundation"] = {"status": "pass" if pipeline_result else "fail"}

    # Stage 1
    s1 = getattr(pipeline_result, "stage1", None)
    if s1:
        s["stage1_healing"] = {
            "status": "pass" if getattr(s1, "success", False) else "fail",
            "errors_fixed":     getattr(s1, "total_errors_fixed", 0),
            "errors_remaining": getattr(s1, "remaining_errors", 0),
            "iterations":       len(getattr(s1, "iterations", [])),
        }

    # Stage 2
    s2 = getattr(pipeline_result, "stage2", None)
    if s2:
        cov_data = None
        if getattr(s2, "coverage", None):
            cd = getattr(s2.coverage, "coverage_data", None)
            if cd:
                cov_data = round(getattr(cd, "overall", 0.0), 3)
        s["stage2_verification"] = {
            "status":        "pass" if getattr(s2, "success", True) else "fail",
            "iterations":    getattr(s2, "iterations", 1),
            "coverage":      cov_data,
            "cdc_violations":getattr(getattr(s2, "cdc", None), "violations_found", 0)
                             if getattr(s2, "cdc", None) else 0,
        }

    # Stage 3
    s3 = getattr(pipeline_result, "stage3", None)
    if s3:
        applied = []
        if getattr(s3, "power", None):
            for a in getattr(s3.power, "applied", []):
                applied.append(f"power:{a.get('technique','?')}@{a.get('target','?')}")
        if getattr(s3, "area", None):
            for a in getattr(s3.area, "applied", []):
                applied.append(f"area:{a.get('technique','?')}@{a.get('target','?')}")
        s["stage3_optimization"] = {
            "status":           "pass" if getattr(s3, "compile_ok", False) else "fail",
            "fec_passed":       bool(getattr(s3, "fec_passed", False)),
            "synth_cells":      getattr(getattr(s3, "synth_before", None), "total_cells", 0)
                                 if getattr(s3, "synth_before", None) else 0,
            "synth_cells_after":getattr(getattr(s3, "synth_after", None), "total_cells", 0)
                                 if getattr(s3, "synth_after", None) else 0,
            "power_mw_before":  getattr(getattr(s3, "power", None), "original_power", None).total_mw
                                 if getattr(s3, "power", None) and s3.power.original_power else 0.0,
            "power_mw_after":   getattr(getattr(s3, "power", None), "optimized_power", None).total_mw
                                 if getattr(s3, "power", None) and s3.power.optimized_power else 0.0,
            "area_gates_before":getattr(getattr(s3, "area", None), "original_area", None).total_gates
                                 if getattr(s3, "area", None) and s3.area.original_area else 0,
            "area_gates_after": getattr(getattr(s3, "area", None), "optimized_area", None).total_gates
                                 if getattr(s3, "area", None) and s3.area.optimized_area else 0,
            "applied_optimizations": applied,
        }

    # Timing
    timing = getattr(pipeline_result, "timing", None)
    if timing:
        s["timing"] = {
            "status":        "pass" if getattr(timing, "success", False) else "fail",
            "wns_ns":        getattr(timing, "wns", None),
            "tns_ns":        getattr(timing, "tns", None),
            "freq_mhz":      getattr(timing, "achieved_freq_mhz", None),
            "summary":       str(getattr(timing, "summary", ""))[:120],
        }

    # Stage 4
    s4 = getattr(pipeline_result, "stage4", None)
    if s4:
        s["stage4_physical"] = {
            "status":   "pass" if getattr(s4, "success", False) else "fail",
            "summary":  str(getattr(s4, "summary", ""))[:200],
            "has_def":  bool(getattr(s4, "def_file", None)),
            "has_gds":  bool(getattr(s4, "gds_file", None)),
        }

    result["stages"] = s

except Exception as e:
    import traceback
    result["errors"].append(f"pipeline_exception: {type(e).__name__}: {str(e)[:200]}")
    result["traceback"] = traceback.format_exc()[-1500:]

print("__TAPEOUT_AI_RESULT__" + json.dumps(result, default=str))
'''

    out_dir = _PROJECT_ROOT / "benchmarks" / "results" / "fsm_full_pipeline" / fsm_id
    out_dir.mkdir(parents=True, exist_ok=True)

    cmd = ["python", "-c", worker, str(primary), top_module, str(out_dir)]
    try:
        proc = subprocess.run(
            cmd,
            cwd=str(_PROJECT_ROOT),
            capture_output=True, text=True,
            timeout=PER_FSM_TIMEOUT_S,
            env={**__import__("os").environ, "PYTHONPATH": str(_PROJECT_ROOT)},
        )
        for line in proc.stdout.splitlines():
            if line.startswith("__TAPEOUT_AI_RESULT__"):
                return json.loads(line[len("__TAPEOUT_AI_RESULT__"):])
        return {
            "fsm_id": fsm_id, "design": primary.name, "top_module": top_module,
            "error": f"no result line (rc={proc.returncode})",
            "stderr_tail": proc.stderr[-500:] if proc.stderr else "",
        }
    except subprocess.TimeoutExpired:
        return {
            "fsm_id": fsm_id, "design": primary.name, "top_module": top_module,
            "error": f"timeout after {PER_FSM_TIMEOUT_S}s",
        }


def main():
    fsm_ids = sys.argv[1:] if len(sys.argv) > 1 else DEFAULT_FSMS
    fsms_root = _PROJECT_ROOT / "benchmarks" / "designs" / "fsms"
    results = []
    print(f"Running {len(fsm_ids)} FSMs end-to-end (timeout {PER_FSM_TIMEOUT_S}s each)")
    print()
    t_total = time.time()

    for i, fsm_id in enumerate(fsm_ids, 1):
        d = fsms_root / fsm_id
        if not d.exists():
            print(f"[{i}/{len(fsm_ids)}] {fsm_id}: dir not found")
            continue
        print(f"[{i}/{len(fsm_ids)}] {fsm_id} ...", flush=True)
        t0 = time.time()
        r = run_one_fsm(fsm_id, d)
        r["fsm_id"] = fsm_id
        r["elapsed_s"] = round(time.time() - t0, 1)
        results.append(r)

        # One-line summary
        if r.get("error"):
            print(f"  ERROR: {r['error']}  ({r['elapsed_s']}s)")
        else:
            stages = r.get("stages", {})
            f = stages.get("foundation",       {}).get("status", "?")
            h = stages.get("stage1_healing",   {}).get("status", "?")
            v = stages.get("stage2_verification", {}).get("status", "?")
            o = stages.get("stage3_optimization", {}).get("status", "?")
            t = stages.get("timing",            {}).get("status", "?")
            p4 = stages.get("stage4_physical",  {}).get("status", "?")
            applied = len(stages.get("stage3_optimization", {}).get("applied_optimizations", []))
            cost = r.get("cost", {}).get("total_cost_usd", 0.0)
            print(f"  F:{f} H:{h} V:{v} O:{o} T:{t} P:{p4}  "
                  f"opts={applied}  ${cost:.4f}  ({r['elapsed_s']}s)")

    # Save full results
    out_dir = _PROJECT_ROOT / "benchmarks" / "results" / "fsm_full_pipeline"
    out_dir.mkdir(parents=True, exist_ok=True)
    out = out_dir / f"summary_{int(time.time())}.json"
    out.write_text(json.dumps(results, indent=2, default=str))

    # Summary table
    print()
    print("=" * 70)
    print(f"  FULL PIPELINE SUMMARY — {len(results)} FSMs in {time.time() - t_total:.0f}s")
    print("=" * 70)
    stages_in_order = ["foundation", "stage1_healing", "stage2_verification",
                       "stage3_optimization", "timing", "stage4_physical"]
    pass_cnt = {s: 0 for s in stages_in_order}
    fail_cnt = {s: 0 for s in stages_in_order}
    not_run  = {s: 0 for s in stages_in_order}
    total_cost = 0.0
    fec_pass = 0
    fec_total = 0
    opts_total = 0
    gds_count = 0
    for r in results:
        s = r.get("stages", {})
        for stg in stages_in_order:
            st = s.get(stg, {}).get("status")
            if st == "pass": pass_cnt[stg] += 1
            elif st == "fail": fail_cnt[stg] += 1
            else: not_run[stg] += 1
        if "stage3_optimization" in s:
            fec_total += 1
            if s["stage3_optimization"].get("fec_passed"): fec_pass += 1
            opts_total += len(s["stage3_optimization"].get("applied_optimizations", []))
        if s.get("stage4_physical", {}).get("has_gds"):
            gds_count += 1
        total_cost += r.get("cost", {}).get("total_cost_usd", 0.0)
    print()
    print(f"  {'Stage':<25s} {'Pass':>5s} {'Fail':>5s} {'Skip':>5s}")
    for stg in stages_in_order:
        print(f"  {stg:<25s} {pass_cnt[stg]:>5} {fail_cnt[stg]:>5} {not_run[stg]:>5}")
    print()
    print(f"  Optimizations applied (total):   {opts_total}")
    print(f"  FEC passed when run:             {fec_pass}/{fec_total}")
    print(f"  GDS files produced:              {gds_count}")
    print(f"  Total Claude API cost:           ${total_cost:.4f}")
    print()
    print(f"  Detailed results: {out}")


if __name__ == "__main__":
    main()
