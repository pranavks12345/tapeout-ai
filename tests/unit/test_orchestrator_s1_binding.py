"""tests/unit/test_orchestrator_s1_binding.py — orchestrator Stage 1 typed
FEC-gate binding (orchestrator_s1_typed_binding).

Anchored in:
- runs/s1_fec_gate_against_original/RESULTS.md (the gate helper this task wires up)
- shared/types.py (StageResult / StageStatus / Verdict / PipelineRunResult — locked)
- orchestrator/pipeline_orchestrator.py (the binding under test)

Contract under test:

  After Stage 1 runs in the orchestrator, the orchestrator MUST:

    1. Invoke `apply_fec_gate_against_original` (the typed FEC gate)
       BEFORE handing control to Stage 2.
    2. Gate Stage 2 entry on `stage_result.status == StageStatus.PASS`.
       Any other value (FAIL / UNDETERMINED / ERROR / SKIPPED) MUST
       short-circuit — Stage 2 is NOT invoked.
    3. Produce a typed `PipelineRunResult` with the Stage 1 typed
       verdict in `stages[0]` and `product_ready=False` on every
       non-PASS path.
    4. NEVER consult the legacy `Stage1Result.success` field (compile-
       clean only) for the gate decision.
    5. On `timed_out=True`, NEVER surface PASS — defensive clamp at the
       orchestrator boundary even if the inner helper leaked one.

All four required unit cases live here; the fifth (integration) lives
under `tests/integration/test_orchestrator_s1_binding.py`.

The tests are *structural* — they stub Foundation, Stage 1's runner,
Stage 2 / Stage 3 / Stage 4 / Timing so the surface tested is only the
orchestrator's binding logic. The gate itself is fully covered by
`tests/unit/test_pipeline_contracts.py` (227+ checks) and
`tests/integration/test_s1_fec_gate.py` (real Yosys round-trip).
"""
from __future__ import annotations

import dataclasses
from pathlib import Path
from typing import Any, Optional

import pytest

import orchestrator.pipeline_orchestrator as po
from agents.stage1_healing.stage1_orchestrator import Stage1Result
from shared.types import (
    ClaimStrength,
    CounterexampleRef,
    EvidenceArtifact,
    EvidenceKind,
    PipelineRunResult,
    StageName,
    StageResult,
    StageStatus,
    Verdict,
)


# ─────────────────────────────────────────────────────────────────────────────
# Fixtures: a tiny FSM the harness can write to disk and a set of stubs that
# bypass every real stage so we can isolate the orchestrator's binding.
# ─────────────────────────────────────────────────────────────────────────────


_ORIGINAL_RTL = """\
module tiny(input clk, input rst, output reg [3:0] q);
    always @(posedge clk) begin
        if (rst) q <= 4'd0;
        else q <= q + 1;
    end
endmodule
"""

_HEALED_RTL_EQUIV = """\
module tiny(input clk, input rst, output reg [3:0] q);
    always @(posedge clk) begin
        if (rst) q <= 4'b0000;
        else     q <= q + 4'd1;
    end
endmodule
"""


class _FakeDB:
    """Minimal stand-in for `UnifiedDatabase` — only the methods the
    orchestrator calls on the Foundation result."""

    def get_all_modules(self):
        class _M:
            name = "tiny"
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


class _FakeStage1Orchestrator:
    """Stub Stage 1: returns a `Stage1Result` whose `final_code` differs
    from `original_code`, simulating a clean-compiling heal that the FEC
    gate is responsible for either blessing or rolling back."""

    def __init__(self, *a, **k):
        self.invoked = False

    def run(self, design_path, unified_db=None, **kwargs):
        self.invoked = True
        return Stage1Result(
            success=True,
            original_code=_ORIGINAL_RTL,
            final_code=_HEALED_RTL_EQUIV,
        )


class _Stage2Spy:
    """Track whether Stage 2 was invoked. Used to assert
    short-circuit semantics on every non-PASS Stage 1 gate."""

    invocations: list[Any] = []

    def __init__(self, *a, **k):
        pass

    def run(self, *a, **k):
        _Stage2Spy.invocations.append(("run", a, k))

        class _S2R:
            summary = "stub-stage2"
            coverage = None
            coverage_score = 0.0
            testbench_code = ""
            success = True
        return _S2R()


class _Stage3Spy:
    invocations: list[Any] = []

    def __init__(self, *a, **k):
        pass

    def run(self, *a, **k):
        _Stage3Spy.invocations.append(("run", a, k))

        class _S3R:
            summary = "stub-stage3"
            compile_ok = True
            optimized_code = _HEALED_RTL_EQUIV
            power = None
            area = None
            synth_before = None
            project_files = {"tiny.v": _HEALED_RTL_EQUIV}
        return _S3R()


@pytest.fixture(autouse=True)
def _reset_spies():
    _Stage2Spy.invocations.clear()
    _Stage3Spy.invocations.clear()
    yield


@pytest.fixture
def patched_orchestrator(monkeypatch, tmp_path):
    """Patch Foundation + every stage but Stage 1's gate so we can drive
    the orchestrator without invoking real Yosys / OpenROAD / etc."""

    monkeypatch.setattr(po, "build_foundation", lambda *a, **k: _FakeDB())
    monkeypatch.setattr(po, "Stage1Orchestrator", _FakeStage1Orchestrator)
    monkeypatch.setattr(po, "Stage2Orchestrator", _Stage2Spy)
    monkeypatch.setattr(po, "Stage3Orchestrator", _Stage3Spy)
    # Defang Timing + Stage 4 — on machines where Docker + OpenROAD ARE
    # available (e.g. macOS dev with the openlane image pulled), the
    # default `_run_timing` / `_run_stage4` paths kick off real Docker
    # synthesis which can stall for minutes. This fixture isn't about
    # exercising Stage 4 — it's about Stage 1's typed gate semantics.
    # Stub both to return None so the post-Stage-3 chain is a fast no-op.
    monkeypatch.setattr(po.PipelineOrchestrator, "_run_timing",
                        lambda *a, **k: None)
    monkeypatch.setattr(po.PipelineOrchestrator, "_run_stage4",
                        lambda *a, **k: None)

    rtl_path = tmp_path / "tiny.v"
    rtl_path.write_text(_ORIGINAL_RTL)
    return rtl_path


def _typed_stage1_result(
    status: StageStatus,
    verdict: Optional[Verdict],
    *,
    timed_out: bool = False,
    with_fec_evidence: bool = True,
    with_cex: bool = False,
) -> StageResult:
    """Build a `StageResult` shaped like the FEC gate would emit."""
    claim_strength = {
        StageStatus.PASS: ClaimStrength.PROVEN,
        StageStatus.FAIL: ClaimStrength.COUNTEREXAMPLE,
        StageStatus.UNDETERMINED: ClaimStrength.INCONCLUSIVE,
        StageStatus.ERROR: ClaimStrength.ERROR,
    }[status]
    evidence: list[EvidenceArtifact] = []
    if with_fec_evidence and verdict in (Verdict.EQUIVALENT,
                                          Verdict.NOT_EQUIVALENT):
        evidence.append(EvidenceArtifact(
            kind=EvidenceKind.FEC if verdict == Verdict.EQUIVALENT
            else EvidenceKind.COUNTEREXAMPLE,
            path=f"stage1/fec.{verdict.value.lower()}.log",
            description="stub fec evidence",
        ))
    if status == StageStatus.PASS and verdict == Verdict.EQUIVALENT and not evidence:
        evidence.append(EvidenceArtifact(
            kind=EvidenceKind.FEC,
            path="stage1/fec.equivalent.log",
            description="stub fec evidence",
        ))
    cex = (CounterexampleRef(exists=True, summary="stub cex")
           if with_cex else CounterexampleRef(exists=False))
    return StageResult(
        stage=StageName.STAGE_1,
        status=status,
        verdict=verdict,
        claim_strength=claim_strength,
        message=f"stub gate verdict={verdict.value if verdict else 'NONE'}",
        timed_out=timed_out,
        timeout_seconds=120.0,
        evidence=evidence,
        counterexample=cex,
        metrics={"stub": True},
    )


def _stub_gate(typed: StageResult):
    """Build a `stage1_fec_gate` stub that sets `stage_result` on the
    legacy `Stage1Result` and returns it. Mirrors
    `apply_fec_gate_against_original`'s contract."""

    def _gate(legacy: Stage1Result, **kwargs):
        legacy.stage_result = typed
        if typed.verdict == Verdict.NOT_EQUIVALENT:
            # Mirror the helper's rollback side-effect so tests stay
            # faithful to the real gate's contract.
            legacy.final_code = legacy.original_code
            legacy.modified_files = {}
        return legacy

    return _gate


# ─────────────────────────────────────────────────────────────────────────────
# Required tests — one per prompt §"Required tests" 1–4
# ─────────────────────────────────────────────────────────────────────────────


def test_orchestrator_advances_to_stage2_when_typed_status_is_pass(
    patched_orchestrator,
):
    """REQUIRED #1. A `stage_result.status == PASS` MUST admit Stage 2."""
    rtl = patched_orchestrator
    typed = _typed_stage1_result(StageStatus.PASS, Verdict.EQUIVALENT)
    orch = po.PipelineOrchestrator(
        verbose=False, stage1_fec_gate=_stub_gate(typed)
    )

    result = orch.run(rtl)

    assert _Stage2Spy.invocations, (
        "Stage 2 MUST be invoked when the typed Stage 1 status is PASS"
    )
    assert result.stage1_gate_invoked is True
    assert result.stage1_gate_short_circuited is False
    assert result.pipeline_run_result is not None
    prr = result.pipeline_run_result
    assert prr.stages, "PipelineRunResult must carry the typed Stage 1 result"
    assert prr.stages[0].status == StageStatus.PASS
    assert prr.stages[0].verdict == Verdict.EQUIVALENT
    assert any(e.kind == EvidenceKind.FEC for e in prr.stages[0].evidence)


def test_orchestrator_short_circuits_when_typed_status_is_fail_neq(
    patched_orchestrator,
):
    """REQUIRED #2. NEQ verdict (`status=FAIL`) MUST NOT advance to Stage 2.
    The orchestrator-level `final_verdict` MUST be `Verdict.NOT_EQUIVALENT`.
    The legacy `Stage1Result.success` field is NOT consulted (we set it
    True deliberately to prove the gate ignores it)."""
    rtl = patched_orchestrator
    typed = _typed_stage1_result(
        StageStatus.FAIL, Verdict.NOT_EQUIVALENT, with_cex=True
    )

    orch = po.PipelineOrchestrator(
        verbose=False, stage1_fec_gate=_stub_gate(typed)
    )
    result = orch.run(rtl)

    assert not _Stage2Spy.invocations, (
        "Stage 2 MUST NOT be invoked when Stage 1 typed verdict is NOT_EQUIVALENT"
    )
    assert result.stage1_gate_invoked is True
    assert result.stage1_gate_short_circuited is True
    prr = result.pipeline_run_result
    assert prr is not None
    assert prr.final_verdict == Verdict.NOT_EQUIVALENT
    assert prr.product_ready is False
    assert prr.status == StageStatus.FAIL
    # Confirm we did NOT consult the legacy `.success` (which the stub
    # Stage 1 set to True) for the gate decision.
    assert result.stage1.success is True
    assert result.stage1.stage_result.status == StageStatus.FAIL


def test_orchestrator_short_circuits_when_typed_status_is_undetermined(
    patched_orchestrator,
):
    """REQUIRED #3. UNDETERMINED MUST NOT advance.
    `final_verdict=UNDETERMINED + product_ready=False`."""
    rtl = patched_orchestrator
    typed = _typed_stage1_result(
        StageStatus.UNDETERMINED, Verdict.UNDETERMINED,
        with_fec_evidence=False,
    )
    orch = po.PipelineOrchestrator(
        verbose=False, stage1_fec_gate=_stub_gate(typed)
    )
    result = orch.run(rtl)

    assert not _Stage2Spy.invocations, (
        "UNDETERMINED MUST NOT advance — never advance under uncertainty"
    )
    assert result.stage1_gate_short_circuited is True
    prr = result.pipeline_run_result
    assert prr is not None
    assert prr.final_verdict == Verdict.UNDETERMINED
    assert prr.product_ready is False
    assert prr.status == StageStatus.UNDETERMINED


def test_orchestrator_short_circuits_when_timed_out_true(patched_orchestrator):
    """REQUIRED #4 (negative). `timed_out=True` MUST set
    `product_ready=False` and stop. NEVER PASS — even if the inner gate
    somehow returned PASS, the orchestrator boundary defensively clamps."""
    rtl = patched_orchestrator
    # First: a "well-behaved" timeout — the inner helper already mapped
    # to UNDETERMINED. We verify orchestrator still short-circuits.
    typed = _typed_stage1_result(
        StageStatus.UNDETERMINED, Verdict.UNDETERMINED, timed_out=True,
        with_fec_evidence=False,
    )
    orch = po.PipelineOrchestrator(
        verbose=False, stage1_fec_gate=_stub_gate(typed)
    )
    result = orch.run(rtl)
    assert not _Stage2Spy.invocations
    prr = result.pipeline_run_result
    assert prr is not None
    assert prr.product_ready is False
    assert prr.status != StageStatus.PASS
    assert prr.stages[0].timed_out is True

    # Second (defensive clamp): a misbehaving inner gate leaks `PASS`
    # alongside `timed_out=True`. The orchestrator MUST clamp this to
    # UNDETERMINED — `timed_out + PASS` is never product-ready.
    _Stage2Spy.invocations.clear()
    leaky_typed = _typed_stage1_result(
        StageStatus.PASS, Verdict.EQUIVALENT, timed_out=True
    )
    orch2 = po.PipelineOrchestrator(
        verbose=False, stage1_fec_gate=_stub_gate(leaky_typed)
    )
    result2 = orch2.run(rtl)
    assert not _Stage2Spy.invocations, (
        "timed_out=True MUST be clamped to non-PASS at the orchestrator boundary"
    )
    prr2 = result2.pipeline_run_result
    assert prr2 is not None
    assert prr2.product_ready is False
    assert prr2.stages[0].status == StageStatus.UNDETERMINED
    assert prr2.stages[0].verdict == Verdict.UNDETERMINED


# ─────────────────────────────────────────────────────────────────────────────
# Supporting tests
# ─────────────────────────────────────────────────────────────────────────────


def test_orchestrator_records_error_on_gate_exception(patched_orchestrator):
    """If the gate raises, the orchestrator MUST record an ERROR typed
    StageResult and short-circuit. Never fall through to Stage 2 on a
    gate bug — falling through would mean an unguarded heal reaches
    downstream stages, which is the failure mode this task closes."""
    rtl = patched_orchestrator

    def _raising_gate(legacy, **kwargs):
        raise RuntimeError("simulated gate fault")

    orch = po.PipelineOrchestrator(
        verbose=False, stage1_fec_gate=_raising_gate
    )
    result = orch.run(rtl)

    assert not _Stage2Spy.invocations
    assert result.stage1_gate_invoked is True
    assert result.stage1_gate_short_circuited is True
    prr = result.pipeline_run_result
    assert prr is not None
    assert prr.stages[0].status == StageStatus.ERROR
    assert prr.stages[0].verdict == Verdict.ERROR
    assert prr.product_ready is False


def test_orchestrator_legacy_success_field_is_not_consulted_for_gate(
    patched_orchestrator,
):
    """Belt-and-braces guard: even with `Stage1Result.success=True`, a
    typed FAIL MUST block Stage 2. This is what makes the binding
    soundness-equivalent to closing the audit's §4 hole."""
    rtl = patched_orchestrator
    # Stage1Result.success defaults to True from `_FakeStage1Orchestrator`.
    typed = _typed_stage1_result(
        StageStatus.FAIL, Verdict.NOT_EQUIVALENT, with_cex=True
    )
    orch = po.PipelineOrchestrator(
        verbose=False, stage1_fec_gate=_stub_gate(typed)
    )
    result = orch.run(rtl)
    # The contract: success-true is irrelevant; FAIL still blocks.
    assert result.stage1.success is True
    assert not _Stage2Spy.invocations


def test_orchestrator_pipeline_run_result_present_on_pass_path(
    patched_orchestrator,
):
    """Even on the PASS path (where Stage 2 advances), the orchestrator
    MUST publish a `PipelineRunResult` with Stage 1's typed result in
    `stages[0]`. Downstream stages have not migrated yet — that's
    captured in `product_ready` reflecting only Stage 1's status."""
    rtl = patched_orchestrator
    typed = _typed_stage1_result(StageStatus.PASS, Verdict.EQUIVALENT)
    orch = po.PipelineOrchestrator(
        verbose=False, stage1_fec_gate=_stub_gate(typed)
    )
    result = orch.run(rtl)
    prr = result.pipeline_run_result
    assert prr is not None
    assert len(prr.stages) == 1
    assert prr.stages[0].stage == StageName.STAGE_1
