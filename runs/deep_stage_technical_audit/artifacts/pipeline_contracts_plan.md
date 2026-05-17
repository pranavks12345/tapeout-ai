# pipeline_contracts_plan.md

Cross-stage typed contracts for RTL-AUTOPILOT. Companion to [docs/PIPELINE_CONTRACTS_PLAN.md](../../../docs/PIPELINE_CONTRACTS_PLAN.md), [docs/RTL_TO_GDSII_PIPELINE.md](../../../docs/RTL_TO_GDSII_PIPELINE.md) §"Stage contracts (typed)", [docs/ORCHESTRATOR_DESIGN.md](../../../docs/ORCHESTRATOR_DESIGN.md).

**Rule.** This audit specifies contracts; the implementation is the next session's job. Allowed files for the implementation are declared per task.

---

## 1. Why contracts first

Every other P0 fix (FEC gate, splice fix, Stage 4 truth policy, resume) reads or writes a typed cross-stage object. Today every stage hand-rolls field access via `getattr` or `dict.get`. Locking the contract:

- Lets `RunState` exist (resume + budget).
- Lets `FECGateResult` slot into `StageRecord` cleanly.
- Lets the canonical bundle have a predictable shape.
- Lets the dashboard read instead of recompute.

---

## 2. Top-level types

```python
# shared/types.py (NEW) — proposed
from dataclasses import dataclass, field
from enum import Enum
from pathlib import Path
from typing import Optional, Any

class Stage(Enum):
    FOUNDATION = "foundation"
    STAGE1 = "stage1"
    STAGE2 = "stage2"
    STAGE3 = "stage3"
    TIMING = "timing"
    STAGE4 = "stage4"
    PIPELINE_FEC = "pipeline_fec"

class Verdict(Enum):
    OK = "ok"
    UNDETERMINED = "undetermined"
    NOT_OK = "not_ok"
    TIMEOUT = "timeout"
    SKIPPED = "skipped"
    ERROR = "error"

class StageStatus(Enum):
    PENDING = "pending"
    RUNNING = "running"
    OK = "ok"
    UNDETERMINED = "undetermined"
    ERROR = "error"
    TIMEOUT = "timeout"
    SKIPPED = "skipped"
    ABORTED = "aborted"
```

---

## 3. Per-stage contracts

### 3.1 FoundationOutput

```python
@dataclass
class FoundationOutput:
    db: UnifiedDatabase                            # typed (per foundation/types.py)
    parse_report: ParseReport
    dialect_map: dict[Path, Dialect]
    sdc: Optional[SDCData]
    vcd: Optional[VCDSummary]
    constraints: ConstraintManager
    artifacts: ArtifactRefs
    error: Optional[StructuredError] = None
    runtime_s: float = 0.0
```

- **Source.** `foundation/foundation_orchestrator.build_foundation()`.
- **Consumed by.** Stage 1 (intent inference + verifier), Stage 2 (CDC + TB gen), Stage 3 (opportunity finders), Stage 4 (top module name).
- **Required artifacts.** `db.json` + `db.pkl` round-trip; `parse_report.md`; `dialect.json`; `fsm_extracted.json`; `sdc_parsed.json`; `vcd_summary.json`.
- **Statuses.** `OK`, `ERROR(FoundationErrorReason)`.
- **Serialization.** JSON (primary), pickle (fast).
- **Tests.** `tests/unit/test_unified_db_contract.py` (round-trip + structural diff = 0 against legacy).

### 3.2 HealingInput / HealingOutput

```python
@dataclass
class HealingInput:
    user_rtl: dict[str, str]
    work_dir: Path
    db: UnifiedDatabase
    intent: IntentDoc
    user_testbench: Optional[Path] = None
    memory: MemoryLayer
    budget: Budget
    intent_allows_behavior_change: bool = False

@dataclass
class HealingOutput:
    healed_rtl: dict[str, str]
    iterations: list[HealingIteration]
    errors_fixed: list[ErrorRecord]
    errors_remaining: list[ErrorRecord]
    fec_against_original: Optional[FECStatus]         # NEW required field
    fec_runtime_total_s: float
    verdict: Verdict
    cost: CostReport
    artifacts: ArtifactRefs
    error: Optional[StructuredError] = None
```

- **Source / consumer.** Stage 1 orchestrator.
- **Statuses.** `OK` (clean + FEC-equivalent), `UNDETERMINED`, `ERROR`.
- **Tests.** Stage 1 FEC-cohort regression; healer-window unit; golden cohort.

### 3.3 VerificationInput / VerificationOutput

```python
@dataclass
class VerificationInput:
    verified_rtl: dict[str, str]
    db: UnifiedDatabase
    intent: IntentDoc
    target_coverage: float = 0.85
    user_testbench: Optional[Path] = None
    memory: MemoryLayer
    budget: Budget

@dataclass
class VerificationOutput:
    cdc: CDCReport
    cdc_fec: Optional[FECStatus]                       # NEW when CDC mutated RTL
    testbench_v: str
    testbench_compile_ok: bool
    sim: SimResult
    coverage: CoverageReport
    verdict: Verdict
    cost: CostReport
    artifacts: ArtifactRefs
    error: Optional[StructuredError] = None
```

### 3.4 OptimizationInput / OptimizationOutput

```python
@dataclass
class OptimizationInput:
    verified_rtl: dict[str, str]
    db: UnifiedDatabase
    intent: IntentDoc
    target_freq_mhz: float
    optimize_power: bool
    optimize_area: bool
    priority: Priority
    memory: MemoryLayer
    budget: Budget

@dataclass
class TechniqueAttempt:
    technique: str
    target: str
    iteration: int
    compile_ok: bool
    fec: FECGateResult                                 # the gate's full result
    accepted: bool
    cost: CostReport

@dataclass
class OptimizationOutput:
    optimized_rtl: dict[str, str]
    synth_before: SynthResult
    synth_after: SynthResult
    power: PowerResult
    area: AreaResult
    techniques_attempted: list[TechniqueAttempt]
    techniques_accepted: list[TechniqueAttempt]
    fec_verdicts: list[FECGateResult]                  # one per technique + final
    verdict: Verdict
    cost: CostReport
    artifacts: ArtifactRefs
    error: Optional[StructuredError] = None
```

### 3.5 TimingInput / TimingOutput

```python
@dataclass
class TimingInput:
    optimized_rtl: dict[str, str]
    target_freq_mhz: float
    pdk: PDKConfig
    clock_name: Optional[str]
    user_sdc: Optional[str] = None
    budget: Budget

@dataclass
class TimingOutput:
    wns_ns: Optional[float]                            # None when not measurable
    tns_ns: Optional[float]
    achieved_freq_mhz: Optional[float]
    num_cells: int
    clock_name: str
    netlist_path: Path
    sdc_path: Path
    timing_passed: Optional[bool]                      # None when not measurable
    reason: Optional[str]                              # sub_cell_design | synth_failed | clock_name_unknown | ok
    sta_ran: bool
    artifacts: ArtifactRefs
    error: Optional[StructuredError] = None
```

### 3.6 PhysicalInput / PhysicalOutput

```python
@dataclass
class PhysicalInput:
    timing_netlist: Path
    timing_sdc: Path
    top_module: str
    pdk: PDKConfig
    target_freq_mhz: float
    require_real_drc_lvs: bool = False
    budget: Budget

@dataclass
class DRCResult:
    clean: Optional[bool]                              # True only after real Magic clean
    tool: Optional[str]                                # magic | openroad_builtin | None
    raw_log_path: Optional[Path]
    violations: list[DRCViolation]
    reason: Optional[str]

@dataclass
class LVSResult:
    match: Optional[bool]
    tool: Optional[str]
    raw_log_path: Optional[Path]
    mismatches: list[LVSMismatch]
    reason: Optional[str]

@dataclass
class PhysicalOutput:
    synthesis_passed: bool
    timing_passed: bool
    drc: DRCResult
    lvs: LVSResult
    gds_file: Optional[Path]
    def_file: Optional[Path]
    num_cells: int
    healing_iterations: int
    user_decisions_needed: list[Decision]
    success: bool                                       # synth ∧ timing ∧ drc.clean is True ∧ lvs.match is True ∧ gds_file
    artifacts: ArtifactRefs
    error: Optional[StructuredError] = None
```

---

## 4. Cross-cutting types

### 4.1 MemoryEvent (Tier 0 JSONL line)

```python
@dataclass
class MemoryEvent:
    ts: str
    run_id: str
    stage: Stage
    agent: str
    iter: int
    model: str
    temperature: float
    seed: Optional[int]
    inputs_digest: str
    prompt_sha: str
    outputs: dict[str, Any]
    evidence: str                                      # compile_clean | fec_equivalent | drc_clean | ...
    verdict: Verdict
    cost_usd: float
    runtime_s: float
```

### 4.2 AgentDecision (cross-stage)

```python
@dataclass
class AgentDecision:
    agent: str
    decision: str                                      # what the agent decided
    rationale: str
    confidence: float
    used_memory_hits: list[str]                        # ids of hits that entered the prompt
    evidence: Optional[FECGateResult] = None
```

### 4.3 ToolRunResult

```python
@dataclass
class ToolRunResult:
    tool: str                                          # yosys | iverilog | verilator | openroad | magic | netgen | opensta | sv2v
    version: Optional[str]
    cmd: str
    exit_code: int
    stdout_path: Path
    stderr_path: Path
    runtime_s: float
```

### 4.4 ArtifactBundle

```python
@dataclass
class ArtifactBundle:
    run_id: RunId
    root: Path                                         # runs/<task>/
    manifest_json: Path                                # SHA256 list of every file
    results_json: Path
    results_md: Path
    state_json: Path
    claim_boundaries_md: Path
    reproducer_sh: Path
    per_stage: dict[Stage, Path]                       # stage → artifact dir
    schema_version: str = "1.0"
```

### 4.5 PipelineRunState

```python
@dataclass
class PipelineRunState:
    id: RunId
    project: Project
    db: Optional[UnifiedDatabase]
    constraints: ConstraintManager
    memory: MemoryLayer
    budget: Budget
    stages: list[StageRecord]                          # append-only
    checkpoints: dict[Stage, ApprovalState]
    pipeline_fec: Optional[FECGateResult]
```

### 4.6 FailureRecord

```python
class FailureClass(Enum):
    DESIGN_BUG = "design_bug"
    CONSTRAINT_BUG = "constraint_bug"
    TOOLCHAIN_ERROR = "toolchain_error"
    PDK_MISSING = "pdk_missing"
    DOCKER_UNAVAILABLE = "docker_unavailable"
    FEC_UNDETERMINED = "fec_undetermined"
    FEC_NOT_EQUIVALENT = "fec_not_equivalent"
    BUDGET_EXHAUSTED = "budget_exhausted"
    USER_ABORTED = "user_aborted"
    UNKNOWN = "unknown"

@dataclass
class StructuredError:
    cls: FailureClass
    stage: Stage
    message: str
    detail: dict[str, Any] = field(default_factory=dict)
    cex_path: Optional[Path] = None
```

### 4.7 ClaimBoundary

```python
@dataclass
class ClaimBoundary:
    what_works: list[str]
    what_does_not_work: list[str]
    what_is_unknown: list[str]
    sources: list[str]                                 # each claim must cite a file or run
```

---

## 5. Serialization format

JSON primary; pickle optional secondary for `UnifiedDatabase`. Every dataclass has `to_json() / from_json()` produced by a small `serde` helper (e.g. `dataclasses-json` or hand-rolled). Every dataclass round-trips byte-identical (modulo timestamps).

---

## 6. Tests needed per dataclass

| Dataclass | Tests |
|---|---|
| Each | round-trip JSON; default fields produce a valid empty object |
| `FoundationOutput` | on picorv32 → fields match prior benchmark JSON numerically |
| `HealingOutput` | FSM mutation cohort entry round-trips |
| `OptimizationOutput` | per-technique attempt list round-trips |
| `TimingOutput` | `None` fields render as `unmeasurable` in summary, not `0.0 PASS` |
| `PhysicalOutput` | `DRCResult.clean=None` does NOT satisfy `success=True` |
| `PipelineRunState` | full round-trip on a smoke run; resume reconstructs the same object |

---

## 7. Done criterion for the implementation task

Roadmap task 1 (`pipeline_contract_lock`) is "done" when:

- Every dataclass exists in `shared/types.py` (or `shared/contracts/`).
- Every dataclass round-trips JSON byte-identical (modulo timestamps) on a smoke run.
- `PipelineOrchestrator.run()` returns both `PipelineResult` (legacy) and `RunState` (typed). Structural diff = 0.
- `make forbidden-file-check` passes.
- `make validate-task` passes.
- `RESULTS.md` declares: types only, no behavior change.

---

## 8. Why this is the first implementation task

| Argument | Evidence |
|---|---|
| Every other P0 reads/writes these types | FEC gate result; Stage 1 `fec_against_original`; Stage 4 `DRCResult.clean: Optional[bool]`; orchestrator `RunState.state.json` per stage |
| It is type-only — lowest behaviour risk | No FEC, splice, or Stage 4 truth change; cannot accidentally introduce false `EQUIVALENT` |
| It unlocks resume | `RunState` → `state.json` per stage transition |
| It unlocks the canonical bundle | `ArtifactBundle` shape is the bundle's contract |
| It unlocks the dashboard rewrite | dashboard reads `RunState` instead of dict |
| It unlocks the memory layer | `MemoryEvent` is the Tier 0 line shape |

---

## 9. Anti-patterns the contracts must refuse

- A stage returns a `dict` instead of its typed `Output`.
- A `null` field in `results.json` re-rendered as `0.0` or `"PASS"`.
- A `DRCResult.clean=None` satisfying `PhysicalOutput.success=True`.
- A `FECGateResult.accepted=True` when `verdict=ERROR` or `verdict=UNDETERMINED` under `REQUIRE_EQUIVALENT`.
- A `Stage1Output.fec_against_original=None` shipped as "compile-clean only" when `intent_allows_behavior_change=False`. (The contract makes this **required** when intent doesn't allow behaviour change.)

---

## 10. Next implementation prompt

[../prompts/pipeline_contracts_implementation_prompt.md](../prompts/pipeline_contracts_implementation_prompt.md).

Allowed files:
- `shared/types.py` (NEW; or `shared/contracts/`)
- `orchestrator/pipeline_orchestrator.py` (signature additions only — both objects returned)
- `agents/stage<N>_*/stage<N>_orchestrator.py` (signature additions only)
- `tests/unit/test_pipeline_contracts.py` (NEW)
- `runs/pipeline_contract_lock/`

Forbidden: every other implementation file.

Tests: round-trip JSON + structural diff = 0 + reproducibility byte-identical.

Done: typed objects produced + tests pass.
