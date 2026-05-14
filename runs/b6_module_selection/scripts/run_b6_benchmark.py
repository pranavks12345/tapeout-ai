"""
B6 benchmark — measures the FEC module-selection contract end-to-end.

For each labeled case we run formal_equivalence_check twice (reproducibility
check) and record:

  - the verdict (FECStatus)
  - the method used
  - per-case runtime (s)
  - whether the two runs produced the same verdict
  - whether the discovered_modules list was populated as expected

The cases cover every B6 contract bullet:

  C1  explicit correct module in a helper file       → EQUIVALENT
  C2  explicit helper-module direct target           → EQUIVALENT
  C3  explicit WRONG module name (typo)              → ERROR + discovery
  C4  ambiguous file, no explicit, identical inputs  → ERROR (no silent fallback)
  C5  explicit non-last module (target_mod first)    → EQUIVALENT
  C6  helper file, gate mutated, explicit top        → NOT_EQUIVALENT (or UNDETERMINED)
  C7  real RTL: picorv32.v, no explicit module       → ERROR (multi-top ambiguity)
  C8  real RTL: picorv32.v, explicit picorv32_pcpi_mul (not last) → EQUIV or UNDETERM

We do NOT report aggregate rates over an unlabeled set: this is a hand-curated
case list. The eight TESTING_RULES metrics are computed from per-case ground
truth (`expected_set` / `forbidden_set`).

Run from repo root:
    python3 runs/b6_module_selection/scripts/run_b6_benchmark.py
"""
from __future__ import annotations

import json
import statistics
import sys
import time
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parents[3]
sys.path.insert(0, str(REPO_ROOT))

from shared.formal_equivalence import (  # noqa: E402
    formal_equivalence_check,
    yosys_available,
    get_yosys_version,
)

RUN_DIR = REPO_ROOT / "runs" / "b6_module_selection"
LOG_DIR = RUN_DIR / "logs"
RESULTS_DIR = RUN_DIR / "results"
LOG_DIR.mkdir(parents=True, exist_ok=True)
RESULTS_DIR.mkdir(parents=True, exist_ok=True)

PICORV32_PATH = REPO_ROOT / "benchmarks" / "designs" / "picorv32" / "picorv32.v"


# ── Fixtures (kept in-sync with tests/unit/test_formal_equivalence.py) ────

HELPER_FILE_GOLD = """\
module helper (
    input  wire [3:0] x,
    output wire [3:0] y
);
    assign y = ~x;
endmodule

module top_mod (
    input  wire [3:0] a,
    output wire [3:0] b
);
    wire [3:0] inv_a;
    helper h0 (.x(a), .y(inv_a));
    assign b = inv_a;
endmodule
"""

HELPER_FILE_GATE_MUTATED = """\
module helper (
    input  wire [3:0] x,
    output wire [3:0] y
);
    assign y = ~x;
endmodule

module top_mod (
    input  wire [3:0] a,
    output wire [3:0] b
);
    wire [3:0] inv_a;
    helper h0 (.x(a), .y(inv_a));
    assign b = inv_a ^ 4'h1;
endmodule
"""

TARGET_NOT_LAST = """\
module target_mod (
    input  wire [3:0] a,
    output wire [3:0] b
);
    assign b = a + 4'd1;
endmodule

module unused_helper (
    input  wire [3:0] x,
    output wire [3:0] y
);
    assign y = x & 4'hF;
endmodule

module trailing_top (
    input  wire [3:0] p,
    output wire [3:0] q
);
    assign q = ~p;
endmodule
"""


def _picorv32_src() -> str:
    return PICORV32_PATH.read_text()


CASES = [
    {
        "id": "C1_helper_file_explicit_top_identical",
        "type": "integration",
        "description": (
            "Top+helper file, explicit `top_mod` on both sides, identical "
            "inputs. Must prove EQUIVALENT."
        ),
        "gold_factory": lambda: HELPER_FILE_GOLD,
        "gate_factory": lambda: HELPER_FILE_GOLD,
        "gold_module": "top_mod",
        "gate_module": "top_mod",
        "define_macros": None,
        "expected_set": ["equivalent"],
        "forbidden_set": ["error", "not_equivalent"],
        "timeout_s": 60,
    },
    {
        "id": "C2_helper_file_explicit_helper_identical",
        "type": "integration",
        "description": (
            "Top+helper file, explicit `helper` (leaf cell) on both sides, "
            "identical. Targeting helpers directly is a B6 contract item."
        ),
        "gold_factory": lambda: HELPER_FILE_GOLD,
        "gate_factory": lambda: HELPER_FILE_GOLD,
        "gold_module": "helper",
        "gate_module": "helper",
        "define_macros": None,
        "expected_set": ["equivalent"],
        "forbidden_set": ["error", "not_equivalent"],
        "timeout_s": 60,
    },
    {
        "id": "C3_wrong_module_name_is_error",
        "type": "negative",
        "description": (
            "Typo'd `gold_module` — file does not contain that name. Must "
            "ERROR up-front with the discovered modules surfaced. Must NOT "
            "drop through to Yosys with a cryptic message."
        ),
        "gold_factory": lambda: HELPER_FILE_GOLD,
        "gate_factory": lambda: HELPER_FILE_GOLD,
        "gold_module": "no_such_module",
        "gate_module": "top_mod",
        "define_macros": None,
        "expected_set": ["error"],
        "forbidden_set": ["equivalent", "not_equivalent", "undetermined"],
        "timeout_s": 60,
    },
    {
        "id": "C4_ambiguous_no_explicit_is_error",
        "type": "negative",
        "description": (
            "Three independent top candidates, no explicit module. Pre-B6 "
            "would silently pick `trailing_top` and return EQUIVALENT for "
            "identical inputs — a quiet trust regression. B6 must ERROR."
        ),
        "gold_factory": lambda: TARGET_NOT_LAST,
        "gate_factory": lambda: TARGET_NOT_LAST,
        "gold_module": None,
        "gate_module": None,
        "define_macros": None,
        "expected_set": ["error"],
        "forbidden_set": ["equivalent", "not_equivalent", "undetermined"],
        "timeout_s": 60,
    },
    {
        "id": "C5_target_not_last_explicit",
        "type": "integration",
        "description": (
            "`target_mod` is the FIRST of 3 top candidates. Pre-B6 auto-"
            "detect could never reach it. With explicit selection it must "
            "verify cleanly."
        ),
        "gold_factory": lambda: TARGET_NOT_LAST,
        "gate_factory": lambda: TARGET_NOT_LAST,
        "gold_module": "target_mod",
        "gate_module": "target_mod",
        "define_macros": None,
        "expected_set": ["equivalent"],
        "forbidden_set": ["error", "not_equivalent"],
        "timeout_s": 60,
    },
    {
        "id": "C6_explicit_top_catches_mutation",
        "type": "negative",
        "description": (
            "Behaviour-changing mutation on `top_mod` (XOR with 1) with "
            "explicit selection. Verdict must NOT be EQUIVALENT — preferred "
            "NOT_EQUIVALENT, UNDETERMINED acceptable. Confirms module "
            "selection does not mask real mismatches."
        ),
        "gold_factory": lambda: HELPER_FILE_GOLD,
        "gate_factory": lambda: HELPER_FILE_GATE_MUTATED,
        "gold_module": "top_mod",
        "gate_module": "top_mod",
        "define_macros": None,
        "expected_set": ["not_equivalent", "undetermined"],
        "forbidden_set": ["equivalent"],
        "timeout_s": 60,
    },
    {
        "id": "C7_picorv32_no_explicit_is_error",
        "type": "real_rtl",
        "description": (
            "Real RTL: picorv32.v (8 modules, 4 non-instantiated). No "
            "explicit module — auto-detect must surface ERROR listing the "
            "candidates. Pre-B6 silently picked `picorv32_wb`."
        ),
        "gold_factory": _picorv32_src,
        "gate_factory": _picorv32_src,
        "gold_module": None,
        "gate_module": None,
        "define_macros": {"assert": ""},
        "expected_set": ["error"],
        "forbidden_set": ["equivalent", "not_equivalent"],
        "timeout_s": 60,
    },
    {
        "id": "C8_picorv32_explicit_pcpi_mul_not_last",
        "type": "real_rtl",
        "description": (
            "Real RTL: picorv32_pcpi_mul is the 3rd of 8 modules in "
            "picorv32.v — not the last. Explicit selection must verify "
            "this specific module. EQUIVALENT (best) or UNDETERMINED "
            "(B9-sound) acceptable; ERROR/NOT_EQUIVALENT forbidden."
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

    log_path = LOG_DIR / f"{case['id']}.attempt{attempt}.yosys.log"
    log_path.write_text(r.yosys_log or "")

    return {
        "status": r.status.value,
        "method": r.method.value,
        "message_head": (r.message or "")[:400],
        "runtime_s": round(elapsed, 3),
        "gold_module_resolved": r.gold_module,
        "gate_module_resolved": r.gate_module,
        "discovered_modules": r.discovered_modules,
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
            "gold_module": case["gold_module"],
            "gate_module": case["gate_module"],
            "define_macros": case["define_macros"],
            "expected_set": case["expected_set"],
            "forbidden_set": case["forbidden_set"],
            "attempts": attempts,
            "verdict": verdict,
            "method": first["method"],
            "discovered_modules": first["discovered_modules"],
            "in_expected": in_expected,
            "in_forbidden": in_forbidden,
            "pass": pass_,
            "reproducible": reproducible,
        })

    # ── Eight TESTING_RULES metrics over the labeled set ─────────────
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
        # B6 introduces no new counterexample paths — cex extraction is unchanged.
        "cex_extraction_success_rate": None,
        "mean_runtime_s": round(statistics.mean(runtimes), 3) if runtimes else 0.0,
        "p95_runtime_s": round(
            statistics.quantiles(runtimes, n=20)[18], 3
        ) if len(runtimes) >= 2 else (round(runtimes[0], 3) if runtimes else 0.0),
        "reproducibility": "byte-identical-verdict" if reproducibility else "drifted",
    }

    summary = {
        "task": "b6_module_selection",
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
