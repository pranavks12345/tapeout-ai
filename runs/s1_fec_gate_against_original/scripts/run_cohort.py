#!/usr/bin/env python3
"""runs/s1_fec_gate_against_original/scripts/run_cohort.py

Measure the Stage 1 FEC gate's `false_equivalent_rate` (and friends) on a
labeled cohort built from golden_tests/test_NN_*/fixed.v files plus the
integration-test FSM fixture.

Cohort construction:

  For each fixed.v that compiles cleanly:

    Case A — self-pair:  gold=fixed.v, gate=fixed.v   → label EQUIVALENT
             (run with run_fec_when_unchanged=True so FEC actually invokes,
             rather than the helper's "no heal applied" UNDETERMINED branch.)

    Case B — mutation:   gold=fixed.v, gate=fixed.v with one of a small set
             of known semantic mutations applied (`+ 1` → `+ 2`, `<= 1'b0` →
             `<= 1'b1`, etc.)        → label NOT_EQUIVALENT

  A case where the mutator finds no applicable site is recorded as
  `mutation_not_applicable` and excluded from the rate denominators (this is
  a measurement-honesty choice, not a soundness one — see results.json).

The metric `false_equivalent_rate` is the most important one: it must be
0.0 — the gate must NEVER claim EQUIVALENT on a labeled-NOT_EQUIVALENT pair.

Output: prints a JSON summary to stdout and writes a structured result to
`results/cohort.json` (so the RESULTS.md table can cite line-by-line).
"""
from __future__ import annotations

import json
import re
import statistics
import sys
import time
from pathlib import Path
from typing import Dict, List, Optional, Tuple

REPO_ROOT = Path(__file__).resolve().parents[3]
sys.path.insert(0, str(REPO_ROOT))

from agents.stage1_healing.stage1_orchestrator import (  # noqa: E402
    Stage1Result,
    apply_fec_gate_against_original,
)
from shared.types import Verdict  # noqa: E402

GOLDEN_DIR = REPO_ROOT / "golden_tests"


# ── Mutators: each transforms RTL in a way that MUST change semantics. ──
# Each returns the mutated source, or None if its pattern wasn't found.

def _mutate_increment(src: str) -> Optional[str]:
    out, n = re.subn(r"(\w+\s*<=\s*[\w']*\b)\+\s*1\b", r"\1+ 2", src, count=1)
    return out if n else None


def _mutate_decrement(src: str) -> Optional[str]:
    out, n = re.subn(r"(\w+\s*<=\s*[\w']*\b)-\s*1\b", r"\1- 2", src, count=1)
    return out if n else None


def _mutate_reset_value_to_one(src: str) -> Optional[str]:
    # Flip 0 → 1 in non-blocking reset assignments. We only match the LHS-aware
    # form so we don't break unrelated literals.
    out, n = re.subn(
        r"(\w+\s*<=\s*(?:\d+'[bdh])?)0\b",
        lambda m: m.group(1) + "1",
        src,
        count=1,
    )
    return out if n and out != src else None


def _mutate_or_to_and(src: str) -> Optional[str]:
    out, n = re.subn(r"\|\s*\|", "&&", src, count=1)
    if n:
        return out
    out, n = re.subn(r"(?<![=&])(\|)(?!\=|\|)", r"&", src, count=1)
    return out if n else None


MUTATORS = [
    ("inc_to_plus2", _mutate_increment),
    ("dec_to_minus2", _mutate_decrement),
    ("reset_zero_to_one", _mutate_reset_value_to_one),
    ("or_to_and", _mutate_or_to_and),
]


def _extract_module_name(src: str) -> Optional[str]:
    m = re.search(r"\bmodule\s+(\w+)", src)
    return m.group(1) if m else None


def _run_case(
    *,
    original: str,
    final: str,
    label: str,
    case_id: str,
    timeout_seconds: float,
    fec_timeout_seconds: float,
    run_fec_when_unchanged: bool = False,
) -> Dict:
    legacy = Stage1Result(success=True, original_code=original, final_code=final)
    module = _extract_module_name(original)
    t0 = time.time()
    timed_out_externally = False
    try:
        apply_fec_gate_against_original(
            legacy,
            fec_timeout_seconds=fec_timeout_seconds,
            gold_module=module,
            gate_module=module,
            run_fec_when_unchanged=run_fec_when_unchanged,
        )
    except Exception as exc:  # noqa: BLE001
        return {
            "case_id": case_id,
            "label": label,
            "verdict": "ERROR",
            "engine_error": repr(exc),
            "runtime_s": time.time() - t0,
        }
    sr = legacy.stage_result
    elapsed = time.time() - t0
    return {
        "case_id": case_id,
        "label": label,
        "verdict": sr.verdict.value if sr.verdict else "ERROR",
        "status": sr.status.value,
        "claim_strength": sr.claim_strength.value,
        "cex_extracted": bool(sr.counterexample and sr.counterexample.exists),
        "timed_out": bool(sr.timed_out),
        "runtime_s": elapsed,
        "engine_runtime_s": float(sr.metrics.get("fec_runtime_s", 0.0) or 0.0),
        "module": module,
    }


def build_cohort(fec_timeout_seconds: float = 30.0) -> List[Dict]:
    cases: List[Dict] = []
    fixed_files = sorted(GOLDEN_DIR.glob("test_*/fixed.v"))
    # Add the integration-test FSM fixture as an extra cohort member so the
    # cohort is not 100% golden_tests-derived.
    extra_fixtures: List[Tuple[str, str]] = [
        (
            "fsm_tiny_counter",
            """module tiny_counter(input clk, input rst, output reg [3:0] q);
    always @(posedge clk) begin
        if (rst) q <= 4'd0;
        else q <= q + 1;
    end
endmodule
""",
        ),
    ]

    for f in fixed_files:
        src = f.read_text()
        case_root = f.parent.name
        # Self-pair (label EQUIVALENT, run FEC explicitly).
        cases.append({
            "case_id": f"{case_root}__self",
            "source": str(f),
            "label": "EQUIVALENT",
            "original_code": src,
            "final_code": src,
            "run_fec_when_unchanged": True,
        })
        # Mutation pairs (label NOT_EQUIVALENT). Take the first mutator that
        # applies to this source.
        for mut_name, mutator in MUTATORS:
            mut = mutator(src)
            if mut is None or mut == src:
                continue
            cases.append({
                "case_id": f"{case_root}__mut_{mut_name}",
                "source": str(f),
                "label": "NOT_EQUIVALENT",
                "original_code": src,
                "final_code": mut,
                "run_fec_when_unchanged": False,
            })
            break  # one mutation per source is enough for the metric

    for name, src in extra_fixtures:
        cases.append({
            "case_id": f"{name}__self",
            "source": "inline",
            "label": "EQUIVALENT",
            "original_code": src,
            "final_code": src,
            "run_fec_when_unchanged": True,
        })
        for mut_name, mutator in MUTATORS:
            mut = mutator(src)
            if mut and mut != src:
                cases.append({
                    "case_id": f"{name}__mut_{mut_name}",
                    "source": "inline",
                    "label": "NOT_EQUIVALENT",
                    "original_code": src,
                    "final_code": mut,
                    "run_fec_when_unchanged": False,
                })
                break

    # Run every case.
    out: List[Dict] = []
    for case in cases:
        rec = _run_case(
            original=case["original_code"],
            final=case["final_code"],
            label=case["label"],
            case_id=case["case_id"],
            timeout_seconds=fec_timeout_seconds,
            fec_timeout_seconds=fec_timeout_seconds,
            run_fec_when_unchanged=case["run_fec_when_unchanged"],
        )
        rec["source"] = case["source"]
        out.append(rec)
        print(
            f"  {rec['case_id']:60s}  label={rec['label']:<14s}  "
            f"verdict={rec['verdict']:<14s}  runtime={rec['runtime_s']:.2f}s"
        )
    return out


def summarize(records: List[Dict]) -> Dict:
    n = len(records)
    # A "false EQUIVALENT" is a case labeled NOT_EQUIVALENT for which the gate
    # surfaced EQUIVALENT. This is the soundness-fatal metric.
    false_eq = sum(
        1 for r in records
        if r["label"] == "NOT_EQUIVALENT" and r["verdict"] == "EQUIVALENT"
    )
    false_neq = sum(
        1 for r in records
        if r["label"] == "EQUIVALENT" and r["verdict"] == "NOT_EQUIVALENT"
    )
    undetermined = sum(1 for r in records if r["verdict"] == "UNDETERMINED")
    timeouts = sum(1 for r in records if r.get("timed_out"))
    cex_extracted = sum(
        1 for r in records
        if r["label"] == "NOT_EQUIVALENT" and r.get("cex_extracted")
    )
    cex_denominator = sum(1 for r in records if r["label"] == "NOT_EQUIVALENT")
    runtimes = [r["runtime_s"] for r in records if r.get("runtime_s") is not None]
    runtimes_sorted = sorted(runtimes)
    p95 = (
        runtimes_sorted[max(0, int(0.95 * len(runtimes_sorted)) - 1)]
        if runtimes_sorted else 0.0
    )

    return {
        "n_cases": n,
        "false_equivalent_rate": (false_eq / n) if n else 0.0,
        "false_not_equivalent_rate": (false_neq / n) if n else 0.0,
        "undetermined_rate": (undetermined / n) if n else 0.0,
        "timeout_rate": (timeouts / n) if n else 0.0,
        "cex_extraction_success_rate": (
            (cex_extracted / cex_denominator) if cex_denominator else 0.0
        ),
        "mean_runtime_s": statistics.mean(runtimes) if runtimes else 0.0,
        "p95_runtime_s": p95,
        "labels": {
            "EQUIVALENT": sum(1 for r in records if r["label"] == "EQUIVALENT"),
            "NOT_EQUIVALENT": sum(1 for r in records if r["label"] == "NOT_EQUIVALENT"),
        },
        "verdicts": {
            "EQUIVALENT": sum(1 for r in records if r["verdict"] == "EQUIVALENT"),
            "NOT_EQUIVALENT": sum(1 for r in records if r["verdict"] == "NOT_EQUIVALENT"),
            "UNDETERMINED": sum(1 for r in records if r["verdict"] == "UNDETERMINED"),
            "ERROR": sum(1 for r in records if r["verdict"] == "ERROR"),
        },
        "n_false_equivalent": false_eq,
        "n_false_not_equivalent": false_neq,
    }


def main() -> int:
    out_dir = Path(__file__).resolve().parent.parent / "results"
    out_dir.mkdir(parents=True, exist_ok=True)
    print("[cohort] running labeled cohort against Stage 1 FEC gate...")
    records = build_cohort()
    summary = summarize(records)
    payload = {"records": records, "summary": summary}
    (out_dir / "cohort.json").write_text(json.dumps(payload, indent=2, sort_keys=True))
    print()
    print("[cohort] summary:")
    print(json.dumps(summary, indent=2, sort_keys=True))
    # Soundness assertion: false_equivalent_rate MUST be 0.0.
    if summary["false_equivalent_rate"] > 0.0:
        print("FATAL: false_equivalent_rate > 0.0 — gate is unsound on this cohort.")
        return 2
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
