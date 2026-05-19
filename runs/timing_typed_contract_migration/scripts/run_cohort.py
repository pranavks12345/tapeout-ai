#!/usr/bin/env python3
"""Cohort driver for timing_typed_contract_migration.

Drives Timing's typed contract surface across a small set of cases
covering PASS / FAIL / ERROR paths AND the regression hole this
migration closes (WNS=0 + setup_violations>0 MUST surface FAIL even
though the legacy `timing_passed` property says True). Each case
scripts a `TimingResult`-shaped legacy input, runs it through
`TimingAgent._build_stage_result`, and asserts the typed surface
matches expectations.

Computes the metrics required by the task prompt:

  - timing_typed_publish_rate    — fraction of cases that publish a
                                   typed StageResult (target 1.0)
  - timing_pass_rate / timing_fail_rate / timing_error_rate
  - false_pass_rate              — labeled non-PASS cases that
                                   surfaced PASS (target 0.0)
  - false_equivalent_rate        — any case that surfaced
                                   Verdict.EQUIVALENT
                                   (target 0.0 — Timing MUST NEVER
                                   claim EQUIVALENT)
  - mean_runtime_s / p95_runtime_s
  - reproducibility              — byte-identical typed status sequence
                                   across two runs

Usage:
    python runs/timing_typed_contract_migration/scripts/run_cohort.py
    python runs/timing_typed_contract_migration/scripts/run_cohort.py --repro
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

from agents.timing.timing_agent import (  # noqa: E402
    TimingAgent,
    TimingResult,
)
from shared.types import (  # noqa: E402
    EvidenceKind,
    StageName,
    StageStatus,
    Verdict,
)


# Real-RTL fixtures used in cohort case construction (so each case
# carries genuine RTL through the typed surface — not opaque blobs).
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


def _pass_result(*, wns_ns: float = 1.234, num_cells: int = 24,
                 target_freq_mhz: float = 100.0,
                 num_dff: int = 4,
                 num_setup_violations: int = 0,
                 sta_log: str = "Path Type: max\n... slack (MET)") -> TimingResult:
    return TimingResult(
        success=True, docker_available=True,
        synthesis_passed=True, sta_ran=True,
        num_cells=num_cells, num_dff=num_dff,
        num_wires=num_cells * 2,
        wns_ns=wns_ns, tns_ns=0.0, whs_ns=0.5,
        num_setup_violations=num_setup_violations,
        target_freq_mhz=target_freq_mhz,
        achieved_freq_mhz=target_freq_mhz + 12.3,
        clock_period_ns=1000.0 / target_freq_mhz,
        clock_name="clk", clock_detected=True,
        netlist_path="/tmp/synth.v",
        sdc_path="/tmp/constraints.sdc",
        sta_log=sta_log,
    )


def _fail_result(*, wns_ns: float = -2.5,
                 num_setup_violations: int = 4,
                 target_freq_mhz: float = 400.0) -> TimingResult:
    return TimingResult(
        success=False, docker_available=True,
        synthesis_passed=True, sta_ran=True,
        num_cells=180, num_dff=24,
        wns_ns=wns_ns, tns_ns=-12.4,
        num_setup_violations=num_setup_violations,
        target_freq_mhz=target_freq_mhz,
        achieved_freq_mhz=target_freq_mhz * 0.8,
        clock_period_ns=1000.0 / target_freq_mhz,
        clock_name="clk", clock_detected=True,
        netlist_path="/tmp/synth.v",
        sdc_path="/tmp/constraints.sdc",
        sta_log="Path Type: max\n... -2.500 slack (VIOLATED)",
    )


def _docker_missing_result() -> TimingResult:
    r = TimingResult(
        success=False, docker_available=False,
        target_freq_mhz=100.0, clock_period_ns=10.0, clock_name="clk",
    )
    r.errors.append("Docker not available or image not pulled")
    return r


def _liberty_missing_result() -> TimingResult:
    r = TimingResult(
        success=False, docker_available=True,
        target_freq_mhz=100.0, clock_period_ns=10.0, clock_name="clk",
    )
    r.errors.append("Liberty file not found: /pdk/sky130A/.../*.lib")
    return r


def _synth_failed_result() -> TimingResult:
    r = TimingResult(
        success=False, docker_available=True,
        synthesis_passed=False, sta_ran=False,
        target_freq_mhz=100.0, clock_period_ns=10.0, clock_name="clk",
    )
    r.errors.append("Yosys: ERROR: Module 'top' not found")
    return r


def _sta_crashed_result() -> TimingResult:
    r = TimingResult(
        success=False, docker_available=True,
        synthesis_passed=True, sta_ran=False,
        num_cells=10, target_freq_mhz=100.0,
        clock_period_ns=10.0, clock_name="clk",
        netlist_path="/tmp/synth.v",
    )
    r.errors.append("OpenSTA failed: parse error")
    return r


def _agent_exception_result() -> TimingResult:
    r = TimingResult(
        success=False, docker_available=True,
        synthesis_passed=True, sta_ran=False,
        target_freq_mhz=100.0, clock_period_ns=10.0, clock_name="clk",
    )
    r.errors.append("Timing agent error: KeyError 'clk_pll'")
    return r


def _regression_wns_zero_with_violations() -> TimingResult:
    """Regression case: WNS=0 with setup_violations>0.

    Legacy `TimingResult.timing_passed` returns True for `wns_ns >= 0`.
    Typed surface MUST surface FAIL because num_setup_violations > 0.
    The CLAUDE.md §2 reality-check pin: "Timing reports WNS=0
    freq=100MHz pass=True on FSMs even when Stage 4 disagrees."
    """
    r = _pass_result(wns_ns=0.0)
    r.num_setup_violations = 1
    return r


CASES: List[Dict[str, Any]] = [
    {
        "name": "01_tiny_counter_timing_pass",
        "label": "PASS",
        "rtl_fixture": _TINY_COUNTER,
        "legacy": _pass_result(wns_ns=2.5, num_cells=12, num_dff=4),
        "expected_status": "PASS",
        "expected_verdict": "UNDETERMINED",
        "is_real_inspired": True,
    },
    {
        "name": "02_andgate_timing_pass",
        "label": "PASS",
        "rtl_fixture": _ANDGATE,
        "legacy": _pass_result(wns_ns=8.0, num_cells=3, num_dff=0),
        "expected_status": "PASS",
        "expected_verdict": "UNDETERMINED",
        "is_real_inspired": True,
    },
    {
        "name": "03_wns_negative_fail",
        "label": "FAIL",
        "rtl_fixture": _TINY_COUNTER,
        "legacy": _fail_result(),
        "expected_status": "FAIL",
        "expected_verdict": "UNDETERMINED",
        "is_negative": True,
    },
    {
        "name": "04_docker_missing_error",
        "label": "ERROR",
        "rtl_fixture": _TINY_COUNTER,
        "legacy": _docker_missing_result(),
        "expected_status": "ERROR",
        "expected_verdict": "ERROR",
        "is_negative": True,
    },
    {
        "name": "05_liberty_missing_error",
        "label": "ERROR",
        "rtl_fixture": _TINY_COUNTER,
        "legacy": _liberty_missing_result(),
        "expected_status": "ERROR",
        "expected_verdict": "ERROR",
    },
    {
        "name": "06_synth_failed_error",
        "label": "ERROR",
        "rtl_fixture": _TINY_COUNTER,
        "legacy": _synth_failed_result(),
        "expected_status": "ERROR",
        "expected_verdict": "ERROR",
        "is_negative": True,
    },
    {
        "name": "07_sta_crashed_error",
        "label": "ERROR",
        "rtl_fixture": _TINY_COUNTER,
        "legacy": _sta_crashed_result(),
        "expected_status": "ERROR",
        "expected_verdict": "ERROR",
    },
    {
        "name": "08_agent_exception_error",
        "label": "ERROR",
        "rtl_fixture": _TINY_COUNTER,
        "legacy": _agent_exception_result(),
        "expected_status": "ERROR",
        "expected_verdict": "ERROR",
    },
    {
        "name": "09_regression_wns_zero_with_violations_fail",
        "label": "FAIL",
        "rtl_fixture": _TINY_COUNTER,
        "legacy": _regression_wns_zero_with_violations(),
        "expected_status": "FAIL",
        "expected_verdict": "UNDETERMINED",
        "is_regression": True,
    },
]


def _make_agent() -> TimingAgent:
    a = TimingAgent.__new__(TimingAgent)
    a.docker_image = TimingAgent.DOCKER_IMAGE
    a.timeout = 30
    a.verbose = False
    return a


def run_case(case: Dict[str, Any]) -> Dict[str, Any]:
    agent = _make_agent()
    legacy = case["legacy"]
    t0 = time.time()
    typed = agent._build_stage_result(
        legacy, started_at=t0, finished_at=t0 + 0.01)
    elapsed = time.time() - t0

    has_log_evidence = any(
        e.kind == EvidenceKind.LOG for e in typed.evidence)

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
        "has_log_evidence": has_log_evidence,
        "rtl_chars": len(case["rtl_fixture"]),
        "wns_ns": typed.metrics.get("wns_ns"),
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
        "stage_is_orchestrator": typed.stage == StageName.ORCHESTRATOR,
    }


def _signature(records: List[Dict[str, Any]]) -> List[Tuple[str, str, str]]:
    return [
        (r["name"], r["observed_status"], r["observed_verdict"] or "")
        for r in records
    ]


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--repro", action="store_true",
                        help="run cohort twice and verify byte-identical "
                        "typed verdicts")
    parser.add_argument("--out", default=None,
                        help="path for the JSON cohort dump")
    args = parser.parse_args()

    records: List[Dict[str, Any]] = []
    for case in CASES:
        rec = run_case(case)
        records.append(rec)
        flag = "OK" if (
            rec["matches_expected_status"]
            and rec["matches_expected_verdict"]
            and not rec["is_false_pass"]
            and not rec["is_false_equivalent"]
            and rec["typed_published"]
            and rec["stage_kind"] == "TIMING"
            and rec["stage_is_orchestrator"]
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
        repro_records = [run_case(case) for case in CASES]
        sig2 = _signature(repro_records)
        reproducibility = "byte_identical" if sig1 == sig2 else "drifts"
        print(f"\nReproducibility: {reproducibility}")
        if sig1 != sig2:
            print("  sig1:", sig1)
            print("  sig2:", sig2)

    metrics = {
        "timing_typed_publish_rate": round(n_published / max(1, n), 4),
        "timing_pass_rate": round(n_pass / max(1, n), 4),
        "timing_fail_rate": round(n_fail / max(1, n), 4),
        "timing_undetermined_rate": round(n_undet / max(1, n), 4),
        "timing_error_rate": round(n_error / max(1, n), 4),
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
            "stage_kind_is_timing_rate": round(
                sum(1 for r in records if r["stage_kind"] == "TIMING")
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
    print(f"  timing_typed_publish_rate = "
          f"{metrics['timing_typed_publish_rate']}")
    print(f"  false_pass_rate          = {metrics['false_pass_rate']}")
    print(f"  false_equivalent_rate    = {metrics['false_equivalent_rate']}")
    print(f"  mean_runtime_s           = {metrics['mean_runtime_s']}")
    print(f"  p95_runtime_s            = {metrics['p95_runtime_s']}")
    print(f"  wrote {out_path}")

    if (metrics["false_pass_rate"] > 0
            or metrics["false_equivalent_rate"] > 0
            or metrics["timing_typed_publish_rate"] < 1.0):
        print("  FAIL: soundness gate violated")
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
