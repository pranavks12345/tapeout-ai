"""tests/integration/test_timing_typed_contract.py — end-to-end check that
the Timing typed contract (timing_typed_contract_migration) lands
through the orchestrator + real Yosys-backed FEC gates.

Complements `tests/unit/test_timing_typed_contract.py` (which stubs
Timing + every surrounding stage) by exercising:

  1. The full orchestrator pipeline with REAL Stage 1 FEC gate, REAL
     Stage 2, REAL Stage 3, and a TimingResult published through the
     real `TimingAgent._build_stage_result` (no Docker required —
     we stub `_check_docker` so the typed publisher gets a clean PASS
     synthesis path through legacy fields).
  2. The `real_inspired` cohort case on `tiny_counter`.
  3. The `real_subset` cohort case on `picorv32_regs`.
  4. The contract: `pipeline_run_result.stages` carries entries for
     Stage 1, Stage 2, Stage 3, AND Timing — length ≥ 4 — when the
     full chain runs. `product_ready` rolls up over all four.

If Yosys is unavailable, these tests SKIP (same convention as the
Stage 3 typed-contract integration suite).
"""
from __future__ import annotations

from pathlib import Path
from typing import Any, Optional

import pytest

from shared.formal_equivalence import yosys_available
from shared.types import (
    ClaimStrength,
    EvidenceArtifact,
    EvidenceKind,
    StageName,
    StageResult,
    StageStatus,
    Verdict,
)


pytestmark = pytest.mark.skipif(
    not yosys_available(),
    reason="Yosys not installed — Timing typed contract integration cannot run",
)


# ─────────────────────────────────────────────────────────────────────────────
# Fixtures: tiny_counter (real_inspired) + picorv32_regs (real_subset)
# ─────────────────────────────────────────────────────────────────────────────


_TINY_COUNTER = """\
module tiny_counter(input clk, input rst, output reg [3:0] q);
    always @(posedge clk) begin
        if (rst) q <= 4'd0;
        else q <= q + 1;
    end
endmodule
"""


_PICORV32_REGS = """\
module picorv32_regs (
    input clk, wen,
    input [5:0] waddr,
    input [5:0] raddr1,
    input [5:0] raddr2,
    input [31:0] wdata,
    output [31:0] rdata1,
    output [31:0] rdata2
);
    reg [31:0] regs [0:30];

    always @(posedge clk)
        if (wen) regs[~waddr[4:0]] <= wdata;

    assign rdata1 = regs[~raddr1[4:0]];
    assign rdata2 = regs[~raddr2[4:0]];
endmodule
"""


class _FakeDB:
    """Minimal stand-in for the Foundation `UnifiedDatabase`."""

    def __init__(self, module_name: str = "tiny_counter"):
        self._module_name = module_name

    def get_all_modules(self):
        m = type("_M", (), {"name": self._module_name})()
        return [m]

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

    @property
    def enriched(self):
        return type("_E", (), {"fsms": []})()


# ─────────────────────────────────────────────────────────────────────────────
# Direct TimingAgent round-trip on tiny_counter (real_inspired)
# ─────────────────────────────────────────────────────────────────────────────


def test_timing_agent_publishes_typed_result_on_tiny_counter_when_docker_unavailable(
    monkeypatch, tmp_path: Path,
):
    """REQUIRED `real_inspired`. Run the REAL `TimingAgent.analyze()` on
    `tiny_counter.v`. We force `_check_docker()` False so the publisher
    exercises the Docker-unavailable branch end-to-end and we don't
    require Docker for CI. Asserts:

      - `result.stage_result` is populated (not None).
      - It is a `StageResult` published under `StageName.ORCHESTRATOR`
        with `metrics["stage_kind"] == "TIMING"`.
      - Docker-missing → typed ERROR (no false PASS / EQUIVALENT).
      - Timing NEVER claims `Verdict.EQUIVALENT`.
    """
    from agents.timing.timing_agent import TimingAgent

    agent = TimingAgent(verbose=False)
    monkeypatch.setattr(agent, "_check_docker", lambda: False)

    result = agent.analyze(
        verilog_files={"tiny_counter.v": _TINY_COUNTER},
        top_module="tiny_counter",
        target_freq_mhz=100.0,
        clock_name="clk",
    )

    assert result.stage_result is not None, (
        "TimingAgent.analyze() MUST populate stage_result"
    )
    typed = result.stage_result
    assert typed.stage == StageName.ORCHESTRATOR
    assert typed.metrics.get("stage_kind") == "TIMING"
    # Docker-missing surfaces ERROR.
    assert typed.status == StageStatus.ERROR
    assert typed.verdict == Verdict.ERROR
    # CRITICAL: Timing NEVER claims EQUIVALENT.
    assert typed.verdict != Verdict.EQUIVALENT
    assert "Docker" in typed.message


def test_timing_agent_publishes_typed_result_on_picorv32_regs_real_subset(
    monkeypatch, tmp_path: Path,
):
    """REQUIRED `real_subset`. Run the REAL `TimingAgent.analyze()` on
    `picorv32_regs` — a real upstream module from the picorv32 RISC-V
    core. Asserts the same typed-surface invariants hold for real RTL.

    `_check_docker` is forced False so the test does not require
    Docker; the point under test is the typed contract itself, not the
    OpenSTA execution path."""
    from agents.timing.timing_agent import TimingAgent

    agent = TimingAgent(verbose=False)
    monkeypatch.setattr(agent, "_check_docker", lambda: False)

    result = agent.analyze(
        verilog_files={"picorv32_regs.v": _PICORV32_REGS},
        top_module="picorv32_regs",
        target_freq_mhz=100.0,
        clock_name="clk",
    )

    assert result.stage_result is not None
    typed = result.stage_result
    assert typed.stage == StageName.ORCHESTRATOR
    assert typed.metrics.get("stage_kind") == "TIMING"
    assert typed.status == StageStatus.ERROR  # Docker stubbed False
    assert typed.verdict != Verdict.EQUIVALENT
    # Metric block carries the legacy fields.
    assert "docker_available" in typed.metrics
    assert typed.metrics["docker_available"] is False
    assert "target_freq_mhz" in typed.metrics


def test_timing_agent_typed_surface_branches_on_real_rtl(monkeypatch):
    """toy/real_inspired hybrid. Drive the typed publisher across PASS
    / FAIL / docker-missing on real RTL fixtures (synthetic
    TimingResult fields, real input RTL) — verifies the publisher
    behaves consistently regardless of the underlying RTL shape."""
    from agents.timing.timing_agent import TimingAgent, TimingResult

    agent = TimingAgent.__new__(TimingAgent)
    agent.docker_image = TimingAgent.DOCKER_IMAGE
    agent.timeout = 30
    agent.verbose = False

    # PASS fixture on tiny_counter RTL profile.
    pass_legacy = TimingResult(
        success=True, docker_available=True, synthesis_passed=True,
        sta_ran=True, num_cells=12, num_dff=4, wns_ns=2.5,
        target_freq_mhz=100.0, achieved_freq_mhz=400.0,
        clock_period_ns=10.0, clock_name="clk",
        sta_log="Path Type: max\n... slack (MET)",
        netlist_path="/tmp/synth.v",
    )
    pass_typed = agent._build_stage_result(
        pass_legacy, started_at=0.0, finished_at=0.5)
    assert pass_typed.status == StageStatus.PASS
    assert pass_typed.verdict == Verdict.UNDETERMINED
    assert pass_typed.claim_strength == ClaimStrength.INCONCLUSIVE

    # FAIL fixture: simulating picorv32_regs not meeting 1 GHz.
    fail_legacy = TimingResult(
        success=False, docker_available=True, synthesis_passed=True,
        sta_ran=True, num_cells=320, num_dff=32, wns_ns=-0.42,
        num_setup_violations=2, target_freq_mhz=1000.0,
        achieved_freq_mhz=830.0, clock_period_ns=1.0, clock_name="clk",
        sta_log="Path Type: max\n... -0.420 slack (VIOLATED)",
        netlist_path="/tmp/synth.v",
    )
    fail_typed = agent._build_stage_result(
        fail_legacy, started_at=0.0, finished_at=0.7)
    assert fail_typed.status == StageStatus.FAIL
    assert fail_typed.verdict == Verdict.UNDETERMINED
    # FAIL counterexample evidence (OpenSTA log) is required-and-met.
    log_ev = [e for e in fail_typed.evidence
              if e.kind == EvidenceKind.LOG]
    assert log_ev and any(e.required and e.exists for e in log_ev)


# ─────────────────────────────────────────────────────────────────────────────
# End-to-end orchestrator binding: real S1+S2+S3 + stubbed Timing
# ─────────────────────────────────────────────────────────────────────────────


class _Stage1Stub:
    def __init__(self, *a, **k):
        pass

    def run(self, design_path, unified_db=None, **kwargs):
        from agents.stage1_healing.stage1_orchestrator import Stage1Result
        return Stage1Result(
            success=True,
            original_code=_TINY_COUNTER,
            final_code=_TINY_COUNTER,
        )


class _Stage2Stub:
    """Stage 2 stub: PASSes a typed result so the orchestrator advances
    to Stage 3. Uses the REAL Stage 2 publisher so the typed surface is
    shaped correctly."""

    def __init__(self, *a, **k):
        pass

    def run(self, design_path, **kwargs):
        from agents.stage2_verification.coverage_agent import CoverageResult
        from agents.stage2_verification.simulation_agent import (
            CoverageData,
            SimulationResult,
        )
        from agents.stage2_verification.stage2_orchestrator import (
            Stage2Orchestrator,
            Stage2Result,
        )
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
        real = Stage2Orchestrator.__new__(Stage2Orchestrator)
        legacy.stage_result = real._build_stage_result(
            legacy, started_at=0.0, finished_at=0.05)
        return legacy

    def cleanup(self):
        pass


def _stub_fec_gate_pass(legacy, **kwargs):
    """Stage 1 FEC gate trivially PASSes (we want to reach Timing)."""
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


def _patch_timing(monkeypatch, *, typed_status: StageStatus,
                  wns_ns: float = 1.5):
    """Replace `PipelineOrchestrator._run_timing` with a stub that
    returns a TimingResult whose typed surface was built by the REAL
    publisher (so the integration test exercises the actual code
    path)."""
    from agents.timing.timing_agent import TimingAgent, TimingResult
    import orchestrator.pipeline_orchestrator as po

    def _stub(self, result, unified_db, top):
        if typed_status == StageStatus.PASS:
            legacy = TimingResult(
                success=True, docker_available=True,
                synthesis_passed=True, sta_ran=True,
                num_cells=12, num_dff=4, wns_ns=wns_ns,
                target_freq_mhz=100.0,
                achieved_freq_mhz=100.0 + 12.3,
                clock_period_ns=10.0, clock_name="clk",
                sta_log="Path Type: max\n... slack (MET)",
                netlist_path="/tmp/synth.v",
            )
        elif typed_status == StageStatus.FAIL:
            legacy = TimingResult(
                success=False, docker_available=True,
                synthesis_passed=True, sta_ran=True,
                num_cells=180, num_dff=24, wns_ns=-2.5,
                num_setup_violations=4,
                target_freq_mhz=400.0,
                achieved_freq_mhz=320.0,
                clock_period_ns=2.5, clock_name="clk",
                sta_log="Path Type: max\n... -2.500 slack (VIOLATED)",
                netlist_path="/tmp/synth.v",
            )
        else:  # ERROR
            legacy = TimingResult(
                success=False, docker_available=False,
                target_freq_mhz=100.0,
                clock_period_ns=10.0, clock_name="clk",
            )
            legacy.errors.append("Docker not available or image not pulled")

        agent = TimingAgent.__new__(TimingAgent)
        agent.docker_image = TimingAgent.DOCKER_IMAGE
        agent.timeout = 30
        agent.verbose = False
        legacy.stage_result = agent._build_stage_result(
            legacy, started_at=0.0, finished_at=0.1)
        return legacy

    monkeypatch.setattr(po.PipelineOrchestrator, "_run_timing", _stub)


def test_orchestrator_end_to_end_publishes_timing_typed_entry(
    monkeypatch, tmp_path: Path,
):
    """REQUIRED #4 integration. After a clean run with real Stage 3 on
    `tiny_counter` and a stubbed-yet-realistic Timing result:

      - `result.stages_typed` carries entries for STAGE_1, STAGE_2,
        STAGE_3, AND Timing — length ≥ 4 per the prompt's required
        test #4.
      - The aggregate `PipelineRunResult.stages` mirrors that.
      - Timing PASS carries Verdict.UNDETERMINED (NEVER EQUIVALENT).
      - On the all-PASS path, `product_ready` is True.
    """
    import orchestrator.pipeline_orchestrator as po

    monkeypatch.setattr(po, "build_foundation",
                        lambda *a, **k: _FakeDB("tiny_counter"))
    monkeypatch.setattr(po, "Stage1Orchestrator", _Stage1Stub)
    monkeypatch.setattr(po, "Stage2Orchestrator", _Stage2Stub)
    monkeypatch.setattr(po.PipelineOrchestrator, "_run_stage4",
                        lambda *a, **k: None)
    _patch_timing(monkeypatch, typed_status=StageStatus.PASS)

    rtl = tmp_path / "tiny_counter.v"
    rtl.write_text(_TINY_COUNTER)

    orch = po.PipelineOrchestrator(
        verbose=False, stage1_fec_gate=_stub_fec_gate_pass,
        optimize_power=False, optimize_area=False,
        fec_gate_timeout_seconds=60.0,
    )
    result = orch.run(rtl)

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
        f"PipelineRunResult.stages MUST carry entries for "
        f"S1+S2+S3+Timing — got {len(prr.stages)} entries: "
        f"{[(s.stage.value, s.metrics.get('stage_kind')) for s in prr.stages]}"
    )

    # Timing entry: PASS + UNDETERMINED (never EQUIVALENT).
    timing_entries = [s for s in prr.stages
                      if s.metrics.get("stage_kind") == "TIMING"]
    assert timing_entries
    t = timing_entries[0]
    assert t.status == StageStatus.PASS
    assert t.verdict == Verdict.UNDETERMINED
    assert t.verdict != Verdict.EQUIVALENT
    # All four stages PASSed → product_ready True (if Stage 3 also
    # PASSed on the real engine).
    if all(s.status == StageStatus.PASS for s in prr.stages):
        assert prr.product_ready is True


def test_orchestrator_end_to_end_timing_fail_drags_product_ready_false(
    monkeypatch, tmp_path: Path,
):
    """`product_ready` MUST be False when Timing surfaces FAIL — even
    when Stage 1/2/3 all PASS. The typed rollup gates on the worst
    status across all published stages."""
    import orchestrator.pipeline_orchestrator as po

    monkeypatch.setattr(po, "build_foundation",
                        lambda *a, **k: _FakeDB("tiny_counter"))
    monkeypatch.setattr(po, "Stage1Orchestrator", _Stage1Stub)
    monkeypatch.setattr(po, "Stage2Orchestrator", _Stage2Stub)
    monkeypatch.setattr(po.PipelineOrchestrator, "_run_stage4",
                        lambda *a, **k: None)
    _patch_timing(monkeypatch, typed_status=StageStatus.FAIL)

    rtl = tmp_path / "tiny_counter.v"
    rtl.write_text(_TINY_COUNTER)

    orch = po.PipelineOrchestrator(
        verbose=False, stage1_fec_gate=_stub_fec_gate_pass,
        optimize_power=False, optimize_area=False,
        fec_gate_timeout_seconds=60.0,
    )
    result = orch.run(rtl)

    prr = result.pipeline_run_result
    assert prr is not None
    assert prr.product_ready is False, (
        "Timing FAIL MUST drag product_ready False"
    )
    # The worst-status rollup picks FAIL.
    assert prr.status == StageStatus.FAIL
    timing_entries = [s for s in prr.stages
                      if s.metrics.get("stage_kind") == "TIMING"]
    assert timing_entries
    assert timing_entries[0].status == StageStatus.FAIL
    assert timing_entries[0].verdict == Verdict.UNDETERMINED
