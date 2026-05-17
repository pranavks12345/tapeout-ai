# foundation_hardening_prompt.md

## Task

Implement `foundation_unified_db_typed_schema` (roadmap task 4): typed `UnifiedDatabase` schema + `serialize.py` round-trip + contract test on picorv32. **No behaviour change.**

Read first:
- [runs/deep_stage_technical_audit/artifacts/foundation_deep_audit.md](../artifacts/foundation_deep_audit.md)
- [docs/FOUNDATION_HARDENING_PLAN.md](../../../docs/FOUNDATION_HARDENING_PLAN.md)
- [docs/RTL_TO_GDSII_PIPELINE.md](../../../docs/RTL_TO_GDSII_PIPELINE.md) §"Stage 0 — Foundation"
- [docs/TESTING_RULES.md](../../../docs/TESTING_RULES.md)

## Allowed files

- `foundation/types.py` (NEW) — typed `UnifiedDatabase`, `Module`, `Signal`, `Port`, `ClockDomain`, `FSM`, `ParseReport`, `Dialect`, `SDCData`, `VCDSummary`, `HealthCheck`.
- `foundation/serialize.py` (NEW) — `save(db, path)` / `load(path) -> UnifiedDatabase` round-trip.
- `foundation/foundation_orchestrator.py` (signature only: add `-> UnifiedDatabase` annotation + `to_typed()` method).
- `tests/unit/test_unified_db_contract.py` (NEW).
- `tests/unit/test_foundation_serialize.py` (NEW).
- `runs/foundation_unified_db_typed_schema/`.

## Forbidden files

Everything not listed above. No edits to other `foundation/*.py`, no `agents/*`, no `orchestrator/*`, no `shared/*`, no `kg/*`, no `core/*`.

## Behaviour constraints

- `build_foundation(path)` returns the same legacy object today *plus* exposes a typed view via `to_typed()`.
- The typed view's fields mirror the legacy fields one-to-one. No new derived fields.
- Picorv32 numbers MUST match what's recorded today (modules=8, clocks=2, fsms=2, signals=259).

## Required tests

1. **Unit.** Each dataclass round-trips JSON byte-identical (modulo timestamps).
2. **Unit.** Each dataclass has explicit defaults; constructs validly from an empty input.
3. **Integration.** `build_foundation(picorv32_path).to_typed()` returns `modules=8, clocks=2, fsms=2, signals=259`.
4. **Round-trip.** `save(db, p) / load(p) == db` (byte-identical modulo timestamps).
5. **Reproducibility.** Two `build_foundation(picorv32) → save → load → diff` cycles produce zero diff.

## Required artifacts

- `runs/foundation_unified_db_typed_schema/RESULTS.md` (TESTING_RULES.md template).
- `runs/foundation_unified_db_typed_schema/results/results.json` (8 metrics with `n/a` for FEC; reproducibility = `byte_identical`).
- `runs/foundation_unified_db_typed_schema/artifacts/picorv32_db.json` (pinned reference).
- `runs/foundation_unified_db_typed_schema/artifacts/typecheck.log`.
- `runs/foundation_unified_db_typed_schema/artifacts/changed_files.txt`.
- `runs/foundation_unified_db_typed_schema/artifacts/allowed_files.txt`.
- `runs/foundation_unified_db_typed_schema/claim_boundaries.md`.
- `runs/foundation_unified_db_typed_schema/reproducer.sh`.
- `runs/foundation_unified_db_typed_schema/prompts/next_prompt.md` (likely `foundation_db_save_load` if not folded in, or `s1_fec_gate_against_original`).

## Done criteria

- All five tests pass.
- `make forbidden-file-check TASK=foundation_unified_db_typed_schema` passes.
- `make validate-task TASK=foundation_unified_db_typed_schema` passes.
- `RESULTS.md` declares: types only, no behaviour change.

## Final bundle

`make package-task TASK=foundation_unified_db_typed_schema`. Print path, size, SHA256.
