"""tests/integration/test_stage2_typed_contract.py — end-to-end checks
that Stage 2's typed contract surface (stage2_typed_contract_migration)
holds on REAL Verilog through the REAL Stage 2 orchestrator AND through
the full pipeline orchestrator with the Stage 1 gate stubbed.

Complements `tests/unit/test_stage2_typed_contract.py` (which drives
`Stage2Orchestrator._build_stage_result` directly with hand-shaped
legacy results) by exercising the real Stage 2 pipeline:

  - real iverilog + Verilator coverage path
  - real CDC / testbench / sim / coverage agents (rule-based fallback
    when ANTHROPIC_API_KEY is absent)
  - real orchestrator binding that appends Stage 2's typed result into
    `PipelineResult.stages_typed`

If iverilog is unavailable, the relevant tests SKIP. If `picorv32` is
absent (the repo's submodule was not fetched), the picorv32-flavored
test SKIPs. Both behaviours mirror the existing
`tests/integration/test_orchestrator_s1_binding.py` and
`tests/integration/test_orchestrator_reheal_loop_binding.py`.
"""
from __future__ import annotations

import shutil
import subprocess
from pathlib import Path
from typing import List, Optional

import pytest

from agents.stage1_healing.stage1_orchestrator import Stage1Result
from agents.stage2_verification.stage2_orchestrator import (
    Stage2Orchestrator,
    Stage2Result,
)
from shared.types import (
    ClaimStrength,
    EvidenceArtifact,
    EvidenceKind,
    StageName,
    StageResult,
    StageStatus,
    Verdict,
)


def _iverilog_available() -> bool:
    return shutil.which("iverilog") is not None


pytestmark = pytest.mark.skipif(
    not _iverilog_available(),
    reason="iverilog not installed — Stage 2 integration cannot run",
)


# ─────────────────────────────────────────────────────────────────────────────
# Fixtures: tiny_counter is the prior-task cohort fixture (real, small).
# ─────────────────────────────────────────────────────────────────────────────


_TINY_COUNTER = """\
module tiny_counter(input clk, input rst, output reg [3:0] q);
    always @(posedge clk) begin
        if (rst) q <= 4'd0;
        else q <= q + 1;
    end
endmodule
"""


_ANDGATE = """\
module andgate(input a, input b, output y);
    assign y = a & b;
endmodule
"""


# ─────────────────────────────────────────────────────────────────────────────
# Helpers to drive a real Stage2Orchestrator without API access
# ─────────────────────────────────────────────────────────────────────────────


def _run_real_stage2(rtl_path: Path, *, target_coverage: float = 0.85) -> Stage2Result:
    """Run the real Stage 2 orchestrator on a single .v file.

    `max_iterations=1` keeps the run fast (no AI feedback loop). The
    typed `stage_result` is populated by Stage2Orchestrator.run()
    via the `_build_stage_result` publisher introduced in this task.
    """
    orch = Stage2Orchestrator(verbose=False)
    try:
        return orch.run(
            rtl_path,
            target_coverage=target_coverage,
            max_iterations=1,
        )
    finally:
        try:
            orch.cleanup()
        except Exception:
            pass


# ─────────────────────────────────────────────────────────────────────────────
# Required integration test #5 — tiny_counter round-trip
# ─────────────────────────────────────────────────────────────────────────────


def test_stage2_publishes_typed_result_on_tiny_counter(tmp_path: Path):
    """REQUIRED #5. Real Stage 2 against `tiny_counter` publishes a
    typed `StageResult` populated by the real publisher path. The
    typed status is one of {PASS, UNDETERMINED, ERROR} — never
    EQUIVALENT (Stage 2 is not a proof surface). Evidence list is
    non-empty when the design parsed."""
    rtl = tmp_path / "tiny_counter.v"
    rtl.write_text(_TINY_COUNTER)

    s2r = _run_real_stage2(rtl)

    assert isinstance(s2r, Stage2Result)
    typed = s2r.stage_result
    assert typed is not None, (
        "Stage 2 MUST publish a typed StageResult on every invocation"
    )
    assert typed.stage == StageName.STAGE_2

    # Stage 2 is never a proof surface — EQUIVALENT is reserved for
    # Stage 1's FEC gate.
    assert typed.verdict != Verdict.EQUIVALENT, (
        "Stage 2 typed verdict MUST NOT surface EQUIVALENT — "
        "Stage 2 has no FEC engine"
    )
    # Sound-by-construction: a status MUST be one of these four.
    assert typed.status in {
        StageStatus.PASS,
        StageStatus.UNDETERMINED,
        StageStatus.ERROR,
    }
    # Evidence list reflects what the run produced.
    if typed.status != StageStatus.ERROR:
        # Even UNDETERMINED runs publish coverage evidence (with
        # exists=False to mark the gap).
        kinds = {e.kind for e in typed.evidence}
        # At least one of: COVERAGE / SIMULATION / ARTIFACT must appear.
        assert kinds & {
            EvidenceKind.COVERAGE,
            EvidenceKind.SIMULATION,
            EvidenceKind.ARTIFACT,
        }, f"typed.evidence lacked the expected kinds; got {kinds}"

    # Coverage metric is recorded (even on UNDETERMINED — 0.0 is valid).
    assert "coverage_overall" in typed.metrics


# ─────────────────────────────────────────────────────────────────────────────
# real_subset: small upstream module from picorv32
# ─────────────────────────────────────────────────────────────────────────────


_PICORV32_REGS = "benchmarks/designs/picorv32/picorv32.v"


def _extract_picorv32_regs() -> Optional[str]:
    """Return just the `picorv32_regs` module body if the submodule is
    on disk, else None. Keeps the integration test tightly scoped."""
    p = Path(_PICORV32_REGS)
    if not p.exists():
        return None
    text = p.read_text()
    start_idx = text.find("module picorv32_regs")
    if start_idx < 0:
        return None
    end_idx = text.find("endmodule", start_idx)
    if end_idx < 0:
        return None
    return text[start_idx: end_idx + len("endmodule")] + "\n"


def test_stage2_publishes_typed_result_on_picorv32_regs(tmp_path: Path):
    """REQUIRED real_subset. Real upstream module (picorv32 register
    file) round-trips through Stage 2 and publishes a typed
    StageResult. Asserts the same soundness properties as the
    tiny_counter test on a non-trivial real design."""
    body = _extract_picorv32_regs()
    if body is None:
        pytest.skip(
            "picorv32 source not on disk — integration on real upstream "
            "module skipped. Run `git submodule update --init benchmarks/"
            "designs/picorv32` to enable."
        )

    rtl = tmp_path / "picorv32_regs.v"
    rtl.write_text(body)

    s2r = _run_real_stage2(rtl)

    typed = s2r.stage_result
    assert typed is not None
    assert typed.stage == StageName.STAGE_2
    assert typed.verdict != Verdict.EQUIVALENT
    assert typed.status in {
        StageStatus.PASS,
        StageStatus.UNDETERMINED,
        StageStatus.ERROR,
    }


# ─────────────────────────────────────────────────────────────────────────────
# Pipeline orchestrator round-trip: Stage 1 stub PASS + REAL Stage 2 →
# `result.stages_typed` carries entries for BOTH stages
# ─────────────────────────────────────────────────────────────────────────────


class _FakeEnriched:
    fsms: list = []
    signals: list = []
    modules: list = []


class _FakeDB:
    enriched = _FakeEnriched()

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
            original_code=_TINY_COUNTER,
            final_code=_TINY_COUNTER,
        )


class _Stage3Stub:
    def __init__(self, *a, **k):
        pass

    def run(self, *a, **k):
        class _S3R:
            summary = "stub-stage3"
            compile_ok = True
            optimized_code = _TINY_COUNTER
            power = None
            area = None
            synth_before = None
            project_files = {"tiny_counter.v": _TINY_COUNTER}
        return _S3R()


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


def test_pipeline_orchestrator_appends_both_stage1_and_stage2_typed(
    monkeypatch, tmp_path: Path
):
    """REQUIRED integration #5 (binding side). End-to-end:
    `PipelineResult.stages_typed` carries entries for BOTH Stage 1
    AND Stage 2 after a clean run; `pipeline_run_result.stages`
    has length ≥ 2."""
    import orchestrator.pipeline_orchestrator as po

    monkeypatch.setattr(po, "build_foundation", lambda *a, **k: _FakeDB())
    monkeypatch.setattr(po, "Stage1Orchestrator", _Stage1Stub)
    monkeypatch.setattr(po, "Stage3Orchestrator", _Stage3Stub)
    # Stage 2 is NOT stubbed — we want the real publisher.

    rtl = tmp_path / "tiny_counter.v"
    rtl.write_text(_TINY_COUNTER)

    orch = po.PipelineOrchestrator(
        verbose=False, stage1_fec_gate=_stub_fec_gate_pass)
    result = orch.run(rtl)

    prr = result.pipeline_run_result
    assert prr is not None
    stage_names = [s.stage for s in prr.stages]
    assert StageName.STAGE_1 in stage_names, (
        "PipelineRunResult.stages MUST carry Stage 1 entry"
    )
    assert StageName.STAGE_2 in stage_names, (
        "PipelineRunResult.stages MUST carry Stage 2 entry"
    )
    assert len(prr.stages) >= 2

    # The Stage 2 entry came from the REAL publisher, so it MUST
    # carry the integration-derived metrics.
    s2_entries = [s for s in prr.stages if s.stage == StageName.STAGE_2]
    assert s2_entries
    s2 = s2_entries[0]
    assert "coverage_overall" in s2.metrics
    # Soundness: Stage 2 verdict is never EQUIVALENT.
    assert s2.verdict != Verdict.EQUIVALENT
