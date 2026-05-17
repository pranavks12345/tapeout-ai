# dashboard_output_prompt.md — `output_canonical_bundle`

Runs in week 2 after Tier 0 memory lands.

## Prompt to paste into the next Claude Code session

> You are continuing the RTL-AUTOPILOT reset. Read [docs/DASHBOARD_AND_OUTPUT_PLAN.md](../../../docs/DASHBOARD_AND_OUTPUT_PLAN.md), [.claude/skills/dashboard-output/SKILL.md](../../../.claude/skills/dashboard-output/SKILL.md), [cli.py](../../../cli.py), [report_generator.py](../../../report_generator.py) first.
>
> Task: **`output_canonical_bundle`**. Goal: every CLI run writes its output as a canonical bundle under `runs/<run_id>/` instead of scattering into `output/`. New `shared/bundle/` module owns the write; `report_generator.py` becomes a thin renderer over `results.json`.
>
> Allowed files:
> - `shared/bundle/__init__.py` (NEW)
> - `shared/bundle/writer.py` (NEW) — atomic per-stage manifest writer; `RESULTS.md` writer; `results.json` writer; `reproducer.sh` writer.
> - `shared/bundle/schema.py` (NEW) — `results.json` schema from DASHBOARD_AND_OUTPUT_PLAN.md.
> - `cli.py` — `--output` defaults to `runs/<run_id>/`; legacy `output/` continues to receive a copy with a deprecation note (for backward-compat in one release).
> - `report_generator.py` — read `results.json`, render HTML; **no** in-memory pipeline state coupling.
> - `tests/integration/test_canonical_bundle.py` (NEW)
> - `runs/output_canonical_bundle/**`
>
> Forbidden:
> - Modifying stage internals (`agents/stage<N>_*/`).
> - Writing to `output/`, `outputs/`, or `test_output/` as new sources of truth.
> - HTML report that displays a number not present in `results.json`.
>
> Method:
> 1. Define the schema in code (`shared/bundle/schema.py`).
> 2. Writer creates `runs/<run_id>/{RESULTS.md, results/results.json, manifest.json, claim_boundaries.md, reproducer.sh, artifacts/<stage>/manifest.json, ...}`.
> 3. `cli.py` calls the writer at end of run.
> 4. `report_generator.py` reads `results.json` only.
> 5. Integration test: run pipeline on a small FSM; assert every required path exists; assert SHA256s in `manifest.json` match the files; assert `reproducer.sh` regenerates byte-identical `results.json`.
>
> Evidence:
> - Bundle complete on FSM4 / FSM83 / FSM88.
> - Reproducer: `bash reproducer.sh` regenerates `results.json` byte-identically (modulo timestamps + run_id).
> - 8 metrics (where applicable): `reproducibility = byte_identical`.
>
> Done: `runs/output_canonical_bundle/RESULTS.md` verdict = product-ready; `make validate-task` PASS; FSM cohort run end-to-end with new bundle layout.

## Why this task

- Replaces three live output conventions (`output/`, `outputs/`, `test_output/`) with one.
- Unblocks dashboard MVP (week 5).
- Forces every claim to live in `results.json` (no more HTML-only marketing numbers).
