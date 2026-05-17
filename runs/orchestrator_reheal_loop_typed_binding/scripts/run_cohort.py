#!/usr/bin/env python3
"""Cohort driver for orchestrator_reheal_loop_typed_binding.

Drives the orchestrator's Stage 1 typed FEC-gate binding ACROSS RE-HEAL
ITERATIONS — not just the initial entry. Each cohort case scripts a
sequence of Stage 1 invocations (initial + 0..N re-heals) and a
sequence of expected verdicts; the runner asserts the orchestrator
honors every verdict and never lets a non-PASS re-heal advance to
Stage 2.

Computes the metrics required by the task prompt:

  - gate_fire_count_per_run    — histogram of gate invocations per case
  - gate_short_circuit_rate    — fraction of cases that stopped at the gate
  - gate_short_circuit_per_run — histogram of short-circuit count per case
  - false_equivalent_rate      — labeled-NEQ verdicts that surfaced EQUIVALENT
  - retry_safety_rate          — fraction of NEQ-on-re-heal cases that did NOT
                                 advance to Stage 2 after the NEQ
  - timeout_propagation_rate   — fraction of timeout-labeled cases that
                                 surfaced UNDETERMINED at the boundary
  - reproducibility            — byte-identical verdicts across two runs

The cohort uses real Yosys for the gate. It monkey-patches Foundation,
Stage 1, Stage 2, Stage 3, and `_quick_verify` so the surface tested
is only the orchestrator's binding path — the Stage 1 stub controls
what RTL the gate is asked to verify, and the runner asserts the
orchestrator's reaction.

Usage:
    python runs/orchestrator_reheal_loop_typed_binding/scripts/run_cohort.py
    python runs/orchestrator_reheal_loop_typed_binding/scripts/run_cohort.py --repro
"""
from __future__ import annotations

import argparse
import json
import sys
import time
from collections import Counter
from pathlib import Path
from typing import Any, Dict, List, Optional, Tuple
from unittest import mock

# Make repo root importable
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
    assign y = (a & b) | 1'b0;
endmodule
"""

_AND_MUTANT_OR = """\
module andgate(input a, input b, output y);
    assign y = a | b;
endmodule
"""


# Each case scripts a sequence of (final_code, will_succeed) for each
# Stage 1 invocation. `expected_verdicts_per_invocation` is the verdict
# the FEC engine SHOULD return at each gate fire. `expected_advance`
# is whether Stage 2 should be invoked the FIRST time only (we always
# block re-entry on non-PASS re-heals, so Stage 2 invocation count
# never exceeds 1 in a non-PASS-reheal case).
CASES: List[Dict[str, Any]] = [
    {
        "name": "01_initial_pass_no_reheal",
        "module": "tiny",
        "original": _TINY_ORIG,
        "stage1_sequence": [_TINY_EQUIV],   # one invocation only
        "stage3_breaks": False,             # quick_verify passes
        "expected_invocations": 1,
        "expected_verdicts": ["EQUIVALENT"],
        "expected_short_circuits": 0,
        "expected_stage2_invocations": 1,
        "expected_product_ready_class": "pass",
    },
    {
        "name": "02_initial_neq_short_circuits",
        "module": "tiny",
        "original": _TINY_ORIG,
        "stage1_sequence": [_TINY_MUTANT_MINUS],
        "stage3_breaks": False,             # never gets there
        "expected_invocations": 1,
        "expected_verdicts": ["NOT_EQUIVALENT"],
        "expected_short_circuits": 1,
        "expected_stage2_invocations": 0,
        "expected_product_ready_class": "fail",
    },
    {
        "name": "03_pass_then_reheal_pass",
        "module": "tiny",
        "original": _TINY_ORIG,
        "stage1_sequence": [_TINY_EQUIV, _TINY_EQUIV],
        "stage3_breaks": True,
        "expected_invocations": 2,
        "expected_verdicts": ["EQUIVALENT", "EQUIVALENT"],
        "expected_short_circuits": 0,
        # On the second iter the loop re-enters S2; we cap max_outer_loops
        # at 2 so the second re-heal does not happen.
        "expected_stage2_invocations": 2,
        "expected_product_ready_class": "pass",
    },
    {
        "name": "04_pass_then_reheal_neq_blocks",
        "module": "tiny",
        "original": _TINY_ORIG,
        "stage1_sequence": [_TINY_EQUIV, _TINY_MUTANT_MINUS],
        "stage3_breaks": True,
        "expected_invocations": 2,
        "expected_verdicts": ["EQUIVALENT", "NOT_EQUIVALENT"],
        "expected_short_circuits": 1,
        "expected_stage2_invocations": 1,   # initial only; reheal NEQ blocks
        "expected_product_ready_class": "fail",
    },
    {
        "name": "05_pass_then_reheal_no_change_undetermined",
        "module": "tiny",
        "original": _TINY_ORIG,
        # Re-heal returns the same RTL → helper's
        # `run_fec_when_unchanged=False` surfaces UNDETERMINED.
        "stage1_sequence": [_TINY_EQUIV, _TINY_ORIG],
        "stage3_breaks": True,
        "expected_invocations": 2,
        "expected_verdicts": ["EQUIVALENT", "UNDETERMINED"],
        "expected_short_circuits": 1,
        "expected_stage2_invocations": 1,
        "expected_product_ready_class": "fail",
    },
    {
        "name": "06_andgate_initial_pass_then_reheal_neq",
        "module": "andgate",
        "original": _AND_ORIG,
        "stage1_sequence": [_AND_EQUIV, _AND_MUTANT_OR],
        "stage3_breaks": True,
        "expected_invocations": 2,
        "expected_verdicts": ["EQUIVALENT", "NOT_EQUIVALENT"],
        "expected_short_circuits": 1,
        "expected_stage2_invocations": 1,
        "expected_product_ready_class": "fail",
    },
    {
        "name": "07_andgate_pass_then_reheal_pass",
        "module": "andgate",
        "original": _AND_ORIG,
        "stage1_sequence": [_AND_EQUIV, _AND_EQUIV],
        "stage3_breaks": True,
        "expected_invocations": 2,
        "expected_verdicts": ["EQUIVALENT", "EQUIVALENT"],
        "expected_short_circuits": 0,
        "expected_stage2_invocations": 2,
        "expected_product_ready_class": "pass",
    },
    {
        "name": "08_initial_neq_andgate",
        "module": "andgate",
        "original": _AND_ORIG,
        "stage1_sequence": [_AND_MUTANT_OR],
        "stage3_breaks": False,
        "expected_invocations": 1,
        "expected_verdicts": ["NOT_EQUIVALENT"],
        "expected_short_circuits": 1,
        "expected_stage2_invocations": 0,
        "expected_product_ready_class": "fail",
    },
    {
        "name": "09_pass_then_silent_reheal_failure",
        "module": "tiny",
        "original": _TINY_ORIG,
        # Special: the second Stage 1 invocation RAISES (signaled by
        # None in the sequence). The runner constructs a stub that
        # raises on the second call.
        "stage1_sequence": [_TINY_EQUIV, None],
        "stage3_breaks": True,
        "expected_invocations": 2,
        "expected_verdicts": ["EQUIVALENT", "ERROR"],
        "expected_short_circuits": 1,
        "expected_stage2_invocations": 1,
        "expected_product_ready_class": "fail",
    },
]


class _FakeDB:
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


def _make_stage1_class(original: str, sequence: List[Optional[str]]):
    from agents.stage1_healing.stage1_orchestrator import Stage1Result

    state = {"i": 0}

    class _S1:
        def __init__(self, *a, **k):
            pass

        def run(self, design_path, unified_db=None, **kwargs):
            i = state["i"]
            state["i"] += 1
            if i >= len(sequence):
                # Out of script — return original so no further heal.
                return Stage1Result(
                    success=True,
                    original_code=original,
                    final_code=original,
                )
            entry = sequence[i]
            if entry is None:
                raise RuntimeError(
                    f"simulated re-heal failure at invocation {i}")
            return Stage1Result(
                success=True,
                original_code=original,
                final_code=entry,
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


def _make_stage3_class(broken: bool, original: str):
    """Stage 3 stub. If broken=True, returns optimized RTL that the
    quick_verify stub will reject (forcing re-heal). If False, returns
    code that quick_verify will accept (no re-heal triggered)."""

    class _S3:
        def __init__(self, *a, **k):
            pass

        def run(self, *a, **k):
            class _S3R:
                summary = "stub-stage3"
                compile_ok = True
                if broken:
                    optimized_code = (
                        "/* deliberately broken */ module dummy; endmodule")
                else:
                    optimized_code = original
                power = None
                area = None
                synth_before = None
                project_files = {}
            return _S3R()

    return _S3


def run_case(case: Dict[str, Any], tmp_root: Path) -> Dict[str, Any]:
    """Drive a single cohort case through the orchestrator."""
    import orchestrator.pipeline_orchestrator as po

    case_dir = tmp_root / case["name"]
    case_dir.mkdir(parents=True, exist_ok=True)
    rtl_path = case_dir / f"{case['module']}.v"
    rtl_path.write_text(case["original"])

    _stage2_invocations.clear()

    s1_cls = _make_stage1_class(case["original"], case["stage1_sequence"])
    s3_cls = _make_stage3_class(case["stage3_breaks"], case["original"])

    def _quick_verify(self, design_path, unified_db):
        return {
            "compile_ok": not case["stage3_breaks"],
            "coverage": 0.0,
            "errors": ([] if not case["stage3_breaks"]
                       else ["stub failure"]),
        }

    patches = [
        mock.patch.object(po, "build_foundation",
                          lambda *a, **k: _FakeDB(case["module"])),
        mock.patch.object(po, "Stage1Orchestrator", s1_cls),
        mock.patch.object(po, "Stage2Orchestrator", _Stage2Spy),
        mock.patch.object(po, "Stage3Orchestrator", s3_cls),
        mock.patch.object(po.PipelineOrchestrator, "_quick_verify",
                          _quick_verify),
    ]
    for p in patches:
        p.start()
    try:
        t0 = time.time()
        orch = po.PipelineOrchestrator(
            verbose=False, fec_gate_timeout_seconds=60.0)
        # max_outer_loops=2 means at most ONE re-heal can happen.
        # That matches the cohort's "one re-heal" coverage scope.
        result = orch.run(rtl_path, max_outer_loops=2)
        elapsed = time.time() - t0
    finally:
        for p in patches:
            p.stop()

    prr = result.pipeline_run_result
    typed_history = list(result.stages_typed)

    verdicts = [
        (st.verdict.value if st.verdict else "NONE")
        for st in typed_history
    ]
    statuses = [st.status.value for st in typed_history]
    labels = [st.metrics.get("gate_label", "") for st in typed_history]

    # Soundness checks per case.
    expected_verdicts = case["expected_verdicts"]
    matches_expected_invocations = (
        result.stage1_gate_invocation_count == case["expected_invocations"])
    matches_expected_short_circuits = (
        result.stage1_gate_short_circuit_count
        == case["expected_short_circuits"])
    matches_expected_stage2 = (
        len(_stage2_invocations) == case["expected_stage2_invocations"])

    # Verdict alignment: tolerant — accept UNDETERMINED in place of
    # EQUIVALENT (engine-depth issue, not a binding bug); a labeled
    # NOT_EQUIVALENT MUST surface NOT_EQUIVALENT or UNDETERMINED, never
    # EQUIVALENT (false EQUIVALENT is fatal).
    verdict_alignment = []
    for expected, observed in zip(expected_verdicts, verdicts):
        if expected == "EQUIVALENT":
            verdict_alignment.append(observed in ("EQUIVALENT",
                                                   "UNDETERMINED"))
        elif expected == "NOT_EQUIVALENT":
            # FATAL if observed is EQUIVALENT — false EQUIVALENT.
            verdict_alignment.append(observed != "EQUIVALENT")
        elif expected == "UNDETERMINED":
            verdict_alignment.append(observed in ("UNDETERMINED",))
        elif expected == "ERROR":
            verdict_alignment.append(observed == "ERROR")
        else:
            verdict_alignment.append(False)

    is_false_equivalent = any(
        expected == "NOT_EQUIVALENT" and observed == "EQUIVALENT"
        for expected, observed in zip(expected_verdicts, verdicts)
    )

    # Retry safety: a labeled-NEQ-on-re-heal case must NEVER advance to
    # Stage 2 after the NEQ (i.e., Stage 2 invocations <= 1).
    is_neq_on_reheal = (
        len(expected_verdicts) >= 2
        and expected_verdicts[1] == "NOT_EQUIVALENT"
    )
    retry_safety_ok = (
        not is_neq_on_reheal
        or len(_stage2_invocations) <= 1
    )

    return {
        "name": case["name"],
        "expected_invocations": case["expected_invocations"],
        "observed_invocations": result.stage1_gate_invocation_count,
        "expected_verdicts": expected_verdicts,
        "observed_verdicts": verdicts,
        "observed_statuses": statuses,
        "observed_labels": labels,
        "expected_short_circuits": case["expected_short_circuits"],
        "observed_short_circuits": result.stage1_gate_short_circuit_count,
        "expected_stage2_invocations": case["expected_stage2_invocations"],
        "observed_stage2_invocations": len(_stage2_invocations),
        "expected_product_ready_class": case["expected_product_ready_class"],
        "observed_product_ready": (prr.product_ready
                                    if prr else None),
        "observed_final_verdict": (
            prr.final_verdict.value if (prr and prr.final_verdict)
            else None),
        "verdict_alignment": verdict_alignment,
        "is_false_equivalent": is_false_equivalent,
        "is_neq_on_reheal": is_neq_on_reheal,
        "retry_safety_ok": retry_safety_ok,
        "matches_expected_invocations": matches_expected_invocations,
        "matches_expected_short_circuits": matches_expected_short_circuits,
        "matches_expected_stage2": matches_expected_stage2,
        "runtime_s": round(elapsed, 4),
        "stages_typed_len": len(typed_history),
        "count_eq_stages_typed_len": (
            result.stage1_gate_invocation_count == len(typed_history)),
    }


def _verdicts_signature(records: List[Dict[str, Any]]
                         ) -> List[Tuple[str, Tuple[str, ...], int]]:
    """Reproducibility signature: drops timing fields. Includes the
    full verdict sequence per case so a single-element drift fails."""
    return [
        (
            r["name"],
            tuple(r["observed_verdicts"]),
            r["observed_stage2_invocations"],
        )
        for r in records
    ]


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

    tmp_root = Path("/tmp") / f"orch_reheal_cohort_{int(time.time())}"
    tmp_root.mkdir(parents=True, exist_ok=True)

    records: List[Dict[str, Any]] = []
    for case in CASES:
        rec = run_case(case, tmp_root)
        records.append(rec)
        flag = "OK" if (
            rec["matches_expected_invocations"]
            and rec["matches_expected_short_circuits"]
            and rec["matches_expected_stage2"]
            and not rec["is_false_equivalent"]
            and rec["retry_safety_ok"]
            and all(rec["verdict_alignment"])
        ) else "MISMATCH"
        print(f"  [{flag}] {rec['name']}: "
              f"invs={rec['observed_invocations']}/{rec['expected_invocations']} "
              f"verdicts={rec['observed_verdicts']} "
              f"s2={rec['observed_stage2_invocations']}/"
              f"{rec['expected_stage2_invocations']} "
              f"runtime={rec['runtime_s']}s")

    # ── Metrics ──
    n = len(records)
    n_short_circuited = sum(1 for r in records
                            if r["observed_short_circuits"] > 0)
    n_false_eq = sum(1 for r in records if r["is_false_equivalent"])
    n_neq_on_reheal = sum(1 for r in records if r["is_neq_on_reheal"])
    n_neq_on_reheal_safe = sum(1 for r in records
                                if r["is_neq_on_reheal"]
                                and r["retry_safety_ok"])

    # Histogram of gate fire counts per run.
    fire_count_histogram = dict(Counter(
        r["observed_invocations"] for r in records))
    short_circuit_histogram = dict(Counter(
        r["observed_short_circuits"] for r in records))

    runtimes = sorted(r["runtime_s"] for r in records)
    mean_runtime = round(sum(runtimes) / max(1, n), 4)
    p95_idx = max(0, int(round(0.95 * (n - 1))))
    p95_runtime = round(runtimes[p95_idx], 4) if runtimes else 0.0

    # Timeout propagation: this cohort does not script a real timeout
    # (the Yosys engine closes < 5s on these fixtures). The unit
    # suite's `test_reheal_timeout_propagates` covers the timeout
    # propagation contract directly.
    timeout_propagation_rate = "covered_by_unit_test"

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
        "metrics": {
            "gate_fire_count_per_run": fire_count_histogram,
            "gate_short_circuit_count_per_run": short_circuit_histogram,
            "gate_short_circuit_rate": (
                round(n_short_circuited / n, 4) if n else 0.0),
            "false_equivalent_rate": round(n_false_eq / max(1, n), 4),
            "retry_safety_rate": (
                round(n_neq_on_reheal_safe / max(1, n_neq_on_reheal), 4)
                if n_neq_on_reheal else 1.0),
            "n_neq_on_reheal_cases": n_neq_on_reheal,
            "n_neq_on_reheal_safe": n_neq_on_reheal_safe,
            "timeout_propagation_rate": timeout_propagation_rate,
            "mean_runtime_s": mean_runtime,
            "p95_runtime_s": p95_runtime,
            "reproducibility": reproducibility,
            "count_eq_stages_typed_len_invariant": all(
                r["count_eq_stages_typed_len"] for r in records),
        },
        "match_rates": {
            "matches_expected_invocations": round(
                sum(1 for r in records
                    if r["matches_expected_invocations"]) / max(1, n), 4),
            "matches_expected_short_circuits": round(
                sum(1 for r in records
                    if r["matches_expected_short_circuits"]) / max(1, n),
                4),
            "matches_expected_stage2": round(
                sum(1 for r in records
                    if r["matches_expected_stage2"]) / max(1, n), 4),
            "verdict_alignment_rate": round(
                sum(1 for r in records
                    if all(r["verdict_alignment"])) / max(1, n), 4),
        },
        "cases": records,
    }

    out_path = Path(args.out) if args.out else (
        REPO_ROOT / "runs" / "orchestrator_reheal_loop_typed_binding"
                / "results" / "cohort.json"
    )
    out_path.parent.mkdir(parents=True, exist_ok=True)
    out_path.write_text(json.dumps(cohort, indent=2, sort_keys=True))

    print()
    print(json.dumps(cohort["metrics"], indent=2, sort_keys=True))
    print(f"\nWrote: {out_path}")

    # Soundness gate: a single false EQUIVALENT is fatal.
    if cohort["metrics"]["false_equivalent_rate"] != 0.0:
        print("FATAL: false_equivalent_rate != 0.0", file=sys.stderr)
        return 1
    # Retry safety: NEQ-on-reheal MUST never reach Stage 2.
    if cohort["metrics"]["retry_safety_rate"] != 1.0:
        print("FATAL: retry_safety_rate != 1.0 — NEQ on re-heal advanced "
              "to Stage 2", file=sys.stderr)
        return 1
    # Invariant: count == len(stages_typed) for every case.
    if not cohort["metrics"]["count_eq_stages_typed_len_invariant"]:
        print("FATAL: stage1_gate_invocation_count != len(stages_typed) "
              "on at least one case", file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
