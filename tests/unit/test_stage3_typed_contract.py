"""tests/unit/test_stage3_typed_contract.py — Stage 3 typed contract surface
(stage3_typed_contract_migration).

Anchored in:
- runs/orchestrator_s1_typed_binding/RESULTS.md (the pattern this mirrors)
- runs/stage2_typed_contract_migration/RESULTS.md (the prior task; same shape)
- shared/types.py (StageResult / StageStatus / Verdict / PipelineRunResult — locked)
- agents/stage3_optimization/stage3_orchestrator.py (the publisher under test)
- orchestrator/pipeline_orchestrator.py (the binding under test)

Contract under test:

  1. Every `Stage3Orchestrator.run()` invocation publishes a typed
     `StageResult` on `Stage3Result.stage_result`. The field is
     additive (defaults to None) so legacy callers are unaffected.
  2. The typed status / verdict is driven by FEC, NOT compile_ok:
       - `result.fec_result.status == EQUIVALENT`     → PASS + EQUIVALENT
       - `result.fec_result.status == NOT_EQUIVALENT` → FAIL + NOT_EQUIVALENT
                                                        (with CounterexampleRef)
       - `result.fec_result.status == UNDETERMINED`   → UNDETERMINED
       - `result.fec_result.status == ERROR`          → ERROR
       - no FEC + errors                              → ERROR
       - no FEC + compile_ok=False                    → ERROR
       - no FEC + compile_ok=True + opt == orig       → UNDETERMINED  (regression)
       compile_ok=True alone is NEVER sufficient for PASS (Rule R8 +
       the prompt's regression-pin).
  3. Orchestrator appends Stage 3's typed result to
     `PipelineResult.stages_typed` after `_run_stage3` runs.
  4. `PipelineRunResult.stages` carries entries for Stage 1, Stage 2,
     AND Stage 3 after a clean run.
  5. `product_ready` reflects the worst status across Stage 1, Stage 2,
     AND Stage 3.
  6. ERROR / FAIL typed verdict at Stage 3 short-circuits the
     pipeline — Timing / Stage 4 are NOT invoked.

Stubs Foundation + every other stage so the surface tested is only
Stage 3's publisher and the orchestrator's Stage 3 binding logic.
"""
from __future__ import annotations

from pathlib import Path
from typing import Any, List, Optional
from unittest import mock

import pytest

import orchestrator.pipeline_orchestrator as po
import agents.stage3_optimization.stage3_orchestrator as s3_mod
from agents.stage1_healing.stage1_orchestrator import Stage1Result
from agents.stage2_verification.simulation_agent import CoverageData, SimulationResult
from agents.stage2_verification.coverage_agent import CoverageResult
from agents.stage2_verification.stage2_orchestrator import Stage2Result
from agents.stage3_optimization.stage3_orchestrator import (
    Stage3Orchestrator,
    Stage3Result,
)
from shared.formal_equivalence import (
    CounterExample,
    FECMethod,
    FECResult,
    FECStatus,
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
# Helpers / fixtures
# ─────────────────────────────────────────────────────────────────────────────


_ORIGINAL_RTL = """\
module tiny_counter(input clk, input rst, output reg [3:0] q);
    always @(posedge clk) begin
        if (rst) q <= 4'd0;
        else q <= q + 1;
    end
endmodule
"""

_OPTIMIZED_RTL_EQUIV = """\
module tiny_counter(input clk, input rst, output reg [3:0] q);
    always @(posedge clk) begin
        if (rst) q <= 4'b0000;
        else     q <= q + 4'd1;
    end
endmodule
"""

_OPTIMIZED_RTL_NEQ = """\
module tiny_counter(input clk, input rst, output reg [3:0] q);
    always @(posedge clk) begin
        if (rst) q <= 4'd1;          // behaviour-changing: reset to 1, not 0
        else q <= q + 1;
    end
endmodule
"""


def _make_s3_orch() -> Stage3Orchestrator:
    """Build a Stage 3 orchestrator with NO heavy agent init — we only
    call `_build_stage_result`, which is pure data shaping."""
    return Stage3Orchestrator.__new__(Stage3Orchestrator)


def _fec_pass(method: FECMethod = FECMethod.EQUIV_FLOW,
              points: int = 4) -> FECResult:
    return FECResult(
        status=FECStatus.EQUIVALENT,
        method=method,
        message="proved equivalent",
        equivalent_points=points,
        total_points=points,
        runtime_seconds=0.3,
        yosys_log="(stub)",
    )


def _fec_neq() -> FECResult:
    cex = CounterExample(
        cycle=2,
        inputs={"clk": "1", "rst": "1"},
        gold_outputs={"q": "0000"},
        gate_outputs={"q": "0001"},
        differing_outputs=["q"],
        raw_text="diff on q at cycle 2: gold=0000 gate=0001",
    )
    return FECResult(
        status=FECStatus.NOT_EQUIVALENT,
        method=FECMethod.MITER_SAT,
        message="counterexample found on q",
        counterexample=cex,
        runtime_seconds=0.7,
    )


def _fec_undetermined() -> FECResult:
    return FECResult(
        status=FECStatus.UNDETERMINED,
        method=FECMethod.MITER_SAT,
        message="BMC depth 20 exhausted; not proved",
        runtime_seconds=120.0,
    )


def _fec_error() -> FECResult:
    return FECResult(
        status=FECStatus.ERROR,
        method=FECMethod.NONE,
        message="yosys subprocess crashed: signal 11",
    )


# ─────────────────────────────────────────────────────────────────────────────
# REQUIRED #1 (unit, toy_unit): typed PASS publishes with FEC evidence
# ─────────────────────────────────────────────────────────────────────────────


def test_pass_path_publishes_typed_stage_result_with_fec_evidence():
    """REQUIRED #1. Stage 3 publishes a typed StageResult with FEC
    evidence whose status matches the FEC outcome."""
    orch = _make_s3_orch()
    legacy = Stage3Result(
        success=True,
        original_code=_ORIGINAL_RTL,
        optimized_code=_OPTIMIZED_RTL_EQUIV,
        compile_ok=True,
        fec_passed=True,
        fec_result=_fec_pass(),
    )

    typed = orch._build_stage_result(legacy, started_at=0.0, finished_at=0.3)

    assert isinstance(typed, StageResult)
    assert typed.stage == StageName.STAGE_3
    assert typed.status == StageStatus.PASS
    # Stage 3's FEC engine produced EQUIVALENT — the typed verdict
    # mirrors that proof-level outcome (unlike Stage 2 which stays
    # UNDETERMINED on PASS because it has no formal engine).
    assert typed.verdict == Verdict.EQUIVALENT
    assert typed.claim_strength == ClaimStrength.PROVEN
    # FEC evidence is required-and-met on PASS — backs the EQUIVALENT
    # claim per shared/types.py invariants.
    fec_ev = [e for e in typed.evidence if e.kind == EvidenceKind.FEC]
    assert fec_ev, "PASS+EQUIVALENT MUST carry FEC evidence"
    assert fec_ev[0].required is True
    assert fec_ev[0].exists is True
    # Metrics carry the key numbers a downstream consumer needs.
    assert typed.metrics["fec_status"] == "equivalent"
    assert typed.metrics["compile_ok"] is True
    assert typed.metrics["fec_passed"] is True


# ─────────────────────────────────────────────────────────────────────────────
# REQUIRED #2 (unit, mutation): FEC NEQ MUST surface FAIL + CEX
# ─────────────────────────────────────────────────────────────────────────────


def test_fec_neq_surfaces_fail_with_counterexample():
    """REQUIRED #2. A behaviour-changing optimization (FEC NEQ) MUST
    surface FAIL + Verdict.NOT_EQUIVALENT + CounterexampleRef."""
    orch = _make_s3_orch()
    legacy = Stage3Result(
        success=False,
        original_code=_ORIGINAL_RTL,
        # Stage 3 reverts optimized_code to original on NEQ; we still
        # have fec_result.
        optimized_code=_ORIGINAL_RTL,
        compile_ok=False,
        fec_passed=False,
        fec_result=_fec_neq(),
        errors=["Final FEC: counterexample found on q"],
    )

    typed = orch._build_stage_result(legacy, started_at=0.0, finished_at=0.7)

    assert typed.status == StageStatus.FAIL, (
        "FEC NEQ MUST surface FAIL, not ERROR — the verdict drives the status"
    )
    assert typed.verdict == Verdict.NOT_EQUIVALENT
    assert typed.claim_strength == ClaimStrength.COUNTEREXAMPLE
    # CounterexampleRef is populated with the FEC counterexample.
    assert typed.counterexample is not None
    assert typed.counterexample.exists is True
    assert typed.counterexample.cycle == 2
    assert typed.counterexample.signal_count == 1
    # FEC evidence is required-and-met (the CEX is real evidence).
    fec_ev = [e for e in typed.evidence if e.kind == EvidenceKind.FEC]
    cex_ev = [e for e in typed.evidence if e.kind == EvidenceKind.COUNTEREXAMPLE]
    assert fec_ev and fec_ev[0].required and fec_ev[0].exists
    assert cex_ev and cex_ev[0].required and cex_ev[0].exists


# ─────────────────────────────────────────────────────────────────────────────
# REQUIRED #3 (unit, negative): compile_ok=False → typed ERROR
# ─────────────────────────────────────────────────────────────────────────────


def test_compile_ok_false_without_fec_surfaces_error():
    """REQUIRED #3 (negative). compile_ok=False with no FEC verdict MUST
    surface ERROR. Orchestrator does NOT advance to Timing on ERROR."""
    orch = _make_s3_orch()
    legacy = Stage3Result(
        success=True,
        original_code=_ORIGINAL_RTL,
        optimized_code=_ORIGINAL_RTL,
        compile_ok=False,        # the gate signal
        fec_passed=False,
        fec_result=None,         # no FEC ever ran
        errors=[],
    )

    typed = orch._build_stage_result(legacy, started_at=0.0, finished_at=0.05)

    assert typed.status == StageStatus.ERROR
    assert typed.verdict == Verdict.ERROR
    assert typed.claim_strength == ClaimStrength.ERROR
    assert "did not compile" in typed.message.lower() or "compile" in typed.message.lower()


# ─────────────────────────────────────────────────────────────────────────────
# REQUIRED #4 (unit, mutation): a mutation FEC catches MUST not surface PASS
# ─────────────────────────────────────────────────────────────────────────────


def test_mutation_caught_by_fec_never_surfaces_pass():
    """REQUIRED #4 (mutation). A mutation that the FEC engine catches
    MUST NOT surface PASS / EQUIVALENT — the FEC engine is the gate."""
    orch = _make_s3_orch()
    legacy = Stage3Result(
        success=False,
        original_code=_ORIGINAL_RTL,
        optimized_code=_OPTIMIZED_RTL_NEQ,
        compile_ok=False,        # Stage 3 zeros this on NEQ revert
        fec_passed=False,
        fec_result=_fec_neq(),
        errors=["Final FEC: counterexample"],
    )

    typed = orch._build_stage_result(legacy, started_at=0.0, finished_at=0.7)

    assert typed.status != StageStatus.PASS, (
        "A mutation caught by FEC MUST NOT surface PASS"
    )
    assert typed.verdict != Verdict.EQUIVALENT, (
        "A mutation caught by FEC MUST NOT surface EQUIVALENT"
    )


# ─────────────────────────────────────────────────────────────────────────────
# REQUIRED #5 (regression): compile_ok=True without FEC MUST NOT surface PASS
# ─────────────────────────────────────────────────────────────────────────────


def test_regression_compile_ok_without_fec_is_undetermined_not_pass():
    """REQUIRED regression. Pins the current "Stage 3 reports
    compile_ok=True without FEC against the healed input" miscount.

    Legacy reports `compile_ok=True, success=True, fec_passed=False` on
    the no-op-transform path. The typed surface MUST refuse PASS —
    there is no proof evidence. Bias toward UNDETERMINED per
    CLAUDE.md §4 ("prefer surfacing UNDETERMINED over claiming
    EQUIVALENT")."""
    orch = _make_s3_orch()
    legacy = Stage3Result(
        success=True,                       # legacy claim
        original_code=_ORIGINAL_RTL,
        optimized_code=_ORIGINAL_RTL,       # no transform was applied
        compile_ok=True,                    # legacy claim
        fec_passed=False,                   # but no FEC verdict
        fec_result=None,
        errors=[],
    )

    typed = orch._build_stage_result(legacy, started_at=0.0, finished_at=0.05)

    assert typed.status == StageStatus.UNDETERMINED, (
        "compile_ok=True + no FEC verdict MUST NOT surface PASS — "
        "no proof evidence, the regression this migration closes"
    )
    assert typed.verdict == Verdict.UNDETERMINED
    assert typed.claim_strength == ClaimStrength.INCONCLUSIVE
    # The legacy success-true field is preserved (additive surface) —
    # the typed surface is what gates downstream.
    assert legacy.success is True


# ─────────────────────────────────────────────────────────────────────────────
# REQUIRED artifact_inspection: open the StageResult evidence list
# ─────────────────────────────────────────────────────────────────────────────


def test_typed_stage_result_evidence_kinds_match_what_was_observed():
    """Artifact-inspection. Open Stage3Result.optimized_code, FEC
    artifacts, and the evidence list; assert their content matches the
    typed verdict."""
    orch = _make_s3_orch()

    # PASS path: optimized RTL non-empty, FEC EQUIVALENT.
    pass_legacy = Stage3Result(
        success=True,
        original_code=_ORIGINAL_RTL,
        optimized_code=_OPTIMIZED_RTL_EQUIV,
        compile_ok=True,
        fec_passed=True,
        fec_result=_fec_pass(),
    )
    pass_typed = orch._build_stage_result(
        pass_legacy, started_at=0.0, finished_at=0.3)
    # Evidence list contains optimized RTL artifact + FEC log.
    art_ev = [e for e in pass_typed.evidence
              if e.kind == EvidenceKind.ARTIFACT]
    fec_ev = [e for e in pass_typed.evidence
              if e.kind == EvidenceKind.FEC]
    assert any(e.path.endswith("optimized.v") for e in art_ev)
    assert any(e.path.endswith("original.v") for e in art_ev)
    assert fec_ev and fec_ev[0].exists is True
    # The optimized.v artifact metadata reflects what we observed.
    opt_art = next(e for e in art_ev if e.path.endswith("optimized.v"))
    assert opt_art.metadata["changed_from_original"] is True
    assert opt_art.metadata["chars"] == len(_OPTIMIZED_RTL_EQUIV)

    # NEQ path: CEX artifact present and marked required-and-met.
    neq_legacy = Stage3Result(
        success=False,
        original_code=_ORIGINAL_RTL,
        optimized_code=_ORIGINAL_RTL,
        compile_ok=False,
        fec_passed=False,
        fec_result=_fec_neq(),
        errors=["Final FEC: counterexample"],
    )
    neq_typed = orch._build_stage_result(
        neq_legacy, started_at=0.0, finished_at=0.7)
    cex_ev = [e for e in neq_typed.evidence
              if e.kind == EvidenceKind.COUNTEREXAMPLE]
    assert cex_ev, "FEC NEQ MUST carry a COUNTEREXAMPLE evidence artifact"
    assert cex_ev[0].required is True
    assert cex_ev[0].exists is True
    assert "q" in cex_ev[0].metadata["differing_outputs"]


# ─────────────────────────────────────────────────────────────────────────────
# Other unit cases — toy_unit coverage of the remaining branches
# ─────────────────────────────────────────────────────────────────────────────


def test_fec_undetermined_surfaces_undetermined():
    """toy_unit. FEC UNDETERMINED → typed UNDETERMINED (no PASS)."""
    orch = _make_s3_orch()
    legacy = Stage3Result(
        success=False,
        original_code=_ORIGINAL_RTL,
        optimized_code=_ORIGINAL_RTL,    # reverted on UNDETERMINED
        compile_ok=False,
        fec_passed=False,
        fec_result=_fec_undetermined(),
        errors=["Final FEC: BMC depth exhausted"],
    )

    typed = orch._build_stage_result(legacy, started_at=0.0, finished_at=120.0)

    assert typed.status == StageStatus.UNDETERMINED
    assert typed.verdict == Verdict.UNDETERMINED
    assert typed.claim_strength == ClaimStrength.INCONCLUSIVE


def test_fec_error_surfaces_error():
    """toy_unit. FECStatus.ERROR (Yosys crash etc.) → typed ERROR."""
    orch = _make_s3_orch()
    legacy = Stage3Result(
        success=False,
        original_code=_ORIGINAL_RTL,
        optimized_code=_ORIGINAL_RTL,
        compile_ok=False,
        fec_passed=False,
        fec_result=_fec_error(),
        errors=["Final FEC: yosys crashed"],
    )

    typed = orch._build_stage_result(legacy, started_at=0.0, finished_at=0.05)

    assert typed.status == StageStatus.ERROR
    assert typed.verdict == Verdict.ERROR
    assert typed.claim_strength == ClaimStrength.ERROR


def test_optimization_exception_without_fec_surfaces_error():
    """toy_unit (negative). An optimizer exception (no FEC verdict) →
    ERROR. e.g. PowerOptimizer raised and `result.errors` captured it."""
    orch = _make_s3_orch()
    legacy = Stage3Result(
        success=False,
        original_code=_ORIGINAL_RTL,
        optimized_code=_ORIGINAL_RTL,
        compile_ok=True,
        fec_passed=False,
        fec_result=None,
        errors=["Power: PowerOptimizer raised ZeroDivisionError"],
    )

    typed = orch._build_stage_result(legacy, started_at=0.0, finished_at=0.05)

    assert typed.status == StageStatus.ERROR
    assert "Power" in typed.message


def test_no_op_transform_evidence_does_not_claim_fec_evidence():
    """toy_unit. A no-op transform (regression path) MUST NOT carry an
    FEC evidence artifact — there was no FEC run."""
    orch = _make_s3_orch()
    legacy = Stage3Result(
        success=True,
        original_code=_ORIGINAL_RTL,
        optimized_code=_ORIGINAL_RTL,
        compile_ok=True,
        fec_passed=False,
        fec_result=None,
    )

    typed = orch._build_stage_result(legacy, started_at=0.0, finished_at=0.01)

    # Verdict.EQUIVALENT MUST imply an FEC evidence artifact (the type
    # invariant in shared/types.validate_stage_result). On UNDETERMINED
    # we explicitly do NOT publish an FEC artifact because no FEC ran.
    fec_ev = [e for e in typed.evidence if e.kind == EvidenceKind.FEC]
    assert not fec_ev, (
        "No-op transform path published an FEC evidence artifact "
        "without running FEC — that would be a false claim of proof"
    )


def test_fec_equivalent_but_empty_optimized_code_refuses_pass():
    """toy_unit (defensive). FEC says EQUIVALENT but optimized_code is
    empty — refuse PASS. Bias toward ERROR on inconsistent inputs."""
    orch = _make_s3_orch()
    legacy = Stage3Result(
        success=True,
        original_code=_ORIGINAL_RTL,
        optimized_code="",          # corrupt / missing
        compile_ok=True,
        fec_passed=True,
        fec_result=_fec_pass(),
    )

    typed = orch._build_stage_result(legacy, started_at=0.0, finished_at=0.05)

    assert typed.status != StageStatus.PASS, (
        "Inconsistent (FEC EQUIVALENT + empty optimized_code) MUST NOT PASS"
    )


def test_runtime_and_timestamps_are_populated():
    """toy_unit. Runtime + timestamps fields are populated so the
    cohort runner can compute mean / p95 runtime."""
    orch = _make_s3_orch()
    legacy = Stage3Result(
        success=True,
        original_code=_ORIGINAL_RTL,
        optimized_code=_OPTIMIZED_RTL_EQUIV,
        compile_ok=True,
        fec_passed=True,
        fec_result=_fec_pass(),
    )

    typed = orch._build_stage_result(legacy, started_at=100.0, finished_at=100.42)

    assert typed.runtime_seconds == pytest.approx(0.42, rel=1e-3)
    assert typed.started_at and "T" in typed.started_at
    assert typed.finished_at and "T" in typed.finished_at


# ─────────────────────────────────────────────────────────────────────────────
# Orchestrator binding: Stage 3 typed result appears in stages_typed
# ─────────────────────────────────────────────────────────────────────────────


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
            final_code=_OPTIMIZED_RTL_EQUIV,
        )


def _stub_fec_gate_pass(legacy: Stage1Result, **kwargs):
    """Stage 1 FEC gate trivially PASSes — we want to reach Stage 3."""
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


def _stage2_pass_class():
    """Stage 2 always PASSes via a hand-shaped typed surface, so the
    test focuses on Stage 3's binding."""

    def _ctor(self, *a, **k):
        pass

    def _run(self, design_path, **kwargs):
        legacy = Stage2Result(
            success=True,
            testbench_code="module tb; initial $finish; endmodule",
            simulation=SimulationResult(
                success=True, compile_ok=True, runtime_seconds=0.05,
                tests_total=1, tests_passed=1, tests_failed=0,
            ),
            coverage=CoverageResult(
                coverage_data=CoverageData(
                    signal_toggle=0.6, signals_total=5, signals_toggled=3,
                    line_coverage=0.6, lines_total=10, lines_covered=6,
                    overall=0.6,
                ),
                gaps=[], generated_tests=[],
            ),
        )
        # Hand-build the typed surface like the real publisher would.
        from agents.stage2_verification.stage2_orchestrator import Stage2Orchestrator
        real = Stage2Orchestrator.__new__(Stage2Orchestrator)
        legacy.stage_result = real._build_stage_result(
            legacy, started_at=0.0, finished_at=0.05)
        assert legacy.stage_result.status == StageStatus.PASS
        return legacy

    return type("_Stage2Pass", (object,),
                {"__init__": _ctor, "run": _run, "cleanup": lambda self: None})


def _stage3_class_for_typed_status(
    typed_status: StageStatus,
    *,
    verdict: Verdict,
    fec_result: Optional[FECResult] = None,
    compile_ok: bool = True,
    errors: Optional[List[str]] = None,
    optimized_code: str = _OPTIMIZED_RTL_EQUIV,
):
    """Factory for a Stage3Orchestrator stub whose .run() yields a
    Stage3Result with a typed stage_result pre-built by the REAL
    publisher (so the test exercises the integrated code path)."""

    def _ctor(self, *a, **k):
        pass

    def _run(self, design_path, **kwargs):
        legacy = Stage3Result(
            success=not bool(errors),
            original_code=_ORIGINAL_RTL,
            optimized_code=optimized_code,
            compile_ok=compile_ok,
            fec_passed=(typed_status == StageStatus.PASS
                        and verdict == Verdict.EQUIVALENT),
            fec_result=fec_result,
            errors=list(errors or []),
            project_files={"tiny_counter.v": optimized_code},
            top_module_name="tiny_counter",
        )
        real = Stage3Orchestrator.__new__(Stage3Orchestrator)
        legacy.stage_result = real._build_stage_result(
            legacy, started_at=0.0, finished_at=0.05)
        assert legacy.stage_result.status == typed_status, (
            f"fixture mismatch: requested {typed_status}, "
            f"publisher returned {legacy.stage_result.status}"
        )
        assert legacy.stage_result.verdict == verdict, (
            f"fixture mismatch: requested verdict={verdict}, "
            f"publisher returned {legacy.stage_result.verdict}"
        )
        return legacy

    return type("_Stage3WithTyped", (object,),
                {"__init__": _ctor, "run": _run})


class _TimingSpy:
    """Spy: was Timing invoked after Stage 3?"""
    invocations: List[Any] = []


@pytest.fixture
def patched_orchestrator(monkeypatch, tmp_path):
    monkeypatch.setattr(po, "build_foundation", lambda *a, **k: _FakeDB())
    monkeypatch.setattr(po, "Stage1Orchestrator", _Stage1Stub)
    monkeypatch.setattr(po, "Stage2Orchestrator", _stage2_pass_class())
    _TimingSpy.invocations.clear()

    def _timing_spy(self, result, unified_db, top):
        _TimingSpy.invocations.append(("_run_timing", top))
        return None
    monkeypatch.setattr(po.PipelineOrchestrator, "_run_timing", _timing_spy)

    # Stub Stage 4 entirely.
    monkeypatch.setattr(po.PipelineOrchestrator, "_run_stage4",
                        lambda *a, **k: None)
    rtl = tmp_path / "tiny_counter.v"
    rtl.write_text(_ORIGINAL_RTL)
    return rtl


def test_orchestrator_appends_stage3_typed_result(patched_orchestrator,
                                                    monkeypatch):
    """REQUIRED integration #1. After Stage 3 runs, the orchestrator
    MUST append a typed Stage 3 StageResult to `result.stages_typed`.
    The aggregate `PipelineRunResult.stages` MUST carry entries for
    Stage 1, Stage 2, AND Stage 3 after a clean run."""
    monkeypatch.setattr(
        po, "Stage3Orchestrator",
        _stage3_class_for_typed_status(
            StageStatus.PASS, verdict=Verdict.EQUIVALENT,
            fec_result=_fec_pass()))

    orch = po.PipelineOrchestrator(
        verbose=False, stage1_fec_gate=_stub_fec_gate_pass)
    result = orch.run(patched_orchestrator)

    stages = result.stages_typed
    stage_names = [s.stage for s in stages]
    assert StageName.STAGE_1 in stage_names
    assert StageName.STAGE_2 in stage_names
    assert StageName.STAGE_3 in stage_names

    prr = result.pipeline_run_result
    assert prr is not None
    assert len(prr.stages) >= 3

    s3_entries = [s for s in prr.stages if s.stage == StageName.STAGE_3]
    assert s3_entries
    s3 = s3_entries[0]
    assert s3.status == StageStatus.PASS
    assert s3.verdict == Verdict.EQUIVALENT


def test_product_ready_true_when_all_three_published_pass(
    patched_orchestrator, monkeypatch
):
    """`product_ready` MUST be True when Stage 1 AND Stage 2 AND Stage 3
    all PASS — the new positive path this migration unlocks."""
    monkeypatch.setattr(
        po, "Stage3Orchestrator",
        _stage3_class_for_typed_status(
            StageStatus.PASS, verdict=Verdict.EQUIVALENT,
            fec_result=_fec_pass()))

    orch = po.PipelineOrchestrator(
        verbose=False, stage1_fec_gate=_stub_fec_gate_pass)
    result = orch.run(patched_orchestrator)

    prr = result.pipeline_run_result
    assert prr is not None
    assert all(s.status == StageStatus.PASS for s in prr.stages)
    assert prr.product_ready is True


def test_product_ready_false_when_stage3_undetermined(
    patched_orchestrator, monkeypatch
):
    """`product_ready` MUST be False when Stage 3 surfaces UNDETERMINED
    (the regression case: compile_ok=True but no FEC verdict).
    Closes the "conservatively True whenever Stage 3 reports
    compile_ok=True" hole."""
    monkeypatch.setattr(
        po, "Stage3Orchestrator",
        _stage3_class_for_typed_status(
            StageStatus.UNDETERMINED, verdict=Verdict.UNDETERMINED,
            fec_result=None,
            compile_ok=True,
            optimized_code=_ORIGINAL_RTL))  # no transform → UNDETERMINED

    orch = po.PipelineOrchestrator(
        verbose=False, stage1_fec_gate=_stub_fec_gate_pass)
    result = orch.run(patched_orchestrator)

    prr = result.pipeline_run_result
    assert prr is not None
    assert prr.product_ready is False, (
        "Stage 3 UNDETERMINED MUST drag product_ready False"
    )
    assert prr.status == StageStatus.UNDETERMINED


def test_orchestrator_does_not_advance_to_timing_on_stage3_error(
    patched_orchestrator, monkeypatch
):
    """REQUIRED #3 binding side. A Stage 3 ERROR typed StageResult MUST
    stop the pipeline before Timing/Stage 4. compile_ok=False is the
    canonical case."""
    _TimingSpy.invocations.clear()
    monkeypatch.setattr(
        po, "Stage3Orchestrator",
        _stage3_class_for_typed_status(
            StageStatus.ERROR, verdict=Verdict.ERROR,
            fec_result=None,
            compile_ok=False,            # the gate signal
            optimized_code=_ORIGINAL_RTL,
            errors=[]))                  # no errors but compile_ok=False

    orch = po.PipelineOrchestrator(
        verbose=False, stage1_fec_gate=_stub_fec_gate_pass)
    result = orch.run(patched_orchestrator)

    assert not _TimingSpy.invocations, (
        "Timing MUST NOT be invoked when Stage 3 typed status is ERROR"
    )
    prr = result.pipeline_run_result
    assert prr is not None
    assert prr.product_ready is False
    s3_entries = [s for s in prr.stages if s.stage == StageName.STAGE_3]
    assert s3_entries and s3_entries[0].status == StageStatus.ERROR


def test_orchestrator_does_not_advance_to_timing_on_stage3_fail(
    patched_orchestrator, monkeypatch
):
    """Stage 3 FAIL (FEC NEQ — optimization changed behaviour) MUST
    stop the pipeline before Timing/Stage 4. Downstream stages MUST
    NOT treat a FEC-rejected optimization as a successful one."""
    _TimingSpy.invocations.clear()
    monkeypatch.setattr(
        po, "Stage3Orchestrator",
        _stage3_class_for_typed_status(
            StageStatus.FAIL, verdict=Verdict.NOT_EQUIVALENT,
            fec_result=_fec_neq(),
            compile_ok=False,
            optimized_code=_ORIGINAL_RTL,
            errors=["Final FEC: counterexample"]))

    orch = po.PipelineOrchestrator(
        verbose=False, stage1_fec_gate=_stub_fec_gate_pass)
    result = orch.run(patched_orchestrator)

    assert not _TimingSpy.invocations, (
        "Timing MUST NOT be invoked when Stage 3 typed status is FAIL"
    )
    prr = result.pipeline_run_result
    assert prr is not None
    assert prr.product_ready is False
    s3_entries = [s for s in prr.stages if s.stage == StageName.STAGE_3]
    assert s3_entries
    assert s3_entries[0].status == StageStatus.FAIL
    assert s3_entries[0].verdict == Verdict.NOT_EQUIVALENT


def test_stage3_typed_publish_rate_is_one_for_every_run(
    patched_orchestrator, monkeypatch
):
    """Every Stage 3 invocation MUST publish a typed StageResult — the
    `stage3_typed_publish_rate` cohort metric target is 1.0."""
    cases = [
        (StageStatus.PASS, Verdict.EQUIVALENT, _fec_pass(), True, [],
         _OPTIMIZED_RTL_EQUIV),
        (StageStatus.UNDETERMINED, Verdict.UNDETERMINED, None,
         True, [], _ORIGINAL_RTL),
        (StageStatus.ERROR, Verdict.ERROR, None,
         False, [], _ORIGINAL_RTL),
        (StageStatus.FAIL, Verdict.NOT_EQUIVALENT, _fec_neq(),
         False, ["Final FEC: counterexample"], _ORIGINAL_RTL),
    ]
    for st, vd, fec, compile_ok, errors, opt_code in cases:
        monkeypatch.setattr(
            po, "Stage3Orchestrator",
            _stage3_class_for_typed_status(
                st, verdict=vd, fec_result=fec,
                compile_ok=compile_ok, errors=errors,
                optimized_code=opt_code))
        orch = po.PipelineOrchestrator(
            verbose=False, stage1_fec_gate=_stub_fec_gate_pass)
        result = orch.run(patched_orchestrator)
        assert result.stage3 is not None
        assert result.stage3.stage_result is not None, (
            f"stage_result missing on status={st}"
        )
        assert result.stage3.stage_result.stage == StageName.STAGE_3
        s3_typed = [s for s in result.stages_typed
                    if s.stage == StageName.STAGE_3]
        assert s3_typed, f"missing Stage 3 typed entry on status={st}"


def test_legacy_compile_ok_field_is_independent_of_typed_status(
    patched_orchestrator, monkeypatch
):
    """Belt-and-braces: legacy `Stage3Result.compile_ok` reflects the
    old "compile passed" semantics. The TYPED `stage_result.status` is
    what the orchestrator rolls up — the two are decoupled. Setting
    `compile_ok=True` does NOT override an UNDETERMINED typed verdict
    in the product_ready rollup."""
    monkeypatch.setattr(
        po, "Stage3Orchestrator",
        _stage3_class_for_typed_status(
            StageStatus.UNDETERMINED, verdict=Verdict.UNDETERMINED,
            fec_result=None,
            compile_ok=True,
            optimized_code=_ORIGINAL_RTL))

    orch = po.PipelineOrchestrator(
        verbose=False, stage1_fec_gate=_stub_fec_gate_pass)
    result = orch.run(patched_orchestrator)

    # Legacy compile_ok=True is preserved (additive surface).
    assert result.stage3.compile_ok is True
    # But the typed gate STILL blocks product_ready.
    assert result.pipeline_run_result.product_ready is False
