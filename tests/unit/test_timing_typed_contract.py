"""tests/unit/test_timing_typed_contract.py — Timing typed contract surface
(timing_typed_contract_migration).

Anchored in:
- runs/stage3_typed_contract_migration/RESULTS.md (the prior task; same shape)
- runs/stage2_typed_contract_migration/RESULTS.md (Stage 2 typed migration)
- shared/types.py (StageResult / StageStatus / Verdict / PipelineRunResult — locked)
- agents/timing/timing_agent.py (the publisher under test)
- orchestrator/pipeline_orchestrator.py (the binding under test)

Contract under test:

  1. Every `TimingAgent.analyze()` invocation populates
     `TimingResult.stage_result` (additive — default None on the
     dataclass) with a typed `StageResult`.
  2. The typed status / verdict mapping (PASS / FAIL / ERROR /
     UNDETERMINED):
       - sta_ran + WNS >= 0 + no setup violations + synth passed →
         PASS + Verdict.UNDETERMINED + ClaimStrength.INCONCLUSIVE
         (timing is NOT a formal proof — bias inconclusive on PASS).
       - sta_ran + (WNS < 0 OR setup_violations > 0) →
         FAIL + Verdict.UNDETERMINED + ClaimStrength.COUNTEREXAMPLE.
       - docker_available=False  → ERROR + Verdict.ERROR.
       - liberty file missing    → ERROR + Verdict.ERROR.
       - synthesis_passed=False  → ERROR.
       - sta_ran=False           → ERROR.
       - timing agent exception  → ERROR.
       Timing MUST NEVER surface `Verdict.EQUIVALENT`.
  3. The orchestrator's `_run_timing` → `_record_timing_typed` pipeline
     appends Timing's typed result to `result.stages_typed` after
     Timing runs.
  4. `PipelineRunResult.stages` carries entries for Stage 1, Stage 2,
     Stage 3, AND Timing after a clean run (length ≥ 4).
  5. `product_ready` reflects the worst status across all four
     published stages — a Timing FAIL/ERROR drags it False.

Stubs Foundation + the surrounding stages + the TimingAgent itself
(via monkeypatching `TimingAgent` in the orchestrator) so the surface
tested is only the typed publisher and the orchestrator binding logic.
"""
from __future__ import annotations

from pathlib import Path
from typing import Any, List, Optional
from unittest import mock

import pytest

import orchestrator.pipeline_orchestrator as po
import agents.timing.timing_agent as timing_mod
from agents.stage1_healing.stage1_orchestrator import Stage1Result
from agents.stage2_verification.simulation_agent import CoverageData, SimulationResult
from agents.stage2_verification.coverage_agent import CoverageResult
from agents.stage2_verification.stage2_orchestrator import Stage2Result
from agents.stage3_optimization.stage3_orchestrator import (
    Stage3Orchestrator,
    Stage3Result,
)
from agents.timing.timing_agent import TimingAgent, TimingResult, TimingPath
from shared.formal_equivalence import (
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


_TINY_COUNTER_RTL = """\
module tiny_counter(input clk, input rst, output reg [3:0] q);
    always @(posedge clk) begin
        if (rst) q <= 4'd0;
        else q <= q + 1;
    end
endmodule
"""


def _make_timing_agent() -> TimingAgent:
    """Build a TimingAgent without the heavy init path so we only
    exercise `_build_stage_result` (pure data shaping)."""
    a = TimingAgent.__new__(TimingAgent)
    a.docker_image = TimingAgent.DOCKER_IMAGE
    a.timeout = 30
    a.verbose = False
    a.pdk_root = Path("/nonexistent/pdk")
    a.liberty_file = TimingAgent.DOCKER_IMAGE
    return a


def _timing_result_pass(*, num_cells: int = 24,
                        num_dff: int = 4,
                        wns_ns: float = 1.234,
                        target_freq_mhz: float = 100.0,
                        netlist_path: str = "/tmp/timing_agent_XX/synth.v",
                        sdc_path: str = "/tmp/timing_agent_XX/constraints.sdc",
                        sta_log: str = "Path Type: max\n... slack (MET)") -> TimingResult:
    return TimingResult(
        success=True,
        docker_available=True,
        synthesis_passed=True,
        sta_ran=True,
        num_cells=num_cells,
        num_dff=num_dff,
        num_wires=num_cells * 2,
        wns_ns=wns_ns,
        tns_ns=0.0,
        whs_ns=0.5,
        num_setup_violations=0,
        num_hold_violations=0,
        target_freq_mhz=target_freq_mhz,
        achieved_freq_mhz=target_freq_mhz + 12.3,
        clock_period_ns=1000.0 / target_freq_mhz,
        clock_name="clk",
        clock_detected=True,
        netlist_path=netlist_path,
        sdc_path=sdc_path,
        sta_log=sta_log,
        synthesis_log="Number of cells: 24\nNumber of wires: 48",
    )


def _timing_result_fail_wns_neg() -> TimingResult:
    return TimingResult(
        success=False,
        docker_available=True,
        synthesis_passed=True,
        sta_ran=True,
        num_cells=180,
        num_dff=24,
        wns_ns=-2.5,
        tns_ns=-12.4,
        num_setup_violations=4,
        target_freq_mhz=400.0,
        achieved_freq_mhz=320.0,
        clock_period_ns=2.5,
        clock_name="clk",
        clock_detected=True,
        netlist_path="/tmp/timing_agent_XX/synth.v",
        sdc_path="/tmp/timing_agent_XX/constraints.sdc",
        sta_log="Path Type: max\n... -2.500 slack (VIOLATED)",
    )


def _timing_result_docker_missing() -> TimingResult:
    r = TimingResult(
        success=False,
        docker_available=False,
        target_freq_mhz=100.0,
        clock_period_ns=10.0,
        clock_name="clk",
    )
    r.errors.append("Docker not available or image not pulled")
    return r


def _timing_result_liberty_missing() -> TimingResult:
    r = TimingResult(
        success=False,
        docker_available=True,
        target_freq_mhz=100.0,
        clock_period_ns=10.0,
        clock_name="clk",
    )
    r.errors.append(
        "Liberty file not found: /pdk/sky130A/.../sky130_fd_sc_hd__tt_025C_1v80.lib")
    return r


def _timing_result_synth_failed() -> TimingResult:
    r = TimingResult(
        success=False,
        docker_available=True,
        synthesis_passed=False,
        sta_ran=False,
        target_freq_mhz=100.0,
        clock_period_ns=10.0,
        clock_name="clk",
    )
    r.errors.append("Yosys: ERROR: Module 'top' not found")
    return r


def _timing_result_sta_crashed() -> TimingResult:
    r = TimingResult(
        success=False,
        docker_available=True,
        synthesis_passed=True,
        sta_ran=False,
        num_cells=10,
        target_freq_mhz=100.0,
        clock_period_ns=10.0,
        clock_name="clk",
        netlist_path="/tmp/synth.v",
    )
    r.errors.append("OpenSTA failed: parse error in constraints.sdc")
    return r


def _timing_result_agent_exception() -> TimingResult:
    r = TimingResult(
        success=False,
        docker_available=True,
        synthesis_passed=True,
        sta_ran=False,
        target_freq_mhz=100.0,
        clock_period_ns=10.0,
        clock_name="clk",
    )
    r.errors.append("Timing agent error: KeyError 'clk_pll'")
    return r


def _timing_result_passing_with_zero_wns() -> TimingResult:
    """Boundary case: WNS is exactly 0.0 (just-met). The `timing_passed`
    legacy property returns True for WNS≥0; the typed surface should
    too."""
    return _timing_result_pass(wns_ns=0.0)


# ─────────────────────────────────────────────────────────────────────────────
# REQUIRED #1 (toy_unit): Timing publishes typed StageResult on PASS
# ─────────────────────────────────────────────────────────────────────────────


def test_pass_path_publishes_typed_stage_result_with_evidence():
    """REQUIRED #1. Timing publishes a typed StageResult with non-empty
    evidence whose status matches the timing outcome."""
    agent = _make_timing_agent()
    legacy = _timing_result_pass()

    typed = agent._build_stage_result(
        legacy, started_at=0.0, finished_at=0.4)

    assert isinstance(typed, StageResult)
    # Timing is published under ORCHESTRATOR because shared/types.py
    # has no TIMING enum entry (locked contract); disambiguated via
    # metrics["stage_kind"]="TIMING".
    assert typed.stage == StageName.ORCHESTRATOR
    assert typed.metrics["stage_kind"] == "TIMING"
    assert typed.status == StageStatus.PASS
    # Anti-EQUIVALENT invariant: timing PASS NEVER claims EQUIVALENT.
    assert typed.verdict == Verdict.UNDETERMINED
    assert typed.claim_strength == ClaimStrength.INCONCLUSIVE
    # Evidence: OpenSTA log (required-and-met on PASS) + synth netlist
    # + SDC artifact.
    assert typed.evidence, "PASS MUST publish evidence"
    log_ev = [e for e in typed.evidence if e.kind == EvidenceKind.LOG]
    art_ev = [e for e in typed.evidence if e.kind == EvidenceKind.ARTIFACT]
    assert log_ev, "PASS MUST publish OpenSTA log evidence"
    assert any(e.required and e.exists for e in log_ev)
    # Synth netlist artifact is required-and-met on PASS.
    assert any("synth" in e.path.lower() and e.required for e in art_ev)
    # Metrics carry the numeric timing data.
    assert typed.metrics["wns_ns"] == pytest.approx(1.234, rel=1e-6)
    assert typed.metrics["num_cells"] == 24
    assert typed.metrics["target_freq_mhz"] == pytest.approx(100.0)


# ─────────────────────────────────────────────────────────────────────────────
# REQUIRED #2 (negative): WNS<0 → typed FAIL
# ─────────────────────────────────────────────────────────────────────────────


def test_wns_negative_surfaces_fail():
    """REQUIRED #2 (negative). WNS<0 with setup violations MUST surface
    FAIL + Verdict.UNDETERMINED + ClaimStrength.COUNTEREXAMPLE.

    Timing FAIL is a numeric margin failure — not a formal disproof of
    behaviour. Verdict stays UNDETERMINED (we do NOT call this
    NOT_EQUIVALENT; that's reserved for FEC-disproved behaviour
    differences).
    """
    agent = _make_timing_agent()
    legacy = _timing_result_fail_wns_neg()

    typed = agent._build_stage_result(
        legacy, started_at=0.0, finished_at=0.6)

    assert typed.status == StageStatus.FAIL
    assert typed.verdict == Verdict.UNDETERMINED
    assert typed.verdict != Verdict.NOT_EQUIVALENT, (
        "Timing FAIL is a margin failure, not a formal disproof"
    )
    assert typed.claim_strength == ClaimStrength.COUNTEREXAMPLE
    # OpenSTA log is the concrete counterexample: a path with negative
    # slack. Required-and-met on FAIL too.
    log_ev = [e for e in typed.evidence if e.kind == EvidenceKind.LOG]
    assert log_ev and any(e.required and e.exists for e in log_ev)
    # Metrics record the violation count.
    assert typed.metrics["num_setup_violations"] == 4
    assert typed.metrics["wns_ns"] == pytest.approx(-2.5)


# ─────────────────────────────────────────────────────────────────────────────
# REQUIRED #3 (negative): OpenSTA / Docker unavailable → typed ERROR
# ─────────────────────────────────────────────────────────────────────────────


def test_docker_unavailable_surfaces_error():
    """REQUIRED #3 (negative). Docker not running / image not pulled
    MUST surface typed ERROR. No timing claim is possible without
    Docker.
    """
    agent = _make_timing_agent()
    legacy = _timing_result_docker_missing()

    typed = agent._build_stage_result(
        legacy, started_at=0.0, finished_at=0.01)

    assert typed.status == StageStatus.ERROR
    assert typed.verdict == Verdict.ERROR
    assert typed.claim_strength == ClaimStrength.ERROR
    assert "Docker" in typed.message
    assert typed.metrics["stage_kind"] == "TIMING"
    assert typed.metrics["docker_available"] is False


def test_liberty_file_missing_surfaces_error():
    """Negative. PDK liberty file missing MUST surface ERROR — no timing
    claim possible without a PDK."""
    agent = _make_timing_agent()
    legacy = _timing_result_liberty_missing()

    typed = agent._build_stage_result(
        legacy, started_at=0.0, finished_at=0.02)

    assert typed.status == StageStatus.ERROR
    assert typed.verdict == Verdict.ERROR
    assert "PDK" in typed.message or "liberty" in typed.message.lower()


# ─────────────────────────────────────────────────────────────────────────────
# REQUIRED #4 / #5 (toy_unit): PASS MUST NEVER carry Verdict.EQUIVALENT
# ─────────────────────────────────────────────────────────────────────────────


def test_pass_never_carries_verdict_equivalent():
    """REQUIRED #5. Timing PASS MUST NEVER carry Verdict.EQUIVALENT.
    The whole point of the typed surface is to NOT confuse "timing met"
    with "behaviour is provably equivalent" (which is what FEC does)."""
    agent = _make_timing_agent()
    for wns in (0.0, 0.01, 0.5, 1.234, 8.7):
        legacy = _timing_result_pass(wns_ns=wns)
        typed = agent._build_stage_result(
            legacy, started_at=0.0, finished_at=0.1)
        assert typed.status == StageStatus.PASS
        assert typed.verdict != Verdict.EQUIVALENT, (
            f"PASS with WNS={wns} MUST NOT claim EQUIVALENT — "
            f"timing is not formal equivalence"
        )
        assert typed.verdict == Verdict.UNDETERMINED


def test_fail_never_carries_verdict_equivalent_or_not_equivalent():
    """Timing FAIL MUST NOT claim Verdict.EQUIVALENT or NOT_EQUIVALENT —
    timing failure is a numeric margin failure, not a behavioural
    counterexample. NOT_EQUIVALENT is reserved for FEC-disproved
    behaviour differences (Stage 3 territory)."""
    agent = _make_timing_agent()
    legacy = _timing_result_fail_wns_neg()
    typed = agent._build_stage_result(
        legacy, started_at=0.0, finished_at=0.5)
    assert typed.verdict == Verdict.UNDETERMINED
    assert typed.verdict != Verdict.EQUIVALENT
    assert typed.verdict != Verdict.NOT_EQUIVALENT


# ─────────────────────────────────────────────────────────────────────────────
# Negative branches: synth failed, STA crashed, agent exception
# ─────────────────────────────────────────────────────────────────────────────


def test_synthesis_failed_surfaces_error():
    """Negative. Synthesis failure MUST surface ERROR (no netlist → no
    STA possible)."""
    agent = _make_timing_agent()
    legacy = _timing_result_synth_failed()

    typed = agent._build_stage_result(
        legacy, started_at=0.0, finished_at=0.3)

    assert typed.status == StageStatus.ERROR
    assert typed.verdict == Verdict.ERROR
    assert ("synth" in typed.message.lower()
            or "yosys" in typed.message.lower())


def test_sta_did_not_run_surfaces_error():
    """Negative. Synthesis OK but OpenSTA crashed → ERROR."""
    agent = _make_timing_agent()
    legacy = _timing_result_sta_crashed()

    typed = agent._build_stage_result(
        legacy, started_at=0.0, finished_at=0.4)

    assert typed.status == StageStatus.ERROR
    assert typed.verdict == Verdict.ERROR
    assert "OpenSTA" in typed.message or "STA" in typed.message


def test_timing_agent_exception_surfaces_error():
    """Negative. An exception inside TimingAgent.analyze() (captured
    into result.errors as "Timing agent error: ...") MUST surface
    ERROR."""
    agent = _make_timing_agent()
    legacy = _timing_result_agent_exception()

    typed = agent._build_stage_result(
        legacy, started_at=0.0, finished_at=0.1)

    assert typed.status == StageStatus.ERROR
    assert typed.verdict == Verdict.ERROR
    assert "agent" in typed.message.lower()


# ─────────────────────────────────────────────────────────────────────────────
# REGRESSION: "WNS=0 freq=100MHz pass=True on designs Stage 4 disagrees with"
# ─────────────────────────────────────────────────────────────────────────────


def test_regression_wns_zero_with_unflagged_violations_does_not_surface_pass_silently():
    """REGRESSION. Pins the CLAUDE.md §2 reality-check row:
    "Timing reports WNS=0 freq=100MHz pass=True on FSMs even when
    Stage 4 disagrees." The fix here is at the typed-surface level —
    if `num_setup_violations > 0` we MUST surface FAIL, even when WNS
    is reported as 0 (a parse glitch that previously slipped through
    the legacy `timing_passed` heuristic).

    NOTE: this is a typed-surface regression. The legacy property
    `TimingResult.timing_passed` returns `sta_ran and wns_ns >= 0`,
    which would say True on WNS=0 — but the typed surface gates on
    `num_setup_violations == 0` AND WNS ≥ 0 simultaneously. The
    regression pins that joint check."""
    agent = _make_timing_agent()
    # Construct a result that the LEGACY heuristic would call passing
    # (wns_ns=0.0, sta_ran=True) but with a setup violation present —
    # the exact "looks fine but isn't" shape the reality-check flagged.
    legacy = _timing_result_pass(wns_ns=0.0)
    legacy.num_setup_violations = 1  # the contradiction Stage 4 catches

    typed = agent._build_stage_result(
        legacy, started_at=0.0, finished_at=0.05)

    assert typed.status == StageStatus.FAIL, (
        "REGRESSION: WNS=0 with a setup violation MUST surface FAIL — "
        "the typed surface MUST NOT inherit the legacy WNS-only heuristic"
    )
    # The legacy `timing_passed` property still says True here — but the
    # typed surface is the source of truth for downstream consumers.
    assert legacy.timing_passed is True
    # And we still avoid claiming EQUIVALENT.
    assert typed.verdict != Verdict.EQUIVALENT
    assert typed.verdict == Verdict.UNDETERMINED


# ─────────────────────────────────────────────────────────────────────────────
# ARTIFACT INSPECTION: open evidence list / OpenSTA log / netlist
# ─────────────────────────────────────────────────────────────────────────────


def test_typed_stage_result_evidence_kinds_match_observed_outcome(tmp_path: Path):
    """Artifact-inspection. Inspect the typed surface evidence list for
    PASS vs FAIL outcomes; assert the OpenSTA log + synth netlist
    artifacts are present and that their metadata matches the legacy
    TimingResult fields."""
    agent = _make_timing_agent()

    # Set up a PASS legacy with REAL on-disk netlist + SDC files so
    # `exists` reflects ground truth.
    netlist = tmp_path / "synth.v"
    netlist.write_text("module synth(); endmodule")
    sdc = tmp_path / "constraints.sdc"
    sdc.write_text("create_clock -name clk -period 10 [get_ports clk]")

    pass_legacy = _timing_result_pass(
        netlist_path=str(netlist), sdc_path=str(sdc))
    pass_typed = agent._build_stage_result(
        pass_legacy, started_at=0.0, finished_at=0.4)

    log_ev = [e for e in pass_typed.evidence
              if e.kind == EvidenceKind.LOG]
    art_ev = [e for e in pass_typed.evidence
              if e.kind == EvidenceKind.ARTIFACT]
    assert log_ev, "OpenSTA log evidence missing on PASS"
    assert log_ev[0].metadata["wns_ns"] == pytest.approx(1.234, rel=1e-6)
    assert log_ev[0].required is True
    assert log_ev[0].exists is True
    # Netlist artifact reflects on-disk file.
    netlist_arts = [e for e in art_ev if "synth" in e.path.lower()]
    assert netlist_arts
    assert netlist_arts[0].exists is True
    assert netlist_arts[0].metadata["num_cells"] == 24
    # SDC artifact present.
    sdc_arts = [e for e in art_ev if "sdc" in e.path.lower()
                or "constraints" in e.path.lower()]
    assert sdc_arts

    # FAIL path: the OpenSTA log is the counterexample — must be
    # required-and-met to back the FAIL claim.
    fail_legacy = _timing_result_fail_wns_neg()
    fail_typed = agent._build_stage_result(
        fail_legacy, started_at=0.0, finished_at=0.5)
    fail_log_ev = [e for e in fail_typed.evidence
                   if e.kind == EvidenceKind.LOG]
    assert fail_log_ev and fail_log_ev[0].required and fail_log_ev[0].exists


# ─────────────────────────────────────────────────────────────────────────────
# toy_unit branch coverage: WNS exactly zero on PASS path
# ─────────────────────────────────────────────────────────────────────────────


def test_wns_exactly_zero_no_violations_surfaces_pass():
    """toy_unit. WNS == 0 with zero setup violations IS PASS (just-met
    timing). The typed surface must NOT misclassify zero-margin as
    FAIL."""
    agent = _make_timing_agent()
    legacy = _timing_result_passing_with_zero_wns()
    typed = agent._build_stage_result(
        legacy, started_at=0.0, finished_at=0.1)
    assert typed.status == StageStatus.PASS
    assert typed.verdict == Verdict.UNDETERMINED


def test_runtime_and_timestamps_are_populated():
    """toy_unit. Runtime + ISO8601 timestamps populated for cohort
    metric aggregation."""
    agent = _make_timing_agent()
    legacy = _timing_result_pass()
    typed = agent._build_stage_result(
        legacy, started_at=100.0, finished_at=100.42)
    assert typed.runtime_seconds == pytest.approx(0.42, rel=1e-3)
    assert typed.started_at and "T" in typed.started_at
    assert typed.finished_at and "T" in typed.finished_at


def test_top_module_metric_passthrough_via_record_helper():
    """toy_unit. `_record_timing_typed` tags Timing entries with
    `top_module` so downstream consumers can disambiguate multi-top
    projects."""
    orch = po.PipelineOrchestrator.__new__(po.PipelineOrchestrator)
    result = po.PipelineResult(input_path=Path("."), stages_typed=[])
    legacy = _timing_result_pass()
    agent = _make_timing_agent()
    legacy.stage_result = agent._build_stage_result(
        legacy, started_at=0.0, finished_at=0.1)
    orch._record_timing_typed(result, legacy, top_module="tiny_counter")
    assert len(result.stages_typed) == 1
    rec = result.stages_typed[0]
    assert rec.metrics["stage_kind"] == "TIMING"
    assert rec.metrics["top_module"] == "tiny_counter"
    assert rec.metrics["timing_invocation_index"] == 1


def test_no_publication_when_timing_result_is_none():
    """toy_unit. Behavior-preserving: when `_run_timing` returns None
    (no Verilog files / ImportError / silent exception), no Timing
    typed entry is appended. Stage 3 binding tests rely on this — they
    stub `_run_timing` to return None to keep stages_typed length at 3.
    """
    orch = po.PipelineOrchestrator.__new__(po.PipelineOrchestrator)
    result = po.PipelineResult(input_path=Path("."), stages_typed=[])
    orch._record_timing_typed(result, None, top_module="tiny_counter")
    assert result.stages_typed == [], (
        "None TimingResult MUST NOT publish a typed entry — "
        "behaviour-preserving contract with Stage 3 binding tests"
    )


def test_defensive_fallback_when_publisher_missed_stage_result():
    """toy_unit (defensive). If a TimingResult is returned but its
    `stage_result` is None (publisher missed the surface), the
    binding synthesizes an ERROR typed entry rather than silently
    dropping the stage."""
    orch = po.PipelineOrchestrator.__new__(po.PipelineOrchestrator)
    result = po.PipelineResult(input_path=Path("."), stages_typed=[])
    legacy = _timing_result_pass()
    legacy.stage_result = None  # publisher missed it
    orch._record_timing_typed(result, legacy, top_module="tiny_counter")
    assert len(result.stages_typed) == 1
    rec = result.stages_typed[0]
    assert rec.status == StageStatus.ERROR
    assert rec.metrics["stage_kind"] == "TIMING"
    assert rec.metrics.get("missing_publisher") is True


# ─────────────────────────────────────────────────────────────────────────────
# Orchestrator binding: Timing typed result appears in stages_typed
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
    """Stage 3 always PASSes with FEC=EQUIVALENT so we reach Timing."""
    def _ctor(self, *a, **k):
        pass

    def _run(self, design_path, **kwargs):
        legacy = Stage3Result(
            success=True,
            original_code=_TINY_COUNTER_RTL,
            optimized_code=_TINY_COUNTER_RTL,  # no-op transform — but...
            compile_ok=True,
            fec_passed=True,
            fec_result=FECResult(
                status=FECStatus.EQUIVALENT,
                method=FECMethod.EQUIV_FLOW,
                message="proved equivalent",
                equivalent_points=4,
                total_points=4,
                runtime_seconds=0.3,
            ),
            project_files={"tiny_counter.v": _TINY_COUNTER_RTL},
            top_module_name="tiny_counter",
        )
        # ...override optimized_code so the publisher's "no-op → UNDETERMINED"
        # branch doesn't fire — we want a clean PASS to test the Timing
        # binding's positive path.
        legacy.optimized_code = _TINY_COUNTER_RTL + "\n// touched"
        real = Stage3Orchestrator.__new__(Stage3Orchestrator)
        legacy.stage_result = real._build_stage_result(
            legacy, started_at=0.0, finished_at=0.05)
        assert legacy.stage_result.status == StageStatus.PASS, (
            f"fixture: Stage 3 stub PASS expected, got "
            f"{legacy.stage_result.status}"
        )
        return legacy

    return type("_Stage3Pass", (object,),
                {"__init__": _ctor, "run": _run})


def _patch_timing_to_return(monkeypatch, timing_result: TimingResult):
    """Replace `PipelineOrchestrator._run_timing` with a stub that
    returns `timing_result` (pre-published typed surface)."""
    def _stub(self, result, unified_db, top):
        return timing_result
    monkeypatch.setattr(po.PipelineOrchestrator, "_run_timing", _stub)


@pytest.fixture
def patched_orchestrator(monkeypatch, tmp_path):
    monkeypatch.setattr(po, "build_foundation", lambda *a, **k: _FakeDB())
    monkeypatch.setattr(po, "Stage1Orchestrator", _Stage1Stub)
    monkeypatch.setattr(po, "Stage2Orchestrator", _stage2_pass_class())
    monkeypatch.setattr(po, "Stage3Orchestrator", _stage3_pass_class())
    # Stub Stage 4 entirely.
    monkeypatch.setattr(po.PipelineOrchestrator, "_run_stage4",
                        lambda *a, **k: None)
    rtl = tmp_path / "tiny_counter.v"
    rtl.write_text(_TINY_COUNTER_RTL)
    return rtl


def _populate_typed_surface(legacy: TimingResult) -> TimingResult:
    """Run the real `_build_stage_result` on a TimingResult so the
    monkeypatched `_run_timing` returns a legacy result with
    `stage_result` populated, just like the production agent."""
    a = _make_timing_agent()
    legacy.stage_result = a._build_stage_result(
        legacy, started_at=0.0, finished_at=0.1)
    return legacy


def test_orchestrator_appends_timing_typed_result_to_stages_typed(
    patched_orchestrator, monkeypatch
):
    """REQUIRED #4. After Timing runs, the orchestrator MUST append
    Timing's typed StageResult to `result.stages_typed`. The aggregate
    `PipelineRunResult.stages` MUST carry entries for Stage 1, Stage 2,
    Stage 3, AND Timing — length ≥ 4.
    """
    legacy = _populate_typed_surface(_timing_result_pass())
    _patch_timing_to_return(monkeypatch, legacy)

    orch = po.PipelineOrchestrator(
        verbose=False, stage1_fec_gate=_stub_fec_gate_pass)
    result = orch.run(patched_orchestrator)

    stages = result.stages_typed
    names = [s.stage for s in stages]
    kinds = [s.metrics.get("stage_kind") for s in stages]
    assert StageName.STAGE_1 in names
    assert StageName.STAGE_2 in names
    assert StageName.STAGE_3 in names
    assert "TIMING" in kinds, (
        f"Timing typed entry missing; stage_kinds={kinds}"
    )
    prr = result.pipeline_run_result
    assert prr is not None
    assert len(prr.stages) >= 4, (
        f"PipelineRunResult.stages must carry S1+S2+S3+Timing — "
        f"got {len(prr.stages)} entries"
    )
    # Timing entry is PASS with Verdict.UNDETERMINED.
    timing_entries = [s for s in prr.stages
                      if s.metrics.get("stage_kind") == "TIMING"]
    assert timing_entries
    t = timing_entries[0]
    assert t.status == StageStatus.PASS
    assert t.verdict == Verdict.UNDETERMINED


def test_product_ready_false_when_timing_fails(
    patched_orchestrator, monkeypatch
):
    """`product_ready` MUST be False when Timing surfaces FAIL — even
    when Stage 1/2/3 all PASSed. A Timing FAIL drags the rollup down."""
    legacy = _populate_typed_surface(_timing_result_fail_wns_neg())
    _patch_timing_to_return(monkeypatch, legacy)

    orch = po.PipelineOrchestrator(
        verbose=False, stage1_fec_gate=_stub_fec_gate_pass)
    result = orch.run(patched_orchestrator)

    prr = result.pipeline_run_result
    assert prr is not None
    assert prr.product_ready is False, (
        "Timing FAIL MUST drag product_ready False"
    )
    # The aggregate status is the worst (FAIL).
    assert prr.status == StageStatus.FAIL


def test_product_ready_false_when_timing_errors(
    patched_orchestrator, monkeypatch
):
    """`product_ready` MUST be False when Timing surfaces ERROR
    (Docker unavailable). Same rollup rule."""
    legacy = _populate_typed_surface(_timing_result_docker_missing())
    _patch_timing_to_return(monkeypatch, legacy)

    orch = po.PipelineOrchestrator(
        verbose=False, stage1_fec_gate=_stub_fec_gate_pass)
    result = orch.run(patched_orchestrator)

    prr = result.pipeline_run_result
    assert prr is not None
    assert prr.product_ready is False
    timing_entries = [s for s in prr.stages
                      if s.metrics.get("stage_kind") == "TIMING"]
    assert timing_entries
    assert timing_entries[0].status == StageStatus.ERROR


def test_product_ready_true_when_all_four_published_pass(
    patched_orchestrator, monkeypatch
):
    """The new positive path: Stage 1 + Stage 2 + Stage 3 + Timing all
    PASS → product_ready=True. Timing PASS carries
    Verdict.UNDETERMINED — and that does NOT block product_ready (the
    rollup's PASS check looks at `status`, not `verdict`)."""
    legacy = _populate_typed_surface(_timing_result_pass())
    _patch_timing_to_return(monkeypatch, legacy)

    orch = po.PipelineOrchestrator(
        verbose=False, stage1_fec_gate=_stub_fec_gate_pass)
    result = orch.run(patched_orchestrator)

    prr = result.pipeline_run_result
    assert prr is not None
    assert all(s.status == StageStatus.PASS for s in prr.stages), (
        f"Not all stages PASSed: "
        f"{[(s.metrics.get('stage_kind') or s.stage.value, s.status.value) for s in prr.stages]}"
    )
    assert prr.product_ready is True


def test_timing_typed_publish_rate_is_one_when_attempted(
    patched_orchestrator, monkeypatch
):
    """Every attempted Timing invocation MUST publish a typed
    StageResult — cohort metric `timing_typed_publish_rate` target is
    1.0 (when Timing runs)."""
    cases = [
        _timing_result_pass(),
        _timing_result_fail_wns_neg(),
        _timing_result_docker_missing(),
        _timing_result_synth_failed(),
        _timing_result_sta_crashed(),
        _timing_result_agent_exception(),
    ]
    for legacy in cases:
        _populate_typed_surface(legacy)
        _patch_timing_to_return(monkeypatch, legacy)
        orch = po.PipelineOrchestrator(
            verbose=False, stage1_fec_gate=_stub_fec_gate_pass)
        result = orch.run(patched_orchestrator)
        timing_entries = [s for s in result.stages_typed
                          if s.metrics.get("stage_kind") == "TIMING"]
        assert timing_entries, (
            f"Missing Timing typed entry for legacy "
            f"docker={legacy.docker_available} "
            f"synth={legacy.synthesis_passed} "
            f"sta_ran={legacy.sta_ran}"
        )


def test_legacy_timing_passed_field_is_independent_of_typed_status(
    patched_orchestrator, monkeypatch
):
    """Belt-and-braces: legacy `TimingResult.timing_passed` reflects the
    old `sta_ran AND wns_ns >= 0` heuristic. The TYPED `stage_result.
    status` is what the orchestrator rolls up — the two are decoupled.
    Setting `timing_passed=True` does NOT override a FAIL typed verdict
    (the regression case: WNS=0 with violations)."""
    legacy = _timing_result_pass(wns_ns=0.0)
    legacy.num_setup_violations = 2  # the contradiction
    _populate_typed_surface(legacy)
    _patch_timing_to_return(monkeypatch, legacy)

    orch = po.PipelineOrchestrator(
        verbose=False, stage1_fec_gate=_stub_fec_gate_pass)
    result = orch.run(patched_orchestrator)

    # Legacy says timing_passed=True (WNS≥0).
    assert result.timing.timing_passed is True
    # But the typed surface caught the violation and surfaces FAIL.
    timing_entries = [s for s in result.stages_typed
                      if s.metrics.get("stage_kind") == "TIMING"]
    assert timing_entries
    assert timing_entries[0].status == StageStatus.FAIL
    # And product_ready stays False.
    assert result.pipeline_run_result.product_ready is False
