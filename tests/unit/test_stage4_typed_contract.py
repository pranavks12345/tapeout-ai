"""tests/unit/test_stage4_typed_contract.py — Stage 4 typed contract surface
(stage4_typed_contract_migration).

Anchored in:
- runs/stage3_typed_contract_migration/RESULTS.md (Stage 3, one stage back)
- runs/timing_typed_contract_migration/RESULTS.md (Timing, immediately prior)
- shared/types.py (StageResult / StageStatus / Verdict / PipelineRunResult — locked)
- agents/stage4_physical/stage4_orchestrator.py (the publisher under test)
- orchestrator/pipeline_orchestrator.py (the binding under test)

Contract under test:

  1. Every `Stage4Orchestrator.run()` invocation publishes a typed
     `StageResult` on `Stage4Result.stage_result`. The field is
     additive (defaults to None) so legacy callers are unaffected.
  2. The typed status / verdict mapping (PASS / FAIL / ERROR /
     UNDETERMINED):
       - synthesis_passed=False                       → ERROR.
       - OpenROAD client init failed (Docker missing) → ERROR.
       - Stage 4 exception in result.errors           → ERROR.
       - routing_passed=False                         → FAIL.
       - Magic DRC ran AND drc_clean=False            → FAIL.
       - netgen LVS ran AND lvs_match=False           → FAIL.
       - All clean BUT drc_verified_by_magic=False    → UNDETERMINED
         (the CLAUDE.md §2 reality-check regression: drc_clean
         inferred, not verified — typed MUST refuse PASS).
       - All clean AND DRC + LVS verified by sign-off → PASS +
         Verdict.UNDETERMINED + ClaimStrength.INCONCLUSIVE.
         Stage 4 PASS NEVER claims Verdict.EQUIVALENT.
       - Timing wns < -0.5 with routing closed        → FAIL.
       - Timing 0 > wns ≥ -0.5 with routing closed    → UNDETERMINED.
  3. Orchestrator appends Stage 4's typed result to
     `PipelineResult.stages_typed` after `_run_stage4` runs (gated on
     Stage 3 having published, mirroring the Timing binding).
  4. `PipelineRunResult.stages` carries entries for Stage 1, Stage 2,
     Stage 3, Timing, AND Stage 4 after a clean run (length ≥ 5).
  5. `product_ready` reflects the worst status across all five
     published stages.
"""
from __future__ import annotations

from pathlib import Path
from typing import Any, List, Optional
from unittest import mock

import pytest

import orchestrator.pipeline_orchestrator as po
import agents.stage4_physical.stage4_orchestrator as s4_mod
from agents.stage1_healing.stage1_orchestrator import Stage1Result
from agents.stage2_verification.simulation_agent import CoverageData, SimulationResult
from agents.stage2_verification.coverage_agent import CoverageResult
from agents.stage2_verification.stage2_orchestrator import Stage2Result
from agents.stage3_optimization.stage3_orchestrator import (
    Stage3Orchestrator,
    Stage3Result,
)
from agents.stage4_physical.stage4_orchestrator import (
    Stage4Orchestrator,
    Stage4Result,
)
from agents.timing.timing_agent import TimingAgent, TimingResult
from shared.formal_equivalence import FECMethod, FECResult, FECStatus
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


_TINY_COUNTER_RTL = """\
module tiny_counter(input clk, input rst, output reg [3:0] q);
    always @(posedge clk) begin
        if (rst) q <= 4'd0;
        else q <= q + 1;
    end
endmodule
"""


def _make_s4_orch() -> Stage4Orchestrator:
    """Build a Stage 4 orch without invoking __init__ (which would
    require an AI client). We only call `_build_stage_result`, which
    is pure data shaping over the legacy Stage4Result fields."""
    a = Stage4Orchestrator.__new__(Stage4Orchestrator)
    a.target_freq_mhz = 100.0
    a.verbose = False
    return a


def _result_pass_verified(*, num_cells: int = 100, wns_ns: float = 1.5,
                          target_freq_mhz: float = 100.0) -> Stage4Result:
    """All-clean Stage 4 with Magic DRC + netgen LVS actually run."""
    r = Stage4Result(
        success=True,
        synthesis_passed=True,
        timing_passed=True,
        placement_passed=True,
        routing_passed=True,
        drc_clean=True,
        drc_verified_by_magic=True,
        lvs_match=True,
        lvs_verified_by_netgen=True,
        gds_file="/tmp/work/tiny_counter.gds",
        num_cells=num_cells,
        wns_ns=wns_ns,
        target_freq_mhz=target_freq_mhz,
        achieved_freq_mhz=target_freq_mhz + 10.0,
    )
    r.stage_results["pnr"] = {"success": True, "error_summary": ""}
    r.stage_results["drc"] = {"clean": True, "violation_count": 0}
    r.stage_results["lvs"] = {"match": True}
    return r


def _result_pass_inferred_macos() -> Stage4Result:
    """The regression case: drc_clean=True but Magic DRC was SKIPPED
    (macOS / OpenROAD-built-in-only path). Typed surface MUST surface
    UNDETERMINED, not PASS."""
    r = Stage4Result(
        success=True,
        synthesis_passed=True,
        timing_passed=True,
        placement_passed=True,
        routing_passed=True,
        drc_clean=True,                # legacy says clean
        drc_verified_by_magic=False,   # but Magic didn't run
        lvs_match=True,
        lvs_verified_by_netgen=False,  # nor did netgen
        gds_file="/tmp/work/tiny_counter.gds",
        num_cells=100,
        wns_ns=1.5,
        target_freq_mhz=100.0,
        achieved_freq_mhz=110.0,
    )
    r.stage_results["pnr"] = {"success": True, "error_summary": ""}
    return r


def _result_synth_fail() -> Stage4Result:
    r = Stage4Result(success=False, synthesis_passed=False, num_cells=0,
                     target_freq_mhz=100.0)
    r.errors.append("Synthesis/timing: yosys ERROR: Module 'top' not found")
    return r


def _result_routing_fail() -> Stage4Result:
    r = Stage4Result(
        success=False,
        synthesis_passed=True,
        timing_passed=False,
        placement_passed=True,
        routing_passed=False,
        num_cells=200, wns_ns=0.0,
        target_freq_mhz=100.0,
    )
    r.stage_results["pnr"] = {
        "success": False,
        "error_summary": "routing congestion >5% at iteration 5",
    }
    return r


def _result_drc_violations() -> Stage4Result:
    r = Stage4Result(
        success=False,
        synthesis_passed=True,
        timing_passed=True,
        placement_passed=True,
        routing_passed=True,
        drc_clean=False,                # Magic ran and found violations
        drc_verified_by_magic=True,
        lvs_match=False,
        lvs_verified_by_netgen=False,
        gds_file="/tmp/work/tiny_counter.gds",
        num_cells=200, wns_ns=0.5,
        target_freq_mhz=100.0,
    )
    r.stage_results["pnr"] = {"success": True, "error_summary": ""}
    r.stage_results["drc"] = {"clean": False, "violation_count": 7}
    return r


def _result_lvs_mismatch() -> Stage4Result:
    r = Stage4Result(
        success=False,
        synthesis_passed=True,
        timing_passed=True,
        placement_passed=True,
        routing_passed=True,
        drc_clean=True,
        drc_verified_by_magic=True,
        lvs_match=False,
        lvs_verified_by_netgen=True,    # netgen ran AND found mismatch
        gds_file="/tmp/work/tiny_counter.gds",
        num_cells=200, wns_ns=0.5,
        target_freq_mhz=100.0,
    )
    r.stage_results["pnr"] = {"success": True, "error_summary": ""}
    r.stage_results["drc"] = {"clean": True, "violation_count": 0}
    r.stage_results["lvs"] = {"match": False}
    return r


def _result_timing_severe() -> Stage4Result:
    r = Stage4Result(
        success=False,
        synthesis_passed=True,
        timing_passed=False,
        placement_passed=True,
        routing_passed=True,
        drc_clean=True,
        drc_verified_by_magic=True,
        lvs_match=True,
        lvs_verified_by_netgen=True,
        gds_file="/tmp/work/tiny_counter.gds",
        num_cells=200,
        wns_ns=-2.5,                    # severe timing miss
        num_timing_violations=4,
        target_freq_mhz=400.0,
        achieved_freq_mhz=320.0,
    )
    r.stage_results["pnr"] = {"success": True, "error_summary": ""}
    return r


def _result_timing_marginal() -> Stage4Result:
    r = Stage4Result(
        success=True,                   # legacy heuristic says OK (wns > -0.5)
        synthesis_passed=True,
        timing_passed=False,            # but timing didn't meet target
        placement_passed=True,
        routing_passed=True,
        drc_clean=True,
        drc_verified_by_magic=True,
        lvs_match=True,
        lvs_verified_by_netgen=True,
        gds_file="/tmp/work/tiny_counter.gds",
        num_cells=200,
        wns_ns=-0.2,                    # marginal — legacy accepts, typed doesn't
        num_timing_violations=1,
        target_freq_mhz=100.0,
        achieved_freq_mhz=98.0,
    )
    r.stage_results["pnr"] = {"success": True, "error_summary": ""}
    return r


# ─────────────────────────────────────────────────────────────────────────────
# REQUIRED #1 (toy_unit): typed PASS publishes with verified evidence
# ─────────────────────────────────────────────────────────────────────────────


def test_pass_path_publishes_typed_stage_result_with_verified_drc_lvs():
    """REQUIRED #1. Stage 4 publishes a typed StageResult on the
    verified-clean path with required-and-met DRC + LVS evidence.
    Verdict stays UNDETERMINED (physical layout is not formal proof)."""
    orch = _make_s4_orch()
    legacy = _result_pass_verified()

    typed = orch._build_stage_result(legacy, started_at=0.0, finished_at=2.0)

    assert isinstance(typed, StageResult)
    assert typed.stage == StageName.STAGE_4
    assert typed.metrics["stage_kind"] == "STAGE_4"
    assert typed.status == StageStatus.PASS
    # CRITICAL: Stage 4 PASS NEVER claims EQUIVALENT.
    assert typed.verdict == Verdict.UNDETERMINED
    assert typed.verdict != Verdict.EQUIVALENT
    assert typed.claim_strength == ClaimStrength.INCONCLUSIVE
    # GDS + DRC + LVS evidence required-and-met on PASS.
    drc_ev = [e for e in typed.evidence if e.kind == EvidenceKind.DRC]
    lvs_ev = [e for e in typed.evidence if e.kind == EvidenceKind.LVS]
    gds_ev = [e for e in typed.evidence
              if e.kind == EvidenceKind.ARTIFACT]
    assert drc_ev and drc_ev[0].required is True
    assert lvs_ev and lvs_ev[0].required is True
    assert gds_ev and gds_ev[0].required is True
    # Metrics carry the verification provenance flags.
    assert typed.metrics["drc_verified_by_magic"] is True
    assert typed.metrics["lvs_verified_by_netgen"] is True


# ─────────────────────────────────────────────────────────────────────────────
# REQUIRED #2 (negative): DRC violations → typed FAIL
# ─────────────────────────────────────────────────────────────────────────────


def test_drc_violations_surface_fail_with_dr_counterexample():
    """REQUIRED #2 (negative). Magic DRC ran AND drc_clean=False MUST
    surface FAIL + Verdict.UNDETERMINED + ClaimStrength.COUNTEREXAMPLE.
    DRC report is the concrete counterexample — required-and-met."""
    orch = _make_s4_orch()
    legacy = _result_drc_violations()

    typed = orch._build_stage_result(legacy, started_at=0.0, finished_at=2.0)

    assert typed.status == StageStatus.FAIL
    assert typed.verdict == Verdict.UNDETERMINED
    # DRC failure is not a formal disproof of behaviour — it's a
    # manufacturability counterexample. NEVER NOT_EQUIVALENT.
    assert typed.verdict != Verdict.NOT_EQUIVALENT
    assert typed.verdict != Verdict.EQUIVALENT
    assert typed.claim_strength == ClaimStrength.COUNTEREXAMPLE
    drc_ev = [e for e in typed.evidence if e.kind == EvidenceKind.DRC]
    assert drc_ev and drc_ev[0].required and drc_ev[0].exists
    assert "DRC" in typed.message or "drc" in typed.message.lower()


def test_lvs_mismatch_surfaces_fail_with_lvs_counterexample():
    """Negative. netgen LVS ran AND lvs_match=False → FAIL +
    COUNTEREXAMPLE. LVS report required-and-met."""
    orch = _make_s4_orch()
    legacy = _result_lvs_mismatch()

    typed = orch._build_stage_result(legacy, started_at=0.0, finished_at=2.0)

    assert typed.status == StageStatus.FAIL
    assert typed.verdict == Verdict.UNDETERMINED
    assert typed.claim_strength == ClaimStrength.COUNTEREXAMPLE
    lvs_ev = [e for e in typed.evidence if e.kind == EvidenceKind.LVS]
    assert lvs_ev and lvs_ev[0].required and lvs_ev[0].exists


def test_routing_failure_surfaces_fail():
    """Negative. routing_passed=False → FAIL + COUNTEREXAMPLE.
    PnR error summary is the concrete counterexample."""
    orch = _make_s4_orch()
    legacy = _result_routing_fail()

    typed = orch._build_stage_result(legacy, started_at=0.0, finished_at=10.0)

    assert typed.status == StageStatus.FAIL
    assert typed.verdict == Verdict.UNDETERMINED
    assert typed.claim_strength == ClaimStrength.COUNTEREXAMPLE
    assert "routing" in typed.message.lower()


# ─────────────────────────────────────────────────────────────────────────────
# REQUIRED #3 (negative): OpenROAD / Docker unavailable → typed ERROR
# ─────────────────────────────────────────────────────────────────────────────


def test_openroad_docker_init_failure_surfaces_error():
    """REQUIRED #3 (negative). OpenROAD client init failed (Docker
    missing, image not pulled, PDK_ROOT unset) MUST surface typed
    ERROR. No physical-design claim is possible without OpenROAD."""
    orch = _make_s4_orch()
    legacy = Stage4Result(target_freq_mhz=100.0)

    typed = orch._build_stage_result(
        legacy, started_at=0.0, finished_at=0.1,
        init_failure_reason=(
            "OpenROAD client init failed: docker.errors.DockerException"
        ))

    assert typed.status == StageStatus.ERROR
    assert typed.verdict == Verdict.ERROR
    assert typed.claim_strength == ClaimStrength.ERROR
    assert "init" in typed.message.lower() or "OpenROAD" in typed.message
    # The next_recommended_action must mention Docker.
    assert "Docker" in (typed.next_recommended_action or "")


def test_synthesis_failure_surfaces_error():
    """Negative. synthesis_passed=False → ERROR (no netlist → no
    physical design possible)."""
    orch = _make_s4_orch()
    legacy = _result_synth_fail()

    typed = orch._build_stage_result(legacy, started_at=0.0, finished_at=0.5)

    assert typed.status == StageStatus.ERROR
    assert typed.verdict == Verdict.ERROR
    assert "synthesis" in typed.message.lower()


# ─────────────────────────────────────────────────────────────────────────────
# REQUIRED #4 (regression): macOS skip-DRC → UNDETERMINED, never PASS
# ─────────────────────────────────────────────────────────────────────────────


def test_regression_macos_inferred_drc_lvs_does_not_surface_pass():
    """REQUIRED #4 (regression). Pins CLAUDE.md §2 reality-check row:
    "Magic DRC/LVS skipped on macOS → drc_clean inferred, not verified."

    Legacy fields say `drc_clean=True, lvs_match=True, success=True`
    but `drc_verified_by_magic=False` (Magic was skipped on the
    macOS-shortcut path). The typed surface MUST surface UNDETERMINED,
    NOT PASS — no sign-off evidence backs the manufacturability claim.
    Bias toward UNDETERMINED per CLAUDE.md §4.
    """
    orch = _make_s4_orch()
    legacy = _result_pass_inferred_macos()

    typed = orch._build_stage_result(legacy, started_at=0.0, finished_at=2.0)

    assert typed.status == StageStatus.UNDETERMINED, (
        "REGRESSION: drc_clean=True with Magic skipped MUST NOT "
        "surface PASS — the typed surface MUST refuse PASS without "
        "sign-off evidence"
    )
    assert typed.verdict == Verdict.UNDETERMINED
    assert typed.verdict != Verdict.EQUIVALENT
    assert typed.claim_strength == ClaimStrength.INCONCLUSIVE
    # Legacy `success` flag stays True (additive surface).
    assert legacy.success is True
    # The message names what's missing.
    assert ("Magic" in typed.message or "Linux" in typed.message
            or "INFERRED" in typed.message
            or "NOT" in typed.message)
    # The next_recommended_action must point at Linux / sign-off.
    next_act = (typed.next_recommended_action or "").lower()
    assert "linux" in next_act or "magic" in next_act or "netgen" in next_act


# ─────────────────────────────────────────────────────────────────────────────
# Timing-fail branches inside Stage 4's own STA recheck
# ─────────────────────────────────────────────────────────────────────────────


def test_severe_timing_miss_with_routing_passed_surfaces_fail():
    """toy_unit. Routing closed but Stage 4's STA recheck found WNS <
    -0.5 → FAIL + COUNTEREXAMPLE."""
    orch = _make_s4_orch()
    legacy = _result_timing_severe()

    typed = orch._build_stage_result(legacy, started_at=0.0, finished_at=5.0)

    assert typed.status == StageStatus.FAIL
    assert typed.verdict == Verdict.UNDETERMINED
    assert typed.claim_strength == ClaimStrength.COUNTEREXAMPLE
    assert "timing" in typed.message.lower() or "WNS" in typed.message


def test_marginal_timing_miss_surfaces_undetermined_not_pass():
    """toy_unit. Legacy `success` heuristic accepts WNS > -0.5. The
    typed surface refuses PASS without a positive margin."""
    orch = _make_s4_orch()
    legacy = _result_timing_marginal()

    typed = orch._build_stage_result(legacy, started_at=0.0, finished_at=3.0)

    assert typed.status == StageStatus.UNDETERMINED
    assert typed.verdict == Verdict.UNDETERMINED
    # Legacy says success=True but typed refuses PASS.
    assert legacy.success is True
    assert typed.status != StageStatus.PASS


# ─────────────────────────────────────────────────────────────────────────────
# PASS NEVER EQUIVALENT (cross-status invariant)
# ─────────────────────────────────────────────────────────────────────────────


def test_pass_never_carries_verdict_equivalent():
    """Stage 4 PASS MUST NEVER carry Verdict.EQUIVALENT. The whole
    point of the typed surface is to NOT confuse 'manufacturable
    layout' with 'behaviour is provably equivalent'."""
    orch = _make_s4_orch()
    for wns in (0.0, 0.1, 1.5, 5.0):
        legacy = _result_pass_verified(wns_ns=wns)
        typed = orch._build_stage_result(legacy, started_at=0.0, finished_at=2.0)
        assert typed.status == StageStatus.PASS
        assert typed.verdict != Verdict.EQUIVALENT, (
            f"PASS with WNS={wns} MUST NOT claim EQUIVALENT"
        )
        assert typed.verdict == Verdict.UNDETERMINED


def test_fail_never_carries_verdict_equivalent_or_not_equivalent():
    """Stage 4 FAIL MUST NOT claim Verdict.EQUIVALENT or
    NOT_EQUIVALENT — those are reserved for FEC (Stage 3 territory)."""
    orch = _make_s4_orch()
    for builder in (_result_routing_fail, _result_drc_violations,
                    _result_lvs_mismatch, _result_timing_severe):
        legacy = builder()
        typed = orch._build_stage_result(legacy, started_at=0.0, finished_at=2.0)
        assert typed.verdict == Verdict.UNDETERMINED, (
            f"{builder.__name__} verdict was {typed.verdict}"
        )
        assert typed.verdict != Verdict.EQUIVALENT
        assert typed.verdict != Verdict.NOT_EQUIVALENT


# ─────────────────────────────────────────────────────────────────────────────
# Artifact inspection
# ─────────────────────────────────────────────────────────────────────────────


def test_typed_stage_result_evidence_kinds_match_observed_outcome(tmp_path: Path):
    """artifact_inspection. Inspect the typed surface evidence list
    across PASS / FAIL outcomes; assert GDS / DRC / LVS artifacts are
    present and that their metadata matches the legacy Stage4Result
    fields."""
    orch = _make_s4_orch()

    # PASS path: synthesize an on-disk GDS so `exists` reflects ground
    # truth.
    gds = tmp_path / "tiny_counter.gds"
    gds.write_bytes(b"GDS-II stub")
    pass_legacy = _result_pass_verified()
    pass_legacy.gds_file = str(gds)
    pass_typed = orch._build_stage_result(
        pass_legacy, started_at=0.0, finished_at=2.0)

    drc_ev = [e for e in pass_typed.evidence if e.kind == EvidenceKind.DRC]
    lvs_ev = [e for e in pass_typed.evidence if e.kind == EvidenceKind.LVS]
    art_ev = [e for e in pass_typed.evidence
              if e.kind == EvidenceKind.ARTIFACT]
    assert drc_ev, "DRC evidence missing on PASS"
    assert lvs_ev, "LVS evidence missing on PASS"
    assert art_ev, "GDS artifact evidence missing on PASS"
    # GDS artifact reflects on-disk file.
    gds_evs = [e for e in art_ev if e.path.endswith(".gds")]
    assert gds_evs
    assert gds_evs[0].exists is True
    assert gds_evs[0].metadata["num_cells"] == 100
    # DRC metadata: verified_by_magic = True on PASS.
    assert drc_ev[0].metadata["verified_by_magic"] is True
    assert drc_ev[0].metadata["clean"] is True
    # LVS metadata: verified_by_netgen = True on PASS.
    assert lvs_ev[0].metadata["verified_by_netgen"] is True

    # FAIL (DRC violations): drc_ev required-and-met.
    fail_legacy = _result_drc_violations()
    fail_typed = orch._build_stage_result(
        fail_legacy, started_at=0.0, finished_at=2.0)
    fail_drc = [e for e in fail_typed.evidence
                if e.kind == EvidenceKind.DRC]
    assert fail_drc and fail_drc[0].required and fail_drc[0].exists
    assert fail_drc[0].metadata["violation_count"] == 7


def test_runtime_and_timestamps_are_populated():
    """toy_unit. runtime_seconds + ISO8601 timestamps populated."""
    orch = _make_s4_orch()
    legacy = _result_pass_verified()
    typed = orch._build_stage_result(legacy, started_at=100.0, finished_at=102.5)
    assert typed.runtime_seconds == pytest.approx(2.5, rel=1e-3)
    assert typed.started_at and "T" in typed.started_at
    assert typed.finished_at and "T" in typed.finished_at


# ─────────────────────────────────────────────────────────────────────────────
# Orchestrator binding: Stage 4 typed result appears in stages_typed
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
            original_code=_TINY_COUNTER_RTL,
            final_code=_TINY_COUNTER_RTL,
        )


def _stub_fec_gate_pass(legacy: Stage1Result, **kwargs):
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
        from agents.stage2_verification.stage2_orchestrator import Stage2Orchestrator
        real = Stage2Orchestrator.__new__(Stage2Orchestrator)
        legacy.stage_result = real._build_stage_result(
            legacy, started_at=0.0, finished_at=0.05)
        return legacy

    return type("_Stage2Pass", (object,),
                {"__init__": _ctor, "run": _run, "cleanup": lambda self: None})


def _stage3_pass_class():
    def _ctor(self, *a, **k):
        pass

    def _run(self, design_path, **kwargs):
        legacy = Stage3Result(
            success=True,
            original_code=_TINY_COUNTER_RTL,
            optimized_code=_TINY_COUNTER_RTL + "\n// touched",
            compile_ok=True,
            fec_passed=True,
            fec_result=FECResult(
                status=FECStatus.EQUIVALENT,
                method=FECMethod.EQUIV_FLOW,
                message="proved equivalent",
                equivalent_points=4, total_points=4,
                runtime_seconds=0.3,
            ),
            project_files={"tiny_counter.v": _TINY_COUNTER_RTL},
            top_module_name="tiny_counter",
        )
        real = Stage3Orchestrator.__new__(Stage3Orchestrator)
        legacy.stage_result = real._build_stage_result(
            legacy, started_at=0.0, finished_at=0.05)
        return legacy

    return type("_Stage3Pass", (object,),
                {"__init__": _ctor, "run": _run})


def _populate_typed_timing(monkeypatch, *, status: StageStatus):
    """Replace `_run_timing` with a stub that returns a TimingResult
    whose typed surface was built by the REAL Timing publisher."""
    if status == StageStatus.PASS:
        legacy = TimingResult(
            success=True, docker_available=True,
            synthesis_passed=True, sta_ran=True,
            num_cells=12, num_dff=4, wns_ns=1.5,
            target_freq_mhz=100.0, achieved_freq_mhz=112.3,
            clock_period_ns=10.0, clock_name="clk",
            sta_log="Path Type: max\n... slack (MET)",
            netlist_path="/tmp/synth.v",
        )
    else:  # ERROR
        legacy = TimingResult(
            success=False, docker_available=False,
            target_freq_mhz=100.0, clock_period_ns=10.0, clock_name="clk",
        )
        legacy.errors.append("Docker not available or image not pulled")

    agent = TimingAgent.__new__(TimingAgent)
    agent.docker_image = TimingAgent.DOCKER_IMAGE
    agent.timeout = 30
    agent.verbose = False
    legacy.stage_result = agent._build_stage_result(
        legacy, started_at=0.0, finished_at=0.1)

    def _stub(self, result, unified_db, top):
        return legacy

    monkeypatch.setattr(po.PipelineOrchestrator, "_run_timing", _stub)


def _stage4_class_for_typed_status(typed_status: StageStatus,
                                   *,
                                   result_builder=None):
    """Factory for a Stage4Orchestrator stub whose .run() yields a
    Stage4Result with a typed stage_result pre-built by the REAL
    publisher (so the test exercises the integrated path)."""
    if result_builder is None:
        result_builder = _result_pass_verified

    def _ctor(self, *a, **k):
        pass

    def _run(self, verilog_code, top_module, **kwargs):
        legacy = result_builder()
        real = _make_s4_orch()
        # The init-failure branch needs special handling via the
        # init_failure_reason kwarg path. Builders that intend ERROR
        # set legacy.errors with a Stage 4-prefixed message.
        legacy.stage_result = real._build_stage_result(
            legacy, started_at=0.0, finished_at=0.05)
        assert legacy.stage_result.status == typed_status, (
            f"fixture mismatch: requested {typed_status}, got "
            f"{legacy.stage_result.status}"
        )
        return legacy

    def _close(self):
        pass

    return type("_Stage4Stub", (object,),
                {"__init__": _ctor, "run": _run, "close": _close})


@pytest.fixture
def patched_orchestrator(monkeypatch, tmp_path):
    monkeypatch.setattr(po, "build_foundation", lambda *a, **k: _FakeDB())
    monkeypatch.setattr(po, "Stage1Orchestrator", _Stage1Stub)
    monkeypatch.setattr(po, "Stage2Orchestrator", _stage2_pass_class())
    monkeypatch.setattr(po, "Stage3Orchestrator", _stage3_pass_class())
    rtl = tmp_path / "tiny_counter.v"
    rtl.write_text(_TINY_COUNTER_RTL)
    return rtl


def test_orchestrator_appends_stage4_typed_result_to_stages_typed(
    patched_orchestrator, monkeypatch
):
    """REQUIRED #5 binding side. After Stage 4 runs, the orchestrator
    MUST append Stage 4's typed StageResult. The aggregate
    `PipelineRunResult.stages` MUST carry entries for S1+S2+S3+Timing+S4
    — length ≥ 5."""
    _populate_typed_timing(monkeypatch, status=StageStatus.PASS)
    monkeypatch.setattr(
        po.PipelineOrchestrator, "_run_stage4",
        lambda self, code, top, db, result, **kw: setattr(
            result, "stage4",
            _stage4_class_for_typed_status(StageStatus.PASS)().run(code, top)
        )
    )

    orch = po.PipelineOrchestrator(
        verbose=False, stage1_fec_gate=_stub_fec_gate_pass)
    result = orch.run(patched_orchestrator)

    stages = result.stages_typed
    names = [s.stage for s in stages]
    kinds = [s.metrics.get("stage_kind") for s in stages]
    assert StageName.STAGE_1 in names
    assert StageName.STAGE_2 in names
    assert StageName.STAGE_3 in names
    assert "TIMING" in kinds, f"Timing missing; kinds={kinds}"
    assert StageName.STAGE_4 in names, f"Stage 4 missing; names={names}"

    prr = result.pipeline_run_result
    assert prr is not None
    assert len(prr.stages) >= 5, (
        f"PipelineRunResult.stages MUST carry S1+S2+S3+Timing+S4 — "
        f"got {len(prr.stages)} entries"
    )

    s4_entries = [s for s in prr.stages if s.stage == StageName.STAGE_4]
    assert s4_entries
    s4 = s4_entries[0]
    assert s4.status == StageStatus.PASS
    assert s4.verdict == Verdict.UNDETERMINED
    assert s4.verdict != Verdict.EQUIVALENT


def test_product_ready_true_when_all_five_stages_pass(
    patched_orchestrator, monkeypatch
):
    """End-to-end positive: Stage 1 + Stage 2 + Stage 3 + Timing + Stage 4
    all PASS → product_ready=True. Stage 4 PASS carries
    Verdict.UNDETERMINED — the rollup's PASS check looks at status,
    not verdict."""
    _populate_typed_timing(monkeypatch, status=StageStatus.PASS)
    monkeypatch.setattr(
        po.PipelineOrchestrator, "_run_stage4",
        lambda self, code, top, db, result, **kw: setattr(
            result, "stage4",
            _stage4_class_for_typed_status(StageStatus.PASS)().run(code, top)
        )
    )

    orch = po.PipelineOrchestrator(
        verbose=False, stage1_fec_gate=_stub_fec_gate_pass)
    result = orch.run(patched_orchestrator)

    prr = result.pipeline_run_result
    assert prr is not None
    assert all(s.status == StageStatus.PASS for s in prr.stages), (
        f"Not all PASS: "
        f"{[(s.metrics.get('stage_kind') or s.stage.value, s.status.value) for s in prr.stages]}"
    )
    assert prr.product_ready is True


def test_product_ready_false_when_stage4_fails(
    patched_orchestrator, monkeypatch
):
    """Stage 4 FAIL (DRC violations) MUST drag product_ready False even
    when S1+S2+S3+Timing all PASSed."""
    _populate_typed_timing(monkeypatch, status=StageStatus.PASS)
    monkeypatch.setattr(
        po.PipelineOrchestrator, "_run_stage4",
        lambda self, code, top, db, result, **kw: setattr(
            result, "stage4",
            _stage4_class_for_typed_status(
                StageStatus.FAIL, result_builder=_result_drc_violations
            )().run(code, top)
        )
    )

    orch = po.PipelineOrchestrator(
        verbose=False, stage1_fec_gate=_stub_fec_gate_pass)
    result = orch.run(patched_orchestrator)

    prr = result.pipeline_run_result
    assert prr is not None
    assert prr.product_ready is False
    assert prr.status == StageStatus.FAIL


def test_product_ready_false_when_stage4_undetermined_macos_path(
    patched_orchestrator, monkeypatch
):
    """The regression integration: macOS skip-DRC path surfaces
    UNDETERMINED → product_ready=False even though every legacy flag
    is green."""
    _populate_typed_timing(monkeypatch, status=StageStatus.PASS)
    monkeypatch.setattr(
        po.PipelineOrchestrator, "_run_stage4",
        lambda self, code, top, db, result, **kw: setattr(
            result, "stage4",
            _stage4_class_for_typed_status(
                StageStatus.UNDETERMINED,
                result_builder=_result_pass_inferred_macos
            )().run(code, top)
        )
    )

    orch = po.PipelineOrchestrator(
        verbose=False, stage1_fec_gate=_stub_fec_gate_pass)
    result = orch.run(patched_orchestrator)

    prr = result.pipeline_run_result
    assert prr is not None
    assert prr.product_ready is False
    s4 = [s for s in prr.stages if s.stage == StageName.STAGE_4][0]
    # Legacy fields stay green; typed surface refuses PASS.
    assert result.stage4.drc_clean is True
    assert result.stage4.success is True
    assert s4.status == StageStatus.UNDETERMINED


def test_stage4_typed_publish_rate_is_one_when_attempted(
    patched_orchestrator, monkeypatch
):
    """Every attempted Stage 4 invocation publishes a typed
    StageResult. Cohort metric `stage4_typed_publish_rate` target is
    1.0 (when Stage 4 actually runs)."""
    _populate_typed_timing(monkeypatch, status=StageStatus.PASS)
    cases = [
        (StageStatus.PASS, _result_pass_verified),
        (StageStatus.UNDETERMINED, _result_pass_inferred_macos),
        (StageStatus.FAIL, _result_drc_violations),
        (StageStatus.FAIL, _result_routing_fail),
        (StageStatus.ERROR, _result_synth_fail),
    ]
    for expected_status, builder in cases:
        def _stub_s4(self, code, top, db, result, *,
                     _b=builder, _s=expected_status, **kw):
            result.stage4 = _stage4_class_for_typed_status(
                _s, result_builder=_b)().run(code, top)
        monkeypatch.setattr(po.PipelineOrchestrator, "_run_stage4", _stub_s4)
        orch = po.PipelineOrchestrator(
            verbose=False, stage1_fec_gate=_stub_fec_gate_pass)
        result = orch.run(patched_orchestrator)
        s4_entries = [s for s in result.stages_typed
                      if s.stage == StageName.STAGE_4]
        assert s4_entries, (
            f"Stage 4 typed entry missing for builder={builder.__name__}"
        )
