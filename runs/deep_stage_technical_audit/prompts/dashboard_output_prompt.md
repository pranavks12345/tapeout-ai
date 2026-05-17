# dashboard_output_prompt.md

## Task

Implement `output_canonical_bundle` (roadmap task 11): every CLI run writes the canonical `runs/<run>/` bundle. **Dashboard rewrite is NOT in scope here** — that's Phase 5+.

Read first:
- [runs/deep_stage_technical_audit/artifacts/dashboard_output_deep_audit.md](../artifacts/dashboard_output_deep_audit.md)
- [docs/DASHBOARD_AND_OUTPUT_PLAN.md](../../../docs/DASHBOARD_AND_OUTPUT_PLAN.md)
- [docs/RTL_TO_GDSII_PIPELINE.md](../../../docs/RTL_TO_GDSII_PIPELINE.md) §"Pipeline done criteria"
- [docs/TESTING_RULES.md](../../../docs/TESTING_RULES.md)

## Allowed files

- `shared/bundle/__init__.py` (NEW).
- `shared/bundle/writer.py` (NEW) — atomic per-stage writes + `manifest.json` + SHA256.
- `cli.py` (small edit — `--output` writes to `runs/<run>/`; keep legacy `output/` as deprecated with warning).
- `report_generator.py` (rewrite — read `results.json` only; do NOT consume in-process `PipelineResult`).
- `tests/integration/test_canonical_bundle.py` (NEW).
- `runs/output_canonical_bundle/`.

## Forbidden files

Everything not listed above. **In particular do NOT extend `dashboard.py`** — the dashboard rewrite is a separate Phase 5+ task.

## Behaviour constraints

- Every CLI run writes:
  ```
  runs/<run>/
  ├── RESULTS.md
  ├── state.json                # if RunState is wired (from pipeline_contract_lock)
  ├── manifest.json             # SHA256 of every file
  ├── claim_boundaries.md
  ├── reproducer.sh
  ├── results/results.json
  ├── artifacts/<stage>/manifest.json
  └── logs/
  ```
- Atomic writes: temp + rename so a partial write does not corrupt the bundle.
- `report_generator` reads `results.json` only; HTML output renders from the same source as the dashboard.
- Old paths `output/` / `outputs/` / `test_output/` continue to work but log a deprecation warning.

## Required tests

1. **Integration.** CLI run on FSM4 writes the full bundle shape. `make validate-task TASK=<run>` exits 0.
2. **Reproducibility.** `bash runs/<run>/reproducer.sh` regenerates `results/results.json` byte-identically (modulo whitelisted timestamps).
3. **Manifest.** `manifest.json` SHA256 matches every file's actual hash.
4. **Schema.** `results.json` validates against [docs/DASHBOARD_AND_OUTPUT_PLAN.md](../../../docs/DASHBOARD_AND_OUTPUT_PLAN.md) schema.
5. **Deprecation.** Legacy `--output ./output/` still works but logs `WARN: writing to legacy ./output/; future runs should target runs/<task>/`.

## Required artifacts

- `runs/output_canonical_bundle/RESULTS.md`.
- `runs/output_canonical_bundle/results/results.json`.
- `runs/output_canonical_bundle/artifacts/<stage>/manifest.json` (one per stage that ran).
- `runs/output_canonical_bundle/manifest.json`.
- `runs/output_canonical_bundle/claim_boundaries.md`.
- `runs/output_canonical_bundle/reproducer.sh`.
- `runs/output_canonical_bundle/artifacts/changed_files.txt`, `allowed_files.txt`.

## Done criteria

- All five tests pass.
- A fresh CLI run on FSM4 produces the canonical bundle.
- `make forbidden-file-check` + `make validate-task` pass.

## Final bundle

`make package-task TASK=output_canonical_bundle`. Print path, size, SHA256.
