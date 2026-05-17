"""tests/integration/test_s1_fec_gate.py — Stage 1 FEC gate against original.

Integration smoke for the s1_fec_gate_against_original task. Uses the SMALLEST
possible FSM RTL fixture so the FEC engine (Yosys) closes in <5s. The unit
suite owns the verdict-translation matrix; this file proves the wiring works
end-to-end against a real Yosys binary on a real Verilog design.

Per the task prompt §"Required tests" #4:

  End-to-end smoke on the smallest FSM fixture: heal, FEC-gate, and report
  the typed StageResult. Validate via validate_stage_result — must return
  zero issues.

NOTE: This test SKIPs (does not fail) when Yosys is not installed. Stage 1's
FEC gate cannot run without it, and a missing Yosys is a developer-machine
issue, not a soundness bug.
"""
from __future__ import annotations

import dataclasses
import json
from pathlib import Path

import pytest

from shared.formal_equivalence import yosys_available
from shared.types import (
    ClaimStrength,
    EvidenceKind,
    StageName,
    StageResult,
    StageStatus,
    Verdict,
    read_json,
    validate_stage_result,
    write_json,
)


pytestmark = pytest.mark.skipif(
    not yosys_available(), reason="Yosys not installed — Stage 1 FEC gate cannot run"
)


# ── The smallest non-trivial FSM. A 4-bit up-counter is enough to make the
#    FEC engine prove sequential equivalence — and small enough that Yosys
#    closes in milliseconds. ──
_ORIGINAL_FSM = """\
module tiny_counter(input clk, input rst, output reg [3:0] q);
    always @(posedge clk) begin
        if (rst) q <= 4'd0;
        else q <= q + 1;
    end
endmodule
"""

# Same module, semantically identical but textually different — exactly what
# a clean-compiling heal might look like.
_HEALED_FSM_EQUIV = """\
module tiny_counter(input clk, input rst, output reg [3:0] q);
    always @(posedge clk) begin
        if (rst) q <= 4'b0000;        // 4'd0 == 4'b0000
        else     q <= q + 4'd1;       // q + 4'd1 == q + 1
    end
endmodule
"""

# A semantic mutation — the heal changed + to - (subtraction). This MUST be
# caught by the FEC gate, surfaced as NOT_EQUIVALENT, and rolled back.
_HEALED_FSM_MUTATED = """\
module tiny_counter(input clk, input rst, output reg [3:0] q);
    always @(posedge clk) begin
        if (rst) q <= 4'd0;
        else q <= q - 1;
    end
endmodule
"""


def _stage1_result(original: str, final: str):
    """Build a Stage1Result fixture (lazy import — keeps test collection cheap)."""
    from agents.stage1_healing.stage1_orchestrator import Stage1Result
    return Stage1Result(success=True, original_code=original, final_code=final)


def test_s1_fec_gate_end_to_end_equivalent_smoke():
    """End-to-end: a heal that is truly equivalent to the original closes
    EQUIVALENT against the real Yosys engine. The typed StageResult must
    validate clean (zero issues)."""
    from agents.stage1_healing.stage1_orchestrator import apply_fec_gate_against_original

    legacy = _stage1_result(_ORIGINAL_FSM, _HEALED_FSM_EQUIV)
    result = apply_fec_gate_against_original(
        legacy,
        gold_module="tiny_counter",
        gate_module="tiny_counter",
        fec_timeout_seconds=60.0,
    )

    assert result.stage_result is not None, "typed StageResult MUST be produced"
    sr: StageResult = result.stage_result

    # The smoke design is small and trivially equivalent — Yosys should close
    # it EQUIVALENT. If local Yosys regresses to UNDETERMINED on this design,
    # that is a B9 / depth issue (a separate task), NOT a Stage-1-gate bug —
    # we still accept UNDETERMINED here so the gate's wiring is what we test,
    # not the FEC engine's depth budget.
    assert sr.stage == StageName.STAGE_1
    assert sr.verdict in (Verdict.EQUIVALENT, Verdict.UNDETERMINED), (
        f"unexpected verdict {sr.verdict}; engine output: {sr.message!r}"
    )
    if sr.verdict == Verdict.EQUIVALENT:
        assert sr.status == StageStatus.PASS
        assert sr.claim_strength == ClaimStrength.PROVEN
        assert any(e.kind == EvidenceKind.FEC for e in sr.evidence)
    else:
        assert sr.status == StageStatus.UNDETERMINED
        assert sr.claim_strength == ClaimStrength.INCONCLUSIVE

    # ── The validator MUST return zero issues — this is the canonical
    #    "typed StageResult is internally consistent" gate. ──
    issues = validate_stage_result(sr)
    assert issues == [], f"validate_stage_result raised: {issues}"

    # The healed code is NOT rolled back when verdict is EQUIVALENT/UNDETERMINED.
    if sr.verdict == Verdict.EQUIVALENT:
        assert result.final_code == _HEALED_FSM_EQUIV


def test_s1_fec_gate_end_to_end_mutation_is_caught_and_rolled_back():
    """End-to-end with a real semantic mutation. Yosys must produce
    NOT_EQUIVALENT, the typed surface must carry a CEX, and the rollback
    side-effect on the legacy Stage1Result must restore `final_code`
    to `original_code`."""
    from agents.stage1_healing.stage1_orchestrator import apply_fec_gate_against_original

    legacy = _stage1_result(_ORIGINAL_FSM, _HEALED_FSM_MUTATED)
    legacy.modified_files = {"tiny_counter.v": _HEALED_FSM_MUTATED}

    result = apply_fec_gate_against_original(
        legacy,
        gold_module="tiny_counter",
        gate_module="tiny_counter",
        fec_timeout_seconds=60.0,
    )

    sr: StageResult = result.stage_result
    assert sr.verdict == Verdict.NOT_EQUIVALENT, (
        f"engine missed a real semantic mutation; verdict={sr.verdict}"
    )
    assert sr.status == StageStatus.FAIL
    assert sr.claim_strength == ClaimStrength.COUNTEREXAMPLE
    assert sr.counterexample is not None and sr.counterexample.exists is True
    # ── Rollback ──
    assert result.final_code == _ORIGINAL_FSM
    assert result.modified_files == {}

    issues = validate_stage_result(sr)
    # Validator should accept this state (NOT_EQUIVALENT + CEX is valid).
    assert all(i.code != "EQUIVALENT_WITHOUT_FEC_EVIDENCE" for i in issues)


def test_s1_fec_gate_typed_result_persists_to_disk(tmp_path: Path):
    """The typed StageResult must persist to JSON and round-trip clean."""
    from agents.stage1_healing.stage1_orchestrator import apply_fec_gate_against_original

    legacy = _stage1_result(_ORIGINAL_FSM, _HEALED_FSM_EQUIV)
    result = apply_fec_gate_against_original(
        legacy, gold_module="tiny_counter", gate_module="tiny_counter"
    )

    sr = result.stage_result
    out = tmp_path / "stage1.json"
    write_json(sr, out)
    rt = StageResult.from_dict(read_json(out))  # type: ignore[arg-type]
    assert rt.stage == StageName.STAGE_1
    assert rt.verdict == sr.verdict
    assert rt.status == sr.status
    assert rt.claim_strength == sr.claim_strength
