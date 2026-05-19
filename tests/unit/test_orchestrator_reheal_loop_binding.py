"""tests/unit/test_orchestrator_reheal_loop_binding.py — orchestrator
re-heal-loop typed FEC-gate binding (orchestrator_reheal_loop_typed_binding).

Anchored in:

- runs/orchestrator_s1_typed_binding/RESULTS.md (the prior task that wired
  the gate at the INITIAL Stage 1 entry only)
- runs/orchestrator_s1_typed_binding/artifacts/claim_boundaries.md
  (explicitly carries forward "outer re-heal loop is NOT yet gated" as
  the open soundness gap)
- runs/orchestrator_reheal_loop_typed_binding/artifacts/reheal_loop_flow_audit.md
  (the audit of the bypass this task closes)
- shared/types.py (StageResult / StageStatus / Verdict / PipelineRunResult — locked)
- orchestrator/pipeline_orchestrator.py (modified by this task)

Contract under test:

  After Stage 1 runs in the orchestrator — INITIAL invocation OR any
  outer-loop re-heal — the orchestrator MUST:

    1. Invoke `apply_fec_gate_against_original` (the typed FEC gate)
       BEFORE re-entering Stage 2.
    2. Increment `result.stage1_gate_invocation_count` by 1 per gate
       invocation; append the typed `StageResult` to
       `result.stages_typed`. After the run, the count MUST equal the
       length of `stages_typed`.
    3. Gate Stage 2 (re-)entry on
       `stage_result.status == StageStatus.PASS`. Any other value
       (FAIL / UNDETERMINED / ERROR / SKIPPED / timed_out) MUST stop
       the outer loop and return early with `product_ready=False`.
    4. ROLL BACK on a non-PASS re-heal: do NOT advance `current_path`
       to the unsafe re-healed RTL. The last RTL that closed
       EQUIVALENT against the user's original RTL stays as
       `current_path`.
    5. NEVER consult the legacy `Stage1Result.success` field for the
       gate decision (re-affirms the prior task's contract on the
       re-heal path).

The tests are *structural* — they stub Foundation, Stage 1, Stage 2,
Stage 3, and the orchestrator's `_quick_verify` so each test isolates
the orchestrator's binding logic. The gate itself (and the underlying
FEC engine) is fully covered by `tests/unit/test_pipeline_contracts.py`,
`tests/unit/test_orchestrator_s1_binding.py`, and the FEC test suite.
"""
from __future__ import annotations

from pathlib import Path
from typing import Any, List, Optional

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
# Fixture RTL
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


# ─────────────────────────────────────────────────────────────────────────────
# Stubs for Foundation + every stage we don't want to drive
# ─────────────────────────────────────────────────────────────────────────────


class _FakeDB:
    """Minimal stand-in for `UnifiedDatabase`."""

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
    """Always-modifying Stage 1 stub — every call returns a NEW
    Stage1Result whose `final_code != original_code`. Each new
    Stage1Result is a fresh object so `prev_stage1_ref is result.stage1`
    is False after a re-heal call (the audit's E1 silent-failure
    detection relies on identity)."""

    invocations = 0

    def __init__(self, *a, **k):
        pass

    def run(self, design_path, unified_db=None, **kwargs):
        _FakeStage1Orchestrator.invocations += 1
        original = (
            Path(design_path).read_text()
            if Path(design_path).is_file()
            else _ORIGINAL_RTL
        )
        return Stage1Result(
            success=True,
            original_code=original,
            final_code=_HEALED_RTL_EQUIV,
        )


class _SilentlyFailingStage1Orchestrator:
    """Stage 1 stub whose first call succeeds and whose second call
    raises an exception. Mirrors the silent-failure path inside
    `_run_stage1`'s try/except — `result.stage1` keeps its prior value
    on the second call. This is the audit's E1 edge case."""

    invocations = 0

    def __init__(self, *a, **k):
        pass

    def run(self, design_path, unified_db=None, **kwargs):
        _SilentlyFailingStage1Orchestrator.invocations += 1
        if _SilentlyFailingStage1Orchestrator.invocations == 1:
            return Stage1Result(
                success=True,
                original_code=_ORIGINAL_RTL,
                final_code=_HEALED_RTL_EQUIV,
            )
        raise RuntimeError("simulated re-heal failure")


class _Stage2Spy:
    invocations: List[Any] = []

    def __init__(self, *a, **k):
        pass

    def run(self, *a, **k):
        _Stage2Spy.invocations.append(("run", a, k))

        class _S2R:
            summary = "stub-stage2"
            coverage = None
            coverage_score = 1.0
            testbench_code = ""
            success = True
        return _S2R()


class _BrokenStage3Stub:
    """Stage 3 stub returning 'optimized' RTL that will trip
    _quick_verify (we monkeypatch _quick_verify to always FAIL, so the
    actual content is irrelevant — we just need a non-empty
    `optimized_code` so the re-verify branch fires)."""

    invocations = 0

    def __init__(self, *a, **k):
        pass

    def run(self, *a, **k):
        _BrokenStage3Stub.invocations += 1

        class _S3R:
            summary = "stub-stage3-broken"
            compile_ok = True
            optimized_code = "/* deliberately broken */ module tiny; endmodule"
            power = None
            area = None
            synth_before = None
            project_files = {}
        return _S3R()


class _CleanStage3Stub:
    """Stage 3 stub returning 'optimized' RTL that _quick_verify accepts.
    Used for the PASS-only path test where no re-heal is triggered."""

    invocations = 0

    def __init__(self, *a, **k):
        pass

    def run(self, *a, **k):
        _CleanStage3Stub.invocations += 1

        class _S3R:
            summary = "stub-stage3-clean"
            compile_ok = True
            optimized_code = _HEALED_RTL_EQUIV
            power = None
            area = None
            synth_before = None
            project_files = {"tiny.v": _HEALED_RTL_EQUIV}
        return _S3R()


# ─────────────────────────────────────────────────────────────────────────────
# Pytest fixtures
# ─────────────────────────────────────────────────────────────────────────────


@pytest.fixture(autouse=True)
def _reset_spies():
    _Stage2Spy.invocations.clear()
    _FakeStage1Orchestrator.invocations = 0
    _SilentlyFailingStage1Orchestrator.invocations = 0
    _BrokenStage3Stub.invocations = 0
    _CleanStage3Stub.invocations = 0
    yield


def _patched(monkeypatch, *, stage1_cls=_FakeStage1Orchestrator,
             stage3_cls=_BrokenStage3Stub,
             quick_verify_compile_ok: bool = False):
    """Set up the standard monkey-patches: Foundation + Stage 1/2/3
    stubs + `_quick_verify` returning the requested compile_ok value."""

    monkeypatch.setattr(po, "build_foundation", lambda *a, **k: _FakeDB())
    monkeypatch.setattr(po, "Stage1Orchestrator", stage1_cls)
    monkeypatch.setattr(po, "Stage2Orchestrator", _Stage2Spy)
    monkeypatch.setattr(po, "Stage3Orchestrator", stage3_cls)
    # Defang Timing + Stage 4 — on machines with Docker + OpenROAD
    # available, the default paths would launch real synth/STA
    # containers and stall for minutes. This binding suite is about
    # the re-heal loop's typed gate invocation count, not Stage 4.
    monkeypatch.setattr(po.PipelineOrchestrator, "_run_timing",
                        lambda *a, **k: None)
    monkeypatch.setattr(po.PipelineOrchestrator, "_run_stage4",
                        lambda *a, **k: None)

    def _quick_verify(self, design_path, unified_db):
        return {
            "compile_ok": quick_verify_compile_ok,
            "coverage": 0.0,
            "errors": [] if quick_verify_compile_ok else ["stub failure"],
        }

    monkeypatch.setattr(po.PipelineOrchestrator, "_quick_verify", _quick_verify)


def _typed(
    status: StageStatus,
    verdict: Optional[Verdict],
    *,
    timed_out: bool = False,
    with_fec_evidence: bool = True,
    with_cex: bool = False,
) -> StageResult:
    """Build a StageResult shaped like the FEC gate would emit."""
    claim_strength = {
        StageStatus.PASS: ClaimStrength.PROVEN,
        StageStatus.FAIL: ClaimStrength.COUNTEREXAMPLE,
        StageStatus.UNDETERMINED: ClaimStrength.INCONCLUSIVE,
        StageStatus.ERROR: ClaimStrength.ERROR,
    }[status]
    evidence: list[EvidenceArtifact] = []
    if with_fec_evidence and verdict == Verdict.EQUIVALENT:
        evidence.append(EvidenceArtifact(
            kind=EvidenceKind.FEC,
            path=f"stage1/fec.equivalent.log",
            description="stub fec evidence",
        ))
    elif with_fec_evidence and verdict == Verdict.NOT_EQUIVALENT:
        evidence.append(EvidenceArtifact(
            kind=EvidenceKind.COUNTEREXAMPLE,
            path=f"stage1/fec.neq.log",
            description="stub cex evidence",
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


def _sequenced_gate(*sequence: StageResult):
    """Build a `stage1_fec_gate` stub that returns `sequence[i]` on
    invocation i (clamped to the last element). Mirrors the helper's
    rollback contract on NEQ. Tracks invocations + the fresh-typed
    each call returned, so tests can introspect per-invocation
    behavior."""

    state = {"i": 0, "invocations": 0, "last_typed_per_call": []}

    def _gate(legacy: Stage1Result, **kwargs):
        idx = min(state["i"], len(sequence) - 1)
        # IMPORTANT: each invocation must publish a FRESH StageResult
        # (the orchestrator mutates `metrics["gate_label"]` and
        # `metrics["gate_invocation_index"]`, so reusing the same
        # object across invocations would interleave annotations).
        src = sequence[idx]
        fresh = StageResult(
            stage=src.stage,
            status=src.status,
            verdict=src.verdict,
            claim_strength=src.claim_strength,
            message=src.message,
            timed_out=src.timed_out,
            timeout_seconds=src.timeout_seconds,
            evidence=list(src.evidence),
            counterexample=src.counterexample,
            metrics=dict(src.metrics or {}),
            warnings=list(src.warnings),
            errors=list(src.errors),
        )
        legacy.stage_result = fresh
        if fresh.verdict == Verdict.NOT_EQUIVALENT:
            legacy.final_code = legacy.original_code
            legacy.modified_files = {}
        state["i"] += 1
        state["invocations"] += 1
        state["last_typed_per_call"].append(fresh)
        return legacy

    _gate.state = state  # type: ignore[attr-defined]
    return _gate


@pytest.fixture
def rtl_path(tmp_path):
    p = tmp_path / "tiny.v"
    p.write_text(_ORIGINAL_RTL)
    return p


# ─────────────────────────────────────────────────────────────────────────────
# REQUIRED tests — one per prompt §"Required tests"
# ─────────────────────────────────────────────────────────────────────────────


def test_initial_pass_advances_to_stage2_no_reheal(monkeypatch, rtl_path):
    """REQUIRED #1 (initial). Initial PASS + clean Stage 3 → Stage 2
    runs ONCE; no re-heal triggered; gate fires exactly once."""
    _patched(monkeypatch, stage3_cls=_CleanStage3Stub,
             quick_verify_compile_ok=True)
    gate = _sequenced_gate(_typed(StageStatus.PASS, Verdict.EQUIVALENT))

    orch = po.PipelineOrchestrator(verbose=False, stage1_fec_gate=gate)
    result = orch.run(rtl_path, max_outer_loops=2)

    assert gate.state["invocations"] == 1
    assert result.stage1_gate_invocation_count == 1
    assert len(result.stages_typed) == 1
    assert len(_Stage2Spy.invocations) == 1
    prr = result.pipeline_run_result
    assert prr is not None
    assert prr.stages[0].verdict == Verdict.EQUIVALENT
    assert prr.stages[0].metrics.get("gate_label") == "initial"


def test_initial_neq_short_circuits(monkeypatch, rtl_path):
    """REQUIRED #2 (initial). NOT_EQUIVALENT on initial entry → Stage 2
    NEVER invoked, no re-heal even attempted, count == 1."""
    _patched(monkeypatch)
    gate = _sequenced_gate(
        _typed(StageStatus.FAIL, Verdict.NOT_EQUIVALENT, with_cex=True))

    orch = po.PipelineOrchestrator(verbose=False, stage1_fec_gate=gate)
    result = orch.run(rtl_path, max_outer_loops=3)

    assert gate.state["invocations"] == 1
    assert result.stage1_gate_invocation_count == 1
    assert result.stage1_gate_short_circuit_count == 1
    assert not _Stage2Spy.invocations
    prr = result.pipeline_run_result
    assert prr.final_verdict == Verdict.NOT_EQUIVALENT
    assert prr.product_ready is False


def test_reheal_neq_halts_outer_loop(monkeypatch, rtl_path):
    """REQUIRED #3. Initial PASS → Stage 2/3 runs → Stage 3 broke
    compile → re-heal → re-heal gate returns NEQ → outer loop halts;
    Stage 2 is NOT invoked a second time. Gate fires twice; the second
    invocation's typed result is in stages_typed[1]."""
    _patched(monkeypatch)
    gate = _sequenced_gate(
        _typed(StageStatus.PASS, Verdict.EQUIVALENT),
        _typed(StageStatus.FAIL, Verdict.NOT_EQUIVALENT, with_cex=True),
    )

    orch = po.PipelineOrchestrator(verbose=False, stage1_fec_gate=gate)
    result = orch.run(rtl_path, max_outer_loops=3)

    # Initial Stage 2 fires once; re-heal NEQ blocks re-entry → still 1.
    assert len(_Stage2Spy.invocations) == 1
    assert gate.state["invocations"] == 2
    assert result.stage1_gate_invocation_count == 2
    assert result.stage1_gate_short_circuit_count == 1
    assert len(result.stages_typed) == 2
    assert result.stages_typed[0].status == StageStatus.PASS
    assert result.stages_typed[0].metrics.get("gate_label") == "initial"
    assert result.stages_typed[1].status == StageStatus.FAIL
    assert result.stages_typed[1].verdict == Verdict.NOT_EQUIVALENT
    assert result.stages_typed[1].metrics.get("gate_label") == "reheal_iter_1"
    prr = result.pipeline_run_result
    assert prr is not None
    assert prr.product_ready is False
    assert prr.final_verdict == Verdict.NOT_EQUIVALENT


def test_reheal_undetermined_fails_closed(monkeypatch, rtl_path):
    """REQUIRED #4. Initial PASS → re-heal returns UNDETERMINED →
    orchestrator MUST NOT advance. fail closed."""
    _patched(monkeypatch)
    gate = _sequenced_gate(
        _typed(StageStatus.PASS, Verdict.EQUIVALENT),
        _typed(StageStatus.UNDETERMINED, Verdict.UNDETERMINED,
               with_fec_evidence=False),
    )

    orch = po.PipelineOrchestrator(verbose=False, stage1_fec_gate=gate)
    result = orch.run(rtl_path, max_outer_loops=3)

    assert len(_Stage2Spy.invocations) == 1
    assert result.stage1_gate_invocation_count == 2
    assert result.stage1_gate_short_circuit_count == 1
    prr = result.pipeline_run_result
    assert prr.product_ready is False
    assert prr.final_verdict == Verdict.UNDETERMINED


def test_reheal_timeout_propagates(monkeypatch, rtl_path):
    """REQUIRED #5. Initial PASS → re-heal timed out → propagates as
    UNDETERMINED (defensive clamp at the orchestrator boundary even if
    the inner gate leaks a `PASS + timed_out=True`). Loop halts."""
    _patched(monkeypatch)
    # Leaky inner: status=PASS but timed_out=True. The orchestrator's
    # boundary clamp must rewrite this to UNDETERMINED.
    gate = _sequenced_gate(
        _typed(StageStatus.PASS, Verdict.EQUIVALENT),
        _typed(StageStatus.PASS, Verdict.EQUIVALENT, timed_out=True),
    )

    orch = po.PipelineOrchestrator(verbose=False, stage1_fec_gate=gate)
    result = orch.run(rtl_path, max_outer_loops=3)

    assert len(_Stage2Spy.invocations) == 1
    assert result.stage1_gate_invocation_count == 2
    assert result.stage1_gate_short_circuit_count == 1
    reheal_typed = result.stages_typed[1]
    # Defensive clamp at orchestrator boundary kicks in:
    assert reheal_typed.timed_out is True
    assert reheal_typed.status == StageStatus.UNDETERMINED
    assert reheal_typed.verdict == Verdict.UNDETERMINED
    prr = result.pipeline_run_result
    assert prr.product_ready is False


def test_multiple_retries_preserve_prior_failure_history(monkeypatch, rtl_path):
    """REQUIRED #6. Multiple re-heals → all gate invocations recorded
    in `stages_typed`. A later success does NOT erase the earlier
    failure history. (We exercise this via the silent-failure path:
    initial PASS, re-heal #1 fails silently, loop halts at iter 1; the
    typed history then shows [PASS, ERROR] — both preserved.)"""
    _patched(monkeypatch, stage1_cls=_SilentlyFailingStage1Orchestrator)
    gate = _sequenced_gate(_typed(StageStatus.PASS, Verdict.EQUIVALENT))

    orch = po.PipelineOrchestrator(verbose=False, stage1_fec_gate=gate)
    result = orch.run(rtl_path, max_outer_loops=3)

    # Initial gate fires once (PASS); re-heal silently fails, the
    # orchestrator synthesizes an ERROR typed result and appends to
    # stages_typed without invoking the gate stub again.
    assert gate.state["invocations"] == 1, (
        "gate stub MUST NOT be re-invoked on a silent re-heal failure"
    )
    assert result.stage1_gate_invocation_count == 2
    assert len(result.stages_typed) == 2
    assert result.stages_typed[0].status == StageStatus.PASS
    assert result.stages_typed[1].status == StageStatus.ERROR
    assert result.stages_typed[1].verdict == Verdict.ERROR
    # Earlier PASS history preserved alongside the ERROR.
    assert result.stages_typed[0].verdict == Verdict.EQUIVALENT


def test_artifact_log_propagation_survives_retries(monkeypatch, rtl_path):
    """REQUIRED #7. Across two gate invocations (initial PASS + re-heal
    PASS), each typed StageResult preserves its own evidence list. The
    aggregate `PipelineRunResult.stages` carries BOTH evidence
    artifacts — the second invocation does not stomp the first."""
    _patched(monkeypatch, stage3_cls=_CleanStage3Stub,
             quick_verify_compile_ok=True)
    initial = _typed(StageStatus.PASS, Verdict.EQUIVALENT)
    initial.evidence = [EvidenceArtifact(
        kind=EvidenceKind.FEC, path="initial/fec.log",
        description="initial fec evidence")]
    # Even on the clean-Stage-3 path, no re-heal fires — but the test
    # contract is still: artifacts survive across gate calls. We extend
    # to the re-heal path with a different stage3:
    _patched(monkeypatch)
    reheal_pass = _typed(StageStatus.PASS, Verdict.EQUIVALENT)
    reheal_pass.evidence = [EvidenceArtifact(
        kind=EvidenceKind.FEC, path="reheal_1/fec.log",
        description="reheal 1 fec evidence")]
    initial = _typed(StageStatus.PASS, Verdict.EQUIVALENT)
    initial.evidence = [EvidenceArtifact(
        kind=EvidenceKind.FEC, path="initial/fec.log",
        description="initial fec evidence")]
    gate = _sequenced_gate(initial, reheal_pass)

    orch = po.PipelineOrchestrator(verbose=False, stage1_fec_gate=gate)
    result = orch.run(rtl_path, max_outer_loops=2)

    # Both invocations fired; both typed results carry their own
    # evidence; neither is overwritten.
    assert result.stage1_gate_invocation_count == 2
    assert len(result.stages_typed) == 2
    paths = [
        e.path
        for st in result.stages_typed
        for e in st.evidence
        if e.kind == EvidenceKind.FEC
    ]
    assert "initial/fec.log" in paths
    assert "reheal_1/fec.log" in paths


def test_mutation_neq_never_reaches_stage2_after_reheal(monkeypatch, rtl_path):
    """REQUIRED #8. Mutation-class case: a re-heal that introduces
    behavior change (FEC NEQ) MUST NOT reach Stage 2 on the next
    iteration. We assert Stage 2 invocation count == 1 (the initial
    one) and the final pipeline verdict is NOT_EQUIVALENT."""
    _patched(monkeypatch)
    gate = _sequenced_gate(
        _typed(StageStatus.PASS, Verdict.EQUIVALENT),
        _typed(StageStatus.FAIL, Verdict.NOT_EQUIVALENT, with_cex=True),
    )

    orch = po.PipelineOrchestrator(verbose=False, stage1_fec_gate=gate)
    result = orch.run(rtl_path, max_outer_loops=3)

    assert len(_Stage2Spy.invocations) == 1, (
        "FATAL: Stage 2 re-entered after a NOT_EQUIVALENT re-heal — "
        "this is the exact bypass the binding closes."
    )
    prr = result.pipeline_run_result
    assert prr.final_verdict == Verdict.NOT_EQUIVALENT
    assert prr.product_ready is False
    # Belt-and-braces: stage1.success can be True (compile-clean) yet
    # the gate still blocks. The legacy success field is NOT consulted.
    assert result.stage1.success is True


def test_regression_unsafe_bypass_path_is_closed(monkeypatch, rtl_path):
    """REQUIRED #9 (REGRESSION). Reproduces the previously unsafe
    bypass path documented in
    runs/orchestrator_s1_typed_binding/artifacts/claim_boundaries.md
    "What this task does NOT claim ... outer re-heal loop". Before
    this task, a re-heal that was non-PASS would silently advance to
    Stage 2. This test pins the closed behavior:

      - initial PASS → Stage 2 fires once
      - Stage 3 breaks compile (via the broken stub + failing
        _quick_verify)
      - re-heal returns FEC NOT_EQUIVALENT
      - Stage 2 invocation count MUST stay at 1 (NOT 2)

    Failing this test means the bypass has reopened.
    """
    _patched(monkeypatch)
    gate = _sequenced_gate(
        _typed(StageStatus.PASS, Verdict.EQUIVALENT),
        _typed(StageStatus.FAIL, Verdict.NOT_EQUIVALENT, with_cex=True),
    )

    orch = po.PipelineOrchestrator(verbose=False, stage1_fec_gate=gate)
    result = orch.run(rtl_path, max_outer_loops=4)

    assert len(_Stage2Spy.invocations) == 1
    assert result.stage1_gate_short_circuit_count == 1
    prr = result.pipeline_run_result
    assert prr.product_ready is False, (
        "REGRESSION: orchestrator advanced past a NOT_EQUIVALENT "
        "re-heal — the soundness gate has regressed. See "
        "runs/orchestrator_s1_typed_binding/artifacts/claim_boundaries.md."
    )


# ─────────────────────────────────────────────────────────────────────────────
# Supporting tests — additional coverage
# ─────────────────────────────────────────────────────────────────────────────


def test_count_equals_stages_typed_length(monkeypatch, rtl_path):
    """Across every code path, `stage1_gate_invocation_count` MUST
    equal `len(stages_typed)`. This is an invariant that downstream
    metrics (gate_fire_count_per_run histogram, dashboard, bundle)
    rely on."""
    _patched(monkeypatch)
    gate = _sequenced_gate(
        _typed(StageStatus.PASS, Verdict.EQUIVALENT),
        _typed(StageStatus.PASS, Verdict.EQUIVALENT),
    )

    orch = po.PipelineOrchestrator(verbose=False, stage1_fec_gate=gate)
    result = orch.run(rtl_path, max_outer_loops=2)

    assert result.stage1_gate_invocation_count == len(result.stages_typed)


def test_reheal_compares_against_user_original_not_broken_stage3(
        monkeypatch, rtl_path):
    """The re-heal gate MUST compare against the USER ORIGINAL RTL,
    not the broken Stage 3 output. We verify by capturing what the gate
    sees as `legacy.original_code` on the second invocation."""
    _patched(monkeypatch)

    captured = {"original_codes_seen": []}

    def _capturing_gate(legacy: Stage1Result, **kwargs):
        captured["original_codes_seen"].append(legacy.original_code)
        # Return PASS each time so the loop continues.
        legacy.stage_result = _typed(StageStatus.PASS, Verdict.EQUIVALENT)
        return legacy

    orch = po.PipelineOrchestrator(
        verbose=False, stage1_fec_gate=_capturing_gate)
    orch.run(rtl_path, max_outer_loops=2)

    # Initial call sees user RTL; re-heal call ALSO sees user RTL
    # (the orchestrator overrides legacy.original_code on re-heal).
    assert len(captured["original_codes_seen"]) == 2
    assert captured["original_codes_seen"][0] == _ORIGINAL_RTL
    assert captured["original_codes_seen"][1] == _ORIGINAL_RTL, (
        "re-heal gate MUST compare against the USER ORIGINAL RTL "
        "(audit §6 E7); it appears to have used the broken Stage 3 output"
    )


def test_silent_reheal_failure_is_treated_as_error(monkeypatch, rtl_path):
    """E1 in the audit. If `_run_stage1` raises silently, the
    orchestrator MUST surface a typed ERROR StageResult — never
    recycle the prior PASS verdict."""
    _patched(monkeypatch, stage1_cls=_SilentlyFailingStage1Orchestrator)
    gate = _sequenced_gate(_typed(StageStatus.PASS, Verdict.EQUIVALENT))

    orch = po.PipelineOrchestrator(verbose=False, stage1_fec_gate=gate)
    result = orch.run(rtl_path, max_outer_loops=2)

    assert result.stage1_gate_invocation_count == 2
    assert result.stages_typed[1].status == StageStatus.ERROR
    assert result.stages_typed[1].verdict == Verdict.ERROR
    # Gate stub was NOT re-invoked on the silent failure — the
    # orchestrator synthesized the ERROR result internally.
    assert gate.state["invocations"] == 1


def test_max_outer_loops_one_fires_gate_once(monkeypatch, rtl_path):
    """`max_outer_loops=1` means no re-heal can occur (the
    `outer < max_outer_loops` guard is False on the only iteration).
    Gate fires exactly once."""
    _patched(monkeypatch)
    gate = _sequenced_gate(_typed(StageStatus.PASS, Verdict.EQUIVALENT))

    orch = po.PipelineOrchestrator(verbose=False, stage1_fec_gate=gate)
    result = orch.run(rtl_path, max_outer_loops=1)

    assert result.stage1_gate_invocation_count == 1
    assert len(result.stages_typed) == 1


def test_legacy_success_field_not_consulted_on_reheal(monkeypatch, rtl_path):
    """Re-affirms the prior task's contract on the re-heal path:
    `Stage1Result.success=True` MUST NOT override a typed FAIL on the
    re-heal gate."""
    _patched(monkeypatch)
    # First gate call: PASS. Second: FAIL but legacy.success is still
    # True (the stub Stage 1 always returns success=True).
    gate = _sequenced_gate(
        _typed(StageStatus.PASS, Verdict.EQUIVALENT),
        _typed(StageStatus.FAIL, Verdict.NOT_EQUIVALENT, with_cex=True),
    )

    orch = po.PipelineOrchestrator(verbose=False, stage1_fec_gate=gate)
    result = orch.run(rtl_path, max_outer_loops=2)

    # Re-heal Stage 1 returned success=True (stub always does), but
    # the typed FAIL still blocks Stage 2 re-entry.
    assert result.stage1.success is True
    assert len(_Stage2Spy.invocations) == 1
    prr = result.pipeline_run_result
    assert prr.product_ready is False
