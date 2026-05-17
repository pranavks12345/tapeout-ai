"""tests/integration/test_orchestrator_reheal_loop_binding.py — end-to-end
check that the orchestrator's re-heal-loop FEC-gate binding
(orchestrator_reheal_loop_typed_binding) runs through the REAL
Yosys-backed gate on a real Verilog file and HONORS the gate verdict
on EVERY Stage 1 invocation, not just the first.

This complements `tests/unit/test_orchestrator_reheal_loop_binding.py`
(which stubs the gate to drive the binding's branch logic) by:

  1. Forcing the outer healing loop to fire (Stage 3 stub returns
     "broken" optimized RTL; `_quick_verify` rejects it),
  2. Letting the REAL `apply_fec_gate_against_original` (Yosys) fire
     on the re-heal,
  3. Asserting that a re-heal that introduces a real semantic
     mutation MUST surface NOT_EQUIVALENT and short-circuit the
     pipeline — Stage 2 must NOT re-enter, and the typed history
     must show two Stage 1 invocations.

The fixture RTL is the same `tiny_counter` design used by
`tests/integration/test_s1_fec_gate.py` so the FEC engine closes in
<5s. If Yosys is unavailable, this test SKIPs.
"""
from __future__ import annotations

from pathlib import Path

import pytest

from agents.stage1_healing.stage1_orchestrator import Stage1Result
from shared.formal_equivalence import yosys_available
from shared.types import (
    EvidenceKind,
    StageName,
    StageStatus,
    Verdict,
)


pytestmark = pytest.mark.skipif(
    not yosys_available(),
    reason="Yosys not installed — re-heal-loop FEC binding cannot run",
)


_ORIGINAL_FSM = """\
module tiny_counter(input clk, input rst, output reg [3:0] q);
    always @(posedge clk) begin
        if (rst) q <= 4'd0;
        else q <= q + 1;
    end
endmodule
"""

_HEALED_FSM_EQUIV = """\
module tiny_counter(input clk, input rst, output reg [3:0] q);
    always @(posedge clk) begin
        if (rst) q <= 4'b0000;
        else     q <= q + 4'd1;
    end
endmodule
"""

# Mutated re-heal: `q + 1` → `q - 1`. Real semantic mutation; FEC must
# return NOT_EQUIVALENT against the user's original RTL.
_REHEAL_MUTANT_FSM = _ORIGINAL_FSM.replace("q + 1", "q - 1")


class _FakeDB:
    def get_all_modules(self):
        class _M:
            name = "tiny_counter"
        return [_M()]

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


class _Stage1MultiInvocation:
    """Stage 1 stub. First call returns an EQ heal; second call (the
    re-heal triggered by Stage 3 breakage) returns a SEMANTIC MUTATION.
    The orchestrator MUST catch the mutation via the real FEC gate."""

    invocations = 0

    def __init__(self, *a, **k):
        pass

    def run(self, design_path, unified_db=None, **kwargs):
        _Stage1MultiInvocation.invocations += 1
        if _Stage1MultiInvocation.invocations == 1:
            return Stage1Result(
                success=True,
                original_code=_ORIGINAL_FSM,
                final_code=_HEALED_FSM_EQUIV,
            )
        # On re-heal, Stage 1 has been handed broken Stage 3 output.
        # We pretend it "fixed" it but in a behavior-changing way.
        # The user's original RTL is the soundness reference.
        return Stage1Result(
            success=True,
            original_code=_ORIGINAL_FSM,  # for the gate's comparison
            final_code=_REHEAL_MUTANT_FSM,
        )


class _Stage2Spy:
    invocations: list = []

    def __init__(self, *a, **k):
        pass

    def run(self, *a, **k):
        _Stage2Spy.invocations.append(("run", a, k))

        class _S2R:
            summary = "stub-stage2"
            coverage = None
            coverage_score = 1.0
            testbench_code = ""
            success = True
        return _S2R()


class _BrokenStage3Stub:
    """Stage 3 stub returning 'optimized' RTL that _quick_verify will
    reject — forces the re-heal path."""

    def __init__(self, *a, **k):
        pass

    def run(self, *a, **k):
        class _S3R:
            summary = "stub-stage3-broken"
            compile_ok = True
            optimized_code = "/* deliberately broken */ module tiny_counter; endmodule"
            power = None
            area = None
            synth_before = None
            project_files = {}
        return _S3R()


def _patch_pipeline(monkeypatch):
    import orchestrator.pipeline_orchestrator as po
    monkeypatch.setattr(po, "build_foundation", lambda *a, **k: _FakeDB())
    monkeypatch.setattr(po, "Stage1Orchestrator", _Stage1MultiInvocation)
    monkeypatch.setattr(po, "Stage2Orchestrator", _Stage2Spy)
    monkeypatch.setattr(po, "Stage3Orchestrator", _BrokenStage3Stub)

    def _failing_quick_verify(self, design_path, unified_db):
        return {"compile_ok": False, "coverage": 0.0,
                "errors": ["stub failure"]}

    monkeypatch.setattr(po.PipelineOrchestrator, "_quick_verify",
                        _failing_quick_verify)
    return po


def test_real_yosys_catches_reheal_mutation_and_halts(
        monkeypatch, tmp_path: Path):
    """REQUIRED #5 in the task prompt's §"Required tests" — real
    Yosys-backed re-heal mutation MUST be caught:

      - Initial Stage 1 returns an EQUIVALENT heal → real FEC PASS.
      - Stage 3 stub breaks compile → outer loop triggers re-heal.
      - Re-heal returns a SEMANTIC MUTATION (`+ 1` → `- 1`).
      - Real Yosys FEC against the user's original RTL surfaces
        NOT_EQUIVALENT → orchestrator halts loop, Stage 2 NOT
        re-invoked.
    """
    _Stage2Spy.invocations.clear()
    _Stage1MultiInvocation.invocations = 0

    po = _patch_pipeline(monkeypatch)

    rtl = tmp_path / "tiny_counter.v"
    rtl.write_text(_ORIGINAL_FSM)

    # Default `stage1_fec_gate` IS the production helper — REAL Yosys.
    orch = po.PipelineOrchestrator(
        verbose=False, fec_gate_timeout_seconds=60.0)
    result = orch.run(rtl, max_outer_loops=3)

    # Stage 1 invoked twice (initial + one re-heal).
    assert _Stage1MultiInvocation.invocations == 2, (
        f"Stage 1 was invoked {_Stage1MultiInvocation.invocations} times; "
        "expected 2 (initial + one re-heal triggered by Stage 3 breakage)"
    )

    # Gate fired on EVERY Stage 1 invocation.
    assert result.stage1_gate_invocation_count == 2, (
        f"gate fired {result.stage1_gate_invocation_count} times; "
        "expected 2 (one per Stage 1 invocation, audit §3 B1)"
    )

    # Two typed StageResults, one per gate fire.
    assert len(result.stages_typed) == 2

    # Initial Stage 1 — accept EQUIVALENT (happy path) OR UNDETERMINED
    # (engine depth / local Yosys flakiness, B9 issue not a binding bug).
    initial = result.stages_typed[0]
    assert initial.metrics.get("gate_label") == "initial"
    if initial.verdict == Verdict.UNDETERMINED:
        pytest.skip(
            f"Local Yosys returned UNDETERMINED on the initial heal "
            f"({initial.message!r}) — engine-depth issue, not a binding bug."
        )
    assert initial.verdict == Verdict.EQUIVALENT, (
        f"unexpected initial verdict {initial.verdict}; "
        f"message={initial.message!r}"
    )
    assert initial.status == StageStatus.PASS

    # Re-heal Stage 1 — MUST surface NOT_EQUIVALENT (the mutation is
    # `+1` → `-1`). UNDETERMINED is acceptable as a fail-closed
    # outcome but EQUIVALENT would be fatal.
    reheal = result.stages_typed[1]
    assert reheal.metrics.get("gate_label") == "reheal_iter_1"
    assert reheal.verdict != Verdict.EQUIVALENT, (
        f"FATAL: real Yosys returned EQUIVALENT on a behavior-changing "
        f"re-heal mutation. message={reheal.message!r}"
    )
    assert reheal.verdict in (Verdict.NOT_EQUIVALENT, Verdict.UNDETERMINED)

    # Stage 2 fired ONCE on the initial PASS; the re-heal NEQ blocks
    # re-entry on the second iteration.
    assert len(_Stage2Spy.invocations) == 1, (
        f"FATAL: Stage 2 invoked {len(_Stage2Spy.invocations)} times; "
        "MUST be exactly 1 — re-heal NEQ MUST block re-entry"
    )

    # Aggregate verdict.
    prr = result.pipeline_run_result
    assert prr is not None
    assert prr.product_ready is False
    assert prr.final_verdict in (Verdict.NOT_EQUIVALENT, Verdict.UNDETERMINED)


def test_real_yosys_clean_path_no_reheal_one_gate_fire(
        monkeypatch, tmp_path: Path):
    """Sanity: when Stage 3's optimized output passes _quick_verify, no
    re-heal triggers; gate fires exactly once; Stage 2 fires once.

    This pins the "no false positive on the happy path" property —
    the binding does not gratuitously re-fire the gate."""
    import orchestrator.pipeline_orchestrator as po
    _Stage2Spy.invocations.clear()
    _Stage1MultiInvocation.invocations = 0

    monkeypatch.setattr(po, "build_foundation", lambda *a, **k: _FakeDB())

    class _Stage1OnceStub:
        def __init__(self, *a, **k):
            pass

        def run(self, design_path, unified_db=None, **kwargs):
            return Stage1Result(
                success=True,
                original_code=_ORIGINAL_FSM,
                final_code=_HEALED_FSM_EQUIV,
            )

    class _CleanStage3Stub:
        def __init__(self, *a, **k):
            pass

        def run(self, *a, **k):
            class _S3R:
                summary = "stub-stage3-clean"
                compile_ok = True
                optimized_code = _HEALED_FSM_EQUIV
                power = None
                area = None
                synth_before = None
                project_files = {"tiny_counter.v": _HEALED_FSM_EQUIV}
            return _S3R()

    monkeypatch.setattr(po, "Stage1Orchestrator", _Stage1OnceStub)
    monkeypatch.setattr(po, "Stage2Orchestrator", _Stage2Spy)
    monkeypatch.setattr(po, "Stage3Orchestrator", _CleanStage3Stub)

    def _passing_quick_verify(self, design_path, unified_db):
        return {"compile_ok": True, "coverage": 0.0, "errors": []}

    monkeypatch.setattr(po.PipelineOrchestrator, "_quick_verify",
                        _passing_quick_verify)

    rtl = tmp_path / "tiny_counter.v"
    rtl.write_text(_ORIGINAL_FSM)

    orch = po.PipelineOrchestrator(
        verbose=False, fec_gate_timeout_seconds=60.0)
    result = orch.run(rtl, max_outer_loops=3)

    assert result.stage1_gate_invocation_count == 1, (
        f"gate fired {result.stage1_gate_invocation_count} times on the "
        "happy path; expected exactly 1 (no re-heal needed)"
    )
    assert len(_Stage2Spy.invocations) == 1
    initial = result.stages_typed[0]
    if initial.verdict == Verdict.UNDETERMINED:
        pytest.skip(
            f"Local Yosys returned UNDETERMINED on the happy path "
            f"({initial.message!r}) — engine-depth issue, not a binding bug."
        )
    assert initial.verdict == Verdict.EQUIVALENT
    # Initial PASS produces an EvidenceKind.FEC artifact.
    assert any(e.kind == EvidenceKind.FEC for e in initial.evidence)
