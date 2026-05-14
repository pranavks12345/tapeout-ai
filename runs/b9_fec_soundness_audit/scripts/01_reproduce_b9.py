"""Reproduce B9 with the post-fix FEC. Save full Yosys logs for each method."""
import json, os, sys, time
from pathlib import Path

REPO = Path("/Users/pranavkumarsubha/startup_yc/rtl-autopilot")
sys.path.insert(0, str(REPO))
from shared.formal_equivalence import formal_equivalence_check  # noqa: E402

RTL = REPO / "runs/b9_fec_soundness_audit/rtl"
LOGS = REPO / "runs/b9_fec_soundness_audit/logs"
RESULTS = REPO / "runs/b9_fec_soundness_audit/results"

gold = (RTL / "pcpi_mul_gold.v").read_text()
gate = (RTL / "pcpi_mul_gate.v").read_text()

out = {}
for method in ("equiv", "miter", "auto"):
    print(f"\n── method={method} ──", flush=True)
    t0 = time.time()
    r = formal_equivalence_check(
        gold, gate,
        gold_module="picorv32_pcpi_mul", gate_module="picorv32_pcpi_mul",
        timeout_seconds=300,
        method=method,
    )
    dt = time.time() - t0
    print(f"  status={r.status.value} method={r.method.value} runtime={dt:.1f}s")
    print(f"  msg: {(r.message or '')[:200]}")
    if r.counterexample:
        cex = r.counterexample
        print(f"  cex inputs: {dict(list(cex.inputs.items())[:5])}")
        print(f"  cex raw_text[0:300]: {cex.raw_text[:300]!r}")
    # Write the full Yosys log
    log_path = LOGS / f"01_repro_{method}.yosys.log"
    log_path.write_text(r.yosys_log or "")
    script_path = LOGS / f"01_repro_{method}.yosys_script.ys"
    script_path.write_text(r.yosys_script or "")
    out[method] = {
        "status": r.status.value,
        "method": r.method.value,
        "runtime_s": round(dt, 2),
        "message": (r.message or "")[:500],
        "equivalent_points": r.equivalent_points,
        "total_points": r.total_points,
        "unresolved_points": r.unresolved_points,
        "has_counterexample": r.counterexample is not None,
        "cex_inputs": dict(r.counterexample.inputs) if r.counterexample else {},
        "cex_raw_text_excerpt": (r.counterexample.raw_text[:500] if r.counterexample else ""),
        "log_path": str(log_path),
        "script_path": str(script_path),
    }

with open(RESULTS / "01_reproduce_b9.json", "w") as f:
    json.dump(out, f, indent=2)
print(f"\nWrote {RESULTS}/01_reproduce_b9.json")
