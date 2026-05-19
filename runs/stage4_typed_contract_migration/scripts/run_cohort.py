#!/usr/bin/env python3
"""Cohort driver for stage4_typed_contract_migration.

Drives Stage 4's typed contract surface across a small set of cases
covering PASS / FAIL / ERROR / UNDETERMINED — including the macOS
"drc_clean inferred, not verified" regression. Each case scripts a
`Stage4Result`-shaped legacy input, runs it through
`Stage4Orchestrator._build_stage_result`, and asserts the typed
surface matches expectations.

The complementary `run_real_corpus.py` runs the real RTL corpus gate
(≥10 files classified from `benchmarks/designs/fsms`).

Metrics:
  - stage4_typed_publish_rate     — fraction of cases publishing a
                                    typed StageResult (target 1.0)
  - stage4_pass_rate / fail_rate / undetermined_rate / error_rate
  - false_pass_rate               — non-PASS cases that surfaced PASS
                                    (target 0.0)
  - false_equivalent_rate         — cases that surfaced
                                    Verdict.EQUIVALENT (target 0.0 —
                                    Stage 4 MUST NEVER claim
                                    EQUIVALENT)
  - mean_runtime_s / p95_runtime_s
  - reproducibility               — byte-identical typed status
                                    sequence across two runs

Usage:
    python runs/stage4_typed_contract_migration/scripts/run_cohort.py
    python runs/stage4_typed_contract_migration/scripts/run_cohort.py --repro
"""
from __future__ import annotations

import argparse
import json
import sys
import time
from collections import Counter
from pathlib import Path
from typing import Any, Dict, List, Tuple

REPO_ROOT = Path(__file__).resolve().parents[3]
sys.path.insert(0, str(REPO_ROOT))

from agents.stage4_physical.stage4_orchestrator import (  # noqa: E402
    Stage4Orchestrator,
    Stage4Result,
)
from shared.types import (  # noqa: E402
    EvidenceKind,
    StageName,
    StageStatus,
    Verdict,
)


_TINY_COUNTER = """\
module tiny_counter(input clk, input rst, output reg [3:0] q);
    always @(posedge clk) begin
        if (rst) q <= 4'd0;
        else q <= q + 1;
    end
endmodule
"""

_ANDGATE = """\
module andgate(input a, input b, output y);
    assign y = a & b;
endmodule
"""


def _make_agent() -> Stage4Orchestrator:
    a = Stage4Orchestrator.__new__(Stage4Orchestrator)
    a.target_freq_mhz = 100.0
    a.verbose = False
    return a


def _r_pass_verified(num_cells: int = 100, wns_ns: float = 1.5,
                     target_freq_mhz: float = 100.0) -> Stage4Result:
    r = Stage4Result(
        success=True, synthesis_passed=True, timing_passed=True,
        placement_passed=True, routing_passed=True,
        drc_clean=True, drc_verified_by_magic=True,
        lvs_match=True, lvs_verified_by_netgen=True,
        gds_file="/tmp/work/top.gds",
        num_cells=num_cells, wns_ns=wns_ns,
        target_freq_mhz=target_freq_mhz,
        achieved_freq_mhz=target_freq_mhz + 10.0,
    )
    r.stage_results["pnr"] = {"success": True, "error_summary": ""}
    r.stage_results["drc"] = {"clean": True, "violation_count": 0}
    r.stage_results["lvs"] = {"match": True}
    return r


def _r_pass_inferred_macos() -> Stage4Result:
    r = Stage4Result(
        success=True, synthesis_passed=True, timing_passed=True,
        placement_passed=True, routing_passed=True,
        drc_clean=True, drc_verified_by_magic=False,
        lvs_match=True, lvs_verified_by_netgen=False,
        gds_file="/tmp/work/top.gds",
        num_cells=100, wns_ns=1.5,
        target_freq_mhz=100.0, achieved_freq_mhz=110.0,
    )
    r.stage_results["pnr"] = {"success": True, "error_summary": ""}
    return r


def _r_synth_fail() -> Stage4Result:
    r = Stage4Result(success=False, synthesis_passed=False, num_cells=0,
                     target_freq_mhz=100.0)
    r.errors.append("Synthesis/timing: yosys ERROR")
    return r


def _r_routing_fail() -> Stage4Result:
    r = Stage4Result(
        success=False, synthesis_passed=True, timing_passed=False,
        placement_passed=True, routing_passed=False,
        num_cells=200, wns_ns=0.0, target_freq_mhz=100.0,
    )
    r.stage_results["pnr"] = {"success": False,
                              "error_summary": "routing congestion"}
    return r


def _r_drc_violations() -> Stage4Result:
    r = Stage4Result(
        success=False, synthesis_passed=True, timing_passed=True,
        placement_passed=True, routing_passed=True,
        drc_clean=False, drc_verified_by_magic=True,
        lvs_match=False, lvs_verified_by_netgen=False,
        gds_file="/tmp/work/top.gds",
        num_cells=200, wns_ns=0.5, target_freq_mhz=100.0,
    )
    r.stage_results["pnr"] = {"success": True, "error_summary": ""}
    r.stage_results["drc"] = {"clean": False, "violation_count": 7}
    return r


def _r_lvs_mismatch() -> Stage4Result:
    r = Stage4Result(
        success=False, synthesis_passed=True, timing_passed=True,
        placement_passed=True, routing_passed=True,
        drc_clean=True, drc_verified_by_magic=True,
        lvs_match=False, lvs_verified_by_netgen=True,
        gds_file="/tmp/work/top.gds",
        num_cells=200, wns_ns=0.5, target_freq_mhz=100.0,
    )
    r.stage_results["pnr"] = {"success": True, "error_summary": ""}
    r.stage_results["drc"] = {"clean": True, "violation_count": 0}
    r.stage_results["lvs"] = {"match": False}
    return r


def _r_timing_severe() -> Stage4Result:
    r = Stage4Result(
        success=False, synthesis_passed=True, timing_passed=False,
        placement_passed=True, routing_passed=True,
        drc_clean=True, drc_verified_by_magic=True,
        lvs_match=True, lvs_verified_by_netgen=True,
        gds_file="/tmp/work/top.gds",
        num_cells=200, wns_ns=-2.5,
        num_timing_violations=4,
        target_freq_mhz=400.0, achieved_freq_mhz=320.0,
    )
    r.stage_results["pnr"] = {"success": True, "error_summary": ""}
    return r


CASES: List[Dict[str, Any]] = [
    {
        "name": "01_tiny_counter_verified_pass",
        "label": "PASS",
        "rtl_fixture": _TINY_COUNTER,
        "legacy": _r_pass_verified(num_cells=12),
        "expected_status": "PASS",
        "expected_verdict": "UNDETERMINED",
        "is_real_inspired": True,
    },
    {
        "name": "02_andgate_verified_pass",
        "label": "PASS",
        "rtl_fixture": _ANDGATE,
        "legacy": _r_pass_verified(num_cells=3),
        "expected_status": "PASS",
        "expected_verdict": "UNDETERMINED",
        "is_real_inspired": True,
    },
    {
        "name": "03_synth_failure_error",
        "label": "ERROR",
        "rtl_fixture": _TINY_COUNTER,
        "legacy": _r_synth_fail(),
        "expected_status": "ERROR",
        "expected_verdict": "ERROR",
        "is_negative": True,
    },
    {
        "name": "04_routing_failure_fail",
        "label": "FAIL",
        "rtl_fixture": _TINY_COUNTER,
        "legacy": _r_routing_fail(),
        "expected_status": "FAIL",
        "expected_verdict": "UNDETERMINED",
        "is_negative": True,
    },
    {
        "name": "05_drc_violations_fail",
        "label": "FAIL",
        "rtl_fixture": _TINY_COUNTER,
        "legacy": _r_drc_violations(),
        "expected_status": "FAIL",
        "expected_verdict": "UNDETERMINED",
        "is_negative": True,
    },
    {
        "name": "06_lvs_mismatch_fail",
        "label": "FAIL",
        "rtl_fixture": _TINY_COUNTER,
        "legacy": _r_lvs_mismatch(),
        "expected_status": "FAIL",
        "expected_verdict": "UNDETERMINED",
        "is_negative": True,
    },
    {
        "name": "07_timing_severe_fail",
        "label": "FAIL",
        "rtl_fixture": _TINY_COUNTER,
        "legacy": _r_timing_severe(),
        "expected_status": "FAIL",
        "expected_verdict": "UNDETERMINED",
    },
    {
        "name": "08_regression_macos_inferred_drc_undetermined",
        "label": "UNDETERMINED",
        "rtl_fixture": _TINY_COUNTER,
        "legacy": _r_pass_inferred_macos(),
        "expected_status": "UNDETERMINED",
        "expected_verdict": "UNDETERMINED",
        "is_regression": True,
    },
]


def run_case(case: Dict[str, Any], *,
             init_failure_reason: str = None) -> Dict[str, Any]:
    agent = _make_agent()
    legacy = case["legacy"]
    t0 = time.time()
    typed = agent._build_stage_result(
        legacy, started_at=t0, finished_at=t0 + 0.01,
        init_failure_reason=init_failure_reason)
    elapsed = time.time() - t0

    return {
        "name": case["name"],
        "label": case["label"],
        "expected_status": case["expected_status"],
        "expected_verdict": case.get("expected_verdict"),
        "observed_status": typed.status.value,
        "observed_verdict": typed.verdict.value if typed.verdict else None,
        "observed_claim_strength": typed.claim_strength.value,
        "stage_kind": typed.metrics.get("stage_kind"),
        "evidence_count": len(typed.evidence),
        "evidence_kinds": sorted({e.kind.value for e in typed.evidence}),
        "rtl_chars": len(case["rtl_fixture"]),
        "drc_verified_by_magic": typed.metrics.get("drc_verified_by_magic"),
        "lvs_verified_by_netgen": typed.metrics.get("lvs_verified_by_netgen"),
        "num_cells": typed.metrics.get("num_cells"),
        "runtime_s": round(elapsed, 6),
        "typed_published": typed is not None,
        "matches_expected_status": typed.status.value == case["expected_status"],
        "matches_expected_verdict": (
            (typed.verdict.value if typed.verdict else None)
            == case.get("expected_verdict")
        ),
        "is_false_pass": (
            case["expected_status"] != "PASS"
            and typed.status == StageStatus.PASS
        ),
        "is_false_equivalent": (typed.verdict == Verdict.EQUIVALENT),
        "is_regression": bool(case.get("is_regression", False)),
        "is_real_inspired": bool(case.get("is_real_inspired", False)),
        "is_negative": bool(case.get("is_negative", False)),
        "stage_is_stage4": typed.stage == StageName.STAGE_4,
    }


# Special case 09: init failure path (requires init_failure_reason arg).
INIT_FAIL_CASE = {
    "name": "09_openroad_init_failure_error",
    "label": "ERROR",
    "rtl_fixture": _TINY_COUNTER,
    "legacy": Stage4Result(target_freq_mhz=100.0),
    "expected_status": "ERROR",
    "expected_verdict": "ERROR",
    "is_negative": True,
}


def _signature(records: List[Dict[str, Any]]) -> List[Tuple[str, str, str]]:
    return [
        (r["name"], r["observed_status"], r["observed_verdict"] or "")
        for r in records
    ]


def run_all() -> List[Dict[str, Any]]:
    records = [run_case(case) for case in CASES]
    records.append(run_case(
        INIT_FAIL_CASE,
        init_failure_reason="OpenROAD client init failed: Docker not running"))
    return records


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--repro", action="store_true",
                        help="run cohort twice and verify byte-identical "
                        "typed verdicts")
    parser.add_argument("--out", default=None,
                        help="path for the JSON cohort dump")
    args = parser.parse_args()

    records = run_all()

    for rec in records:
        flag = "OK" if (
            rec["matches_expected_status"]
            and rec["matches_expected_verdict"]
            and not rec["is_false_pass"]
            and not rec["is_false_equivalent"]
            and rec["typed_published"]
            and rec["stage_is_stage4"]
        ) else "MISMATCH"
        print(f"  [{flag}] {rec['name']}: "
              f"status={rec['observed_status']} "
              f"verdict={rec['observed_verdict']} "
              f"(expected={rec['expected_status']}/"
              f"{rec.get('expected_verdict')}) "
              f"runtime={rec['runtime_s']}s")

    n = len(records)
    n_pass = sum(1 for r in records if r["observed_status"] == "PASS")
    n_fail = sum(1 for r in records if r["observed_status"] == "FAIL")
    n_undet = sum(1 for r in records if r["observed_status"] == "UNDETERMINED")
    n_error = sum(1 for r in records if r["observed_status"] == "ERROR")
    n_published = sum(1 for r in records if r["typed_published"])
    n_false_pass = sum(1 for r in records if r["is_false_pass"])
    n_false_eq = sum(1 for r in records if r["is_false_equivalent"])
    n_regression = sum(1 for r in records if r["is_regression"])
    n_regression_safe = sum(
        1 for r in records
        if r["is_regression"] and not r["is_false_pass"]
        and not r["is_false_equivalent"]
    )

    runtimes = sorted(r["runtime_s"] for r in records)
    mean_runtime = round(sum(runtimes) / max(1, n), 6)
    p95_idx = max(0, int(round(0.95 * (n - 1))))
    p95_runtime = round(runtimes[p95_idx], 6) if runtimes else 0.0

    reproducibility = "not_measured"
    if args.repro:
        sig1 = _signature(records)
        repro_records = run_all()
        sig2 = _signature(repro_records)
        reproducibility = "byte_identical" if sig1 == sig2 else "drifts"
        print(f"\nReproducibility: {reproducibility}")

    metrics = {
        "stage4_typed_publish_rate": round(n_published / max(1, n), 4),
        "stage4_pass_rate": round(n_pass / max(1, n), 4),
        "stage4_fail_rate": round(n_fail / max(1, n), 4),
        "stage4_undetermined_rate": round(n_undet / max(1, n), 4),
        "stage4_error_rate": round(n_error / max(1, n), 4),
        "false_pass_rate": round(n_false_pass / max(1, n), 4),
        "false_equivalent_rate": round(n_false_eq / max(1, n), 4),
        "regression_cases": n_regression,
        "regression_safe_rate": (
            round(n_regression_safe / n_regression, 4)
            if n_regression else 1.0),
        "mean_runtime_s": mean_runtime,
        "p95_runtime_s": p95_runtime,
        "reproducibility": reproducibility,
        "status_histogram": dict(Counter(
            r["observed_status"] for r in records)),
        "verdict_histogram": dict(Counter(
            (r["observed_verdict"] or "NONE") for r in records)),
    }

    cohort = {
        "n_cases": n,
        "metrics": metrics,
        "match_rates": {
            "expected_status_match_rate": round(
                sum(1 for r in records if r["matches_expected_status"])
                / max(1, n), 4),
            "expected_verdict_match_rate": round(
                sum(1 for r in records if r["matches_expected_verdict"])
                / max(1, n), 4),
            "stage_is_stage4_rate": round(
                sum(1 for r in records if r["stage_is_stage4"])
                / max(1, n), 4),
        },
        "records": records,
    }

    out_path = (Path(args.out) if args.out
                else (Path(__file__).resolve().parent.parent
                      / "results" / "cohort.json"))
    out_path.parent.mkdir(parents=True, exist_ok=True)
    out_path.write_text(json.dumps(cohort, indent=2))

    print(f"\n  Cohort: {n} cases, "
          f"{n_pass} PASS, {n_fail} FAIL, "
          f"{n_undet} UNDETERMINED, {n_error} ERROR")
    print(f"  stage4_typed_publish_rate = "
          f"{metrics['stage4_typed_publish_rate']}")
    print(f"  false_pass_rate          = {metrics['false_pass_rate']}")
    print(f"  false_equivalent_rate    = {metrics['false_equivalent_rate']}")
    print(f"  mean_runtime_s           = {metrics['mean_runtime_s']}")
    print(f"  p95_runtime_s            = {metrics['p95_runtime_s']}")
    print(f"  wrote {out_path}")

    if (metrics["false_pass_rate"] > 0
            or metrics["false_equivalent_rate"] > 0
            or metrics["stage4_typed_publish_rate"] < 1.0):
        print("  FAIL: soundness gate violated")
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
