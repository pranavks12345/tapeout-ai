# FOUNDATION_HARDENING_PLAN.md

Hardening plan for Stage 0 (Foundation). Bounded, sequenced, test-first. Companion to [runs/deep_stage_technical_audit/artifacts/foundation_deep_audit.md](../runs/deep_stage_technical_audit/artifacts/foundation_deep_audit.md).

**Scope.** Foundation is one of the two P0 dependencies for everything else (the other is the cross-stage pipeline contract). The hardening plan is split into five tasks; each is a separate `runs/<task>/` bundle with its own RESULTS.md.

**Hard constraints.**
- No edits outside the declared `allowed_files.txt` per task.
- No behaviour change in the first task (types only).
- Every task ships with: round-trip / contract test, run on picorv32 + the FSM cohort, claim boundaries.
- Failure modes documented up front per [docs/TESTING_RULES.md](TESTING_RULES.md) §2.

---

## Task 1 — `foundation_unified_db_typed_schema`

**Goal.** Define typed dataclasses for `UnifiedDatabase`, `Module`, `Signal`, `Port`, `ClockDomain`, `FSM`, `ParseReport`, `Dialect`, `SDCData`, `VCDSummary`, `HealthCheck`. No behaviour change in `foundation/foundation_orchestrator.py`; the orchestrator returns the same object today *and* a typed view.

**Allowed files.**
- `foundation/types.py` (NEW)
- `foundation/foundation_orchestrator.py` (signature only — add `-> UnifiedDatabase` annotation and `to_typed()` method)
- `tests/unit/test_unified_db_contract.py` (NEW)
- `runs/foundation_unified_db_typed_schema/`

**Forbidden files.**
- All of `foundation/*.py` except `foundation_orchestrator.py` (signature only)
- `agents/*`, `orchestrator/*`, `shared/*`, `kg/*`, `core/*`, `cli.py`, `dashboard.py`

**Tests.**
1. **Unit.** Every dataclass round-trips JSON (`UnifiedDatabase.from_json(db.to_json()) == db` modulo timestamps).
2. **Unit.** Every dataclass has explicit field defaults that survive an empty-input case.
3. **Integration.** `build_foundation(picorv32_path)` produces a typed `UnifiedDatabase` whose dict matches the legacy `UnifiedDatabase` produced today (structural diff = 0).
4. **Reproducibility.** Same input → byte-identical `db.json` (modulo `timestamp`, `schema_version`).

**Expected artifacts.**
- `runs/foundation_unified_db_typed_schema/RESULTS.md`
- `runs/foundation_unified_db_typed_schema/artifacts/typecheck.log`
- `runs/foundation_unified_db_typed_schema/artifacts/picorv32_db.json` (pinned)
- `runs/foundation_unified_db_typed_schema/artifacts/changed_files.txt`
- `runs/foundation_unified_db_typed_schema/results/results.json`

**Done criteria.**
- Typed schema doc included in `RESULTS.md`.
- All four tests pass.
- `make forbidden-file-check` passes.
- `make validate-task` passes.

---

## Task 2 — `foundation_db_save_load`

**Goal.** Implement `foundation/serialize.py` so `UnifiedDatabase` can be saved and reloaded without losing information. Downstream stages can be re-run from a saved DB (the orchestrator resume story depends on this).

**Allowed files.**
- `foundation/serialize.py` (NEW)
- `tests/unit/test_foundation_serialize.py` (NEW)
- `runs/foundation_db_save_load/`

**Forbidden files.** Everything else under `foundation/`, `agents/`, `orchestrator/`, `shared/`, `kg/`, `core/`.

**Tests.**
1. **Unit.** Round-trip on a trivial 1-module RTL.
2. **Integration.** Round-trip on picorv32.
3. **Negative.** A truncated `db.json` raises a typed `FoundationLoadError` (no silent partial load).
4. **Reproducibility.** Two `save → load → save` cycles produce byte-identical bytes (modulo timestamps).

**Done criteria.** `db.json` and `db.pkl` round-trip on picorv32. Tests pinned.

---

## Task 3 — `foundation_sv_preelab_v1`

**Goal.** Replace the soft-warning behaviour of `_verify_parse_completeness_paths` with explicit per-file error surfacing. **Continue the rest of the bundle** rather than crashing. Foundation-side prep for the eventual ibex attempt (roadmap task 21).

**Allowed files.**
- `foundation/sv_preelab.py` (NEW)
- `foundation/foundation_orchestrator.py` (small change in `_parse_design`/`_verify_parse_completeness_paths` to call the new helper; preserve current public API)
- `tests/unit/test_foundation_sv_preelab.py` (NEW)
- `runs/foundation_sv_preelab_v1/`

**Forbidden files.** All other `foundation/*.py`; all other subsystems.

**Tests.**
1. **Unit.** A file with `logic`/`always_ff` post-sv2v → `parse_report` row `status=sv_post_elab_failed`, `reason="sv_features_remain"`.
2. **Integration.** B3 SV cohort: every file passes pre-elab cleanly.
3. **Integration.** ibex submodule: per-file pass/fail manifest is produced; total bundle does not crash.
4. **Negative.** sv2v binary absent → `FoundationError(reason=SV2V_MISSING)` raised before parsing.

**Done criteria.** ibex parses to **a per-file manifest** (not "succeeds end-to-end" — that's a later task). Tests pinned.

---

## Task 4 — `foundation_fsm_extractor_consistency`

**Goal.** Reconcile FSM counts and naming across `fsm_extractor.py`, `design_enricher.py`, `design_metrics.py`. Pin the resolution in tests.

**Allowed files.**
- `foundation/fsm_extractor.py` (refactor only; same public API)
- `foundation/design_enricher.py` (consume the resolved view; no new fields)
- `tests/unit/test_fsm_extractor_consistency.py` (NEW)
- `runs/foundation_fsm_extractor_consistency/`

**Forbidden files.** Everything else.

**Tests.**
1. 1-process FSM fixture → 1 FSM, named after the state register.
2. 2-process FSM fixture → 1 FSM with split states.
3. Anonymous-state FSM fixture → 1 FSM with deterministic name (`fsm_<state_signal>`).
4. NYU GUIDE FSM cohort: enricher count = extractor count for every design.

**Done criteria.** Two-truth problem resolved. Tests pinned on the cohort.

---

## Task 5 — `foundation_metrics_one_truth`

**Goal.** Collapse `DesignMetrics` + `EnrichedDesign` overlap into a single derived view of `UnifiedDatabase`. No new fields; remove duplicates.

**Allowed files.**
- `foundation/design_metrics.py`, `foundation/design_enricher.py` (refactor; same public API)
- `tests/unit/test_foundation_metrics_one_truth.py` (NEW)
- `runs/foundation_metrics_one_truth/`

**Tests.** On picorv32 + FSM cohort, every count appears in exactly one place; consumers (Stage 1, Stage 3) read it from the single canonical location.

---

## Sequencing & timeline

| Task | Depends on | Estimated effort | Risk |
|---|---|---|---|
| 1 `foundation_unified_db_typed_schema` | — | 1 session | low (types only) |
| 2 `foundation_db_save_load` | 1 | 1 session | low |
| 3 `foundation_sv_preelab_v1` | 1 | 1–2 sessions | medium (ibex surface) |
| 4 `foundation_fsm_extractor_consistency` | 1 | 1 session | low |
| 5 `foundation_metrics_one_truth` | 1, 4 | 1 session | low |

Tasks 1, 2, 4, 5 are nominal small refactors. Task 3 is the riskier one — it changes a soft-warning into a hard surface, which may expose ibex files that currently fail silently.

Foundation hardening **does not require** Stage 1/2/3/4 to change. It is an enabler.

---

## Why this order

- **Task 1 first** — every other task's tests need the typed schema to compare against.
- **Task 2 second** — unblocks the orchestrator's resume story (`state.json` per stage).
- **Task 3 third** — gates the ibex end-to-end attempt (roadmap task 34).
- **Tasks 4 + 5** — internal cleanup; safe to defer if other priorities arise.

---

## Compliance with TESTING_RULES.md

Every task above must produce:

1. Unit tests — yes (listed per task).
2. Integration tests — yes (picorv32 / FSM cohort / ibex per task).
3. At least one real RTL case — yes (picorv32 mandatory; ibex on task 3).
4. At least one negative / broken case — yes (listed per task).
5. Runtime measurements — yes (picorv32 baseline ~2 s; pin in `results.json`).
6. Failure-mode documentation — yes (each task's RESULTS.md).
7. JSON benchmark / result artifact — yes (`results/results.json` per task).
8. Explicit claim boundary — yes (`claim_boundaries.md` per task).

Foundation is not verdict-producing, so the eight FEC/FV/sim/repair metrics are reported as `n/a` with explicit justification per [docs/TESTING_RULES.md](TESTING_RULES.md) §3.
