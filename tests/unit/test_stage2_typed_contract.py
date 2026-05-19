"""tests/unit/test_stage2_typed_contract.py — Stage 2 typed contract surface
(stage2_typed_contract_migration).

Anchored in:
- runs/orchestrator_s1_typed_binding/RESULTS.md (the pattern this mirrors)
- runs/orchestrator_reheal_loop_typed_binding/RESULTS.md (the prior task)
- shared/types.py (StageResult / StageStatus / Verdict / PipelineRunResult — locked)
- agents/stage2_verification/stage2_orchestrator.py (the publisher under test)
- orchestrator/pipeline_orchestrator.py (the binding under test)

Contract under test:

  1. Every `Stage2Orchestrator.run()` invocation publishes a typed
     `StageResult` on `Stage2Result.stage_result`. The field is
     additive (defaults to None) so legacy callers are unaffected.
  2. The typed status follows sound-by-construction rules:
       - any entry in `result.errors`            → ERROR
       - no `coverage_data` at all               → UNDETERMINED
       - `coverage_data.overall < floor`         → UNDETERMINED  (the regression hole)
       - `coverage_data.overall >= floor`        → PASS
     compile-clean alone is NEVER sufficient for PASS (Rule R8).
  3. The proof-level verdict is `UNDETERMINED` on every PASS path —
     Stage 2 is sim/coverage, not formal. Only Stage 1's FEC gate may
     surface EQUIVALENT.
  4. Orchestrator appends Stage 2's typed result to
     `PipelineResult.stages_typed` after `_run_stage2` runs.
  5. `PipelineRunResult.product_ready` reflects the worst status across
     Stage 1 AND Stage 2 (PASS on either is necessary; PASS on both is
     necessary for product_ready=True).
  6. ERROR typed verdict at Stage 2 short-circuits the pipeline —
     Stage 3 is NOT invoked.

Stubs Foundation + every other stage so the surface tested is only
Stage 2's publisher and the orchestrator's Stage 2 binding logic.
"""
from __future__ import annotations

from pathlib import Path
from typing import Any, List, Optional
from unittest import mock

import pytest

import orchestrator.pipeline_orchestrator as po
import agents.stage2_verification.stage2_orchestrator as s2_mod
from agents.stage1_healing.stage1_orchestrator import Stage1Result
from agents.stage2_verification.simulation_agent import CoverageData, SimulationResult
from agents.stage2_verification.coverage_agent import CoverageResult
from agents.stage2_verification.stage2_orchestrator import (
    Stage2Orchestrator,
    Stage2Result,
)
from shared.types import (
    ClaimStrength,
    EvidenceArtifact,
    EvidenceKind,
    PipelineRunResult,
    StageName,
    StageResult,
    StageStatus,
    Verdict,
)


# ─────────────────────────────────────────────────────────────────────────────
# Direct unit tests on `Stage2Orchestrator._build_stage_result`
# ─────────────────────────────────────────────────────────────────────────────


def _make_s2_orch() -> Stage2Orchestrator:
    """Build a Stage 2 orchestrator with NO heavy agent init — we only
    call `_build_stage_result`, which is pure data shaping."""
    return Stage2Orchestrator.__new__(Stage2Orchestrator)


def _good_coverage(overall: float = 0.42) -> CoverageResult:
    cd = CoverageData(
        signal_toggle=overall,
        signals_total=10,
        signals_toggled=int(round(overall * 10)),
        line_coverage=overall,
        lines_total=20,
        lines_covered=int(round(overall * 20)),
        overall=overall,
    )
    return CoverageResult(coverage_data=cd, gaps=[], generated_tests=[])


def _zero_coverage() -> CoverageResult:
    """The regression target: simulation ran but signals never toggled."""
    cd = CoverageData(
        signal_toggle=0.0,
        signals_total=10,
        signals_toggled=0,
        line_coverage=0.0,
        lines_total=20,
        lines_covered=0,
        overall=0.0,
    )
    return CoverageResult(coverage_data=cd, gaps=[], generated_tests=[])


def _make_sim(compile_ok: bool = True, vcd_file: Optional[Path] = None,
              runtime: float = 0.1) -> SimulationResult:
    sim = SimulationResult(
        success=True,
        compile_ok=compile_ok,
        runtime_seconds=runtime,
        tests_total=1,
        tests_passed=1 if compile_ok else 0,
        tests_failed=0 if compile_ok else 1,
        vcd_file=vcd_file,
    )
    return sim


def test_pass_path_publishes_typed_stage_result_with_evidence():
    """REQUIRED #1. Stage 2 publishes a typed StageResult with non-empty
    evidence whose status matches the verification outcome."""
    orch = _make_s2_orch()
    legacy = Stage2Result(
        success=True,
        testbench_code="module tb; initial $finish; endmodule",
        simulation=_make_sim(compile_ok=True),
        coverage=_good_coverage(0.42),
        iterations=2,
    )

    typed = orch._build_stage_result(legacy, started_at=0.0, finished_at=0.1)

    assert isinstance(typed, StageResult)
    assert typed.stage == StageName.STAGE_2
    assert typed.status == StageStatus.PASS
    # Stage 2 is not a proof surface — verdict stays UNDETERMINED on PASS.
    assert typed.verdict == Verdict.UNDETERMINED
    assert typed.claim_strength == ClaimStrength.INCONCLUSIVE
    # Evidence is non-empty: testbench + coverage at minimum.
    assert len(typed.evidence) >= 2
    kinds = {e.kind for e in typed.evidence}
    assert EvidenceKind.COVERAGE in kinds
    assert EvidenceKind.ARTIFACT in kinds  # testbench code
    # The PASS path requires coverage evidence + marks it as such.
    cov_ev = [e for e in typed.evidence if e.kind == EvidenceKind.COVERAGE]
    assert cov_ev
    assert cov_ev[0].required is True
    assert cov_ev[0].exists is True
    # Metrics carry the key numbers a downstream consumer needs.
    assert typed.metrics["coverage_overall"] == pytest.approx(0.42)
    assert typed.metrics["coverage_floor"] == pytest.approx(
        orch.TYPED_PASS_COVERAGE_FLOOR)


def test_compile_ok_but_zero_coverage_surfaces_undetermined_not_pass():
    """REQUIRED #2 + regression: `compile_ok=True` but
    `coverage_data.overall == 0.0` MUST surface UNDETERMINED, NEVER PASS.

    Pins the current "Stage 2 always reports success=True with
    coverage_data.overall=0" miscount as a regression test."""
    orch = _make_s2_orch()
    legacy = Stage2Result(
        success=True,                              # legacy says success
        testbench_code="module tb; initial $finish; endmodule",
        simulation=_make_sim(compile_ok=True),
        coverage=_zero_coverage(),
        iterations=1,
    )

    typed = orch._build_stage_result(legacy, started_at=0.0, finished_at=0.1)

    assert typed.status == StageStatus.UNDETERMINED, (
        "compile-clean + 0% coverage MUST NOT surface PASS — Rule R8"
    )
    assert typed.verdict == Verdict.UNDETERMINED
    assert typed.claim_strength == ClaimStrength.INCONCLUSIVE
    # Coverage evidence is marked required-and-not-met so the gap is
    # visible to the orchestrator / dashboard.
    cov_ev = [e for e in typed.evidence if e.kind == EvidenceKind.COVERAGE]
    assert cov_ev and cov_ev[0].required is True
    assert cov_ev[0].exists is False
    # The legacy success-true field is preserved (additive surface) —
    # the typed surface is what gates downstream.
    assert legacy.success is True


def test_testbench_compile_failure_surfaces_typed_error():
    """REQUIRED #3 (negative). Testbench compile failure → typed ERROR
    StageResult. The orchestrator binding gates Stage 3 entry on this."""
    orch = _make_s2_orch()
    legacy = Stage2Result(
        success=False,
        testbench_code="garbage syntax that does not compile",
        simulation=None,
        coverage=None,
        errors=["Testbench: compile_check failed: syntax error at line 1"],
    )

    typed = orch._build_stage_result(legacy, started_at=0.0, finished_at=0.05)

    assert typed.status == StageStatus.ERROR
    assert typed.verdict == Verdict.ERROR
    assert typed.claim_strength == ClaimStrength.ERROR
    assert "Testbench" in typed.message
    assert typed.metrics["errors"]


def test_undetermined_path_when_no_coverage_object():
    """REQUIRED #4-A. No coverage object at all → UNDETERMINED.
    Distinct from `coverage_data.overall == 0` (which means sim ran but
    didn't exercise the design) — UNDETERMINED is the correct claim when
    we never reached the coverage step at all."""
    orch = _make_s2_orch()
    legacy = Stage2Result(
        success=True,
        testbench_code="",
        simulation=None,
        coverage=None,
    )

    typed = orch._build_stage_result(legacy, started_at=0.0, finished_at=0.01)

    assert typed.status == StageStatus.UNDETERMINED
    assert typed.verdict == Verdict.UNDETERMINED
    assert "UNDETERMINED" in typed.message


def test_mutation_with_weak_evidence_never_surfaces_pass():
    """REQUIRED #4 (mutation). A behaviour-changing RTL whose only
    Stage 2 evidence is 0% coverage MUST NOT surface PASS. Stage 2 has
    no FEC engine — its proof-level verdict is UNDETERMINED on every
    PASS, and any zero-coverage path falls below the floor."""
    orch = _make_s2_orch()
    legacy = Stage2Result(
        success=True,
        testbench_code="module tb; initial begin #1; $finish; end endmodule",
        simulation=_make_sim(compile_ok=True),
        coverage=_zero_coverage(),
    )

    typed = orch._build_stage_result(legacy, started_at=0.0, finished_at=0.05)

    assert typed.status != StageStatus.PASS, (
        "A mutation with no real coverage MUST NOT surface PASS"
    )
    # And the proof-level verdict is never EQUIVALENT from Stage 2.
    assert typed.verdict != Verdict.EQUIVALENT


def test_typed_stage_result_evidence_kinds_match_what_was_observed():
    """Artifact-inspection: open the StageResult's evidence list and
    assert their content matches the typed verdict. The PASS path
    must carry a COVERAGE evidence whose metadata reflects the
    observed numbers; the UNDETERMINED path must NOT mark COVERAGE
    evidence as required-and-met."""
    orch = _make_s2_orch()
    pass_legacy = Stage2Result(
        success=True,
        testbench_code="module tb; initial $finish; endmodule",
        simulation=_make_sim(compile_ok=True),
        coverage=_good_coverage(0.55),
    )
    pass_typed = orch._build_stage_result(
        pass_legacy, started_at=0.0, finished_at=0.05)
    pass_cov = next(e for e in pass_typed.evidence
                    if e.kind == EvidenceKind.COVERAGE)
    assert pass_cov.metadata["overall"] == pytest.approx(0.55)
    assert pass_cov.exists is True

    und_legacy = Stage2Result(
        success=True,
        testbench_code="module tb; initial $finish; endmodule",
        simulation=_make_sim(compile_ok=True),
        coverage=_zero_coverage(),
    )
    und_typed = orch._build_stage_result(
        und_legacy, started_at=0.0, finished_at=0.05)
    und_cov = next(e for e in und_typed.evidence
                   if e.kind == EvidenceKind.COVERAGE)
    assert und_cov.metadata["overall"] == pytest.approx(0.0)
    assert und_cov.exists is False, (
        "0% coverage evidence MUST NOT be marked exists=True on UNDETERMINED"
    )


# ─────────────────────────────────────────────────────────────────────────────
# Orchestrator binding: Stage 2 typed result appears in stages_typed
# ─────────────────────────────────────────────────────────────────────────────


_ORIGINAL_RTL = """\
module tiny_counter(input clk, input rst, output reg [3:0] q);
    always @(posedge clk) begin
        if (rst) q <= 4'd0;
        else q <= q + 1;
    end
endmodule
"""

_HEALED_RTL_EQUIV = """\
module tiny_counter(input clk, input rst, output reg [3:0] q);
    always @(posedge clk) begin
        if (rst) q <= 4'b0000;
        else     q <= q + 4'd1;
    end
endmodule
"""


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


class _Stage1Stub:
    def __init__(self, *a, **k):
        pass

    def run(self, design_path, unified_db=None, **kwargs):
        return Stage1Result(
            success=True,
            original_code=_ORIGINAL_RTL,
            final_code=_HEALED_RTL_EQUIV,
        )


class _Stage3Spy:
    invocations: List[Any] = []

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
            project_files = {"tiny_counter.v": _HEALED_RTL_EQUIV}
        return _S3R()


def _make_stage2_class(typed_status: StageStatus, *, overall: float = 0.42,
                       errors: Optional[List[str]] = None,
                       coverage_present: bool = True):
    """Factory producing a Stage2Orchestrator subclass whose .run()
    yields a Stage2Result with a typed `stage_result` pre-set to the
    requested status. Bypasses CDC / testbench / sim / coverage agents."""

    def _ctor(self, *a, **k):
        pass

    def _run(self, design_path, **kwargs):
        legacy = Stage2Result(
            success=(typed_status != StageStatus.ERROR),
            testbench_code="module tb; initial $finish; endmodule",
            simulation=_make_sim(compile_ok=(typed_status != StageStatus.ERROR)),
            coverage=(_good_coverage(overall) if coverage_present
                      else (_zero_coverage() if typed_status == StageStatus.UNDETERMINED
                            else None)),
            errors=list(errors or []),
        )
        # Use the REAL publisher to build the typed result so the test
        # exercises the integrated code path, not a hand-shaped stub.
        real_orch = Stage2Orchestrator.__new__(Stage2Orchestrator)
        legacy.stage_result = real_orch._build_stage_result(
            legacy, started_at=0.0, finished_at=0.01)
        # Sanity: the requested status MUST match what the publisher
        # computed; if not, the fixture is misconfigured.
        assert legacy.stage_result.status == typed_status, (
            f"fixture mismatch: requested {typed_status}, "
            f"publisher returned {legacy.stage_result.status}"
        )
        return legacy

    cls = type(
        "_Stage2WithTypedStatus",
        (object,),
        {"__init__": _ctor, "run": _run, "cleanup": lambda self: None},
    )
    return cls


@pytest.fixture
def patched_orchestrator(monkeypatch, tmp_path):
    monkeypatch.setattr(po, "build_foundation", lambda *a, **k: _FakeDB())
    monkeypatch.setattr(po, "Stage1Orchestrator", _Stage1Stub)
    monkeypatch.setattr(po, "Stage3Orchestrator", _Stage3Spy)
    # Defang Timing + Stage 4 — on machines with Docker + OpenROAD
    # available, the default paths would launch real synth/STA
    # containers and stall for minutes. This fixture is about Stage 2's
    # typed gate, not physical design. Stub both to return None.
    monkeypatch.setattr(po.PipelineOrchestrator, "_run_timing",
                        lambda *a, **k: None)
    monkeypatch.setattr(po.PipelineOrchestrator, "_run_stage4",
                        lambda *a, **k: None)
    _Stage3Spy.invocations.clear()
    rtl = tmp_path / "tiny_counter.v"
    rtl.write_text(_ORIGINAL_RTL)
    return rtl


def _stub_fec_gate_pass(legacy: Stage1Result, **kwargs):
    """Make the Stage 1 FEC gate trivially PASS so we can test the
    Stage 2 binding without depending on Yosys availability."""
    legacy.stage_result = StageResult(
        stage=StageName.STAGE_1,
        status=StageStatus.PASS,
        verdict=Verdict.EQUIVALENT,
        claim_strength=ClaimStrength.PROVEN,
        message="stub PASS",
        evidence=[EvidenceArtifact(
            kind=EvidenceKind.FEC,
            path="stage1/fec.equivalent.log",
            description="stub FEC evidence",
        )],
        metrics={"stub": True},
    )
    return legacy


def test_orchestrator_appends_stage2_typed_result(patched_orchestrator,
                                                   monkeypatch):
    """REQUIRED #5. After Stage 2 runs, the orchestrator MUST append a
    typed Stage 2 StageResult to `result.stages_typed`. The aggregate
    `PipelineRunResult.stages` MUST carry entries for BOTH Stage 1 and
    Stage 2 after a clean run."""
    monkeypatch.setattr(po, "Stage2Orchestrator",
                        _make_stage2_class(StageStatus.PASS, overall=0.42))

    orch = po.PipelineOrchestrator(
        verbose=False, stage1_fec_gate=_stub_fec_gate_pass)
    result = orch.run(patched_orchestrator)

    # The typed surface carries Stage 1 + Stage 2 entries.
    stages = result.stages_typed
    stage_names = [s.stage for s in stages]
    assert StageName.STAGE_1 in stage_names
    assert StageName.STAGE_2 in stage_names

    prr = result.pipeline_run_result
    assert prr is not None
    assert len(prr.stages) >= 2

    # Stage 2 entry: PASS, UNDETERMINED verdict (sim/coverage, not formal).
    s2_entries = [s for s in prr.stages if s.stage == StageName.STAGE_2]
    assert s2_entries
    s2 = s2_entries[0]
    assert s2.status == StageStatus.PASS
    assert s2.verdict == Verdict.UNDETERMINED


def test_product_ready_reflects_worst_status_across_stages(
    patched_orchestrator, monkeypatch
):
    """`product_ready` MUST be False when Stage 2 surfaces UNDETERMINED,
    even though Stage 1 PASSed. Rolling up across both stages closes the
    "conservatively False whenever Stage 2 ran" hole noted in the
    prior task's claim boundaries."""
    monkeypatch.setattr(
        po, "Stage2Orchestrator",
        _make_stage2_class(StageStatus.UNDETERMINED, overall=0.0,
                           coverage_present=False))

    orch = po.PipelineOrchestrator(
        verbose=False, stage1_fec_gate=_stub_fec_gate_pass)
    result = orch.run(patched_orchestrator)

    prr = result.pipeline_run_result
    assert prr is not None
    assert prr.product_ready is False, (
        "Stage 2 UNDETERMINED MUST drag product_ready False"
    )
    # The worst-status rollup surfaces UNDETERMINED at the aggregate.
    assert prr.status == StageStatus.UNDETERMINED


def test_product_ready_true_when_all_published_stages_pass(
    patched_orchestrator, monkeypatch
):
    """When BOTH Stage 1 and Stage 2 publish PASS, `product_ready` is
    True. This is the new positive path the migration unlocks."""
    monkeypatch.setattr(
        po, "Stage2Orchestrator",
        _make_stage2_class(StageStatus.PASS, overall=0.42))

    orch = po.PipelineOrchestrator(
        verbose=False, stage1_fec_gate=_stub_fec_gate_pass)
    result = orch.run(patched_orchestrator)

    prr = result.pipeline_run_result
    assert prr is not None
    # Every published stage PASSed and the orchestrator hit no errors.
    assert all(s.status == StageStatus.PASS for s in prr.stages)
    assert prr.product_ready is True, (
        "All-PASS run MUST publish product_ready=True"
    )


def test_orchestrator_does_not_advance_to_stage3_on_stage2_error(
    patched_orchestrator, monkeypatch
):
    """REQUIRED #3 binding side. A Stage 2 ERROR typed StageResult MUST
    stop the pipeline before Stage 3 — testbench compile failure is the
    canonical case."""
    _Stage3Spy.invocations.clear()
    monkeypatch.setattr(
        po, "Stage2Orchestrator",
        _make_stage2_class(
            StageStatus.ERROR,
            errors=["Testbench: compile_check failed: syntax error"],
        ))

    orch = po.PipelineOrchestrator(
        verbose=False, stage1_fec_gate=_stub_fec_gate_pass)
    result = orch.run(patched_orchestrator)

    assert not _Stage3Spy.invocations, (
        "Stage 3 MUST NOT be invoked when Stage 2 typed status is ERROR"
    )
    prr = result.pipeline_run_result
    assert prr is not None
    assert prr.product_ready is False
    s2_entries = [s for s in prr.stages if s.stage == StageName.STAGE_2]
    assert s2_entries and s2_entries[0].status == StageStatus.ERROR


def test_stage2_typed_publish_rate_is_one_for_every_run(
    patched_orchestrator, monkeypatch
):
    """Every Stage 2 invocation MUST publish a typed StageResult — the
    `stage2_typed_publish_rate` cohort metric target is 1.0."""
    for status, kwargs in [
        (StageStatus.PASS, {"overall": 0.42}),
        (StageStatus.UNDETERMINED,
         {"overall": 0.0, "coverage_present": False}),
        (StageStatus.ERROR,
         {"errors": ["Testbench: compile failed"]}),
    ]:
        monkeypatch.setattr(
            po, "Stage2Orchestrator",
            _make_stage2_class(status, **kwargs))
        orch = po.PipelineOrchestrator(
            verbose=False, stage1_fec_gate=_stub_fec_gate_pass)
        result = orch.run(patched_orchestrator)
        # The typed surface ALWAYS exists, regardless of status.
        assert result.stage2 is not None
        assert result.stage2.stage_result is not None
        assert result.stage2.stage_result.stage == StageName.STAGE_2
        # And it appears in the aggregate.
        s2_typed = [s for s in result.stages_typed
                    if s.stage == StageName.STAGE_2]
        assert s2_typed, f"missing Stage 2 typed entry on status={status}"


def test_legacy_success_field_is_independent_of_typed_status(
    patched_orchestrator, monkeypatch
):
    """Belt-and-braces: legacy `Stage2Result.success` reflects the old
    `len(errors)==0` semantics. The TYPED `stage_result.status` is what
    the orchestrator rolls up — the two are decoupled. Setting
    `success=True` does NOT override an UNDETERMINED typed verdict in
    the product_ready rollup."""
    monkeypatch.setattr(
        po, "Stage2Orchestrator",
        _make_stage2_class(StageStatus.UNDETERMINED, overall=0.0,
                           coverage_present=False))

    orch = po.PipelineOrchestrator(
        verbose=False, stage1_fec_gate=_stub_fec_gate_pass)
    result = orch.run(patched_orchestrator)

    # Legacy success-true is preserved (additive surface).
    assert result.stage2.success is True
    # But the typed gate STILL blocks product_ready.
    assert result.pipeline_run_result.product_ready is False
