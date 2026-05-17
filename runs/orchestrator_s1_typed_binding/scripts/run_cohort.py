#!/usr/bin/env python3
"""Cohort driver for orchestrator_s1_typed_binding.

Runs the orchestrator's Stage 1 typed FEC-gate binding across a labeled
set of (original_rtl, healed_rtl) pairs. Computes the metrics required
by the task prompt:

  - gate_fire_rate           — fraction of runs that INVOKED the gate
  - gate_short_circuit_rate  — fraction of runs that STOPPED at the gate
  - false_equivalent_rate    — labeled-NEQ runs that surfaced EQUIVALENT
  - mean_runtime_s / p95_runtime_s
  - reproducibility          — byte-identical verdicts across two runs

The cohort uses the same fixtures as `runs/s1_fec_gate_against_original/`
plus a "no-heal" case (final_code==original_code, FEC NOT auto-run per
the gate's `run_fec_when_unchanged=False` contract — surfaces
UNDETERMINED, which the binding short-circuits on).

This script monkey-patches Foundation / Stage 2 / Stage 3 so we
exercise ONLY the orchestrator's binding path against the real Yosys
engine. The labeled `expected_verdict` is what FEC SHOULD return; the
labeled `expected_advance` is whether the binding SHOULD admit Stage 2.

Usage:
    python runs/orchestrator_s1_typed_binding/scripts/run_cohort.py
    python runs/orchestrator_s1_typed_binding/scripts/run_cohort.py --repro
"""
from __future__ import annotations

import argparse
import json
import sys
import time
from pathlib import Path
from typing import Any, Dict, List, Optional, Tuple
from unittest import mock

# Make the repo root importable
REPO_ROOT = Path(__file__).resolve().parents[3]
sys.path.insert(0, str(REPO_ROOT))

from shared.formal_equivalence import yosys_available  # noqa: E402
from shared.types import EvidenceKind, StageStatus, Verdict  # noqa: E402


# ─── Fixtures ────────────────────────────────────────────────────────────────
_TINY_ORIG = """\
module tiny(input clk, input rst, output reg [3:0] q);
    always @(posedge clk) begin
        if (rst) q <= 4'd0;
        else q <= q + 1;
    end
endmodule
"""

_TINY_EQUIV = """\
module tiny(input clk, input rst, output reg [3:0] q);
    always @(posedge clk) begin
        if (rst) q <= 4'b0000;
        else     q <= q + 4'd1;
    end
endmodule
"""

_TINY_MUTANT_MINUS = _TINY_ORIG.replace("q + 1", "q - 1")

_AND_ORIG = """\
module andgate(input a, input b, output y);
    assign y = a & b;
endmodule
"""

_AND_EQUIV = """\
module andgate(input a, input b, output y);
    assign y = (a & b) | 1'b0;  // semantically same
endmodule
"""

_AND_MUTANT_OR = """\
module andgate(input a, input b, output y);
    assign y = a | b;  // semantic mutation
endmodule
"""

_MUX_ORIG = """\
module mux2(input sel, input a, input b, output y);
    assign y = sel ? a : b;
endmodule
"""

_MUX_SWAPPED = """\
module mux2(input sel, input a, input b, output y);
    assign y = sel ? b : a;  // a/b swapped — NEQ
endmodule
"""


CASES: List[Dict[str, Any]] = [
    {
        "name": "tiny_counter__equivalent_rewrite",
        "module": "tiny",
        "original": _TINY_ORIG,
        "healed": _TINY_EQUIV,
        "label": "EQUIVALENT",
        "expected_advance": True,
        "legacy_success": True,
    },
    {
        "name": "tiny_counter__plus_to_minus_mutation",
        "module": "tiny",
        "original": _TINY_ORIG,
        "healed": _TINY_MUTANT_MINUS,
        "label": "NOT_EQUIVALENT",
        "expected_advance": False,
        "legacy_success": True,    # compile-clean — gate must ignore this
    },
    {
        "name": "tiny_counter__no_heal",
        "module": "tiny",
        "original": _TINY_ORIG,
        "healed": _TINY_ORIG,   # final == original → helper returns UNDETERMINED
        "label": "UNDETERMINED",
        "expected_advance": False,
        "legacy_success": True,
    },
    {
        "name": "and__equivalent_rewrite",
        "module": "andgate",
        "original": _AND_ORIG,
        "healed": _AND_EQUIV,
        "label": "EQUIVALENT",
        "expected_advance": True,
        "legacy_success": True,
    },
    {
        "name": "and__and_to_or_mutation",
        "module": "andgate",
        "original": _AND_ORIG,
        "healed": _AND_MUTANT_OR,
        "label": "NOT_EQUIVALENT",
        "expected_advance": False,
        "legacy_success": True,
    },
    {
        "name": "mux__no_heal",
        "module": "mux2",
        "original": _MUX_ORIG,
        "healed": _MUX_ORIG,
        "label": "UNDETERMINED",
        "expected_advance": False,
        "legacy_success": True,
    },
    {
        "name": "mux__swap_inputs_mutation",
        "module": "mux2",
        "original": _MUX_ORIG,
        "healed": _MUX_SWAPPED,
        "label": "NOT_EQUIVALENT",
        "expected_advance": False,
        "legacy_success": True,
    },
]


class _FakeDB:
    """Minimal Foundation stand-in."""

    def __init__(self, top: str):
        self._top = top

    def get_all_modules(self):
        class _M:
            pass
        m = _M()
        m.name = self._top
        return [m]

    def get_all_signals(self):
        return []

    def get_health_check(self):
        return {"clocks": {"count": 1}}

    def get_signal(self, *a, **k):
        return None

    def get_clock_domains(self):
        return ["clk"]

    @property
    def design_db(self):
        return None


def _make_stage1_class(original: str, healed: str, legacy_success: bool):
    from agents.stage1_healing.stage1_orchestrator import Stage1Result

    class _S1:
        def __init__(self, *a, **k):
            pass

        def run(self, design_path, unified_db=None, **kwargs):
            return Stage1Result(
                success=legacy_success,
                original_code=original,
                final_code=healed,
            )

    return _S1


_stage2_invocations: List[Any] = []


class _Stage2Spy:
    def __init__(self, *a, **k):
        pass

    def run(self, *a, **k):
        _stage2_invocations.append(("run", a, k))

        class _S2R:
            summary = "stub-stage2"
            coverage = None
            coverage_score = 1.0
            testbench_code = ""
            success = True
        return _S2R()


class _Stage3Stub:
    def __init__(self, *a, **k):
        pass

    def run(self, *a, **k):
        class _S3R:
            summary = "stub-stage3"
            compile_ok = True
            optimized_code = ""
            power = None
            area = None
            synth_before = None
            project_files = {}
        return _S3R()


def run_case(case: Dict[str, Any], tmp_root: Path) -> Dict[str, Any]:
    """Drive a single cohort case through the orchestrator."""
    import orchestrator.pipeline_orchestrator as po
    from agents.stage1_healing.stage1_orchestrator import Stage1Result  # noqa: F401

    case_dir = tmp_root / case["name"]
    case_dir.mkdir(parents=True, exist_ok=True)
    rtl_path = case_dir / f"{case['module']}.v"
    rtl_path.write_text(case["original"])

    _stage2_invocations.clear()

    s1_cls = _make_stage1_class(case["original"], case["healed"],
                                 case["legacy_success"])

    patches = [
        mock.patch.object(po, "build_foundation",
                          lambda *a, **k: _FakeDB(case["module"])),
        mock.patch.object(po, "Stage1Orchestrator", s1_cls),
        mock.patch.object(po, "Stage2Orchestrator", _Stage2Spy),
        mock.patch.object(po, "Stage3Orchestrator", _Stage3Stub),
    ]
    for p in patches:
        p.start()
    try:
        t0 = time.time()
        orch = po.PipelineOrchestrator(
            verbose=False,
            fec_gate_timeout_seconds=60.0,
        )
        result = orch.run(rtl_path)
        elapsed = time.time() - t0
    finally:
        for p in patches:
            p.stop()

    prr = result.pipeline_run_result
    stage1_typed = prr.stages[0] if (prr and prr.stages) else None
    verdict = stage1_typed.verdict.value if (stage1_typed and stage1_typed.verdict) else "NONE"
    status = stage1_typed.status.value if stage1_typed else "NONE"
    advanced = bool(_stage2_invocations)

    has_fec_evidence = bool(
        stage1_typed
        and any(e.kind == EvidenceKind.FEC for e in stage1_typed.evidence)
    )

    return {
        "name": case["name"],
        "label": case["label"],
        "verdict": verdict,
        "status": status,
        "advanced_to_stage2": advanced,
        "expected_advance": case["expected_advance"],
        "gate_invoked": bool(result.stage1_gate_invoked),
        "short_circuited": bool(result.stage1_gate_short_circuited),
        "product_ready": bool(prr.product_ready) if prr else False,
        "has_fec_evidence": has_fec_evidence,
        "runtime_s": round(elapsed, 4),
        "legacy_success": result.stage1.success if result.stage1 else None,
        "is_false_equivalent": (
            case["label"] == "NOT_EQUIVALENT" and verdict == "EQUIVALENT"
        ),
        "is_false_neq": (
            case["label"] == "EQUIVALENT" and verdict == "NOT_EQUIVALENT"
        ),
        "matches_expected_advance": (advanced == case["expected_advance"]),
    }


def _verdicts_signature(records: List[Dict[str, Any]]) -> List[Tuple[str, str, bool]]:
    """Reproducibility signature: drops timing fields."""
    return [(r["name"], r["verdict"], r["advanced_to_stage2"]) for r in records]


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--repro", action="store_true",
                        help="run the cohort twice and verify byte-identical verdicts")
    parser.add_argument("--out", default=None,
                        help="path for the JSON cohort dump")
    args = parser.parse_args()

    if not yosys_available():
        print("Yosys not installed — cannot run cohort.", file=sys.stderr)
        return 2

    tmp_root = Path("/tmp") / f"orch_s1_cohort_{int(time.time())}"
    tmp_root.mkdir(parents=True, exist_ok=True)

    records: List[Dict[str, Any]] = []
    for case in CASES:
        rec = run_case(case, tmp_root)
        records.append(rec)
        flag = "OK" if rec["matches_expected_advance"] else "MISMATCH"
        print(f"  [{flag}] {rec['name']}: label={rec['label']} "
              f"verdict={rec['verdict']} status={rec['status']} "
              f"advanced={rec['advanced_to_stage2']} "
              f"runtime={rec['runtime_s']}s")

    # ── Metrics ──
    n = len(records)
    n_neq_labeled = sum(1 for r in records if r["label"] == "NOT_EQUIVALENT")
    n_eq_labeled = sum(1 for r in records if r["label"] == "EQUIVALENT")
    n_gate_invoked = sum(1 for r in records if r["gate_invoked"])
    n_short_circuited = sum(1 for r in records if r["short_circuited"])
    n_false_eq = sum(1 for r in records if r["is_false_equivalent"])
    n_false_neq = sum(1 for r in records if r["is_false_neq"])

    runtimes = sorted(r["runtime_s"] for r in records)
    mean_runtime = round(sum(runtimes) / max(1, n), 4)
    p95_idx = max(0, int(round(0.95 * (n - 1))))
    p95_runtime = round(runtimes[p95_idx], 4) if runtimes else 0.0

    reproducibility = "not_measured"
    if args.repro:
        sig1 = _verdicts_signature(records)
        repro_records: List[Dict[str, Any]] = []
        for case in CASES:
            repro_records.append(run_case(case, tmp_root))
        sig2 = _verdicts_signature(repro_records)
        reproducibility = "byte_identical" if sig1 == sig2 else "drifts"
        print(f"\nReproducibility: {reproducibility}")
        if sig1 != sig2:
            print("  sig1:", sig1)
            print("  sig2:", sig2)

    cohort = {
        "n_cases": n,
        "labels": {
            "EQUIVALENT": n_eq_labeled,
            "NOT_EQUIVALENT": n_neq_labeled,
            "UNDETERMINED": sum(1 for r in records if r["label"] == "UNDETERMINED"),
        },
        "verdicts": {
            v: sum(1 for r in records if r["verdict"] == v)
            for v in ("EQUIVALENT", "NOT_EQUIVALENT", "UNDETERMINED", "ERROR")
        },
        "metrics": {
            "gate_fire_rate": round(n_gate_invoked / n, 4) if n else 0.0,
            "gate_short_circuit_rate": round(n_short_circuited / n, 4) if n else 0.0,
            "false_equivalent_rate": round(n_false_eq / max(1, n_neq_labeled), 4),
            "false_not_equivalent_rate": round(n_false_neq / max(1, n_eq_labeled), 4),
            "mean_runtime_s": mean_runtime,
            "p95_runtime_s": p95_runtime,
            "reproducibility": reproducibility,
        },
        "expected_advance_match_rate": round(
            sum(1 for r in records if r["matches_expected_advance"]) / max(1, n),
            4),
        "cases": records,
    }

    out_path = Path(args.out) if args.out else (
        REPO_ROOT / "runs" / "orchestrator_s1_typed_binding"
                / "results" / "cohort.json"
    )
    out_path.parent.mkdir(parents=True, exist_ok=True)
    out_path.write_text(json.dumps(cohort, indent=2, sort_keys=True))

    print()
    print(json.dumps(cohort["metrics"], indent=2, sort_keys=True))
    print(f"\nWrote: {out_path}")

    # Soundness gate
    if cohort["metrics"]["false_equivalent_rate"] != 0.0:
        print("FATAL: false_equivalent_rate != 0.0", file=sys.stderr)
        return 1
    if cohort["metrics"]["gate_fire_rate"] != 1.0:
        print("FATAL: gate_fire_rate != 1.0 — every run must invoke the gate",
              file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
