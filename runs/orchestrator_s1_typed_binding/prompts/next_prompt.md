# Next prompt — after orchestrator_s1_typed_binding

Use this exact text as the next Claude CLI session's starting prompt.

---

# orchestrator_reheal_loop_typed_binding

This task is the natural follow-up to `orchestrator_s1_typed_binding`.
The initial Stage 1 binding gate is wired in — but the orchestrator's
OUTER re-heal loop (when Stage 3 breaks compilation and Stage 1 runs
again) does NOT currently call the FEC gate on the re-heal output.
This task closes that gap so EVERY Stage 1 invocation is gated, not
just the first one.

Read first:

- CLAUDE.md
- docs/TESTING_RULES.md
- docs/TASK_LIFECYCLE.md
- docs/PIPELINE_CONTRACTS.md
- docs/PROMPT_PATTERNS.md §2 "Implementation task"
- shared/types.py (StageResult / Verdict / PipelineRunResult — locked)
- agents/stage1_healing/stage1_orchestrator.py (READ — frozen this task)
- orchestrator/pipeline_orchestrator.py (READ — modify in this task)
- runs/orchestrator_s1_typed_binding/RESULTS.md
- runs/orchestrator_s1_typed_binding/artifacts/claim_boundaries.md

## Goal

Inside `PipelineOrchestrator.run()`'s outer healing loop, after every
re-heal in `self._run_stage1(broken_path, ...)`, call
`self._apply_stage1_fec_gate_and_decide(result.stage1)` and refuse to
re-enter Stage 2/Stage 3 if the typed status is not `PASS`. Each gated
re-heal must publish its typed `StageResult` into
`PipelineResult.stages_typed` so the aggregate `PipelineRunResult`
reflects every Stage 1 invocation, not just the first.

## Allowed files

- orchestrator/pipeline_orchestrator.py
- tests/unit/test_orchestrator_reheal_binding.py (NEW)
- tests/integration/test_orchestrator_reheal_binding.py (NEW)
- runs/orchestrator_reheal_loop_typed_binding/**

## Forbidden files

- shared/formal_equivalence.py
- shared/types.py
- agents/stage1_healing/stage1_orchestrator.py
- agents/stage2_verification/*, agents/stage3_optimization/*,
  agents/timing/*, agents/stage4_physical/*
- foundation/*, kg/*, core/*, dashboard.py, cli.py

## Required tests

1. **Unit.** Re-heal loop where the FIRST Stage 1 → PASS, Stage 3
   "breaks" compile, re-heal Stage 1 → PASS again. The cohort records
   TWO `stages_typed` entries with `gate_invoked` count=2.
2. **Unit.** Re-heal where the second Stage 1 → NEQ. Orchestrator MUST
   NOT re-enter Stage 2 on the second pass.
3. **Unit.** Re-heal where the second Stage 1 → UNDETERMINED. Same as
   above; never advance.
4. **Negative.** Re-heal where the gate raises on the second pass.
   ERROR is published; orchestrator stops; no Stage 2/3 re-entry.
5. **Integration.** Real Yosys on `tiny_counter` with a forced re-heal
   path — typed aggregate carries two Stage 1 results.

## Required metrics (in
runs/orchestrator_reheal_loop_typed_binding/results/results.json)

- `gate_fire_count_per_run`: histogram of how many times the gate fired
  per cohort case
- `gate_short_circuit_rate`
- `false_equivalent_rate` MUST be 0.0
- `mean_runtime_s` / `p95_runtime_s` / `reproducibility`

## Required artifacts

- runs/orchestrator_reheal_loop_typed_binding/RESULTS.md
- runs/orchestrator_reheal_loop_typed_binding/results/results.json
- runs/orchestrator_reheal_loop_typed_binding/artifacts/claim_boundaries.md
- runs/orchestrator_reheal_loop_typed_binding/artifacts/changed_files.txt
- runs/orchestrator_reheal_loop_typed_binding/artifacts/allowed_files.txt
- runs/orchestrator_reheal_loop_typed_binding/logs/pytest_unit.log
- runs/orchestrator_reheal_loop_typed_binding/logs/pytest_integration.log
- runs/orchestrator_reheal_loop_typed_binding/logs/validation.log
- runs/orchestrator_reheal_loop_typed_binding/prompts/next_prompt.md
- python scripts/validate_task_artifacts.py runs/orchestrator_reheal_loop_typed_binding (PASS)
- python scripts/package_task_artifacts.py runs/orchestrator_reheal_loop_typed_binding

## Done criteria

- Every re-heal Stage 1 invocation runs through the same FEC-gate
  binding as the initial invocation.
- `stages_typed` carries one entry per Stage 1 invocation.
- `PipelineRunResult.product_ready=False` on every cohort case unless
  every Stage 1 invocation closed EQUIVALENT.
- All five tests above pass.
- `false_equivalent_rate = 0.0`.
- Full unit + integration suites still pass (235+/0 unit, 5+/0
  integration baseline).

## Final summary must answer
create orchestrator_reheal_loop_typed_binding_bundle.zip
1. files changed (paths, one per line)
2. commands run (copy-pasteable, in order)
3. tests run (what passed / what failed)
4. blockers
5. bundle path (absolute) + SHA256
6. validation status
7. readiness verdict
8. exact next prompt
