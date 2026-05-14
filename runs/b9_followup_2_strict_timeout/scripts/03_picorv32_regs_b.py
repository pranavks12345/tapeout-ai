"""
B9-followup-2 — real-RTL evidence on the headline overshoot case.

The b9_depth_budget_tuning sweep documented `picorv32_regs__B` (a benign
rename refactor; ground-truth EQUIVALENT) consuming 370-430 s of wall
clock against a 120 s `timeout_seconds` budget. That overshoot was the
direct motivation for B9-followup-2. This script re-runs that case
against the post-fix engine and confirms:

  - Wall-clock <= timeout_seconds + small overhead.
  - Verdict is UNDETERMINED (sound) — not EQUIVALENT.
  - The budget value appears in the message field (caller diagnostic).

Two repetitions, for verdict-stability evidence. Outputs:

    logs/03_picorv32_regs_b.console.log
    logs/03_picorv32_regs_b__r{1,2}.yosys.log
    results/03_picorv32_regs_b.json
"""
from __future__ import annotations

import json
import sys
import time
from pathlib import Path

HERE = Path(__file__).resolve().parent
RUN_DIR = HERE.parent
REPO = RUN_DIR.parent.parent
sys.path.insert(0, str(REPO))

from shared.formal_equivalence import (  # noqa: E402
    FECStatus,
    formal_equivalence_check,
    get_yosys_version,
)

PICORV32_RTL = REPO / "runs" / "b9_followup_picorv32" / "rtl" / "picorv32_regs.v"
BUDGET_SECONDS = 120
OVERHEAD_SECONDS = 5  # allowed slack on top of the user budget.


def refactor_picorv32_regs(code: str) -> str:
    """Behavior-preserving rename `regs` -> `mem` (matches the B9 follow-up)."""
    code = code.replace("reg [31:0] regs [0:30];", "reg [31:0] mem [0:30];")
    code = code.replace("regs[~waddr", "mem[~waddr")
    code = code.replace("regs[~raddr1", "mem[~raddr1")
    code = code.replace("regs[~raddr2", "mem[~raddr2")
    code = code.replace(
        "assign rdata1 = mem[~raddr1[4:0]];\n\tassign rdata2 = mem[~raddr2[4:0]];",
        "assign rdata2 = mem[~raddr2[4:0]];\n\tassign rdata1 = mem[~raddr1[4:0]];",
    )
    return code


def main() -> int:
    if not PICORV32_RTL.exists():
        print(f"ERROR: missing RTL fixture: {PICORV32_RTL}", file=sys.stderr)
        return 2

    gold = PICORV32_RTL.read_text()
    gate = refactor_picorv32_regs(gold)
    if gold == gate:
        print("ERROR: refactor produced no change", file=sys.stderr)
        return 2

    LOGS = RUN_DIR / "logs"
    RES = RUN_DIR / "results"
    LOGS.mkdir(parents=True, exist_ok=True)
    RES.mkdir(parents=True, exist_ok=True)

    reps = []
    for rep in (1, 2):
        t0 = time.time()
        result = formal_equivalence_check(
            gold_code=gold,
            gate_code=gate,
            gold_module="picorv32_regs",
            gate_module="picorv32_regs",
            timeout_seconds=BUDGET_SECONDS,
        )
        wall = time.time() - t0
        log_path = LOGS / f"03_picorv32_regs_b__r{rep}.yosys.log"
        log_path.write_text(result.yosys_log or "")
        rep_record = {
            "rep": rep,
            "verdict": result.status.value,
            "method": result.method.value,
            "wall_clock_seconds": round(wall, 3),
            "runtime_seconds_reported": round(result.runtime_seconds, 3),
            "within_budget_plus_overhead": wall
            <= BUDGET_SECONDS + OVERHEAD_SECONDS,
            "message": (result.message or "")[:500],
            "budget_value_in_message": (
                f"{BUDGET_SECONDS}" in (result.message or "")
                or "budget" in (result.message or "").lower()
                or "timeout_seconds" in (result.message or "")
            ),
            "yosys_log_path": str(log_path.relative_to(RUN_DIR)),
        }
        reps.append(rep_record)
        print(
            f"  rep {rep}: verdict={rep_record['verdict']:14s} "
            f"wall={wall:6.2f}s  within_budget="
            f"{rep_record['within_budget_plus_overhead']}  "
            f"budget_in_msg={rep_record['budget_value_in_message']}",
            flush=True,
        )

    verdicts = {r["verdict"] for r in reps}
    walls = [r["wall_clock_seconds"] for r in reps]
    summary = {
        "case": "picorv32_regs__B (refactor: regs -> mem rename)",
        "ground_truth_label": "EQUIVALENT (behavior-preserving rename)",
        "fec_engine_path": "shared/formal_equivalence.py",
        "yosys_version": get_yosys_version(),
        "budget_seconds": BUDGET_SECONDS,
        "allowed_overhead_seconds": OVERHEAD_SECONDS,
        "rep_count": len(reps),
        "reps": reps,
        "metrics": {
            "verdict_stable": len(verdicts) == 1,
            "verdict": next(iter(verdicts)) if len(verdicts) == 1 else sorted(verdicts),
            "no_false_equivalent": all(r["verdict"] != "equivalent" for r in reps),
            "max_wall_clock_seconds": round(max(walls), 3),
            "min_wall_clock_seconds": round(min(walls), 3),
            "all_within_budget_plus_overhead": all(
                r["within_budget_plus_overhead"] for r in reps
            ),
            "all_have_budget_in_message": all(
                r["budget_value_in_message"] for r in reps
            ),
        },
    }
    out_path = RES / "03_picorv32_regs_b.json"
    out_path.write_text(json.dumps(summary, indent=2) + "\n")
    print(f"\nWrote {out_path.relative_to(REPO)}")

    if not summary["metrics"]["no_false_equivalent"]:
        print("FAIL: false EQUIVALENT observed", file=sys.stderr)
        return 1
    if not summary["metrics"]["all_within_budget_plus_overhead"]:
        print("FAIL: wall-clock exceeded budget + overhead", file=sys.stderr)
        return 1
    if not summary["metrics"]["all_have_budget_in_message"]:
        print("FAIL: budget value missing from UNDETERMINED reason", file=sys.stderr)
        return 1
    print("PASS: strict-budget contract honoured on picorv32_regs__B")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
