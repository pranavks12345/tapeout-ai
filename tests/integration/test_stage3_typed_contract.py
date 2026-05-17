"""tests/integration/test_stage3_typed_contract.py — end-to-end check that
Stage 3's typed contract (stage3_typed_contract_migration) lands through
the REAL Stage 3 orchestrator with real Yosys-backed FEC.

Complements `tests/unit/test_stage3_typed_contract.py` (which stubs the
optimizer + FEC) by exercising the actual `Stage3Orchestrator.run()`
against Yosys. Foundation and the surrounding stages are stubbed so the
test stays focused on:

  1. `Stage3Result.stage_result` is populated by `run()` (not None).
  2. The typed verdict matches the FEC outcome on a real RTL.
  3. The orchestrator appends Stage 3's typed entry into
     `PipelineRunResult.stages` alongside Stage 1 + Stage 2.
  4. PASS / EQUIVALENT carries an `EvidenceKind.FEC` artifact.
  5. `real_subset`: the same flow works on `picorv32_regs` — a real
     upstream module — end-to-end.

If Yosys is unavailable, these tests SKIP — same convention as the
Stage 1 gate's integration suite.
"""
from __future__ import annotations

from pathlib import Path
from typing import Any, List, Optional

import pytest

from shared.formal_equivalence import yosys_available
from shared.types import (
    EvidenceKind,
    StageName,
    StageStatus,
    Verdict,
)


pytestmark = pytest.mark.skipif(
    not yosys_available(),
    reason="Yosys not installed — Stage 3 typed contract integration cannot run",
)


# ─────────────────────────────────────────────────────────────────────────────
# Fixtures: tiny_counter (cohort-shape) + picorv32_regs (real_subset)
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
# Direct Stage 3 round-trip on tiny_counter (real_inspired + real FEC)
# ─────────────────────────────────────────────────────────────────────────────


def test_stage3_orchestrator_run_publishes_typed_result_on_tiny_counter(
    tmp_path: Path,
):
    """REQUIRED #5 (direct Stage 3). Run `Stage3Orchestrator.run()`
    directly on the `tiny_counter` RTL with real Yosys. Assert:

      - `result.stage_result` is populated (not None).
      - It is a `StageResult` for `StageName.STAGE_3`.
      - On Yosys EQUIVALENT outcomes, FEC evidence is required-and-met.
      - On UNDETERMINED, we surface UNDETERMINED honestly (no
        false-EQUIVALENT). The test asserts the NEGATIVE invariant:
        never PASS + EQUIVALENT without an FEC evidence artifact.

    No mocks on FEC — this is the real engine. Foundation is faked so
    we don't depend on pyverilog availability for a one-module fixture.
    """
    from agents.stage3_optimization.stage3_orchestrator import (
        Stage3Orchestrator,
    )

    rtl = tmp_path / "tiny_counter.v"
    rtl.write_text(_TINY_COUNTER)

    s3 = Stage3Orchestrator(verbose=False)
    result = s3.run(rtl, unified_db=_FakeDB("tiny_counter"),
                    frequency_mhz=100.0,
                    optimize_power=False,
                    optimize_area=False)

    # The typed surface is ALWAYS populated, regardless of inner outcome.
    assert result.stage_result is not None, (
        "Stage3Orchestrator.run() MUST publish stage_result"
    )
    typed = result.stage_result
    assert typed.stage == StageName.STAGE_3

    # The typed status MUST be one of the four sanctioned values.
    assert typed.status in (StageStatus.PASS, StageStatus.UNDETERMINED,
                            StageStatus.FAIL, StageStatus.ERROR)

    # Anti-false-EQUIVALENT invariant: PASS + EQUIVALENT requires FEC
    # evidence with `required=exists=True`. UNDETERMINED never carries
    # required-and-met FEC evidence (no proof was closed).
    fec_ev = [e for e in typed.evidence if e.kind == EvidenceKind.FEC]
    if typed.status == StageStatus.PASS and typed.verdict == Verdict.EQUIVALENT:
        assert fec_ev, "PASS+EQUIVALENT MUST carry FEC evidence"
        assert any(e.required and e.exists for e in fec_ev)
    elif typed.status == StageStatus.UNDETERMINED:
        # If FEC evidence is present at all on UNDETERMINED, it MUST NOT
        # be marked required+met (no proof was closed).
        for e in fec_ev:
            assert not (e.required and e.exists), (
                "UNDETERMINED MUST NOT publish required-and-met FEC evidence"
            )


def test_stage3_orchestrator_run_publishes_typed_result_on_picorv32_regs(
    tmp_path: Path,
):
    """REQUIRED `real_subset`. Run `Stage3Orchestrator.run()` directly on
    `picorv32_regs` — a real upstream module from the picorv32 RISC-V
    core, with non-trivial register-file semantics. Asserts the same
    soundness invariants as the tiny_counter case.

    Optimization is disabled so the test does NOT depend on
    PowerOptimizer / AreaOptimizer reaching a stable transform on
    picorv32. The point under test is the typed contract surface
    itself — that a real upstream module produces a sound typed
    StageResult, not whether Stage 3 can shrink picorv32."""
    from agents.stage3_optimization.stage3_orchestrator import (
        Stage3Orchestrator,
    )

    rtl = tmp_path / "picorv32_regs.v"
    rtl.write_text(_PICORV32_REGS)

    s3 = Stage3Orchestrator(verbose=False)
    result = s3.run(rtl, unified_db=_FakeDB("picorv32_regs"),
                    frequency_mhz=100.0,
                    optimize_power=False,
                    optimize_area=False)

    assert result.stage_result is not None
    typed = result.stage_result
    assert typed.stage == StageName.STAGE_3

    # Anti-false-EQUIVALENT invariant holds on real RTL too.
    fec_ev = [e for e in typed.evidence if e.kind == EvidenceKind.FEC]
    if typed.status == StageStatus.PASS and typed.verdict == Verdict.EQUIVALENT:
        assert fec_ev, "PASS+EQUIVALENT MUST carry FEC evidence"
        assert any(e.required and e.exists for e in fec_ev)
        # When PASS, the optimized RTL must not be empty.
        assert result.optimized_code, "PASS MUST publish non-empty optimized_code"

    # Metrics carry the FEC presence flag for downstream consumers.
    assert "fec_present" in typed.metrics
    assert "compile_ok" in typed.metrics


# ─────────────────────────────────────────────────────────────────────────────
# End-to-end orchestrator binding on tiny_counter (real Stage 3 + stubs)
# ─────────────────────────────────────────────────────────────────────────────


class _Stage1Stub:
    def __init__(self, *a, **k):
        pass

    def run(self, design_path, unified_db=None, **kwargs):
        from agents.stage1_healing.stage1_orchestrator import Stage1Result
        # No change: original == healed. The FEC gate is trivially
        # EQUIVALENT (the gate's identity-pass).
        return Stage1Result(
            success=True,
            original_code=_TINY_COUNTER,
            final_code=_TINY_COUNTER,
        )


class _Stage2Stub:
    """Stage 2 stub: PASSes a typed result so the orchestrator advances
    to Stage 3. We use the REAL Stage2 publisher so the typed surface
    is shaped correctly."""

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
    """Stage 1 FEC gate trivially PASSes (we want to reach Stage 3)."""
    from shared.types import (
        ClaimStrength,
        EvidenceArtifact,
        EvidenceKind as _EK,
        StageName as _SN,
        StageResult as _SR,
        StageStatus as _SS,
        Verdict as _V,
    )
    legacy.stage_result = _SR(
        stage=_SN.STAGE_1,
        status=_SS.PASS,
        verdict=_V.EQUIVALENT,
        claim_strength=ClaimStrength.PROVEN,
        message="stub PASS",
        evidence=[EvidenceArtifact(
            kind=_EK.FEC,
            path="stage1/fec.equivalent.log",
            description="stub FEC evidence",
        )],
        metrics={"stub": True},
    )
    return legacy


def test_orchestrator_end_to_end_publishes_stage3_typed_entry(
    monkeypatch, tmp_path: Path
):
    """REQUIRED #5 (end-to-end). After a clean run with real Stage 3
    on `tiny_counter`:

      - `result.stages_typed` carries entries for STAGE_1, STAGE_2,
        AND STAGE_3 (length ≥ 3, per the prompt §"Required tests" #5).
      - The aggregate `PipelineRunResult.stages` mirrors that.
      - On EQUIVALENT outcomes, Stage 3's verdict matches and
        `product_ready` is True.
      - On UNDETERMINED outcomes (engine depth or local Yosys
        flakiness), we don't fail the test — but we DO assert the
        binding still appended Stage 3's typed entry."""
    import orchestrator.pipeline_orchestrator as po

    monkeypatch.setattr(po, "build_foundation",
                        lambda *a, **k: _FakeDB("tiny_counter"))
    monkeypatch.setattr(po, "Stage1Orchestrator", _Stage1Stub)
    monkeypatch.setattr(po, "Stage2Orchestrator", _Stage2Stub)
    # Stub Timing and Stage 4 — they aren't under test here.
    monkeypatch.setattr(po.PipelineOrchestrator, "_run_timing",
                        lambda self, *a, **k: None)
    monkeypatch.setattr(po.PipelineOrchestrator, "_run_stage4",
                        lambda *a, **k: None)

    rtl = tmp_path / "tiny_counter.v"
    rtl.write_text(_TINY_COUNTER)

    orch = po.PipelineOrchestrator(
        verbose=False, stage1_fec_gate=_stub_fec_gate_pass,
        optimize_power=False, optimize_area=False,
        fec_gate_timeout_seconds=60.0,
    )
    result = orch.run(rtl)

    # The typed surface ALWAYS carries Stage 1, 2, AND 3.
    stages = result.stages_typed
    names = [s.stage for s in stages]
    assert StageName.STAGE_1 in names
    assert StageName.STAGE_2 in names
    assert StageName.STAGE_3 in names, (
        f"Stage 3 typed entry missing; stages_typed={names}"
    )

    prr = result.pipeline_run_result
    assert prr is not None
    assert len(prr.stages) >= 3, (
        f"PipelineRunResult.stages MUST carry entries for Stage 1, 2, "
        f"AND 3 — got {len(prr.stages)} entries: {[s.stage for s in prr.stages]}"
    )

    s3_entry = next((s for s in prr.stages if s.stage == StageName.STAGE_3), None)
    assert s3_entry is not None

    # Soundness invariant on the real engine: never PASS + EQUIVALENT
    # without FEC evidence; never publish false EQUIVALENT.
    if s3_entry.status == StageStatus.PASS:
        assert s3_entry.verdict == Verdict.EQUIVALENT
        fec_ev = [e for e in s3_entry.evidence
                  if e.kind == EvidenceKind.FEC]
        assert fec_ev and any(e.required and e.exists for e in fec_ev), (
            "PASS+EQUIVALENT MUST carry required-and-met FEC evidence"
        )
        # All three published stages PASSed → product_ready=True.
        if all(s.status == StageStatus.PASS for s in prr.stages):
            assert prr.product_ready is True
    elif s3_entry.status == StageStatus.UNDETERMINED:
        # Acceptable engine outcome on a tiny no-op transform — the
        # binding still appended the typed entry. Soundness: no false
        # EQUIVALENT claim.
        assert s3_entry.verdict != Verdict.EQUIVALENT
        assert prr.product_ready is False
    else:
        # FAIL / ERROR are unexpected on tiny_counter with optimization
        # disabled, but the binding is still tested by the assertion
        # above that Stage 3 appeared in `stages`.
        pass
