"""
shared/types.py — typed cross-stage contracts for the RTL-AUTOPILOT pipeline.

This module defines the *type-level scaffolding* every old pipeline stage
(Stage 1 / 2 / 3 / Timing / Stage 4 / Orchestrator / FEC gate) will report
results through, once each stage's `<task>_contract_migration` task lands.

This module is intentionally **passive**:

- It introduces zero new behaviour.
- It does NOT import any stage code.
- It does NOT modify `shared/formal_equivalence.py` (the proof engine
  remains the single source of truth on verdicts).
- It is JSON-serializable end-to-end so a future bundle / dashboard / KG
  layer can persist any pipeline run without further glue.

Core law preserved by every type here:

  - false EQUIVALENT is fatal
  - UNDETERMINED is acceptable
  - compile-clean is not success
  - AI suggestions are not trusted until proof-gated
  - no stage may claim success without typed result + evidence artifact

See docs/PIPELINE_CONTRACTS.md and
runs/pipeline_contract_lock/artifacts/current_contract_inventory.md.
"""
from __future__ import annotations

import dataclasses
import datetime as _dt
import enum
import hashlib
import json
import os
from dataclasses import dataclass, field, fields, is_dataclass
from pathlib import Path
from typing import (
    Any,
    Callable,
    Dict,
    Iterable,
    List,
    Mapping,
    Optional,
    Type,
    TypeVar,
    Union,
)


# =============================================================================
# Enums
# =============================================================================


class Verdict(str, enum.Enum):
    """Proof-level outcome of a verification primitive (FEC, FV, sim-vs-spec).

    Mirrors `shared.formal_equivalence.FECStatus` minus SKIPPED (which is a
    runner-level state expressed via `StageStatus.SKIPPED`). A false
    `EQUIVALENT` is fatal — bias toward `UNDETERMINED` when uncertain.
    """

    EQUIVALENT = "EQUIVALENT"
    NOT_EQUIVALENT = "NOT_EQUIVALENT"
    UNDETERMINED = "UNDETERMINED"
    ERROR = "ERROR"


class StageStatus(str, enum.Enum):
    """Runner-level status of a single stage invocation.

    Separate from `Verdict`: a stage can `PASS` (tool ran cleanly) yet hold
    `Verdict.UNDETERMINED` (proof inconclusive). The orchestrator must
    treat `PASS + UNDETERMINED` as not-product-ready unless the stage's
    contract permits an undetermined verdict.
    """

    PASS = "PASS"
    FAIL = "FAIL"
    UNDETERMINED = "UNDETERMINED"
    ERROR = "ERROR"
    SKIPPED = "SKIPPED"


class StageName(str, enum.Enum):
    """Canonical stage identifiers used across the pipeline."""

    STAGE_1 = "STAGE_1"
    STAGE_2 = "STAGE_2"
    STAGE_3 = "STAGE_3"
    STAGE_4 = "STAGE_4"
    ORCHESTRATOR = "ORCHESTRATOR"
    FEC = "FEC"
    FV = "FV"
    SIM = "SIM"
    FRONTEND = "FRONTEND"
    REPAIR = "REPAIR"
    MEMORY = "MEMORY"


class EvidenceKind(str, enum.Enum):
    """Type of artifact backing a stage claim. UNKNOWN is allowed but
    SHOULD be replaced with a concrete kind before a run is published."""

    COMPILE = "COMPILE"
    SIMULATION = "SIMULATION"
    FEC = "FEC"
    FV = "FV"
    DRC = "DRC"
    LVS = "LVS"
    COVERAGE = "COVERAGE"
    COUNTEREXAMPLE = "COUNTEREXAMPLE"
    LOG = "LOG"
    ARTIFACT = "ARTIFACT"
    WAIVER = "WAIVER"
    UNKNOWN = "UNKNOWN"


class RiskLevel(str, enum.Enum):
    """Shared (cross-stage) risk grading. Distinct from any stage-local
    `RiskLevel` in legacy modules; importers must not confuse the two."""

    LOW = "LOW"
    MEDIUM = "MEDIUM"
    HIGH = "HIGH"
    FATAL = "FATAL"


class ClaimStrength(str, enum.Enum):
    """Tier of evidence behind a claim. Maps to the language tiers in
    docs/CLAIM_BOUNDARY_STANDARD.md."""

    PROVEN = "PROVEN"                   # unbounded proof primitive closed
    COUNTEREXAMPLE = "COUNTEREXAMPLE"   # concrete divergence demonstrated
    INCONCLUSIVE = "INCONCLUSIVE"       # bounded/UNDETERMINED — preferred over over-claim
    UNSUPPORTED = "UNSUPPORTED"         # no evidence at all
    ERROR = "ERROR"


class TimeoutPolicy(str, enum.Enum):
    """How a stage MUST respond when wall-clock budget is exceeded."""

    STRICT = "STRICT"                   # exceeding budget => UNDETERMINED, never EQUIVALENT
    BEST_EFFORT = "BEST_EFFORT"
    NOT_APPLICABLE = "NOT_APPLICABLE"


# =============================================================================
# Type aliases & helpers
# =============================================================================


JsonValue = Union[None, bool, int, float, str, List["JsonValue"], Dict[str, "JsonValue"]]
T = TypeVar("T")


def _enum_to_value(x: Any) -> Any:
    return x.value if isinstance(x, enum.Enum) else x


def to_json_dict(obj: Any) -> JsonValue:
    """Recursively convert a dataclass / enum / mapping / iterable into a
    JSON-serializable structure. Pure conversion — no I/O.
    """
    if obj is None or isinstance(obj, (bool, int, float, str)):
        return obj
    if isinstance(obj, enum.Enum):
        return obj.value
    if isinstance(obj, Path):
        return str(obj)
    if isinstance(obj, (_dt.datetime, _dt.date)):
        return obj.isoformat()
    if is_dataclass(obj):
        result: Dict[str, JsonValue] = {}
        for f in fields(obj):
            result[f.name] = to_json_dict(getattr(obj, f.name))
        return result
    if isinstance(obj, Mapping):
        return {str(k): to_json_dict(v) for k, v in obj.items()}
    if isinstance(obj, (list, tuple, set)):
        return [to_json_dict(v) for v in obj]
    # Best-effort fallback for objects with __dict__ — never raise.
    return str(obj)


def write_json(obj: Any, path: Union[str, os.PathLike], *, indent: int = 2) -> Path:
    """Serialize `obj` to `path` (parents created). Returns the resolved Path."""
    p = Path(path)
    p.parent.mkdir(parents=True, exist_ok=True)
    p.write_text(json.dumps(to_json_dict(obj), indent=indent, sort_keys=True))
    return p


def read_json(path: Union[str, os.PathLike]) -> JsonValue:
    """Read a JSON file produced by `write_json`. No schema validation —
    typed reconstruction is the caller's responsibility via `*.from_dict`.
    """
    return json.loads(Path(path).read_text())


def _coerce_enum(enum_cls: Type[enum.Enum], value: Any) -> enum.Enum:
    if isinstance(value, enum_cls):
        return value
    if isinstance(value, str):
        return enum_cls(value)
    raise TypeError(f"cannot coerce {value!r} into {enum_cls.__name__}")


def file_sha256(path: Union[str, os.PathLike], *, chunk: int = 1 << 16) -> str:
    """SHA256 of a file as a lowercase hex digest. Convenience for
    `EvidenceArtifact.sha256` population by stage runners."""
    h = hashlib.sha256()
    with open(path, "rb") as fh:
        while True:
            block = fh.read(chunk)
            if not block:
                break
            h.update(block)
    return h.hexdigest()


# =============================================================================
# Evidence + counterexample
# =============================================================================


@dataclass
class EvidenceArtifact:
    """A file (log, netlist, GDS, waveform, FEC trace, ...) backing a claim.

    `required=True` marks the artifact as gating — a stage cannot claim
    PASS without it. `exists` is set by the stage at write time. `sha256`
    is optional but strongly encouraged for reproducibility audits.
    """

    kind: EvidenceKind = EvidenceKind.UNKNOWN
    path: str = ""
    description: str = ""
    required: bool = False
    exists: bool = False
    sha256: Optional[str] = None
    metadata: Dict[str, Any] = field(default_factory=dict)

    @classmethod
    def from_dict(cls, d: Mapping[str, Any]) -> "EvidenceArtifact":
        return cls(
            kind=_coerce_enum(EvidenceKind, d.get("kind", EvidenceKind.UNKNOWN.value)),
            path=str(d.get("path", "")),
            description=str(d.get("description", "")),
            required=bool(d.get("required", False)),
            exists=bool(d.get("exists", False)),
            sha256=d.get("sha256"),
            metadata=dict(d.get("metadata") or {}),
        )


@dataclass
class CounterexampleRef:
    """Reference to a concrete counterexample (input assignment that
    distinguishes gold vs gate). `exists=False` means no counterexample
    is associated — common for EQUIVALENT, UNDETERMINED, or ERROR."""

    exists: bool = False
    path: Optional[str] = None
    cycle: Optional[int] = None
    signal_count: Optional[int] = None
    summary: Optional[str] = None
    raw_path: Optional[str] = None
    metadata: Dict[str, Any] = field(default_factory=dict)

    @classmethod
    def from_dict(cls, d: Mapping[str, Any]) -> "CounterexampleRef":
        return cls(
            exists=bool(d.get("exists", False)),
            path=d.get("path"),
            cycle=d.get("cycle"),
            signal_count=d.get("signal_count"),
            summary=d.get("summary"),
            raw_path=d.get("raw_path"),
            metadata=dict(d.get("metadata") or {}),
        )


# =============================================================================
# Stage IO
# =============================================================================


@dataclass
class StageInput:
    """Typed input bundle handed to a stage.

    `config` is intentionally a free-form dict — stages will tighten this
    to per-stage typed configs as each stage migrates. `run_id` is the
    single thread that joins every artifact in a pipeline run.
    """

    stage: StageName = StageName.ORCHESTRATOR
    repo_root: str = ""
    input_files: List[str] = field(default_factory=list)
    module: Optional[str] = None
    top_module: Optional[str] = None
    config: Dict[str, Any] = field(default_factory=dict)
    run_id: str = ""
    artifacts_dir: str = ""

    @classmethod
    def from_dict(cls, d: Mapping[str, Any]) -> "StageInput":
        return cls(
            stage=_coerce_enum(StageName, d.get("stage", StageName.ORCHESTRATOR.value)),
            repo_root=str(d.get("repo_root", "")),
            input_files=list(d.get("input_files") or []),
            module=d.get("module"),
            top_module=d.get("top_module"),
            config=dict(d.get("config") or {}),
            run_id=str(d.get("run_id", "")),
            artifacts_dir=str(d.get("artifacts_dir", "")),
        )


@dataclass
class StageResult:
    """Typed output bundle from a stage invocation.

    Invariants enforced by `validate_stage_result`:

      - if `status == StageStatus.PASS`, then `claim_strength` must NOT
        be UNSUPPORTED.
      - if `verdict == Verdict.EQUIVALENT`, then there must be at least
        one `EvidenceKind.FEC` evidence artifact (this is the core
        anti-false-EQUIVALENT guard at the type level).
      - if `timed_out` is True, then `status` must be UNDETERMINED or
        ERROR — never PASS.
    """

    stage: StageName = StageName.ORCHESTRATOR
    status: StageStatus = StageStatus.UNDETERMINED
    verdict: Optional[Verdict] = None
    claim_strength: ClaimStrength = ClaimStrength.UNSUPPORTED
    message: str = ""
    started_at: Optional[str] = None      # ISO8601
    finished_at: Optional[str] = None     # ISO8601
    runtime_seconds: Optional[float] = None
    timed_out: bool = False
    timeout_seconds: Optional[float] = None
    evidence: List[EvidenceArtifact] = field(default_factory=list)
    counterexample: Optional[CounterexampleRef] = None
    metrics: Dict[str, Any] = field(default_factory=dict)
    warnings: List[str] = field(default_factory=list)
    errors: List[str] = field(default_factory=list)
    next_recommended_action: Optional[str] = None

    @classmethod
    def from_dict(cls, d: Mapping[str, Any]) -> "StageResult":
        verdict_raw = d.get("verdict")
        cex_raw = d.get("counterexample")
        return cls(
            stage=_coerce_enum(StageName, d.get("stage", StageName.ORCHESTRATOR.value)),
            status=_coerce_enum(StageStatus, d.get("status", StageStatus.UNDETERMINED.value)),
            verdict=_coerce_enum(Verdict, verdict_raw) if verdict_raw is not None else None,
            claim_strength=_coerce_enum(
                ClaimStrength,
                d.get("claim_strength", ClaimStrength.UNSUPPORTED.value),
            ),
            message=str(d.get("message", "")),
            started_at=d.get("started_at"),
            finished_at=d.get("finished_at"),
            runtime_seconds=d.get("runtime_seconds"),
            timed_out=bool(d.get("timed_out", False)),
            timeout_seconds=d.get("timeout_seconds"),
            evidence=[EvidenceArtifact.from_dict(e) for e in (d.get("evidence") or [])],
            counterexample=(
                CounterexampleRef.from_dict(cex_raw) if isinstance(cex_raw, Mapping) else None
            ),
            metrics=dict(d.get("metrics") or {}),
            warnings=list(d.get("warnings") or []),
            errors=list(d.get("errors") or []),
            next_recommended_action=d.get("next_recommended_action"),
        )


# =============================================================================
# FEC gate
# =============================================================================


@dataclass
class FECGateResult:
    """The output of any FEC checkpoint a stage runs.

    A stage SHALL NOT publish its own `StageResult` as PASS based on an
    FEC verdict unless `b9_contract_preserved=True` AND
    `false_equivalent_risk=False`. This is the type-level encoding of
    CLAUDE.md §4 hard rules.
    """

    verdict: Verdict = Verdict.UNDETERMINED
    false_equivalent_risk: bool = True
    equivalent_allowed: bool = False
    counterexample: Optional[CounterexampleRef] = None
    b9_contract_preserved: bool = True
    timeout_seconds: Optional[float] = None
    runtime_seconds: Optional[float] = None
    timed_out: bool = False
    timeout_policy: TimeoutPolicy = TimeoutPolicy.STRICT
    artifacts: List[EvidenceArtifact] = field(default_factory=list)
    message: str = ""
    metrics: Dict[str, Any] = field(default_factory=dict)

    @classmethod
    def from_dict(cls, d: Mapping[str, Any]) -> "FECGateResult":
        cex_raw = d.get("counterexample")
        return cls(
            verdict=_coerce_enum(Verdict, d.get("verdict", Verdict.UNDETERMINED.value)),
            false_equivalent_risk=bool(d.get("false_equivalent_risk", True)),
            equivalent_allowed=bool(d.get("equivalent_allowed", False)),
            counterexample=(
                CounterexampleRef.from_dict(cex_raw) if isinstance(cex_raw, Mapping) else None
            ),
            b9_contract_preserved=bool(d.get("b9_contract_preserved", True)),
            timeout_seconds=d.get("timeout_seconds"),
            runtime_seconds=d.get("runtime_seconds"),
            timed_out=bool(d.get("timed_out", False)),
            timeout_policy=_coerce_enum(
                TimeoutPolicy,
                d.get("timeout_policy", TimeoutPolicy.STRICT.value),
            ),
            artifacts=[EvidenceArtifact.from_dict(a) for a in (d.get("artifacts") or [])],
            message=str(d.get("message", "")),
            metrics=dict(d.get("metrics") or {}),
        )


# =============================================================================
# Pipeline aggregate
# =============================================================================


@dataclass
class ClaimBoundary:
    """Per-run claim boundary, per docs/CLAIM_BOUNDARY_STANDARD.md."""

    allowed_claims: List[str] = field(default_factory=list)
    forbidden_claims: List[str] = field(default_factory=list)
    unknowns: List[str] = field(default_factory=list)
    limitations: List[str] = field(default_factory=list)

    @classmethod
    def from_dict(cls, d: Mapping[str, Any]) -> "ClaimBoundary":
        return cls(
            allowed_claims=list(d.get("allowed_claims") or []),
            forbidden_claims=list(d.get("forbidden_claims") or []),
            unknowns=list(d.get("unknowns") or []),
            limitations=list(d.get("limitations") or []),
        )


@dataclass
class Budget:
    """Run budget envelope. `fail_closed_on_budget_exhaustion=True` means
    a run that exhausts its budget MUST surface UNDETERMINED, never PASS.
    """

    max_runtime_seconds: Optional[float] = None
    max_llm_calls: Optional[int] = None
    max_repair_attempts: Optional[int] = None
    max_stage_retries: Optional[int] = None
    fail_closed_on_budget_exhaustion: bool = True

    @classmethod
    def from_dict(cls, d: Mapping[str, Any]) -> "Budget":
        return cls(
            max_runtime_seconds=d.get("max_runtime_seconds"),
            max_llm_calls=d.get("max_llm_calls"),
            max_repair_attempts=d.get("max_repair_attempts"),
            max_stage_retries=d.get("max_stage_retries"),
            fail_closed_on_budget_exhaustion=bool(
                d.get("fail_closed_on_budget_exhaustion", True)
            ),
        )


@dataclass
class ResumeState:
    """Snapshot enough to resume a pipeline run from its last checkpoint.

    A future orchestrator task (`orchestrator_budget_resume`) will populate
    this. Today no stage writes it. Tracked here so consumers (dashboard,
    bundle) can rely on the shape ahead of implementation.
    """

    run_id: str = ""
    completed_stages: List[StageName] = field(default_factory=list)
    current_stage: Optional[StageName] = None
    artifacts_dir: str = ""
    checkpoint_path: Optional[str] = None
    can_resume: bool = False
    reason_if_not: Optional[str] = None

    @classmethod
    def from_dict(cls, d: Mapping[str, Any]) -> "ResumeState":
        return cls(
            run_id=str(d.get("run_id", "")),
            completed_stages=[
                _coerce_enum(StageName, s) for s in (d.get("completed_stages") or [])
            ],
            current_stage=(
                _coerce_enum(StageName, d["current_stage"]) if d.get("current_stage") else None
            ),
            artifacts_dir=str(d.get("artifacts_dir", "")),
            checkpoint_path=d.get("checkpoint_path"),
            can_resume=bool(d.get("can_resume", False)),
            reason_if_not=d.get("reason_if_not"),
        )


@dataclass
class PipelineRunResult:
    """Top-level aggregate of a pipeline run.

    `product_ready` is the single field a user-facing surface (CLI,
    dashboard, GitHub Action) MUST consult. It defaults to False — a run
    is not product-ready unless every required gate set it explicitly.
    """

    run_id: str = ""
    status: StageStatus = StageStatus.UNDETERMINED
    stages: List[StageResult] = field(default_factory=list)
    final_verdict: Optional[Verdict] = None
    product_ready: bool = False
    claim_boundaries: ClaimBoundary = field(default_factory=ClaimBoundary)
    artifacts: List[EvidenceArtifact] = field(default_factory=list)
    metrics: Dict[str, Any] = field(default_factory=dict)
    next_recommended_action: Optional[str] = None
    budget: Optional[Budget] = None
    resume_state: Optional[ResumeState] = None

    @classmethod
    def from_dict(cls, d: Mapping[str, Any]) -> "PipelineRunResult":
        return cls(
            run_id=str(d.get("run_id", "")),
            status=_coerce_enum(StageStatus, d.get("status", StageStatus.UNDETERMINED.value)),
            stages=[StageResult.from_dict(s) for s in (d.get("stages") or [])],
            final_verdict=(
                _coerce_enum(Verdict, d["final_verdict"]) if d.get("final_verdict") else None
            ),
            product_ready=bool(d.get("product_ready", False)),
            claim_boundaries=ClaimBoundary.from_dict(d.get("claim_boundaries") or {}),
            artifacts=[EvidenceArtifact.from_dict(a) for a in (d.get("artifacts") or [])],
            metrics=dict(d.get("metrics") or {}),
            next_recommended_action=d.get("next_recommended_action"),
            budget=(Budget.from_dict(d["budget"]) if isinstance(d.get("budget"), Mapping) else None),
            resume_state=(
                ResumeState.from_dict(d["resume_state"])
                if isinstance(d.get("resume_state"), Mapping)
                else None
            ),
        )


# =============================================================================
# Validation
# =============================================================================


@dataclass
class ValidationIssue:
    """A single contract violation surfaced by `validate_stage_result`."""

    code: str
    message: str
    risk: RiskLevel = RiskLevel.MEDIUM


def validate_stage_result(result: StageResult) -> List[ValidationIssue]:
    """Return the list of contract violations on `result`. Empty list means
    the result is internally consistent. This is intentionally a *pure*
    function — it does not touch the filesystem.

    Encodes the core anti-false-EQUIVALENT and anti-over-claim invariants
    from CLAUDE.md §4.
    """

    issues: List[ValidationIssue] = []

    if result.status == StageStatus.PASS and result.claim_strength == ClaimStrength.UNSUPPORTED:
        issues.append(
            ValidationIssue(
                code="PASS_WITHOUT_EVIDENCE",
                message="status=PASS requires claim_strength != UNSUPPORTED",
                risk=RiskLevel.HIGH,
            )
        )

    if result.verdict == Verdict.EQUIVALENT:
        has_fec_evidence = any(e.kind == EvidenceKind.FEC for e in result.evidence)
        if not has_fec_evidence:
            issues.append(
                ValidationIssue(
                    code="EQUIVALENT_WITHOUT_FEC_EVIDENCE",
                    message=(
                        "verdict=EQUIVALENT requires at least one EvidenceArtifact "
                        "with kind=FEC. false-EQUIVALENT is fatal — bias to UNDETERMINED."
                    ),
                    risk=RiskLevel.FATAL,
                )
            )

    if result.timed_out and result.status == StageStatus.PASS:
        issues.append(
            ValidationIssue(
                code="TIMEOUT_BUT_PASS",
                message="timed_out=True is incompatible with status=PASS",
                risk=RiskLevel.HIGH,
            )
        )

    if result.verdict == Verdict.NOT_EQUIVALENT and result.counterexample is None:
        issues.append(
            ValidationIssue(
                code="NOT_EQUIVALENT_WITHOUT_CEX",
                message=(
                    "verdict=NOT_EQUIVALENT should carry a CounterexampleRef "
                    "(set exists=False if you genuinely have none)"
                ),
                risk=RiskLevel.MEDIUM,
            )
        )

    for ev in result.evidence:
        if ev.required and not ev.exists:
            issues.append(
                ValidationIssue(
                    code="REQUIRED_EVIDENCE_MISSING",
                    message=f"required evidence missing: kind={ev.kind.value} path={ev.path!r}",
                    risk=RiskLevel.HIGH,
                )
            )

    return issues


# =============================================================================
# Public exports
# =============================================================================


__all__ = [
    # enums
    "Verdict",
    "StageStatus",
    "StageName",
    "EvidenceKind",
    "RiskLevel",
    "ClaimStrength",
    "TimeoutPolicy",
    # dataclasses
    "EvidenceArtifact",
    "CounterexampleRef",
    "StageInput",
    "StageResult",
    "FECGateResult",
    "ClaimBoundary",
    "Budget",
    "ResumeState",
    "PipelineRunResult",
    "ValidationIssue",
    # helpers
    "to_json_dict",
    "write_json",
    "read_json",
    "file_sha256",
    "validate_stage_result",
    # type aliases
    "JsonValue",
]
