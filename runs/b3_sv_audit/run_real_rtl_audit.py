"""
B3 SV audit — real-RTL audit.

Iterate over real SV targets present in the repo, and for each:
  1. classify constructs used (dialect_detector)
  2. attempt Yosys-native -sv parse alone (no FEC)
  3. report PASS / WARN / FAIL with first error or warning line

This is a parsing-only audit — we do NOT attempt formal equivalence
on real designs in B3 (B3B work). Purpose is to bound how far the
current SV path can go without sv2v / yosys-slang.
"""
import csv
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent.parent
sys.path.insert(0, str(ROOT))

from foundation.dialect_detector import detect_dialect_file, HDLDialect

OUT = Path(__file__).resolve().parent / "artifacts" / "real_rtl_targets.csv"
OUT.parent.mkdir(parents=True, exist_ok=True)

# Real SV targets in the repo: 5 FSM benchmarks + ibex selected RTL files
# (limit ibex to a handful — the goal is sampling, not exhaustive run)
TARGETS = []

for fsm_sv in sorted((ROOT / "benchmarks" / "designs" / "fsms").glob("FSM*/example*.sv")):
    TARGETS.append(("fsm_benchmark", fsm_sv))

ibex_rtl = ROOT / "benchmarks" / "designs" / "ibex" / "rtl"
if ibex_rtl.exists():
    # Pick a representative sample of ibex modules
    pick = [
        "ibex_alu.sv",
        "ibex_compressed_decoder.sv",
        "ibex_branch_predict.sv",
        "ibex_register_file_ff.sv",
        "ibex_decoder.sv",
    ]
    for name in pick:
        p = ibex_rtl / name
        if p.exists():
            TARGETS.append(("ibex_rtl", p))


def try_yosys_sv_parse(path: Path) -> tuple[str, str]:
    """Return (verdict, first_diagnostic)."""
    script = f"read_verilog -sv {path}\nhierarchy -check\nproc\nopt_clean"
    try:
        p = subprocess.run(["yosys", "-q", "-p", script],
                           capture_output=True, text=True, timeout=120)
    except subprocess.TimeoutExpired:
        return "TIMEOUT", "yosys exceeded 120s"
    combined = (p.stdout or "") + "\n" + (p.stderr or "")
    if p.returncode == 0:
        if "Warning" in combined:
            first_w = [l for l in combined.splitlines() if "Warning" in l]
            return "WARN", first_w[0][:240] if first_w else ""
        return "PASS", ""
    first_err = [l for l in combined.splitlines() if "ERROR" in l or "error" in l.lower()]
    diag = first_err[0][:240] if first_err else combined[-240:]
    return "FAIL", diag


def main():
    rows = []
    print("Auditing real SV targets ...")
    for category, path in TARGETS:
        rel = path.relative_to(ROOT)
        report = detect_dialect_file(path)
        verdict, diag = try_yosys_sv_parse(path)
        # cap feature list to 6 names
        feats = ",".join(sorted(report.sv_features)[:6])
        rows.append({
            "category": category,
            "path": str(rel),
            "dialect": report.dialect.value,
            "sv_features": feats,
            "line_count": report.line_count,
            "yosys_sv_parse": verdict,
            "diagnostic": diag.replace(",", ";"),
        })
        print(f"  [{category}] {rel}  dialect={report.dialect.value}  parse={verdict}")

    fields = ["category", "path", "dialect", "sv_features", "line_count",
              "yosys_sv_parse", "diagnostic"]
    with OUT.open("w", newline="") as f:
        w = csv.DictWriter(f, fieldnames=fields)
        w.writeheader()
        w.writerows(rows)
    print(f"\nWrote {OUT}")

    total = len(rows)
    pass_n = sum(1 for r in rows if r["yosys_sv_parse"] == "PASS")
    warn_n = sum(1 for r in rows if r["yosys_sv_parse"] == "WARN")
    fail_n = sum(1 for r in rows if r["yosys_sv_parse"] == "FAIL")
    timeout_n = sum(1 for r in rows if r["yosys_sv_parse"] == "TIMEOUT")
    print(f"Summary: {pass_n}/{total} PASS  {warn_n}/{total} WARN  "
          f"{fail_n}/{total} FAIL  {timeout_n}/{total} TIMEOUT")


if __name__ == "__main__":
    main()
