# orchestrator_deep_audit.md

**Subsystem.** Orchestration spine.
**Code locus.** [orchestrator/pipeline_orchestrator.py](../../../orchestrator/pipeline_orchestrator.py) (1,259 LOC), [orchestrator/interactive_controller.py](../../../orchestrator/interactive_controller.py) (559 LOC). Companion: [docs/ORCHESTRATOR_DESIGN.md](../../../docs/ORCHESTRATOR_DESIGN.md).

---

## 1. How stages are chained today

[PipelineOrchestrator.run()](../../../orchestrator/pipeline_orchestrator.py) (entry line 205):

```
build_foundation()                # _run_foundation
  ↓ user_callback("healing")      # _checkpoint
Stage1.run()                      # _run_stage1
  ↓ user_callback("verification")
for outer in 1..max_outer_loops:
    Stage2.run()                  # _run_stage2
        ↓ user_callback("optimization")
    Stage3.run()                  # _run_stage3
    quick_verify(optimized_rtl)   # _quick_verify
    if broken: continue           # re-enter outer loop (Stage1 re-heal)
    break
TimingAgent.run()                 # _run_timing
Stage4Orchestrator.run()          # _run_stage4 (Docker-gated)
write_outputs()
```

State passed: `UnifiedDatabase`, `PipelineResult`. No typed `StageInputs/Outputs/RunState`.

---

## 2. Outer healing loop

`for outer in range(1, max_outer_loops + 1)` ([line 289](../../../orchestrator/pipeline_orchestrator.py)). Re-enters if Stage 3's optimized RTL fails the quick verify (i.e. compile broken).

- **Bounded.** Default `max_outer_loops=3`.
- **Not measured.** No metric on how often it fires, succeeds, or terminates the run.
- **No outer-loop FEC.** The outer-loop healed RTL is re-fed to Stage 1; no FEC against the *pre-Stage-3* baseline is recorded.

---

## 3. Retry handling

| Layer | Mechanism | Limit |
|---|---|---|
| Stage 1 inner | `max_iterations` (default 5) in `Stage1Orchestrator` | 5 |
| Outer healing | `max_outer_loops` in orchestrator | 3 |
| Stage 3 per-technique | implicit (single attempt per technique today) | 1 (no CEX-retry yet) |
| Stage 4 healing | `max_healing_iterations` (default 3) | 3 |
| Subprocess transient (docker, yosys) | none | — |
| Anthropic API | implicit (no explicit retry policy) | — |

No global per-stage wall-clock budget. No global token budget.

---

## 4. How failures surface

[PipelineResult](../../../orchestrator/pipeline_orchestrator.py) (line 44):

```python
@dataclass
class PipelineResult:
    success: bool = False
    errors: list[str] = field(default_factory=list)        # ← stringly typed
    warnings: list[str] = field(default_factory=list)
    stage1: Optional[Stage1Result] = None
    stage2: Optional[Stage2Result] = None
    ...
```

Errors are appended as **strings** (`result.errors.append(f"Power FEC: {fec.summary}")`). No `FailureClass` enum; no structured error.

---

## 5. Checkpoint UX

[_checkpoint()](../../../orchestrator/pipeline_orchestrator.py) (line 1080):
- If `user_callback` is set, calls it with a `decision` payload.
- Decision options: `continue` / `retry` / `skip` / `abort`.
- No persistence of the decision — once the run dies, the user choice is lost.

[interactive_controller.py](../../../orchestrator/interactive_controller.py) wires this to the dashboard (single-process). The dashboard's module-level state holds the pending decisions.

---

## 6. What is legacy or broken

| Symbol | State | Notes |
|---|---|---|
| `PerfectOrchestrator` (referenced by [main.py](../../../main.py)) | **does not exist** | `main.py` is dead. `DELETE_LATER`. |
| `verify_pipeline.py` | superseded | `DELETE_LATER`. |
| `core/design_state.DesignState` | partial | declared as cross-stage state but orchestrator never uses it; passes `UnifiedDatabase`+`PipelineResult` instead. `REWRITE`. |
| `_write_outputs()` (line 917) | partial | writes to `output/` (legacy) instead of canonical `runs/<task>/`. Migrate to bundle shape. |

---

## 7. Orchestrator contract (proposed)

### State machine

```
PENDING → RUNNING → {OK | UNDETERMINED | ERROR | TIMEOUT | SKIPPED | ABORTED}
```

Per stage, recorded in `StageRecord`. Atomic write of `state.json` at every stage transition.

### `RunState`

```python
@dataclass
class RunState:
    id: RunId
    project: Project
    db: Optional[UnifiedDatabase]
    constraints: ConstraintManager
    memory: MemoryLayer
    budget: Budget
    stages: list[StageRecord]              # append-only
    checkpoints: dict[Stage, ApprovalState]
    pipeline_fec: Optional[FECGateResult]
```

### `Budget`

```python
@dataclass
class Budget:
    wall_clock_s: dict[Stage, int]
    tokens: dict[Stage, int]
    usd: dict[Stage, float]
    overall_wall_clock_s: int
    overall_usd: float
```

### `StructuredError`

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
    detail: dict = field(default_factory=dict)
    cex_path: Optional[Path] = None
```

Every `result.errors` string today maps to one of these.

---

## 8. Retry policy

| Trigger | Action | Budget |
|---|---|---|
| S1 compile fail | re-prompt healer | ≤ `max_heal_iterations` (5) |
| S1 FEC NOT_EQUIVALENT | revert; record CEX; advance to next iteration | counts as one iteration |
| S3 FEC NOT_EQUIVALENT | revert; CEX → next prompt | ≤ 3 per technique |
| S3 FEC UNDETERMINED | revert; mark technique UNDETERMINED; move on | n/a |
| Timing WNS<0 | S4 healer reduces target_freq; one timing retry | 1 |
| S4 routing fail | healer adjusts; re-enter S4 | ≤ 3 |
| S4 DRC fail | healer; re-enter | ≤ 3 |
| S4 LVS fail | escalate to user (design bug) | 0 |
| Subprocess transient | re-run once | 1 |
| Anthropic API error | exponential back-off; honour budget | bounded |

Hard stop: any retry that would exceed `Budget.wall_clock_s[stage] * 1.5` → `StageStatus.TIMEOUT`.

---

## 9. Resume / checkpoint plan

After every stage transition, the orchestrator atomically writes:

```
runs/<task>/state.json                 # full RunState (latest)
runs/<task>/checkpoints/<stage>.json   # per-stage approval record
```

`cli.py resume runs/<task>/` reads `state.json`, identifies first `PENDING` stage, re-enters there. Each stage's `inputs_digest` is recorded so resume can detect drift (e.g. user edited RTL between runs) and surface a warning + require `--re-enter <stage>`.

---

## 10. Why "RunState first"

The orchestrator's gaps are all symptoms of one root cause: no typed cross-stage state.

| Gap | Cured by |
|---|---|
| no resume | `state.json` per-stage write |
| stringly-typed errors | `StructuredError` |
| no budget | `Budget` carried through |
| no per-stage manifest | `StageRecord.artifacts` |
| no checkpoint persistence | `RunState.checkpoints` |
| Pipeline-cumulative FEC line missing in bundle | `RunState.pipeline_fec` |

That's why **roadmap task 1 (`pipeline_contract_lock`)** is the entry point for orchestrator work.

---

## 11. Next implementation prompt

[../prompts/pipeline_contracts_implementation_prompt.md](../prompts/pipeline_contracts_implementation_prompt.md):

- Task: `pipeline_contract_lock` (roadmap task 1).
- Allowed files: `shared/types.py` (NEW; or `shared/contracts/`), `orchestrator/pipeline_orchestrator.py` (signature additions only — return `RunState` alongside `PipelineResult`), `agents/stage<N>_*/stage<N>_orchestrator.py` (signature additions only — return typed `StageOutputs` alongside today's `Stage<N>Result`), `tests/unit/test_pipeline_contracts.py` (NEW).
- Forbidden: any other change.
- Tests: round-trip JSON for each dataclass; structural diff = 0 between `PipelineResult` and `RunState` shape; reproducibility byte-identical.
- Done: typed objects produced; tests pass; `make forbidden-file-check` passes.

This unlocks task 6 (`orchestrator_runstate_persist`), task 18 (`orchestrator_budget_plumbing`), task 19 (`orchestrator_resume_subcommand`).
