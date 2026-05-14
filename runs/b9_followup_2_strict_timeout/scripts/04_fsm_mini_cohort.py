"""
B9-followup-2 — FSM mini-cohort soundness + strict-budget evidence.

Runs identity and a benign behavior-changing mutation against four real
FSM designs from benchmarks/designs/fsms/. Tests two contracts under
the post-fix engine:

  1. SOUNDNESS — `false_equivalent_rate = 0`. A mutated FSM must never
     be classified as EQUIVALENT.
  2. STRICT BUDGET — every per-case wall-clock <= timeout_seconds plus
     a small fixed overhead. This is the contract the B9-followup-2
     fix introduces; it must hold whenever both engines (equiv + miter)
     run on a single FEC call.

Outputs:
    logs/04_fsm_mini_cohort.console.log
    results/04_fsm_mini_cohort.json
"""
from __future__ import annotations

import json
import re
import statistics
import sys
import time
from pathlib import Path
from typing import Callable, Optional

HERE = Path(__file__).resolve().parent
RUN_DIR = HERE.parent
REPO = RUN_DIR.parent.parent
sys.path.insert(0, str(REPO))

from shared.formal_equivalence import (  # noqa: E402
    FECStatus,
    formal_equivalence_check,
    get_yosys_version,
)

BUDGET_SECONDS = 30
OVERHEAD_SECONDS = 3

# Four FSM designs, all single-module synthesizable Verilog-2001.
CASES = [
    {
        "fsm_id": "FSM1",
        "path": REPO / "benchmarks" / "designs" / "fsms" / "FSM1" / "2012_q2b.v",
        "module": "top_module",
    },
    {
        "fsm_id": "FSM4",
        "path": REPO / "benchmarks" / "designs" / "fsms" / "FSM4" / "2013_q2bfsm.v",
        "module": "top_module",
    },
    {
        "fsm_id": "FSM14",
        "path": REPO / "benchmarks" / "designs" / "fsms" / "FSM14" / "bit_diff_fsmd_2p_3.v",
        "module": "bit_diff_fsmd_2p_3",
    },
    {
        "fsm_id": "FSM18",
        "path": REPO / "benchmarks" / "designs" / "fsms" / "FSM18" / "bit_diff_fsmd_4p.v",
        "module": "bit_diff_fsmd_4p",
    },
]


def _flip_first_blocking_eq(code: str) -> Optional[str]:
    """Flip the polarity of the first `if (xxx == N)` we find, producing
    a behaviour-changing mutation that is detectable by either flow."""
    m = re.search(r"==\s*([0-9]+)", code)
    if not m:
        return None
    pos = m.start()
    # Replace `== N` with `!= N` once.
    return code[:pos] + "!=" + code[pos + 2 :]


def _flip_first_assignment(code: str) -> Optional[str]:
    """Fallback: replace the first `<= 1'b0` with `<= 1'b1` (or vice
    versa). Many FSM coding styles use this pattern."""
    for pat, repl in [
        ("<= 1'b0", "<= 1'b1"),
        ("<= 1'b1", "<= 1'b0"),
        ("<= 0;", "<= 1;"),
        ("= 1'b0", "= 1'b1"),
    ]:
        if pat in code:
            return code.replace(pat, repl, 1)
    return None


def _mutate(code: str) -> Optional[str]:
    for fn in (_flip_first_blocking_eq, _flip_first_assignment):
        out = fn(code)
        if out and out != code:
            return out
    return None


def _run(case: dict, mutation: bool) -> dict:
    src = case["path"].read_text()
    if mutation:
        gate = _mutate(src)
        if gate is None:
            return {
                "case_id": f"{case['fsm_id']}__mutation",
                "skipped": "no_mutation_pattern_matched",
            }
        gold = src
    else:
        gold = src
        gate = src

    t0 = time.time()
    result = formal_equivalence_check(
        gold_code=gold,
        gate_code=gate,
        gold_module=case["module"],
        gate_module=case["module"],
        timeout_seconds=BUDGET_SECONDS,
    )
    wall = time.time() - t0
    return {
        "case_id": f"{case['fsm_id']}__{'mutation' if mutation else 'identity'}",
        "fsm_id": case["fsm_id"],
        "module": case["module"],
        "kind": "mutation" if mutation else "identity",
        "expected_verdict_class": "not_equivalent_or_undetermined" if mutation else "equivalent_or_undetermined",
        "verdict": result.status.value,
        "method": result.method.value,
        "wall_clock_seconds": round(wall, 3),
        "runtime_seconds_reported": round(result.runtime_seconds, 3),
        "within_budget_plus_overhead": wall <= BUDGET_SECONDS + OVERHEAD_SECONDS,
        "message": (result.message or "")[:300],
    }


def main() -> int:
    records = []
    for case in CASES:
        if not case["path"].exists():
            print(f"  SKIP missing fixture: {case['path']}", file=sys.stderr)
            continue
        for is_mut in (False, True):
            rec = _run(case, is_mut)
            if "skipped" in rec:
                print(f"  SKIP {rec['case_id']}: {rec['skipped']}", flush=True)
            else:
                print(
                    f"  {rec['case_id']:30s} verdict={rec['verdict']:14s} "
                    f"wall={rec['wall_clock_seconds']:5.2f}s  "
                    f"within_budget={rec['within_budget_plus_overhead']}",
                    flush=True,
                )
            records.append(rec)

    # Filter to actual FEC invocations.
    runs = [r for r in records if "verdict" in r]
    if not runs:
        print("ERROR: no successful FEC runs", file=sys.stderr)
        return 1

    mutations = [r for r in runs if r["kind"] == "mutation"]
    identities = [r for r in runs if r["kind"] == "identity"]
    walls = [r["wall_clock_seconds"] for r in runs]

    false_eq_count = sum(1 for r in mutations if r["verdict"] == "equivalent")
    false_neq_count = sum(1 for r in identities if r["verdict"] == "not_equivalent")
    timeout_count = sum(
        1 for r in runs
        if "timeout" in (r["message"] or "").lower()
        or "did not finish" in (r["message"] or "").lower()
        or "budget" in (r["message"] or "").lower()
    )
    undetermined_count = sum(1 for r in runs if r["verdict"] == "undetermined")

    p95 = sorted(walls)[max(0, int(round(0.95 * (len(walls) - 1))))]
    metrics = {
        "case_count": len(runs),
        "false_equivalent_count": false_eq_count,
        "false_equivalent_rate": round(false_eq_count / max(1, len(mutations)), 4),
        "false_not_equivalent_count": false_neq_count,
        "false_not_equivalent_rate": round(false_neq_count / max(1, len(identities)), 4),
        "undetermined_count": undetermined_count,
        "undetermined_rate": round(undetermined_count / len(runs), 4),
        "timeout_count": timeout_count,
        "timeout_rate": round(timeout_count / len(runs), 4),
        "mean_runtime_s": round(statistics.fmean(walls), 3),
        "p95_runtime_s": round(p95, 3),
        "all_within_budget_plus_overhead": all(r["within_budget_plus_overhead"] for r in runs),
        "max_wall_clock_seconds": round(max(walls), 3),
        "cex_extraction_success_rate": None,  # not exercised in this mini cohort
        "repair_success_rate": None,
    }
    summary = {
        "eval_name": "b9_followup_2_strict_timeout__fsm_mini_cohort",
        "yosys_version": get_yosys_version(),
        "budget_seconds": BUDGET_SECONDS,
        "allowed_overhead_seconds": OVERHEAD_SECONDS,
        "records": records,
        "metrics": metrics,
    }
    RES = RUN_DIR / "results"
    RES.mkdir(parents=True, exist_ok=True)
    (RES / "04_fsm_mini_cohort.json").write_text(json.dumps(summary, indent=2) + "\n")

    print("\nmetrics:", json.dumps(metrics, indent=2))
    if metrics["false_equivalent_count"] != 0:
        print("FAIL: non-zero false_equivalent_count", file=sys.stderr)
        return 1
    if not metrics["all_within_budget_plus_overhead"]:
        print("FAIL: a case overran the wall-clock budget", file=sys.stderr)
        return 1
    print("PASS: FSM mini-cohort sound and within budget")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
