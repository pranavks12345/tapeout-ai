#!/usr/bin/env python3
"""Cohort driver for stage2_typed_contract_migration.

Drives Stage 2's typed contract surface across a small set of cases
covering PASS / UNDETERMINED / ERROR paths AND the regression hole
that the migration closes (compile-clean + 0% coverage MUST NOT
surface PASS). Each case scripts a `Stage2Result`-shaped legacy
input, runs it through `Stage2Orchestrator._build_stage_result`, and
asserts the typed surface matches expectations.

Computes the metrics required by the task prompt:

  - stage2_typed_publish_rate    — fraction of cases that publish a
                                   typed StageResult (target 1.0)
  - stage2_pass_rate / fail_rate / undetermined_rate / error_rate
  - false_pass_rate              — labeled non-PASS cases that surfaced PASS
                                   (target 0.0 — the regression closer)
  - mean_runtime_s / p95_runtime_s
  - reproducibility              — byte-identical typed status sequence
                                   across two runs

Usage:
    python runs/stage2_typed_contract_migration/scripts/run_cohort.py
    python runs/stage2_typed_contract_migration/scripts/run_cohort.py --repro
"""
from __future__ import annotations

import argparse
import json
import sys
import time
from collections import Counter
from pathlib import Path
from typing import Any, Dict, List, Optional, Tuple

REPO_ROOT = Path(__file__).resolve().parents[3]
sys.path.insert(0, str(REPO_ROOT))

from agents.stage2_verification.coverage_agent import CoverageResult  # noqa: E402
from agents.stage2_verification.simulation_agent import (  # noqa: E402
    CoverageData,
    SimulationResult,
)
from agents.stage2_verification.stage2_orchestrator import (  # noqa: E402
    Stage2Orchestrator,
    Stage2Result,
)
from shared.types import (  # noqa: E402
    EvidenceKind,
    StageName,
    StageStatus,
    Verdict,
)


def _coverage(overall: float) -> CoverageResult:
    cd = CoverageData(
        signal_toggle=overall,
        signals_total=10,
        signals_toggled=int(round(overall * 10)),
        line_coverage=overall,
        lines_total=20,
        lines_covered=int(round(overall * 20)),
        overall=overall,
    )
    return CoverageResult(coverage_data=cd)


def _sim(compile_ok: bool = True) -> SimulationResult:
    return SimulationResult(
        success=True,
        compile_ok=compile_ok,
        runtime_seconds=0.1,
        tests_total=1,
        tests_passed=1 if compile_ok else 0,
        tests_failed=0 if compile_ok else 1,
        vcd_file=None,
    )


CASES: List[Dict[str, Any]] = [
    {
        "name": "01_tiny_counter_pass_full_coverage",
        "label": "PASS",
        "legacy": dict(
            success=True,
            testbench_code="module tb; initial $finish; endmodule",
            simulation=_sim(True),
            coverage=_coverage(0.85),
            iterations=2,
        ),
        "expected_status": "PASS",
    },
    {
        "name": "02_andgate_pass_minimal_coverage",
        "label": "PASS",
        "legacy": dict(
            success=True,
            testbench_code="module tb; initial $finish; endmodule",
            simulation=_sim(True),
            coverage=_coverage(0.42),
            iterations=1,
        ),
        "expected_status": "PASS",
    },
    {
        "name": "03_regression_zero_coverage_undetermined",
        "label": "UNDETERMINED",
        "legacy": dict(
            success=True,                       # legacy says success
            testbench_code="module tb; initial $finish; endmodule",
            simulation=_sim(True),
            coverage=_coverage(0.0),            # but no signals toggled
            iterations=1,
        ),
        "expected_status": "UNDETERMINED",
        "is_regression": True,
    },
    {
        "name": "04_no_coverage_object_undetermined",
        "label": "UNDETERMINED",
        "legacy": dict(
            success=True,
            testbench_code="",
            simulation=None,
            coverage=None,
        ),
        "expected_status": "UNDETERMINED",
    },
    {
        "name": "05_testbench_compile_failure_error",
        "label": "ERROR",
        "legacy": dict(
            success=False,
            testbench_code="garbage that does not compile",
            simulation=None,
            coverage=None,
            errors=["Testbench: compile_check failed: syntax error"],
        ),
        "expected_status": "ERROR",
    },
    {
        "name": "06_simulation_exception_error",
        "label": "ERROR",
        "legacy": dict(
            success=False,
            testbench_code="module tb; initial $finish; endmodule",
            simulation=None,
            coverage=None,
            errors=["Simulation: iverilog timed out after 30s"],
        ),
        "expected_status": "ERROR",
    },
    {
        "name": "07_coverage_just_below_floor_undetermined",
        "label": "UNDETERMINED",
        "legacy": dict(
            success=True,
            testbench_code="module tb; initial $finish; endmodule",
            simulation=_sim(True),
            coverage=_coverage(0.005),  # below 0.01 floor
            iterations=1,
        ),
        "expected_status": "UNDETERMINED",
    },
    {
        "name": "08_coverage_at_floor_pass",
        "label": "PASS",
        "legacy": dict(
            success=True,
            testbench_code="module tb; initial $finish; endmodule",
            simulation=_sim(True),
            coverage=_coverage(0.01),  # exactly at floor
            iterations=1,
        ),
        "expected_status": "PASS",
    },
]


def run_case(case: Dict[str, Any]) -> Dict[str, Any]:
    orch = Stage2Orchestrator.__new__(Stage2Orchestrator)
    legacy = Stage2Result(**case["legacy"])
    t0 = time.time()
    typed = orch._build_stage_result(legacy, started_at=t0, finished_at=t0 + 0.01)
    elapsed = time.time() - t0

    return {
        "name": case["name"],
        "label": case["label"],
        "expected_status": case["expected_status"],
        "observed_status": typed.status.value,
        "observed_verdict": typed.verdict.value if typed.verdict else None,
        "observed_claim_strength": typed.claim_strength.value,
        "evidence_count": len(typed.evidence),
        "evidence_kinds": sorted({e.kind.value for e in typed.evidence}),
        "coverage_overall": typed.metrics.get("coverage_overall"),
        "runtime_s": round(elapsed, 6),
        "typed_published": typed is not None,
        "matches_expected": typed.status.value == case["expected_status"],
        "is_false_pass": (
            case["expected_status"] != "PASS"
            and typed.status == StageStatus.PASS
        ),
        "is_false_equivalent": typed.verdict == Verdict.EQUIVALENT,
        "is_regression": bool(case.get("is_regression", False)),
        "stage_is_stage2": typed.stage == StageName.STAGE_2,
    }


def _signature(records: List[Dict[str, Any]]) -> List[Tuple[str, str, str]]:
    return [
        (r["name"], r["observed_status"], r["observed_verdict"] or "")
        for r in records
    ]


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--repro", action="store_true",
                        help="run cohort twice and verify byte-identical typed verdicts")
    parser.add_argument("--out", default=None,
                        help="path for the JSON cohort dump")
    args = parser.parse_args()

    records: List[Dict[str, Any]] = []
    for case in CASES:
        rec = run_case(case)
        records.append(rec)
        flag = "OK" if (
            rec["matches_expected"]
            and not rec["is_false_pass"]
            and not rec["is_false_equivalent"]
            and rec["typed_published"]
            and rec["stage_is_stage2"]
        ) else "MISMATCH"
        print(f"  [{flag}] {rec['name']}: "
              f"status={rec['observed_status']} "
              f"(expected={rec['expected_status']}) "
              f"cov={rec['coverage_overall']} "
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
        "stage2_typed_publish_rate": round(n_published / max(1, n), 4),
        "stage2_pass_rate": round(n_pass / max(1, n), 4),
        "stage2_fail_rate": round(n_fail / max(1, n), 4),
        "stage2_undetermined_rate": round(n_undet / max(1, n), 4),
        "stage2_error_rate": round(n_error / max(1, n), 4),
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
    }

    cohort = {
        "n_cases": n,
        "metrics": metrics,
        "match_rates": {
            "expected_status_match_rate": round(
                sum(1 for r in records if r["matches_expected"]) / max(1, n),
                4),
            "stage_field_is_stage2_rate": round(
                sum(1 for r in records if r["stage_is_stage2"]) / max(1, n),
                4),
        },
        "cases": records,
    }

    out_path = Path(args.out) if args.out else (
        REPO_ROOT / "runs" / "stage2_typed_contract_migration"
                / "results" / "cohort.json"
    )
    out_path.parent.mkdir(parents=True, exist_ok=True)
    out_path.write_text(json.dumps(cohort, indent=2, sort_keys=True))

    print()
    print(json.dumps(metrics, indent=2, sort_keys=True))
    print(f"\nWrote: {out_path}")

    # ── Soundness gates ────────────────────────────────────────────────
    if metrics["false_pass_rate"] != 0.0:
        print("FATAL: false_pass_rate != 0.0 — a non-PASS case "
              "surfaced PASS at Stage 2", file=sys.stderr)
        return 1
    if metrics["false_equivalent_rate"] != 0.0:
        print("FATAL: false_equivalent_rate != 0.0 — Stage 2 "
              "MUST NEVER surface EQUIVALENT (not a proof surface)",
              file=sys.stderr)
        return 1
    if metrics["stage2_typed_publish_rate"] != 1.0:
        print("FATAL: stage2_typed_publish_rate != 1.0 — some Stage 2 "
              "invocation skipped the typed surface", file=sys.stderr)
        return 1
    if metrics["regression_safe_rate"] != 1.0:
        print("FATAL: the compile-clean + 0% coverage regression case "
              "surfaced PASS — Rule R8 violated", file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
