"""
B9-followup-2 — deterministic reproducer for the wall-clock overshoot bug.

Pre-fix, `formal_equivalence_check(..., timeout_seconds=T, ...)` could
take up to 2*T wall-clock seconds in `method="auto"` because the equiv
flow and the miter flow were each invoked with a fresh `timeout_seconds`
budget. On `picorv32_regs__B` this manifested as 370-430 s elapsed
against a 120 s budget (see runs/b9_depth_budget_tuning/RESULTS.md).

This reproducer uses `unittest.mock.patch` to make the bug visible in
~5 seconds rather than ~5 minutes. We patch `_run_yosys_script` so each
Yosys invocation sleeps for `min(timeout_seconds, slow_seconds)` and then
returns a benign "timed out" line. The auto branch then triggers the
double-budgeted code path (equiv -> UNDETERMINED -> miter cross-check).

Outputs (relative to this run dir):
    logs/01_reproduce_overshoot.json
    logs/01_reproduce_overshoot.console.log
"""
from __future__ import annotations

import json
import sys
import time
from pathlib import Path
from unittest.mock import patch

HERE = Path(__file__).resolve().parent
RUN_DIR = HERE.parent
REPO = RUN_DIR.parent.parent
sys.path.insert(0, str(REPO))

from shared.formal_equivalence import (  # noqa: E402
    FECStatus,
    formal_equivalence_check,
)

# Trivial combinational + sequential pair so module resolution and SV
# pre-elaboration both pass without calling Yosys themselves. The mocked
# Yosys call is the only externally observable runtime.
GOLD = """
module overshoot_dut (
    input clk,
    input rst,
    input [7:0] a,
    output reg [7:0] q
);
    always @(posedge clk or posedge rst) begin
        if (rst) q <= 8'd0;
        else q <= a;
    end
endmodule
"""

GATE = GOLD  # identical; we only care about wall-clock behaviour here.

BUDGET_SECONDS = 2
SLOW_SECONDS = 2.0  # what the fake yosys call sleeps for.


def _make_fake_yosys(call_log: list):
    """Return a fake `_run_yosys_script` that simulates slow Yosys runs."""

    def fake(script: str, timeout_seconds: int = 120):  # noqa: ARG001
        # Yosys would honour `timeout_seconds` via subprocess.run(timeout=).
        # Pre-fix the wrapper invokes Yosys with the *full* user budget
        # each time, so we mimic that here.
        sleep_for = min(float(timeout_seconds), SLOW_SECONDS)
        call_log.append({
            "passed_timeout_seconds": int(timeout_seconds),
            "slept_seconds": round(sleep_for, 3),
            "script_head": script[:80].replace("\n", " "),
        })
        time.sleep(sleep_for)
        # Mimic subprocess.TimeoutExpired -> -1, "", "Yosys timed out ..."
        return -1, "", f"Yosys timed out after {timeout_seconds}s"

    return fake


def main() -> int:
    call_log: list = []
    fake = _make_fake_yosys(call_log)

    started = time.time()
    with patch(
        "shared.formal_equivalence._run_yosys_script",
        side_effect=fake,
    ):
        result = formal_equivalence_check(
            gold_code=GOLD,
            gate_code=GATE,
            gold_module="overshoot_dut",
            gate_module="overshoot_dut",
            timeout_seconds=BUDGET_SECONDS,
            method="auto",
        )
    elapsed = time.time() - started

    summary = {
        "budget_seconds": BUDGET_SECONDS,
        "wall_clock_seconds": round(elapsed, 3),
        "wall_clock_over_budget": elapsed > BUDGET_SECONDS,
        "wall_clock_over_2x_budget_minus_margin": elapsed > (2 * BUDGET_SECONDS - 0.5),
        "verdict": result.status.value,
        "message_head": (result.message or "")[:300],
        "runtime_seconds_reported_by_wrapper": round(result.runtime_seconds, 3),
        "yosys_calls": call_log,
        "yosys_call_count": len(call_log),
    }

    LOGS = RUN_DIR / "logs"
    LOGS.mkdir(parents=True, exist_ok=True)
    (LOGS / "01_reproduce_overshoot.json").write_text(
        json.dumps(summary, indent=2) + "\n"
    )

    print(json.dumps(summary, indent=2))
    print(
        f"\nBudget: {BUDGET_SECONDS}s; wall-clock: {elapsed:.2f}s; "
        f"verdict: {result.status.value}"
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
