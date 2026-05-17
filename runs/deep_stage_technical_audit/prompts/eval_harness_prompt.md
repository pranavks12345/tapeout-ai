# eval_harness_prompt.md

## Task

Implement `eval_harness_e2e_v1` (roadmap task 12): a single command that produces per-stage 8-metric numbers + reproducibility + cost for the full pipeline on a labelled cohort.

Read first:
- [runs/deep_stage_technical_audit/artifacts/eval_benchmark_deep_audit.md](../artifacts/eval_benchmark_deep_audit.md)
- [docs/EVAL_HARNESS_PLAN.md](../../../docs/EVAL_HARNESS_PLAN.md)
- [.claude/skills/eval-harness/SKILL.md](../../../.claude/skills/eval-harness/SKILL.md)
- [.claude/skills/pipeline-testing/SKILL.md](../../../.claude/skills/pipeline-testing/SKILL.md)
- [docs/TESTING_RULES.md](../../../docs/TESTING_RULES.md)
- [docs/DASHBOARD_AND_OUTPUT_PLAN.md](../../../docs/DASHBOARD_AND_OUTPUT_PLAN.md) §"results.json schema"

## Allowed files

- `benchmarks/run_e2e_eval.py` (NEW).
- `benchmarks/eval_cohort.py` (NEW) — labelled FSM cohort + picorv32 entry.
- `benchmarks/eval_negative_cohort.py` (NEW) — negative cohort (unrecoverable / bad SDC / synthetic).
- `tests/integration/test_eval_harness.py` (NEW).
- `runs/eval_harness_e2e_v1/`.

## Forbidden files

Everything not listed above. **No edits to `agents/`, `orchestrator/`, `shared/`, `foundation/`, `core/`, `kg/`.** The harness only reads from outside; never mutates.

## Behaviour constraints

- The harness runs each cohort entry through the pipeline (via `orchestrator.run_pipeline` or equivalent CLI).
- Emits a single canonical `results.json` per case (schema from [docs/DASHBOARD_AND_OUTPUT_PLAN.md](../../../docs/DASHBOARD_AND_OUTPUT_PLAN.md)).
- Aggregates into `cohort_summary.json` with mean + p95 + per-metric histogram + cohort-wide `false_safe_rate`.
- Runs every cohort entry **twice** to verify byte-identical reproducibility (modulo whitelisted timestamps).
- Records cost per stage + per model.

## Required tests

1. **Unit.** `eval_cohort` enumerates the FSM cohort + picorv32 + the negative cohort.
2. **Integration.** Run the harness on a 3-entry subset (FSM4 + FSM88 + picorv32) → 3 `results.json` + 1 `cohort_summary.json`.
3. **Reproducibility.** Each entry runs twice; byte-identical `results.json` (modulo whitelisted timestamp fields).
4. **Schema.** Every emitted `results.json` validates against the schema in [docs/DASHBOARD_AND_OUTPUT_PLAN.md](../../../docs/DASHBOARD_AND_OUTPUT_PLAN.md).

## Required artifacts

- `runs/eval_harness_e2e_v1/RESULTS.md`.
- `runs/eval_harness_e2e_v1/results/results.json` (the meta — eval-of-the-eval; 8 metrics for the harness itself: most `n/a`, `reproducibility=byte_identical`).
- `runs/eval_harness_e2e_v1/artifacts/cohort_summary.json`.
- `runs/eval_harness_e2e_v1/artifacts/per_case/<case>/results.json` (one per entry).
- `runs/eval_harness_e2e_v1/artifacts/changed_files.txt`, `allowed_files.txt`.
- `runs/eval_harness_e2e_v1/claim_boundaries.md`.
- `runs/eval_harness_e2e_v1/reproducer.sh`.

## Done criteria

- All four tests pass.
- The 3-entry subset produces correct numbers; numbers documented in `claim_boundaries.md` (no inflated claims).
- `make forbidden-file-check` + `make validate-task` pass.

## Final bundle

`make package-task TASK=eval_harness_e2e_v1`. Print path, size, SHA256.
