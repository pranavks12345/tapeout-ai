#!/usr/bin/env python3
"""Cohort driver for stage3_typed_contract_migration.

Drives Stage 3's typed contract surface across a small set of cases
covering PASS / FAIL / UNDETERMINED / ERROR paths AND the regression
hole that the migration closes (compile_ok=True without an FEC
verdict against the healed input MUST NOT surface PASS). Each case
scripts a `Stage3Result`-shaped legacy input, runs it through
`Stage3Orchestrator._build_stage_result`, and asserts the typed
surface matches expectations.

Computes the metrics required by the task prompt:

  - stage3_typed_publish_rate    — fraction of cases that publish a
                                   typed StageResult (target 1.0)
  - stage3_pass_rate / fail_rate / undetermined_rate / error_rate
  - false_equivalent_rate        — labeled non-EQUIVALENT cases that
                                   surfaced Verdict.EQUIVALENT
                                   (target 0.0 — the soundness gate)
  - false_pass_rate              — labeled non-PASS cases that
                                   surfaced PASS (target 0.0)
  - mean_runtime_s / p95_runtime_s
  - reproducibility              — byte-identical typed status sequence
                                   across two runs

Usage:
    python runs/stage3_typed_contract_migration/scripts/run_cohort.py
    python runs/stage3_typed_contract_migration/scripts/run_cohort.py --repro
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

from agents.stage3_optimization.stage3_orchestrator import (  # noqa: E402
    Stage3Orchestrator,
    Stage3Result,
)
from shared.formal_equivalence import (  # noqa: E402
    CounterExample,
    FECMethod,
    FECResult,
    FECStatus,
)
from shared.types import (  # noqa: E402
    EvidenceKind,
    StageName,
    StageStatus,
    Verdict,
)


_ORIGINAL = """\
module tiny_counter(input clk, input rst, output reg [3:0] q);
    always @(posedge clk) begin
        if (rst) q <= 4'd0;
        else q <= q + 1;
    end
endmodule
"""

_OPTIMIZED = """\
module tiny_counter(input clk, input rst, output reg [3:0] q);
    always @(posedge clk) begin
        if (rst) q <= 4'b0000;
        else q <= q + 4'd1;
    end
endmodule
"""

_ANDGATE = """\
module andgate(input a, input b, output y);
    assign y = a & b;
endmodule
"""


def _fec_equiv() -> FECResult:
    return FECResult(
        status=FECStatus.EQUIVALENT,
        method=FECMethod.EQUIV_FLOW,
        runtime_seconds=0.4,
        equivalent_points=4,
        total_points=4,
        message="FEC PASS",
    )


def _fec_neq() -> FECResult:
    cex = CounterExample(
        cycle=3,
        inputs={"rst": "0"},
        gold_outputs={"q": "0001"},
        gate_outputs={"q": "0010"},
        differing_outputs=["q"],
        raw_text="cycle 3: q differs",
    )
    return FECResult(
        status=FECStatus.NOT_EQUIVALENT,
        method=FECMethod.MITER_SAT,
        runtime_seconds=0.6,
        counterexample=cex,
        message="designs differ on q at cycle 3",
    )


def _fec_undet() -> FECResult:
    return FECResult(
        status=FECStatus.UNDETERMINED,
        method=FECMethod.MITER_SAT,
        runtime_seconds=120.0,
        unresolved_points=2,
        total_points=4,
        message="BMC exhausted depth without verdict",
    )


def _fec_error() -> FECResult:
    return FECResult(
        status=FECStatus.ERROR,
        message="yosys: command not found",
    )


CASES: List[Dict[str, Any]] = [
    {
        "name": "01_tiny_counter_fec_equivalent_pass",
        "label": "PASS",
        "legacy": dict(
            success=True,
            original_code=_ORIGINAL,
            optimized_code=_OPTIMIZED,
            compile_ok=True,
            fec_result=_fec_equiv(),
            fec_passed=True,
            top_module_name="tiny_counter",
        ),
        "expected_status": "PASS",
        "expected_verdict": "EQUIVALENT",
    },
    {
        "name": "02_andgate_fec_equivalent_pass",
        "label": "PASS",
        "legacy": dict(
            success=True,
            original_code=_ANDGATE,
            optimized_code=_ANDGATE.replace("a & b", "(a) & (b)"),
            compile_ok=True,
            fec_result=_fec_equiv(),
            fec_passed=True,
            top_module_name="andgate",
        ),
        "expected_status": "PASS",
        "expected_verdict": "EQUIVALENT",
    },
    {
        "name": "03_mutation_fec_not_equivalent_fail",
        "label": "FAIL",
        "legacy": dict(
            success=False,
            original_code=_ORIGINAL,
            optimized_code=_ORIGINAL,  # Stage 3 reverts on FEC fail
            compile_ok=False,
            fec_result=_fec_neq(),
            fec_passed=False,
            errors=["Final FEC: designs differ on q at cycle 3"],
            top_module_name="tiny_counter",
        ),
        "expected_status": "FAIL",
        "expected_verdict": "NOT_EQUIVALENT",
        "is_mutation": True,
    },
    {
        "name": "04_fec_undetermined_undetermined",
        "label": "UNDETERMINED",
        "legacy": dict(
            success=False,
            original_code=_ORIGINAL,
            optimized_code=_OPTIMIZED,
            compile_ok=True,
            fec_result=_fec_undet(),
            fec_passed=False,
            top_module_name="tiny_counter",
        ),
        "expected_status": "UNDETERMINED",
        "expected_verdict": "UNDETERMINED",
    },
    {
        "name": "05_compile_failure_error",
        "label": "ERROR",
        "legacy": dict(
            success=False,
            original_code=_ORIGINAL,
            optimized_code="",
            compile_ok=False,
            fec_result=None,
            fec_passed=False,
            errors=["compile_check: syntax error at line 1"],
            top_module_name="tiny_counter",
        ),
        "expected_status": "ERROR",
        "expected_verdict": "ERROR",
    },
    {
        "name": "06_fec_engine_error_error",
        "label": "ERROR",
        "legacy": dict(
            success=False,
            original_code=_ORIGINAL,
            optimized_code=_OPTIMIZED,
            compile_ok=True,
            fec_result=_fec_error(),
            fec_passed=False,
            top_module_name="tiny_counter",
        ),
        "expected_status": "ERROR",
        "expected_verdict": "ERROR",
    },
    {
        "name": "07_regression_no_transform_no_fec_undetermined",
        "label": "UNDETERMINED",
        "legacy": dict(
            # The regression case the prompt pins: legacy says
            # success=True + compile_ok=True + fec_passed=False because
            # no transform was applied. Typed surface MUST refuse PASS.
            success=True,
            original_code=_ORIGINAL,
            optimized_code=_ORIGINAL,
            compile_ok=True,
            fec_result=None,
            fec_passed=False,
            top_module_name="tiny_counter",
        ),
        "expected_status": "UNDETERMINED",
        "expected_verdict": "UNDETERMINED",
        "is_regression": True,
    },
    {
        "name": "08_power_optimizer_outer_exception_error",
        "label": "ERROR",
        "legacy": dict(
            success=False,
            original_code=_ORIGINAL,
            optimized_code=_ORIGINAL,
            compile_ok=False,
            fec_result=None,
            fec_passed=False,
            errors=["Power: optimizer crashed: division by zero"],
            top_module_name="tiny_counter",
        ),
        "expected_status": "ERROR",
        "expected_verdict": "ERROR",
    },
]


def run_case(case: Dict[str, Any]) -> Dict[str, Any]:
    orch = Stage3Orchestrator.__new__(Stage3Orchestrator)
    legacy = Stage3Result(**case["legacy"])
    t0 = time.time()
    typed = orch._build_stage_result(
        legacy, started_at=t0, finished_at=t0 + 0.01)
    elapsed = time.time() - t0

    cex_exists = (
        typed.counterexample is not None and typed.counterexample.exists
    )
    has_fec_evidence = any(
        e.kind == EvidenceKind.FEC for e in typed.evidence)

    return {
        "name": case["name"],
        "label": case["label"],
        "expected_status": case["expected_status"],
        "expected_verdict": case.get("expected_verdict"),
        "observed_status": typed.status.value,
        "observed_verdict": typed.verdict.value if typed.verdict else None,
        "observed_claim_strength": typed.claim_strength.value,
        "evidence_count": len(typed.evidence),
        "evidence_kinds": sorted({e.kind.value for e in typed.evidence}),
        "has_fec_evidence": has_fec_evidence,
        "has_counterexample": cex_exists,
        "fec_status": typed.metrics.get("fec_status"),
        "compile_ok": typed.metrics.get("compile_ok"),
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
        "is_false_equivalent": (
            case.get("expected_verdict") != "EQUIVALENT"
            and typed.verdict == Verdict.EQUIVALENT
        ),
        "is_regression": bool(case.get("is_regression", False)),
        "is_mutation": bool(case.get("is_mutation", False)),
        "stage_is_stage3": typed.stage == StageName.STAGE_3,
        "fec_evidence_required_and_met": any(
            e.kind == EvidenceKind.FEC and e.required and e.exists
            for e in typed.evidence
        ),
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
            and rec["stage_is_stage3"]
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
    n_mutation = sum(1 for r in records if r["is_mutation"])
    n_mutation_caught = sum(
        1 for r in records
        if r["is_mutation"] and not r["is_false_pass"]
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
        "stage3_typed_publish_rate": round(n_published / max(1, n), 4),
        "stage3_pass_rate": round(n_pass / max(1, n), 4),
        "stage3_fail_rate": round(n_fail / max(1, n), 4),
        "stage3_undetermined_rate": round(n_undet / max(1, n), 4),
        "stage3_error_rate": round(n_error / max(1, n), 4),
        "false_pass_rate": round(n_false_pass / max(1, n), 4),
        "false_equivalent_rate": round(n_false_eq / max(1, n), 4),
        "regression_cases": n_regression,
        "regression_safe_rate": (
            round(n_regression_safe / n_regression, 4)
            if n_regression else 1.0),
        "mutation_cases": n_mutation,
        "mutation_caught_rate": (
            round(n_mutation_caught / n_mutation, 4)
            if n_mutation else 1.0),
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
            "stage_field_is_stage3_rate": round(
                sum(1 for r in records if r["stage_is_stage3"])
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
    print(f"  stage3_typed_publish_rate = "
          f"{metrics['stage3_typed_publish_rate']}")
    print(f"  false_pass_rate          = {metrics['false_pass_rate']}")
    print(f"  false_equivalent_rate    = {metrics['false_equivalent_rate']}")
    print(f"  mean_runtime_s           = {metrics['mean_runtime_s']}")
    print(f"  p95_runtime_s            = {metrics['p95_runtime_s']}")
    print(f"  wrote {out_path}")

    # Exit non-zero if any soundness gate failed.
    if (metrics["false_pass_rate"] > 0
            or metrics["false_equivalent_rate"] > 0
            or metrics["stage3_typed_publish_rate"] < 1.0):
        print("  FAIL: soundness gate violated")
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
