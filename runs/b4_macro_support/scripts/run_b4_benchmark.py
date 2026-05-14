"""
B4 benchmark — measures the FEC macro-shim contract end-to-end.

For each labeled case we run formal_equivalence_check twice (reproducibility
check) and record:

  - the verdict (FECStatus)
  - the method used
  - per-case runtime (s)
  - whether the two runs produced the same verdict

We do NOT report aggregate rates over an unlabeled set: this is a small
hand-curated case list (4 cases), and the eight TESTING_RULES metrics are
computed from the per-case ground truth.

Run from repo root:
    python3 runs/b4_macro_support/scripts/run_b4_benchmark.py

Outputs:
    runs/b4_macro_support/results/results.json
    runs/b4_macro_support/logs/*.yosys.log   (truncated yosys tails)
"""
from __future__ import annotations

import json
import os
import statistics
import sys
import time
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parents[3]
sys.path.insert(0, str(REPO_ROOT))

from shared.formal_equivalence import (  # noqa: E402
    formal_equivalence_check,
    FECStatus,
    yosys_available,
    get_yosys_version,
)

RUN_DIR = REPO_ROOT / "runs" / "b4_macro_support"
LOG_DIR = RUN_DIR / "logs"
RESULTS_DIR = RUN_DIR / "results"
LOG_DIR.mkdir(parents=True, exist_ok=True)
RESULTS_DIR.mkdir(parents=True, exist_ok=True)

PICORV32_PATH = REPO_ROOT / "benchmarks" / "designs" / "picorv32" / "picorv32.v"


# ── Cases ──────────────────────────────────────────────────────────────────
# Each case has:
#   id            : short name
#   description   : human-readable, what we're testing
#   gold / gate   : Verilog source
#   gold_module / gate_module
#   define_macros : dict passed to FEC (or None)
#   expected_set  : set of *acceptable* statuses (the contract)
#   forbidden_set : set of statuses that would be a regression
#   timeout_s     : per-case timeout
#
# Note on "expected_set" vs a single expected value: per TESTING_RULES, we
# do not bias toward a particular verdict — UNDETERMINED is always
# acceptable on sequential designs whose divergence may live past the BMC
# horizon. We only assert what the SOUND verdicts are.

ASSERT_USING_GOLD = """\
module assert_using (
    input  wire clk,
    input  wire rst,
    input  wire [3:0] a,
    output reg  [3:0] q
);
    always @(posedge clk) begin
        if (rst) begin
            q <= 4'h0;
        end else begin
            `assert(a != 4'hF)
            q <= a;
        end
    end
endmodule
"""

ASSERT_USING_GATE_BEHAVIOUR_CHANGING = """\
module assert_using (
    input  wire clk,
    input  wire rst,
    input  wire [3:0] a,
    output reg  [3:0] q
);
    always @(posedge clk) begin
        if (rst) begin
            q <= 4'h0;
        end else begin
            `assert(a != 4'hF)
            q <= a ^ 4'h1;
        end
    end
endmodule
"""


def _picorv32_src() -> str:
    return PICORV32_PATH.read_text()


CASES = [
    {
        "id": "C1_assert_design_no_shim",
        "type": "negative",
        "description": (
            "Design uses `assert(...) but caller forgot to pass "
            "define_macros. Yosys parse must fail; FEC must surface ERROR. "
            "Forbidden: EQUIVALENT (would be a B4 soundness bug)."
        ),
        "gold_factory": lambda: ASSERT_USING_GOLD,
        "gate_factory": lambda: ASSERT_USING_GOLD,
        "gold_module": None,
        "gate_module": None,
        "define_macros": None,
        "expected_set": ["error"],
        "forbidden_set": ["equivalent", "not_equivalent"],
        "timeout_s": 60,
    },
    {
        "id": "C2_assert_design_with_shim_identical",
        "type": "real_rtl",
        "description": (
            "Identical design that uses `assert(...) with the macro shim. "
            "Must prove EQUIVALENT via the equiv flow."
        ),
        "gold_factory": lambda: ASSERT_USING_GOLD,
        "gate_factory": lambda: ASSERT_USING_GOLD,
        "gold_module": None,
        "gate_module": None,
        "define_macros": {"assert": ""},
        "expected_set": ["equivalent"],
        "forbidden_set": ["error", "not_equivalent"],
        "timeout_s": 60,
    },
    {
        "id": "C3_assert_design_with_shim_mutation",
        "type": "negative",
        "description": (
            "Behaviour-changing mutation (XOR with 1) on an assert-using "
            "design, with the shim active. The shim must not mask the diff; "
            "verdict must be NOT_EQUIVALENT (preferred) or UNDETERMINED. "
            "Forbidden: EQUIVALENT (false-safe — B4/B9 soundness bug)."
        ),
        "gold_factory": lambda: ASSERT_USING_GOLD,
        "gate_factory": lambda: ASSERT_USING_GATE_BEHAVIOUR_CHANGING,
        "gold_module": None,
        "gate_module": None,
        "define_macros": {"assert": ""},
        "expected_set": ["not_equivalent", "undetermined"],
        "forbidden_set": ["equivalent"],
        "timeout_s": 60,
    },
    {
        "id": "C4_picorv32_pcpi_mul_identical_with_shim",
        "type": "real_rtl",
        "description": (
            "Real RTL from benchmarks/designs/picorv32/picorv32.v: identical "
            "picorv32_pcpi_mul-vs-itself with the macro shim active. "
            "Acceptable: EQUIVALENT (best) or UNDETERMINED (B9-sound). "
            "Forbidden: ERROR (file must read) or NOT_EQUIVALENT (identical)."
        ),
        "gold_factory": _picorv32_src,
        "gate_factory": _picorv32_src,
        "gold_module": "picorv32_pcpi_mul",
        "gate_module": "picorv32_pcpi_mul",
        "define_macros": {"assert": ""},
        "expected_set": ["equivalent", "undetermined"],
        "forbidden_set": ["error", "not_equivalent"],
        "timeout_s": 180,
    },
]


def run_once(case: dict, attempt: int) -> dict:
    gold = case["gold_factory"]()
    gate = case["gate_factory"]()
    t0 = time.time()
    r = formal_equivalence_check(
        gold, gate,
        gold_module=case["gold_module"],
        gate_module=case["gate_module"],
        timeout_seconds=case["timeout_s"],
        define_macros=case["define_macros"],
    )
    elapsed = time.time() - t0

    # Save yosys log tail per (case, attempt) so we have evidence on disk.
    log_path = LOG_DIR / f"{case['id']}.attempt{attempt}.yosys.log"
    log_path.write_text(r.yosys_log or "")

    return {
        "status": r.status.value,
        "method": r.method.value,
        "message_head": (r.message or "")[:300],
        "runtime_s": round(elapsed, 3),
        "yosys_log_path": str(log_path.relative_to(REPO_ROOT)),
    }


def main() -> int:
    if not yosys_available():
        print("Yosys not available — aborting.")
        return 2

    yosys_version = get_yosys_version() or "unknown"
    print(f"Yosys: {yosys_version}")

    case_results = []
    runtimes = []
    failed = []

    for case in CASES:
        print(f"\n── {case['id']} ──")
        attempts = []
        for attempt in (1, 2):
            res = run_once(case, attempt)
            print(
                f"  attempt {attempt}: status={res['status']:<14} "
                f"method={res['method']:<12} runtime={res['runtime_s']}s"
            )
            attempts.append(res)
            runtimes.append(res["runtime_s"])

        first, second = attempts
        reproducible = (
            first["status"] == second["status"]
            and first["method"] == second["method"]
        )
        verdict = first["status"]
        in_expected = verdict in case["expected_set"]
        in_forbidden = verdict in case["forbidden_set"]
        pass_ = in_expected and not in_forbidden

        if not pass_:
            failed.append(case["id"])

        case_results.append({
            "id": case["id"],
            "type": case["type"],
            "description": case["description"],
            "define_macros": case["define_macros"],
            "expected_set": case["expected_set"],
            "forbidden_set": case["forbidden_set"],
            "attempts": attempts,
            "verdict": verdict,
            "method": first["method"],
            "in_expected": in_expected,
            "in_forbidden": in_forbidden,
            "pass": pass_,
            "reproducible": reproducible,
        })

    # ── Eight TESTING_RULES metrics over the labeled set ─────────────
    # Labels: each case ships with `expected_set` / `forbidden_set` so we
    # can compute per-case correctness deterministically.
    total = len(case_results)
    false_safe = sum(
        1 for c in case_results
        if "equivalent" in c["forbidden_set"] and c["verdict"] == "equivalent"
    )
    false_unsafe = sum(
        1 for c in case_results
        if c["verdict"] == "not_equivalent"
        and "not_equivalent" in c["forbidden_set"]
    )
    undetermined = sum(1 for c in case_results if c["verdict"] == "undetermined")
    timeouts = sum(
        1 for c in case_results
        if "timeout" in (c["attempts"][0]["message_head"] or "").lower()
    )
    reproducibility = all(c["reproducible"] for c in case_results)

    metrics = {
        "labeled_case_count": total,
        "false_equivalent_count": false_safe,
        "false_equivalent_rate": false_safe / total if total else 0.0,
        "false_not_equivalent_count": false_unsafe,
        "false_not_equivalent_rate": false_unsafe / total if total else 0.0,
        "undetermined_count": undetermined,
        "undetermined_rate": undetermined / total if total else 0.0,
        "timeout_count": timeouts,
        "timeout_rate": timeouts / total if total else 0.0,
        # cex extraction: B4 does not introduce new cex paths. NOT measured.
        "cex_extraction_success_rate": None,
        "mean_runtime_s": round(statistics.mean(runtimes), 3) if runtimes else 0.0,
        "p95_runtime_s": round(
            statistics.quantiles(runtimes, n=20)[18], 3
        ) if len(runtimes) >= 2 else (round(runtimes[0], 3) if runtimes else 0.0),
        "reproducibility": "byte-identical-verdict" if reproducibility else "drifted",
    }

    summary = {
        "task": "b4_macro_support",
        "yosys_version": yosys_version,
        "case_count": total,
        "failed_case_ids": failed,
        "all_pass": not failed,
        "metrics": metrics,
        "cases": case_results,
    }

    out_path = RESULTS_DIR / "results.json"
    out_path.write_text(json.dumps(summary, indent=2))
    print(f"\nWrote {out_path}")
    print(f"all_pass={summary['all_pass']}  failed={failed}")
    return 0 if summary["all_pass"] else 1


if __name__ == "__main__":
    raise SystemExit(main())
