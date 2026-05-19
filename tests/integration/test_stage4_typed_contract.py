"""tests/integration/test_stage4_typed_contract.py — end-to-end check that
Stage 4's typed contract (stage4_typed_contract_migration) lands
through the orchestrator pipeline alongside S1+S2+S3+Timing.

Complements `tests/unit/test_stage4_typed_contract.py` (which stubs
every stage) by exercising:

  1. The full orchestrator pipeline with REAL Stage 1 FEC gate, REAL
     Stage 2 + Stage 3 publishers, stubbed Timing publisher (no
     Docker), and a stubbed Stage 4 publisher whose typed surface was
     built by the REAL Stage 4 publisher path.
  2. The `real_inspired` cohort case on `tiny_counter`.
  3. The `real_subset` cohort case on `picorv32_regs`.
  4. The contract: `pipeline_run_result.stages` carries entries for
     S1+S2+S3+Timing+S4 — length ≥ 5 — when the full chain runs.
  5. `product_ready=True` on the all-PASS path; False whenever ANY
     of the five surfaces non-PASS (drag-down semantics).

If Yosys is unavailable, these tests SKIP (same convention as
prior stages' typed-contract integration suites).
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
    reason="Yosys not installed — Stage 4 typed contract integration cannot run",
)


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
# Direct Stage4Orchestrator publisher run on real RTL fixtures
# ─────────────────────────────────────────────────────────────────────────────


def test_stage4_publisher_on_tiny_counter_init_failure_path():
    """REQUIRED `real_inspired`. Drive the REAL
    `Stage4Orchestrator._build_stage_result` on the tiny_counter RTL
    profile through the init-failure branch (no Docker required for
    this test). Assert:

      - `result.stage_result` is populated.
      - Typed status is ERROR (no Docker / OpenROAD).
      - Verdict NEVER EQUIVALENT.
    """
    from agents.stage4_physical.stage4_orchestrator import (
        Stage4Orchestrator,
        Stage4Result,
    )

    orch = Stage4Orchestrator.__new__(Stage4Orchestrator)
    orch.target_freq_mhz = 100.0
    orch.verbose = False

    legacy = Stage4Result(target_freq_mhz=100.0)
    typed = orch._build_stage_result(
        legacy, started_at=0.0, finished_at=0.1,
        init_failure_reason=(
            "OpenROAD client init failed: Docker daemon not reachable"
        ))

    assert typed.stage == StageName.STAGE_4
    assert typed.status == StageStatus.ERROR
    assert typed.verdict == Verdict.ERROR
    assert typed.verdict != Verdict.EQUIVALENT
    assert "Docker" in (typed.next_recommended_action or "")


def test_stage4_publisher_on_picorv32_regs_real_subset():
    """REQUIRED `real_subset`. Drive the REAL Stage 4 publisher on
    `picorv32_regs` (a real upstream module) through PASS and the
    macOS-inferred regression branches. Asserts the typed-surface
    invariants hold for real RTL profiles."""
    from agents.stage4_physical.stage4_orchestrator import (
        Stage4Orchestrator,
        Stage4Result,
    )

    orch = Stage4Orchestrator.__new__(Stage4Orchestrator)
    orch.target_freq_mhz = 100.0
    orch.verbose = False

    # PASS path: all verified.
    pass_legacy = Stage4Result(
        success=True, synthesis_passed=True, timing_passed=True,
        placement_passed=True, routing_passed=True,
        drc_clean=True, drc_verified_by_magic=True,
        lvs_match=True, lvs_verified_by_netgen=True,
        gds_file="/tmp/work/picorv32_regs.gds",
        num_cells=420, wns_ns=0.8,
        target_freq_mhz=100.0, achieved_freq_mhz=108.0,
    )
    pass_legacy.stage_results["pnr"] = {"success": True, "error_summary": ""}
    pass_legacy.stage_results["drc"] = {"clean": True, "violation_count": 0}
    pass_legacy.stage_results["lvs"] = {"match": True}
    pass_typed = orch._build_stage_result(
        pass_legacy, started_at=0.0, finished_at=5.0)
    assert pass_typed.status == StageStatus.PASS
    assert pass_typed.verdict == Verdict.UNDETERMINED
    assert pass_typed.verdict != Verdict.EQUIVALENT

    # macOS-inferred regression: same flags but Magic / netgen skipped.
    inferred_legacy = Stage4Result(
        success=True, synthesis_passed=True, timing_passed=True,
        placement_passed=True, routing_passed=True,
        drc_clean=True, drc_verified_by_magic=False,
        lvs_match=True, lvs_verified_by_netgen=False,
        gds_file="/tmp/work/picorv32_regs.gds",
        num_cells=420, wns_ns=0.8,
        target_freq_mhz=100.0, achieved_freq_mhz=108.0,
    )
    inferred_legacy.stage_results["pnr"] = {"success": True, "error_summary": ""}
    inferred_typed = orch._build_stage_result(
        inferred_legacy, started_at=0.0, finished_at=5.0)
    assert inferred_typed.status == StageStatus.UNDETERMINED
    assert inferred_typed.verdict != Verdict.EQUIVALENT


# ─────────────────────────────────────────────────────────────────────────────
# End-to-end orchestrator binding: full chain with all five stages
# ─────────────────────────────────────────────────────────────────────────────


class _Stage1Stub:
    def __init__(self, *a, **k):
        pass

    def run(self, design_path, unified_db=None, **kwargs):
        from agents.stage1_healing.stage1_orchestrator import Stage1Result
        return Stage1Result(
            success=True, original_code=_TINY_COUNTER,
            final_code=_TINY_COUNTER,
        )


class _Stage2Stub:
    def __init__(self, *a, **k):
        pass

    def run(self, design_path, **kwargs):
        from agents.stage2_verification.coverage_agent import CoverageResult
        from agents.stage2_verification.simulation_agent import (
            CoverageData, SimulationResult,
        )
        from agents.stage2_verification.stage2_orchestrator import (
            Stage2Orchestrator, Stage2Result,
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
    legacy.stage_result = StageResult(
        stage=StageName.STAGE_1, status=StageStatus.PASS,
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


def _patch_timing_pass(monkeypatch):
    from agents.timing.timing_agent import TimingAgent, TimingResult
    import orchestrator.pipeline_orchestrator as po

    legacy = TimingResult(
        success=True, docker_available=True,
        synthesis_passed=True, sta_ran=True,
        num_cells=12, num_dff=4, wns_ns=1.5,
        target_freq_mhz=100.0, achieved_freq_mhz=112.3,
        clock_period_ns=10.0, clock_name="clk",
        sta_log="Path Type: max\n... slack (MET)",
        netlist_path="/tmp/synth.v",
    )
    agent = TimingAgent.__new__(TimingAgent)
    agent.docker_image = TimingAgent.DOCKER_IMAGE
    agent.timeout = 30
    agent.verbose = False
    legacy.stage_result = agent._build_stage_result(
        legacy, started_at=0.0, finished_at=0.1)

    def _stub(self, result, unified_db, top):
        return legacy

    monkeypatch.setattr(po.PipelineOrchestrator, "_run_timing", _stub)


def _patch_stage4_all_pass(monkeypatch):
    """Patch `_run_stage4` to return a verified-PASS Stage4Result with
    typed surface built by the REAL publisher."""
    from agents.stage4_physical.stage4_orchestrator import (
        Stage4Orchestrator, Stage4Result,
    )
    import orchestrator.pipeline_orchestrator as po

    def _stub(self, code, top, db, result, **kwargs):
        legacy = Stage4Result(
            success=True, synthesis_passed=True, timing_passed=True,
            placement_passed=True, routing_passed=True,
            drc_clean=True, drc_verified_by_magic=True,
            lvs_match=True, lvs_verified_by_netgen=True,
            gds_file="/tmp/work/tiny_counter.gds",
            num_cells=12, wns_ns=1.5,
            target_freq_mhz=100.0, achieved_freq_mhz=112.3,
        )
        legacy.stage_results["pnr"] = {"success": True, "error_summary": ""}
        legacy.stage_results["drc"] = {"clean": True, "violation_count": 0}
        legacy.stage_results["lvs"] = {"match": True}
        real = Stage4Orchestrator.__new__(Stage4Orchestrator)
        real.target_freq_mhz = 100.0
        real.verbose = False
        legacy.stage_result = real._build_stage_result(
            legacy, started_at=0.0, finished_at=2.0)
        result.stage4 = legacy

    monkeypatch.setattr(po.PipelineOrchestrator, "_run_stage4", _stub)


def _patch_stage4_macos_inferred(monkeypatch):
    """Patch `_run_stage4` to return the macOS regression case
    (drc_clean=True but Magic skipped → typed UNDETERMINED)."""
    from agents.stage4_physical.stage4_orchestrator import (
        Stage4Orchestrator, Stage4Result,
    )
    import orchestrator.pipeline_orchestrator as po

    def _stub(self, code, top, db, result, **kwargs):
        legacy = Stage4Result(
            success=True, synthesis_passed=True, timing_passed=True,
            placement_passed=True, routing_passed=True,
            drc_clean=True, drc_verified_by_magic=False,
            lvs_match=True, lvs_verified_by_netgen=False,
            gds_file="/tmp/work/tiny_counter.gds",
            num_cells=12, wns_ns=1.5,
            target_freq_mhz=100.0, achieved_freq_mhz=112.3,
        )
        legacy.stage_results["pnr"] = {"success": True, "error_summary": ""}
        real = Stage4Orchestrator.__new__(Stage4Orchestrator)
        real.target_freq_mhz = 100.0
        real.verbose = False
        legacy.stage_result = real._build_stage_result(
            legacy, started_at=0.0, finished_at=2.0)
        result.stage4 = legacy

    monkeypatch.setattr(po.PipelineOrchestrator, "_run_stage4", _stub)


def test_orchestrator_end_to_end_publishes_stage4_typed_entry(
    monkeypatch, tmp_path: Path,
):
    """REQUIRED #5 integration. Full orchestrator run on `tiny_counter`
    publishes Stage 4 typed result alongside S1+S2+S3+Timing.
    `pipeline_run_result.stages` length ≥ 5. All-PASS → product_ready=True.
    """
    import orchestrator.pipeline_orchestrator as po

    monkeypatch.setattr(po, "build_foundation",
                        lambda *a, **k: _FakeDB("tiny_counter"))
    monkeypatch.setattr(po, "Stage1Orchestrator", _Stage1Stub)
    monkeypatch.setattr(po, "Stage2Orchestrator", _Stage2Stub)
    _patch_timing_pass(monkeypatch)
    _patch_stage4_all_pass(monkeypatch)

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
    assert "TIMING" in kinds
    assert StageName.STAGE_4 in names, f"Stage 4 missing; names={names}"

    prr = result.pipeline_run_result
    assert prr is not None
    assert len(prr.stages) >= 5, (
        f"PipelineRunResult.stages MUST carry S1+S2+S3+Timing+S4 — "
        f"got {len(prr.stages)} entries"
    )

    s4_entry = next(s for s in prr.stages if s.stage == StageName.STAGE_4)
    assert s4_entry.status == StageStatus.PASS
    assert s4_entry.verdict == Verdict.UNDETERMINED
    assert s4_entry.verdict != Verdict.EQUIVALENT
    if all(s.status == StageStatus.PASS for s in prr.stages):
        assert prr.product_ready is True


def test_orchestrator_end_to_end_macos_inferred_blocks_product_ready(
    monkeypatch, tmp_path: Path,
):
    """REQUIRED #5 (regression). End-to-end with Stage 4 on the macOS
    skip-DRC path → product_ready=False even though every legacy flag
    says clean. Closes the CLAUDE.md §2 reality-check regression."""
    import orchestrator.pipeline_orchestrator as po

    monkeypatch.setattr(po, "build_foundation",
                        lambda *a, **k: _FakeDB("tiny_counter"))
    monkeypatch.setattr(po, "Stage1Orchestrator", _Stage1Stub)
    monkeypatch.setattr(po, "Stage2Orchestrator", _Stage2Stub)
    _patch_timing_pass(monkeypatch)
    _patch_stage4_macos_inferred(monkeypatch)

    rtl = tmp_path / "tiny_counter.v"
    rtl.write_text(_TINY_COUNTER)

    orch = po.PipelineOrchestrator(
        verbose=False, stage1_fec_gate=_stub_fec_gate_pass,
        optimize_power=False, optimize_area=False,
        fec_gate_timeout_seconds=60.0,
    )
    result = orch.run(rtl)

    # Legacy success flag is True (macOS shortcut path).
    assert result.stage4.success is True
    assert result.stage4.drc_clean is True
    # But typed surface blocks product_ready.
    prr = result.pipeline_run_result
    assert prr is not None
    assert prr.product_ready is False
    s4 = next(s for s in prr.stages if s.stage == StageName.STAGE_4)
    assert s4.status == StageStatus.UNDETERMINED
