# migration_plan.md

How the legacy `Stage*Result` types migrate onto `shared/types.py`. Each
row below is a **separate future task** with its own `runs/<task>/`
bundle. **None are part of `pipeline_contract_lock`.**

Each migration follows the same pattern:

1. Add a typed `StageResult` (or stage-specific subclass) **alongside**
   the legacy class, populated from the same data the legacy class
   already carries.
2. Add typed fields the legacy class is missing (per
   [current_contract_inventory.md](current_contract_inventory.md) §"Missing fields").
3. Have the orchestrator persist `PipelineRunResult.to_json_dict()` to
   `runs/<run_id>/state.json`.
4. After confidence builds, switch downstream consumers off the legacy
   class one-by-one.

The legacy `Stage*Result` classes remain on disk during the migration
window — see CLAUDE.md §4 "No silent deletes."

---

## Migration matrix

| # | Task | Owner stage | Legacy type | Adds field(s) | Allowed files (per task) | Gating invariant |
|---|---|---|---|---|---|---|
| 1 | `s1_fec_gate_against_original` | Stage 1 | [`Stage1Result`](../../../agents/stage1_healing/stage1_orchestrator.py) | `fec_against_original: Optional[FECGateResult]`; `claim_strength: ClaimStrength` | `agents/stage1_healing/*.py`, `tests/unit/`, `runs/<task>/**` | A heal cycle that does not close FEC → `Verdict.UNDETERMINED`, never `EQUIVALENT`. |
| 2 | `s2_coverage_truth` | Stage 2 | `Stage2Result` | `coverage_verified: bool`; `coverage_gaps: List[str]`; `evidence: List[EvidenceArtifact]` with `kind=COVERAGE` | `agents/stage2_verification/*.py`, `tests/unit/`, `runs/<task>/**` | `coverage_pct=0.0` with `coverage_verified=False` MUST surface as `StageStatus.UNDETERMINED`. |
| 3 | `s3_module_splice_fix` | Stage 3 | `Stage3Result` | `fec_per_module: Dict[str, FECGateResult]`; `repair_attempts: int`; `repair_success: bool` | `agents/stage3_optimization/*.py`, `tests/unit/`, `runs/<task>/**` | Module splice off-by-one fix; CEX → re-prompt loop bounded by `Budget.max_repair_attempts`. |
| 4 | `timing_truth_split` | Timing | [`TimingResult`](../../../agents/timing/timing_agent.py) | `timing_proven: bool`; `sdc_present: bool`; `corners_run: List[str]` | `agents/timing/*.py`, `tests/unit/`, `runs/<task>/**` | `wns_ns >= 0` AND `sdc_present=False` MUST surface as `StageStatus.UNDETERMINED`, not PASS. |
| 5 | `s4_truth_policy` | Stage 4 | [`Stage4Result`](../../../agents/stage4_physical/stage4_orchestrator.py) | `drc_verified: bool`; `lvs_verified: bool`; `pdk_used: str`; `tool_versions: Dict[str,str]` | `agents/stage4_physical/*.py`, `tests/unit/`, `runs/<task>/**` | macOS-inferred `drc_clean` / `lvs_match` MUST surface as `StageStatus.UNDETERMINED`. |
| 6 | `orchestrator_budget_resume` | Orchestrator | [`PipelineResult`](../../../orchestrator/pipeline_orchestrator.py) | `run_id: str`; `budget: Budget`; `resume_state: ResumeState`; `final_verdict: Verdict` | `orchestrator/pipeline_orchestrator.py`, `tests/`, `runs/<task>/**` | `Budget.fail_closed_on_budget_exhaustion=True` → exhausted budget = `UNDETERMINED`. |
| 7 | `canonical_pipeline_bundle` | Orchestrator | n/a | `PipelineRunResult` persisted to `runs/<run_id>/state.json` | `orchestrator/`, `scripts/`, `runs/<task>/**` | Every run produces a single canonical JSON manifest consumable by the dashboard / GitHub Action. |
| 8 | `kg_rag_memory_tier_0` | Memory | n/a | per-run JSON memory (Tier 0) using existing `PipelineRunResult` | `shared/memory_*` (new), `runs/<task>/**` | Tier 0 is a passive write of `PipelineRunResult` — no behaviour change to existing runs. |

---

## Ordering rationale

1. **Stage 1 first** — the Stage 1 false-PASS is the most prominent
   soundness hole. It must close before any orchestrator claims
   `final_verdict=EQUIVALENT`.
2. **Stage 2 coverage second** — coverage truth is independent of Stage
   1; can land in parallel.
3. **Stage 3 module splice + CEX loop third** — depends on Stage 1
   closing the heal→FEC loop, because Stage 3's CEX repair will reuse
   the same `FECGateResult` shape.
4. **Timing truth split fourth** — small, low-risk; can land any time
   after the contracts exist.
5. **Stage 4 truth policy fifth** — depends on a Linux PDK install (per
   audit, `gf180mcu` is the next target), but the type-level fix can
   land independently.
6. **Orchestrator budget + resume sixth** — useful once stages report
   typed results.
7. **Canonical bundle seventh** — finalize the per-run JSON manifest.
8. **KG/RAG Tier 0 last** — passive consumer; no soundness pressure to
   land it early.

---

## What this task does NOT do

- Does not migrate any stage. No edits to `agents/`, `orchestrator/`,
  `foundation/`, `core/`, `kg/`, `dashboard.py`, `cli.py`.
- Does not modify `shared/formal_equivalence.py`.
- Does not change `shared/__init__.py` — `shared.types` is imported
  directly (e.g. `from shared.types import Verdict`) so re-exporting
  through the package's `__init__.py` is deferred.
- Does not introduce a runtime dependency on the new types — legacy
  consumers still see legacy types.

This is the **type-only** lock task. Behaviour of every existing stage
is unchanged.
