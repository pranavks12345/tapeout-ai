# ORCHESTRATOR_DESIGN.md

The orchestrator for RTL-AUTOPILOT. Pairs with [RTL_TO_GDSII_PIPELINE.md](RTL_TO_GDSII_PIPELINE.md) (stage contracts) and [AGENT_SYSTEM_DESIGN.md](AGENT_SYSTEM_DESIGN.md) (agent contracts). Mirror at [runs/original_rtl_to_gdsii_operating_system/artifacts/orchestrator_design.md](../runs/original_rtl_to_gdsii_operating_system/artifacts/orchestrator_design.md).

---

## Today vs. designed-for

| Concern | Today (`orchestrator/pipeline_orchestrator.py`) | Designed-for |
|---|---|---|
| Stage scheduling | Sequential Foundation → S1 → S2 → S3 → Timing → S4 with outer healing loop (≤ 3). | Same flow; explicit typed stage contract; explicit dependencies; selective resume. |
| Tool execution | Subprocess inside each agent; stderr redirection. | Same; centralised tool-availability check at run start; deterministic env (PATH, locale, seeds). |
| Agent routing | Hard-coded per-stage. | Same; agent selection by capability (e.g. healer strategy by reasoner classification). |
| Retry | `max_iterations` per stage; `max_outer_loops` for outer healing. | Same; plus per-agent retry with bounded budget; FEC verdict drives retry vs accept. |
| Failure classification | `result.errors`/`result.warnings` lists. | Structured: `FoundationError`, `HealError`, `VerifyError`, `OptError`, `TimingError`, `Stage4Error`, with class + cause + recovery hint. |
| Artifact capture | `write_outputs` at end. | Per-stage artifact write (atomic), with manifest. |
| Time/budget limits | None (pipeline runs to completion). | Per-stage wall-clock + token budget; soft (warn) and hard (abort) limits. |
| Resume | None. | Resume-from-stage from a serialized `RunState`. |
| Human approval | `user_callback` per stage if attached. | Same; serialized so a dashboard can resume after restart. |
| Rollback | No persistent rollback (just outer-healing loop). | Stage-level rollback: revert to last good RTL on FEC fail. |
| State | `UnifiedDatabase` + `PipelineResult` passed through. | `RunState` (typed) including `RunId`, `Project`, `db`, `constraints`, `memory`, `budget`, `stage_outputs`, `verdicts`. |
| Logging | `print` + `logger.debug`. | Structured JSONL per stage + summary `RESULTS.md` per run. |
| Run report | `metrics.json` + `report.html`. | Canonical bundle (see [DASHBOARD_AND_OUTPUT_PLAN.md](DASHBOARD_AND_OUTPUT_PLAN.md)). |

---

## RunState (the typed state machine)

```python
# pseudo-types
@dataclass
class RunId:
    name: str           # e.g. "picorv32_full_2026-05-13"
    sha: str            # git sha at start
    started_at: str     # ISO timestamp

@dataclass
class Budget:
    wall_clock_s: dict[Stage, int]      # per-stage wall-clock budget
    tokens: dict[Stage, int]            # per-stage token budget
    usd: dict[Stage, float]             # per-stage USD cap (soft)
    overall_wall_clock_s: int
    overall_usd: float

class StageStatus(Enum):
    PENDING; RUNNING; OK; UNDETERMINED; ERROR; TIMEOUT; SKIPPED; ABORTED

@dataclass
class StageRecord:
    stage: Stage
    status: StageStatus
    started_at: str; ended_at: str
    inputs_digest: str                  # for resume idempotency
    outputs: StageOutputs               # see RTL_TO_GDSII_PIPELINE.md
    verdict: Verdict
    fec_against_input: FECVerdict
    cost: CostReport
    artifacts: list[Path]
    error: Optional[StructuredError]

@dataclass
class RunState:
    id: RunId
    project: Project
    db: Optional[UnifiedDatabase]       # serialized at end of Stage 0
    constraints: ConstraintManager
    memory: MemoryLayer
    budget: Budget
    stages: list[StageRecord]           # append-only
    checkpoints: dict[str, ApprovalState]
    pipeline_fec: Optional[PipelineFECResult]
```

`RunState` is persisted as `runs/<task>/state.json` after every stage transition, atomic write via temp+rename. Resume reads this and re-enters at the first `PENDING` stage.

---

## Stage scheduler

Default pipeline:

```
Foundation → Stage 1 → Stage 2 → Stage 3 → Timing → Stage 4 → Pipeline-FEC → Bundle
```

Branches:

- **`--from-stage <s>`**: resume from a `PENDING` or re-driven stage (skip earlier `OK`s).
- **`--only-stage <s>`**: run a single stage; load prior state for its inputs.
- **`--no-stage4`**: stop after Pipeline-FEC; skip P&R.
- **`--no-optimize`**: skip Stage 3 + Timing + Stage 4.
- **`--verify-only`**: Stage 0 + Stage 1 + Stage 2 + Pipeline-FEC; emit `verification_bundle`.

Outer healing loop (today's mechanism, preserved):

- If `Stage 3.outputs.compile_ok=False` after re-verify, **and** `stage_records.count_of(Stage1, status=ERROR_RETRY_OK) < max_outer_loops`, re-enter Stage 1 with the broken RTL.

---

## Retry policy

Per stage, per agent:

| Retry trigger | Action | Budget |
|---|---|---|
| Compile fail in S1 healer | Re-prompt with previous-attempts window | ≤ `max_heal_iterations` (default 5) |
| FEC `NOT_EQUIVALENT` after S3 transform | Revert; record CEX; feed CEX into next S3 attempt | ≤ 3 per technique |
| FEC `UNDETERMINED` after S3 transform | Revert; mark transform as `UNDETERMINED`; move on | n/a |
| Timing `WNS<0` in Gate T | Stage 4 healer reduces target_freq; re-enter Timing once | 1 retry |
| Stage 4 routing fail | Healer adjusts floorplan + target_freq; re-enter Stage 4 | ≤ `max_healing_iterations` (default 3) |
| Stage 4 DRC fail | Healer adjusts constraints; re-enter Stage 4 | ≤ 3 |
| Stage 4 LVS fail | Escalate to user (likely design bug) | 0 retry |
| Subprocess crash (Yosys / iverilog / Verilator / Docker) | Re-run once with the same inputs (transient) | 1 retry |
| Anthropic API error | Exponential back-off; honor budget | bounded |

**Hard stop:** any retry that would push the stage budget past `Budget.wall_clock_s[stage] * 1.5` → fail the stage with `TIMEOUT`, surface to user.

---

## Failure classification

```python
class FailureClass(Enum):
    DESIGN_BUG          # input RTL itself broken in a way Stage 1 can't auto-fix
    CONSTRAINT_BUG      # SDC / target_freq incompatible
    TOOLCHAIN_ERROR     # iverilog/Verilator/Yosys/OpenSTA/OpenROAD/Magic/netgen failed
    PDK_MISSING         # required PDK not installed
    DOCKER_UNAVAILABLE  # Docker daemon down
    FEC_UNDETERMINED    # FEC could not prove (acceptable)
    FEC_NOT_EQUIVALENT  # transform changed behavior (revert)
    BUDGET_EXHAUSTED    # wall-clock or token budget hit
    USER_ABORTED        # checkpoint callback returned 'abort'
    UNKNOWN
```

Every error in `StageRecord.error` carries one of these classes. The bundle's `RESULTS.md` aggregates by class.

---

## Artifact capture

Per stage, the orchestrator:

1. Creates `runs/<task>/artifacts/<stage>/`.
2. Asks the stage agent for an `ArtifactRefs` object listing files relative to that dir.
3. Verifies all referenced files exist + are non-empty (when expected).
4. Writes `<stage>/manifest.json` with file list + SHA256.
5. Writes `<stage>/stage_record.json` with the structured `StageRecord`.
6. Optionally GZIPs verbose logs (`*.log`) over a size threshold.

The bundle is therefore *self-describing*: any future session can read `runs/<task>/artifacts/<stage>/manifest.json` and verify byte-for-byte.

---

## Resume

```
$ python cli.py resume runs/picorv32_full_2026-05-13
```

Steps:

1. Load `state.json`.
2. Re-validate `state.id.sha` against current git HEAD; warn if drifted.
3. Reconstruct `RunState` from disk (`db.json`, `constraints.json`, `memory/`).
4. Identify the first `PENDING` stage; re-enter the scheduler there.
5. Re-run only `PENDING` and following stages; preserve `OK` stage outputs as inputs.

Idempotency: each stage records an `inputs_digest`. If the digest at resume matches the recorded `OK` digest, the stage is skipped. If it changed (e.g. user edited RTL between runs), surface a warning and require explicit re-run with `--re-enter <stage>`.

---

## Human approval points

Today: per-stage `_checkpoint` calls `user_callback(decision)` returning `continue` / `retry` / `skip` / `abort`. Reset preserves this.

New: every checkpoint write is persisted to `runs/<task>/checkpoints/<stage>.json` with the decision, reason, timestamp, and user. A dashboard can re-attach mid-run and see the decision history.

Default behavior (no `user_callback` attached):

- `--auto-approve` (default for CLI without `--interactive`): `continue` on no-issue, `abort` on `has_issues=True`.
- `--interactive`: prompt the user in the terminal with the same decision options.

---

## Rollback

Per-stage rollback semantics:

- **S1.** On final-iteration fail, the orchestrator can either accept the input RTL (status `UNDETERMINED`) or abort (`ERROR`). It does NOT silently ship a bad heal.
- **S2.** No rollback (verification doesn't modify RTL).
- **S3.** Per-technique rollback: FEC fail reverts the transform; the per-technique `StageRecord` records the attempt as `UNDETERMINED`. Stage-level rollback: if all techniques fail, Stage 3 returns the input RTL with `compile_ok=True; reduction=0`.
- **Timing.** No rollback (analysis only).
- **S4.** Per-iteration rollback: failed healing iteration restores the last good `floorplan.def` / `place.def`. Stage-level rollback: if all iterations fail, Stage 4 returns `success=False` with the best partial result.

No rollback ever modifies the user's input files.

---

## Per-stage budgets (defaults)

| Stage | Wall-clock | Tokens | USD soft cap |
|---|---|---|---|
| Foundation | 60 s (small) / 300 s (real CPU) | 0 (no LLM) | $0 |
| Stage 1 | 5 min (default 5 iters × ~1 min) | 200 K | $5 |
| Stage 2 | 5 min | 100 K | $3 |
| Stage 3 | 10 min | 300 K | $10 |
| Timing | 5 min | 0 | $0 |
| Stage 4 | 30 min (Docker + P&R) | 100 K | $3 |
| Pipeline-FEC | 5 min | 0 | $0 |

Budgets are overridable via `--budget-stage1-wall 600 --budget-stage1-tokens 400000` etc. Stage-level overage > 1.5× hard-stops the stage.

---

## Run report

At end of run, the orchestrator writes:

- `runs/<task>/RESULTS.md` (template in [TASK_LIFECYCLE.md](TASK_LIFECYCLE.md)) — pipeline verdict, per-stage status, claim boundaries, blockers, next prompt.
- `runs/<task>/results/results.json` — machine-readable summary (schema in [.claude/skills/pipeline-testing/SKILL.md](../.claude/skills/pipeline-testing/SKILL.md)).
- `runs/<task>/artifacts/` — per-stage manifests + outputs.
- `runs/<task>/state.json` — final `RunState`.

The `Bundle-Auditor` agent (see [AGENT_SYSTEM_DESIGN.md](AGENT_SYSTEM_DESIGN.md)) runs at end-of-run by default and surfaces any completeness issues.

---

## Existing code mapping → designed-for orchestrator

| Designed-for concept | Today's analog | Reuse / Rewrite |
|---|---|---|
| `RunState` | `PipelineResult` + module-level `state` dict | Rewrite as typed dataclass; preserve `summary` API. |
| `StageRecord` | Per-stage result dataclasses (`Stage1Result`, `Stage2Result`, ...) | Wrap in `StageRecord`; preserve old types as `outputs` field. |
| `Budget` | Hard-coded `max_iterations` in each stage | Replace with `Budget` carried through. |
| `_checkpoint` callback | Already exists | Persist decision; preserve API for backward-compat. |
| Resume | None | NEW; orthogonal to existing code; requires `state.json` write at every stage boundary. |
| Failure classification | `result.errors` strings | Wrap with `StructuredError`; keep the string in `error.message`. |
| Per-stage artifact write | `_write_outputs` at end | Move write inside each stage; preserve final `_write_outputs` as a no-op safety net. |

**Implementation order (proposed).**

1. Define typed `StageInputs` / `StageOutputs` / `StageRecord` / `RunState` (no code changes to stages yet — just types).
2. Make `PipelineOrchestrator.run()` populate `RunState` alongside `PipelineResult`. Both written at end.
3. Move per-stage writes inside each stage (atomic). Manifest written on success.
4. Add `state.json` write at every stage boundary.
5. Add `resume` CLI subcommand.
6. Add `Budget` plumbing.
7. Add `FailureClass` enum and migrate `result.errors`.
8. Add `Bundle-Auditor` agent run at end.

Each item is a separate `runs/<task>/` task with its own `RESULTS.md`.

---

## LangGraph / Temporal / external orchestrator?

Open decision — researched in [TOOLCHAIN_PLAN.md](TOOLCHAIN_PLAN.md) §"Orchestration runtime". Default recommendation: **stay with the in-house orchestrator + `RunState`**, because:

- The pipeline is sequential with a small outer loop. Not a graph.
- Reproducibility matters more than flexibility.
- LangGraph and friends bring their own state model that doesn't map cleanly to "per-stage artifacts + FEC verdict trail".
- We can always wrap the orchestrator behind a LangGraph node later if multi-agent negotiation is needed.

Revisit at end of Phase 6 (eval-harness) if a clear win emerges.

---

## Pre-flight checks

Before Foundation runs, the orchestrator verifies:

1. `iverilog --version`, `verilator --version`, `yosys -V` available.
2. `sv2v --version` available **if** any input file looks SV.
3. `docker info` succeeds **if** `--no-stage4` is not set.
4. PDK liberty file exists for the target PDK.
5. `ANTHROPIC_API_KEY` set **if** any stage will call the API.
6. Output dir writable.
7. Disk space ≥ 1 GB (Stage 4 produces ~hundreds of MB of intermediate files).

Each missing pre-flight is recorded in `RunState.preflight_issues`; the run aborts before Stage 0 with a single user message.

---

## What this orchestrator is NOT

- Not a generic AI workflow engine.
- Not multi-tenant (one run = one process; no shared cluster state).
- Not a hosted service.
- Not an agent-to-agent negotiation runtime.

It is a deterministic, resumable, audited sequencer for a six-stage pipeline.
