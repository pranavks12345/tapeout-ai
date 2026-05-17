"""
tests/unit/test_pipeline_contracts.py — contract-layer tests for `shared/types.py`.

These tests assert *only* the shape and serialization of the typed
contracts. They do NOT exercise any old pipeline stage and they do NOT
import `shared.formal_equivalence`. The contract layer must be cheap to
load and cheap to test.
"""
from __future__ import annotations

import json
from pathlib import Path

import pytest

from shared.types import (
    Budget,
    ClaimBoundary,
    ClaimStrength,
    CounterexampleRef,
    EvidenceArtifact,
    EvidenceKind,
    FECGateResult,
    PipelineRunResult,
    ResumeState,
    RiskLevel,
    StageInput,
    StageName,
    StageResult,
    StageStatus,
    TimeoutPolicy,
    ValidationIssue,
    Verdict,
    file_sha256,
    read_json,
    to_json_dict,
    validate_stage_result,
    write_json,
)


# -----------------------------------------------------------------------------
# Enums
# -----------------------------------------------------------------------------


def test_enums_serialize_to_string_values():
    """All enums must round-trip cleanly through their `.value` string."""
    enum_pairs = [
        (Verdict.EQUIVALENT, "EQUIVALENT"),
        (Verdict.NOT_EQUIVALENT, "NOT_EQUIVALENT"),
        (Verdict.UNDETERMINED, "UNDETERMINED"),
        (Verdict.ERROR, "ERROR"),
        (StageStatus.PASS, "PASS"),
        (StageStatus.FAIL, "FAIL"),
        (StageStatus.UNDETERMINED, "UNDETERMINED"),
        (StageStatus.ERROR, "ERROR"),
        (StageStatus.SKIPPED, "SKIPPED"),
        (StageName.STAGE_1, "STAGE_1"),
        (StageName.STAGE_2, "STAGE_2"),
        (StageName.STAGE_3, "STAGE_3"),
        (StageName.STAGE_4, "STAGE_4"),
        (StageName.ORCHESTRATOR, "ORCHESTRATOR"),
        (StageName.FEC, "FEC"),
        (StageName.FV, "FV"),
        (StageName.SIM, "SIM"),
        (StageName.FRONTEND, "FRONTEND"),
        (StageName.REPAIR, "REPAIR"),
        (StageName.MEMORY, "MEMORY"),
        (EvidenceKind.COMPILE, "COMPILE"),
        (EvidenceKind.SIMULATION, "SIMULATION"),
        (EvidenceKind.FEC, "FEC"),
        (EvidenceKind.FV, "FV"),
        (EvidenceKind.DRC, "DRC"),
        (EvidenceKind.LVS, "LVS"),
        (EvidenceKind.COVERAGE, "COVERAGE"),
        (EvidenceKind.COUNTEREXAMPLE, "COUNTEREXAMPLE"),
        (EvidenceKind.LOG, "LOG"),
        (EvidenceKind.ARTIFACT, "ARTIFACT"),
        (EvidenceKind.WAIVER, "WAIVER"),
        (EvidenceKind.UNKNOWN, "UNKNOWN"),
        (RiskLevel.LOW, "LOW"),
        (RiskLevel.MEDIUM, "MEDIUM"),
        (RiskLevel.HIGH, "HIGH"),
        (RiskLevel.FATAL, "FATAL"),
        (ClaimStrength.PROVEN, "PROVEN"),
        (ClaimStrength.COUNTEREXAMPLE, "COUNTEREXAMPLE"),
        (ClaimStrength.INCONCLUSIVE, "INCONCLUSIVE"),
        (ClaimStrength.UNSUPPORTED, "UNSUPPORTED"),
        (ClaimStrength.ERROR, "ERROR"),
        (TimeoutPolicy.STRICT, "STRICT"),
        (TimeoutPolicy.BEST_EFFORT, "BEST_EFFORT"),
        (TimeoutPolicy.NOT_APPLICABLE, "NOT_APPLICABLE"),
    ]
    for enum_value, expected_str in enum_pairs:
        assert enum_value.value == expected_str
        assert to_json_dict(enum_value) == expected_str


def test_verdict_set_completeness():
    """Verdict must cover exactly the four canonical proof outcomes."""
    assert set(v.value for v in Verdict) == {
        "EQUIVALENT",
        "NOT_EQUIVALENT",
        "UNDETERMINED",
        "ERROR",
    }


def test_stage_status_set_completeness():
    assert set(s.value for s in StageStatus) == {
        "PASS",
        "FAIL",
        "UNDETERMINED",
        "ERROR",
        "SKIPPED",
    }


# -----------------------------------------------------------------------------
# Empty-input defaults
# -----------------------------------------------------------------------------


@pytest.mark.parametrize(
    "cls",
    [
        EvidenceArtifact,
        CounterexampleRef,
        StageInput,
        StageResult,
        FECGateResult,
        ClaimBoundary,
        Budget,
        ResumeState,
        PipelineRunResult,
    ],
)
def test_dataclasses_construct_with_no_args(cls):
    """Every typed contract must construct with no args (sensible defaults).

    Stage runners need this so a stage that errors before populating its
    own result can still hand back a valid object describing the failure.
    """
    obj = cls()
    payload = to_json_dict(obj)
    # Must be a dict and JSON-serializable.
    assert isinstance(payload, dict)
    json.dumps(payload, sort_keys=True)


# -----------------------------------------------------------------------------
# StageResult for each status
# -----------------------------------------------------------------------------


def _fec_evidence(path: str = "logs/fec.log") -> EvidenceArtifact:
    return EvidenceArtifact(
        kind=EvidenceKind.FEC,
        path=path,
        description="Yosys equiv_status output",
        required=True,
        exists=True,
        sha256="0" * 64,
    )


def test_stage_result_pass_with_evidence_validates_clean():
    r = StageResult(
        stage=StageName.STAGE_3,
        status=StageStatus.PASS,
        verdict=Verdict.EQUIVALENT,
        claim_strength=ClaimStrength.PROVEN,
        message="FEC equiv_status closed on all 12 output bits.",
        evidence=[_fec_evidence()],
    )
    issues = validate_stage_result(r)
    assert issues == []


def test_stage_result_fail_with_counterexample():
    cex = CounterexampleRef(
        exists=True,
        path="artifacts/cex.txt",
        cycle=42,
        signal_count=3,
        summary="gold.q=1, gate.q=0 on cycle 42",
    )
    r = StageResult(
        stage=StageName.STAGE_3,
        status=StageStatus.FAIL,
        verdict=Verdict.NOT_EQUIVALENT,
        claim_strength=ClaimStrength.COUNTEREXAMPLE,
        counterexample=cex,
        evidence=[
            EvidenceArtifact(
                kind=EvidenceKind.COUNTEREXAMPLE,
                path="artifacts/cex.txt",
                required=True,
                exists=True,
            )
        ],
        message="design differs on q@42",
    )
    # FAIL state with a real counterexample is internally consistent.
    assert validate_stage_result(r) == []


def test_stage_result_undetermined_is_acceptable():
    r = StageResult(
        stage=StageName.FEC,
        status=StageStatus.UNDETERMINED,
        verdict=Verdict.UNDETERMINED,
        claim_strength=ClaimStrength.INCONCLUSIVE,
        message="BMC depth 20 exhausted; no counterexample found",
        timed_out=False,
    )
    assert validate_stage_result(r) == []


def test_stage_result_error_state():
    r = StageResult(
        stage=StageName.STAGE_2,
        status=StageStatus.ERROR,
        verdict=Verdict.ERROR,
        claim_strength=ClaimStrength.ERROR,
        message="Verilator binary not found on PATH",
        errors=["Verilator not installed"],
    )
    # ERROR results are not held to the PASS-needs-evidence invariant.
    assert validate_stage_result(r) == []


# -----------------------------------------------------------------------------
# Anti-false-EQUIVALENT type-level guard
# -----------------------------------------------------------------------------


def test_equivalent_without_fec_evidence_is_fatal():
    """The core invariant: claiming EQUIVALENT without FEC evidence is fatal."""
    r = StageResult(
        stage=StageName.STAGE_1,
        status=StageStatus.PASS,
        verdict=Verdict.EQUIVALENT,
        claim_strength=ClaimStrength.PROVEN,
        message="all good (no proof attached)",
        evidence=[],
    )
    issues = validate_stage_result(r)
    codes = {i.code for i in issues}
    assert "EQUIVALENT_WITHOUT_FEC_EVIDENCE" in codes
    fatal = [i for i in issues if i.code == "EQUIVALENT_WITHOUT_FEC_EVIDENCE"]
    assert fatal and fatal[0].risk == RiskLevel.FATAL


def test_pass_without_evidence_is_flagged():
    r = StageResult(
        stage=StageName.STAGE_1,
        status=StageStatus.PASS,
        claim_strength=ClaimStrength.UNSUPPORTED,
    )
    codes = {i.code for i in validate_stage_result(r)}
    assert "PASS_WITHOUT_EVIDENCE" in codes


def test_timed_out_pass_is_flagged():
    r = StageResult(
        stage=StageName.FEC,
        status=StageStatus.PASS,
        verdict=Verdict.EQUIVALENT,
        claim_strength=ClaimStrength.PROVEN,
        evidence=[_fec_evidence()],
        timed_out=True,
        timeout_seconds=60.0,
    )
    codes = {i.code for i in validate_stage_result(r)}
    assert "TIMEOUT_BUT_PASS" in codes


def test_required_missing_evidence_is_flagged():
    r = StageResult(
        stage=StageName.STAGE_4,
        status=StageStatus.PASS,
        claim_strength=ClaimStrength.PROVEN,
        verdict=None,
        evidence=[
            EvidenceArtifact(
                kind=EvidenceKind.DRC,
                path="reports/drc.rpt",
                required=True,
                exists=False,
            )
        ],
    )
    codes = {i.code for i in validate_stage_result(r)}
    assert "REQUIRED_EVIDENCE_MISSING" in codes


# -----------------------------------------------------------------------------
# FECGateResult — one fixture per Verdict
# -----------------------------------------------------------------------------


def test_fec_gate_equivalent_fixture():
    g = FECGateResult(
        verdict=Verdict.EQUIVALENT,
        false_equivalent_risk=False,
        equivalent_allowed=True,
        b9_contract_preserved=True,
        runtime_seconds=1.2,
        timeout_policy=TimeoutPolicy.STRICT,
        artifacts=[_fec_evidence()],
        message="equiv_status closed",
    )
    rt = FECGateResult.from_dict(json.loads(json.dumps(to_json_dict(g))))
    assert rt == g


def test_fec_gate_not_equivalent_fixture():
    cex = CounterexampleRef(
        exists=True,
        path="cex/cex0.json",
        cycle=7,
        signal_count=2,
        summary="reg q diverges at cycle 7",
        raw_path="cex/cex0.raw.txt",
    )
    g = FECGateResult(
        verdict=Verdict.NOT_EQUIVALENT,
        false_equivalent_risk=False,
        equivalent_allowed=False,
        counterexample=cex,
        b9_contract_preserved=True,
        runtime_seconds=0.4,
        message="counterexample found",
    )
    rt = FECGateResult.from_dict(json.loads(json.dumps(to_json_dict(g))))
    assert rt == g
    assert rt.counterexample is not None
    assert rt.counterexample.cycle == 7


def test_fec_gate_undetermined_fixture():
    g = FECGateResult(
        verdict=Verdict.UNDETERMINED,
        false_equivalent_risk=True,
        equivalent_allowed=False,
        b9_contract_preserved=True,
        timed_out=True,
        timeout_seconds=60.0,
        runtime_seconds=60.0,
        message="BMC depth 20 exhausted",
    )
    rt = FECGateResult.from_dict(json.loads(json.dumps(to_json_dict(g))))
    assert rt == g


def test_fec_gate_error_fixture():
    g = FECGateResult(
        verdict=Verdict.ERROR,
        false_equivalent_risk=True,
        equivalent_allowed=False,
        b9_contract_preserved=True,
        message="Yosys binary missing",
    )
    rt = FECGateResult.from_dict(json.loads(json.dumps(to_json_dict(g))))
    assert rt == g


# -----------------------------------------------------------------------------
# Counterexample / Evidence
# -----------------------------------------------------------------------------


def test_evidence_artifact_required_missing():
    ev = EvidenceArtifact(
        kind=EvidenceKind.FEC,
        path="logs/fec.log",
        required=True,
        exists=False,
    )
    rt = EvidenceArtifact.from_dict(to_json_dict(ev))
    assert rt == ev
    # The validator on a containing StageResult would flag this case.
    r = StageResult(
        stage=StageName.STAGE_1,
        status=StageStatus.PASS,
        claim_strength=ClaimStrength.PROVEN,
        evidence=[ev],
    )
    codes = {i.code for i in validate_stage_result(r)}
    assert "REQUIRED_EVIDENCE_MISSING" in codes


def test_counterexample_absent_vs_present():
    absent = CounterexampleRef()
    assert absent.exists is False
    assert absent.path is None

    present = CounterexampleRef(
        exists=True,
        path="cex.json",
        cycle=3,
        signal_count=1,
        summary="q diverges at cycle 3",
    )
    rt = CounterexampleRef.from_dict(to_json_dict(present))
    assert rt == present


# -----------------------------------------------------------------------------
# Budget / ClaimBoundary
# -----------------------------------------------------------------------------


def test_budget_strict_fail_closed_default():
    """Default budget must be fail-closed — we cannot publish PASS on
    exhausted budget by accident."""
    b = Budget()
    assert b.fail_closed_on_budget_exhaustion is True


def test_budget_round_trip_with_caps():
    b = Budget(
        max_runtime_seconds=1800.0,
        max_llm_calls=50,
        max_repair_attempts=3,
        max_stage_retries=2,
        fail_closed_on_budget_exhaustion=True,
    )
    rt = Budget.from_dict(to_json_dict(b))
    assert rt == b


def test_claim_boundary_stores_allowed_and_forbidden():
    cb = ClaimBoundary(
        allowed_claims=["FEC verdict reported per module."],
        forbidden_claims=["Production-ready", "Verified at scale"],
        unknowns=["Does ibex parse end-to-end yet?"],
        limitations=["No Stage 4 truth policy yet"],
    )
    rt = ClaimBoundary.from_dict(to_json_dict(cb))
    assert rt == cb
    assert "Production-ready" in rt.forbidden_claims


# -----------------------------------------------------------------------------
# PipelineRunResult aggregation
# -----------------------------------------------------------------------------


def _make_stage_result(stage: StageName, status: StageStatus) -> StageResult:
    return StageResult(
        stage=stage,
        status=status,
        claim_strength=(
            ClaimStrength.PROVEN if status == StageStatus.PASS else ClaimStrength.INCONCLUSIVE
        ),
        message=f"{stage.value} returned {status.value}",
    )


def test_pipeline_run_aggregates_multiple_stages():
    run = PipelineRunResult(
        run_id="run-2026-05-14-001",
        status=StageStatus.UNDETERMINED,
        final_verdict=Verdict.UNDETERMINED,
        product_ready=False,
        stages=[
            _make_stage_result(StageName.STAGE_1, StageStatus.PASS),
            _make_stage_result(StageName.STAGE_2, StageStatus.PASS),
            _make_stage_result(StageName.STAGE_3, StageStatus.UNDETERMINED),
        ],
        claim_boundaries=ClaimBoundary(
            allowed_claims=["S1 and S2 compile-clean"],
            forbidden_claims=["EQUIVALENT (no proof recorded)"],
            unknowns=["S3 verdict pending FEC re-run"],
        ),
        budget=Budget(max_runtime_seconds=900.0),
    )
    assert run.product_ready is False
    assert len(run.stages) == 3
    rt = PipelineRunResult.from_dict(json.loads(json.dumps(to_json_dict(run))))
    assert rt == run


def test_pipeline_run_default_is_not_product_ready():
    """Default PipelineRunResult MUST default product_ready=False so any
    stage that forgets to set it never accidentally publishes PASS."""
    r = PipelineRunResult()
    assert r.product_ready is False
    assert r.status == StageStatus.UNDETERMINED


# -----------------------------------------------------------------------------
# JSON round-trip on major models
# -----------------------------------------------------------------------------


def test_stage_result_json_roundtrip(tmp_path: Path):
    r = StageResult(
        stage=StageName.STAGE_3,
        status=StageStatus.PASS,
        verdict=Verdict.EQUIVALENT,
        claim_strength=ClaimStrength.PROVEN,
        runtime_seconds=2.5,
        evidence=[_fec_evidence("logs/fec.log")],
        metrics={"yosys_runtime_s": 1.4, "cells": 240},
    )
    out = tmp_path / "stage_result.json"
    written = write_json(r, out)
    assert written.exists()
    loaded = read_json(written)
    rt = StageResult.from_dict(loaded)  # type: ignore[arg-type]
    assert rt == r


def test_pipeline_run_json_roundtrip(tmp_path: Path):
    run = PipelineRunResult(
        run_id="abc",
        status=StageStatus.PASS,
        final_verdict=Verdict.EQUIVALENT,
        product_ready=True,
        stages=[
            StageResult(
                stage=StageName.FEC,
                status=StageStatus.PASS,
                verdict=Verdict.EQUIVALENT,
                claim_strength=ClaimStrength.PROVEN,
                evidence=[_fec_evidence()],
            )
        ],
        claim_boundaries=ClaimBoundary(allowed_claims=["module-level equivalence proven"]),
        budget=Budget(max_runtime_seconds=300.0),
        resume_state=ResumeState(
            run_id="abc",
            completed_stages=[StageName.FEC],
            current_stage=None,
            artifacts_dir="runs/abc",
            can_resume=False,
        ),
    )
    out = tmp_path / "run.json"
    write_json(run, out)
    rt = PipelineRunResult.from_dict(read_json(out))  # type: ignore[arg-type]
    assert rt == run


def test_to_json_dict_is_pure_strings_for_enums():
    """Make sure no enum leaks through as a Python object — JSON must be safe."""
    payload = to_json_dict(
        StageResult(
            stage=StageName.STAGE_1,
            status=StageStatus.PASS,
            verdict=Verdict.EQUIVALENT,
            claim_strength=ClaimStrength.PROVEN,
            evidence=[_fec_evidence()],
        )
    )
    s = json.dumps(payload, sort_keys=True)
    assert '"stage": "STAGE_1"' in s
    assert '"status": "PASS"' in s
    assert '"verdict": "EQUIVALENT"' in s


def test_file_sha256_round_trip(tmp_path: Path):
    f = tmp_path / "blob.bin"
    f.write_bytes(b"hello pipeline")
    digest = file_sha256(f)
    # Lowercase hex, 64 chars.
    assert len(digest) == 64
    assert digest == digest.lower()
    # SHA256 of "hello pipeline" — verify with a second call (determinism).
    assert digest == file_sha256(f)


def test_validation_issue_default_risk_is_medium():
    iss = ValidationIssue(code="X", message="example")
    assert iss.risk == RiskLevel.MEDIUM


# -----------------------------------------------------------------------------
# s1_fec_gate_against_original — typed surface from Stage 1
# -----------------------------------------------------------------------------
#
# These tests exercise the typed contract layer on the actual Stage 1 helper
# `apply_fec_gate_against_original`. They use an injectable `fec_runner` stub
# so Yosys is NEVER invoked from the unit suite — the gate's translation from
# `FECStatus` to `Verdict` / `StageStatus` / `ClaimStrength` is what we cover.
#
# Per the task prompt:
#   1. `final_code == original_code` (no heal) → Verdict.UNDETERMINED.
#   2. Semantic mutation → NOT_EQUIVALENT + CEX.exists=True + rollback.
#   3. Compile-clean + FEC-EQUIVALENT → EQUIVALENT + EvidenceKind.FEC present.
#   4. Integration smoke (in tests/integration/test_s1_fec_gate.py).
#   5. Timeout → StageStatus.UNDETERMINED + timed_out=True (never PASS).


class _StubFECStatus:
    """Tiny enum stand-in so we don't import shared.formal_equivalence here."""
    def __init__(self, value: str) -> None:
        self.value = value


class _StubCounterExample:
    def __init__(
        self,
        *,
        cycle: int = 3,
        differing_outputs=None,
        raw_text: str = "Cycle 3:\n  q=1 vs q=0\n",
    ) -> None:
        self.cycle = cycle
        self.differing_outputs = list(differing_outputs or ["q"])
        self.inputs = {"clk": "1", "rst": "0"}
        self.gold_outputs = {"q": "1"}
        self.gate_outputs = {"q": "0"}
        self.raw_text = raw_text


class _StubFECResult:
    def __init__(
        self,
        *,
        status_value: str,
        message: str = "",
        runtime_seconds: float = 0.05,
        counterexample=None,
        timed_out: bool = False,
    ) -> None:
        self.status = _StubFECStatus(status_value)
        self.message = message
        self.runtime_seconds = runtime_seconds
        self.counterexample = counterexample
        self.timed_out = timed_out


def _make_legacy_result(*, original: str, final: str, compile_clean: bool = True):
    """Build a Stage1Result fixture matching the legacy `success`-is-compile-clean
    semantic. Imported here lazily so this file does not pull stage1
    dependencies for unrelated tests."""
    from agents.stage1_healing.stage1_orchestrator import Stage1Result
    return Stage1Result(
        success=compile_clean,
        original_code=original,
        final_code=final,
    )


_BUGGY_RTL = """\
module simple_counter(input clk, input rst, output reg [7:0] count);
    always @(posedge clk) begin
        if (rst) count <= 8'b0;
        else count <= count + 1;
    end
endmodule
"""

_HEALED_RTL_EQUIV = """\
module simple_counter(input clk, input rst, output reg [7:0] count);
    always @(posedge clk) begin
        if (rst) count <= 8'd0;       // same semantics, different literal
        else count <= count + 1;
    end
endmodule
"""

_HEALED_RTL_MUTATED = """\
module simple_counter(input clk, input rst, output reg [7:0] count);
    always @(posedge clk) begin
        if (rst) count <= 8'b0;
        else count <= count - 1;      // SEMANTIC MUTATION: subtraction
    end
endmodule
"""


def test_s1_fec_gate_unchanged_rtl_is_undetermined_not_pass():
    """Test #1 from the task prompt: when Stage 1 didn't alter the RTL
    (final_code == original_code), the typed surface MUST be UNDETERMINED.
    Compile-clean is NEVER auto-PASS without an FEC run."""
    from agents.stage1_healing.stage1_orchestrator import apply_fec_gate_against_original

    legacy = _make_legacy_result(original=_BUGGY_RTL, final=_BUGGY_RTL)

    def _should_not_be_called(**kw):
        raise AssertionError("FEC runner must NOT be invoked when final == original")

    result = apply_fec_gate_against_original(legacy, fec_runner=_should_not_be_called)

    assert result.stage_result is not None
    assert result.fec_against_original is not None
    assert result.stage_result.verdict == Verdict.UNDETERMINED
    assert result.stage_result.status == StageStatus.UNDETERMINED
    assert result.stage_result.claim_strength == ClaimStrength.INCONCLUSIVE
    assert result.fec_against_original.verdict == Verdict.UNDETERMINED
    # The legacy compile-clean field is left alone (still True).
    assert result.success is True
    # Typed StageResult validates clean — UNDETERMINED requires no FEC evidence.
    assert validate_stage_result(result.stage_result) == []


def test_s1_fec_gate_semantic_mutation_is_not_equivalent_and_rolls_back():
    """Test #2: heal that mutated semantics surfaces NOT_EQUIVALENT with
    `CounterexampleRef.exists=True`, and the heal is rolled back."""
    from agents.stage1_healing.stage1_orchestrator import apply_fec_gate_against_original

    legacy = _make_legacy_result(original=_BUGGY_RTL, final=_HEALED_RTL_MUTATED)
    legacy.modified_files = {"design.v": _HEALED_RTL_MUTATED}

    def _stub_runner(**kw):
        # Caller MUST pass gold=original, gate=final.
        assert kw["gold_code"] == _BUGGY_RTL
        assert kw["gate_code"] == _HEALED_RTL_MUTATED
        return _StubFECResult(
            status_value="not_equivalent",
            message="SAT found counterexample at cycle 3",
            counterexample=_StubCounterExample(),
        )

    result = apply_fec_gate_against_original(legacy, fec_runner=_stub_runner)

    assert result.stage_result is not None
    assert result.stage_result.verdict == Verdict.NOT_EQUIVALENT
    assert result.stage_result.status == StageStatus.FAIL
    assert result.stage_result.claim_strength == ClaimStrength.COUNTEREXAMPLE
    assert result.stage_result.counterexample is not None
    assert result.stage_result.counterexample.exists is True
    assert result.stage_result.counterexample.cycle == 3
    # ── Rollback assertions ──
    assert result.final_code == _BUGGY_RTL, "FEC-rejected heal MUST be rolled back"
    assert result.modified_files == {}, "modified_files MUST be cleared on rollback"
    # Validator must not raise FATAL — NOT_EQUIVALENT with CEX is internally consistent.
    issues = validate_stage_result(result.stage_result)
    assert all(i.code != "EQUIVALENT_WITHOUT_FEC_EVIDENCE" for i in issues)


def test_s1_fec_gate_equivalent_carries_fec_evidence():
    """Test #3: heal that closed FEC EQUIVALENT surfaces as EQUIVALENT with
    at least one EvidenceKind.FEC artifact attached."""
    from agents.stage1_healing.stage1_orchestrator import apply_fec_gate_against_original

    legacy = _make_legacy_result(original=_BUGGY_RTL, final=_HEALED_RTL_EQUIV)

    def _stub_runner(**kw):
        return _StubFECResult(
            status_value="equivalent",
            message="equiv_status: all 8 outputs proven equivalent",
            runtime_seconds=0.42,
        )

    result = apply_fec_gate_against_original(legacy, fec_runner=_stub_runner)

    assert result.stage_result.verdict == Verdict.EQUIVALENT
    assert result.stage_result.status == StageStatus.PASS
    assert result.stage_result.claim_strength == ClaimStrength.PROVEN
    # ── Evidence assertion: at least one EvidenceKind.FEC artifact. ──
    fec_artifacts = [
        e for e in result.stage_result.evidence if e.kind == EvidenceKind.FEC
    ]
    assert len(fec_artifacts) >= 1
    # ── FECGateResult mirror ──
    gate = result.fec_against_original
    assert gate.verdict == Verdict.EQUIVALENT
    assert gate.equivalent_allowed is True
    assert gate.false_equivalent_risk is False
    assert gate.timed_out is False
    # ── Validator: an EQUIVALENT verdict WITHOUT FEC evidence would be FATAL.
    #    With our evidence, it must be clean.
    assert validate_stage_result(result.stage_result) == []
    # ── Healed code is NOT rolled back. ──
    assert result.final_code == _HEALED_RTL_EQUIV


def test_s1_fec_gate_timeout_is_undetermined_never_pass():
    """Test #5: a Stage 1 FEC run that times out at the configured wall-clock
    budget MUST surface as StageStatus.UNDETERMINED + timed_out=True. NEVER PASS."""
    from agents.stage1_healing.stage1_orchestrator import apply_fec_gate_against_original

    legacy = _make_legacy_result(original=_BUGGY_RTL, final=_HEALED_RTL_EQUIV)

    def _stub_runner(**kw):
        # Engine reports it timed out — even if the partial verdict looked
        # like EQUIVALENT, the helper MUST surface UNDETERMINED.
        return _StubFECResult(
            status_value="undetermined",
            message="FEC timeout after 1.0s",
            runtime_seconds=1.0,
            timed_out=True,
        )

    result = apply_fec_gate_against_original(
        legacy, fec_runner=_stub_runner, fec_timeout_seconds=1.0
    )

    assert result.stage_result.status == StageStatus.UNDETERMINED
    assert result.stage_result.verdict == Verdict.UNDETERMINED
    assert result.stage_result.timed_out is True
    assert result.stage_result.timeout_seconds == 1.0
    assert result.fec_against_original.timed_out is True
    assert result.fec_against_original.timeout_policy == TimeoutPolicy.STRICT
    # Validator must NOT allow PASS + timed_out.
    issues = validate_stage_result(result.stage_result)
    assert all(i.code != "TIMEOUT_BUT_PASS" for i in issues)


def test_s1_fec_gate_engine_exception_surfaces_as_error():
    """Defensive test: an unexpected FEC engine exception MUST NOT crash the
    gate. Surface StageStatus.ERROR with the error recorded — never PASS."""
    from agents.stage1_healing.stage1_orchestrator import apply_fec_gate_against_original

    legacy = _make_legacy_result(original=_BUGGY_RTL, final=_HEALED_RTL_EQUIV)

    def _broken_runner(**kw):
        raise RuntimeError("yosys binary disappeared")

    result = apply_fec_gate_against_original(legacy, fec_runner=_broken_runner)

    assert result.stage_result.status == StageStatus.ERROR
    assert result.stage_result.verdict == Verdict.ERROR
    assert result.stage_result.claim_strength == ClaimStrength.ERROR
    assert "yosys binary disappeared" in (result.stage_result.errors[0] if result.stage_result.errors else "")


def test_s1_fec_gate_typed_result_json_roundtrips(tmp_path: Path):
    """The typed StageResult attached to a Stage1Result must serialize and
    round-trip clean through the contract layer's JSON I/O — this is what
    the canonical bundle / dashboard will consume."""
    from agents.stage1_healing.stage1_orchestrator import apply_fec_gate_against_original

    legacy = _make_legacy_result(original=_BUGGY_RTL, final=_HEALED_RTL_EQUIV)

    def _stub_runner(**kw):
        return _StubFECResult(
            status_value="equivalent",
            message="proven",
            runtime_seconds=0.1,
        )

    result = apply_fec_gate_against_original(legacy, fec_runner=_stub_runner)
    out = tmp_path / "stage1.json"
    write_json(result.stage_result, out)
    rt = StageResult.from_dict(read_json(out))  # type: ignore[arg-type]
    assert rt == result.stage_result
    assert rt.verdict == Verdict.EQUIVALENT
