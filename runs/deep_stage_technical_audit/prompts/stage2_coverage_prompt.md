# stage2_coverage_prompt.md

## Task

Implement `s2_coverage_real_numbers` (roadmap task 7): diagnose and fix the `coverage: 0.0` regression so Stage 2 produces real coverage numbers on the FSM cohort.

Read first:
- [runs/deep_stage_technical_audit/artifacts/stage2_verification_deep_audit.md](../artifacts/stage2_verification_deep_audit.md)
- [benchmarks/results/fsm_full_pipeline/summary_1778545889.json](../../../benchmarks/results/fsm_full_pipeline/summary_1778545889.json) (every FSM has `coverage: 0.0`)
- [agents/stage2_verification/coverage_agent.py](../../../agents/stage2_verification/coverage_agent.py)
- [agents/stage2_verification/verilator_coverage.py](../../../agents/stage2_verification/verilator_coverage.py)
- [docs/TESTING_RULES.md](../../../docs/TESTING_RULES.md)

## Allowed files

- `agents/stage2_verification/coverage_agent.py` (refactor + fix).
- `agents/stage2_verification/verilator_coverage.py` (flag + path fix).
- `agents/stage2_verification/coverage_fix.py` (NEW — root-cause diagnosis).
- `tests/unit/test_verilator_coverage.py` (NEW).
- `tests/integration/test_stage2_coverage_real.py` (NEW).
- `runs/s2_coverage_real_numbers/`.

## Forbidden files

Everything not listed above. No `agents/stage1_healing/`, no `agents/stage3_optimization/`, no `orchestrator/`, no `foundation/`, no `shared/`.

## Behaviour constraints

- On FSM4 / FSM83 / FSM88, post-fix `coverage > 0.0`.
- Gap-targeted regen: when `coverage < target`, the agent emits `uncovered_transitions: list[str]` and re-invokes `TestbenchAgent` with that list as a hint; loop bounded by Stage 2 budget.
- Do NOT inflate coverage numbers — the test must compile + simulate; the coverage is measured, not fabricated.

## Required tests

1. **Unit (`test_verilator_coverage.py`).** Run `run_verilator_coverage(fsm4_path, tb_path)` → `coverage.dat` exists; parsed coverage > 0.
2. **Integration (`test_stage2_coverage_real.py`).** Stage 2 end-to-end on FSM4 → `Stage2Result.coverage > 0`.
3. **Integration.** FSM83 + FSM88 same.
4. **Negative.** A testbench that never enters the FSM → `coverage_unavailable` flag set; not surfaced as `coverage = 0.0 PASS`.

## Required eight metrics

- `coverage_target_hit_rate` ≥ 0.5 on FSM4/83/88 (baseline).
- `mean_runtime_s`, `p95_runtime_s`, `reproducibility=byte_identical`.
- Other FEC-flavored metrics are `n/a` (coverage is not a FEC verdict).

## Required artifacts

- `runs/s2_coverage_real_numbers/RESULTS.md`.
- `runs/s2_coverage_real_numbers/results/results.json`.
- `runs/s2_coverage_real_numbers/artifacts/stage2/coverage.json` per FSM.
- `runs/s2_coverage_real_numbers/artifacts/changed_files.txt`.
- `runs/s2_coverage_real_numbers/artifacts/allowed_files.txt`.
- `runs/s2_coverage_real_numbers/claim_boundaries.md`.
- `runs/s2_coverage_real_numbers/reproducer.sh`.

## Done criteria

- All four tests pass.
- FSM4/83/88 produce non-zero coverage on a fresh run.
- `make forbidden-file-check` + `make validate-task` pass.

## Final bundle

`make package-task TASK=s2_coverage_real_numbers`. Print path, size, SHA256.
