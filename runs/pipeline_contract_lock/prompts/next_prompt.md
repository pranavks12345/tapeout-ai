# Next prompt — after pipeline_contract_lock

Use this exact text as the next Claude CLI session's starting prompt.

The pipeline contract types now exist in `shared/types.py` with 36
passing tests. The single highest-leverage next task is closing the
Stage 1 false-PASS hole by gating every heal cycle on an FEC verdict
against the original RTL.

---

# s1_fec_gate_against_original

We are wiring Stage 1 healing onto the typed contract layer **and**
closing the false-PASS hole the deep audit identified: Stage 1 today
returns `success=True` when RTL compiles cleanly even if the heal
silently altered semantics.

Read first:

- CLAUDE.md
- docs/TESTING_RULES.md
- docs/TASK_LIFECYCLE.md
- docs/PIPELINE_CONTRACTS.md
- docs/PROMPT_PATTERNS.md §2 "Implementation task"
- shared/types.py (the contract layer locked by pipeline_contract_lock)
- runs/pipeline_contract_lock/RESULTS.md
- runs/pipeline_contract_lock/artifacts/migration_plan.md (row 1)
- runs/deep_stage_technical_audit/artifacts/stage1_healing_deep_audit.md

## Allowed files

- agents/stage1_healing/stage1_orchestrator.py
- agents/stage1_healing/ultimate_stage1_orchestrator.py (only if imported by the call site)
- tests/unit/test_pipeline_contracts.py (extend with S1 fixtures only)
- tests/integration/test_s1_fec_gate.py (NEW)
- runs/s1_fec_gate_against_original/**

## Forbidden files

- shared/formal_equivalence.py (FEC engine is frozen for this task)
- shared/types.py (the contracts are locked)
- foundation/*, kg/*, core/*, dashboard.py, cli.py
- agents/stage2_verification/*, agents/stage3_optimization/*, agents/timing/*, agents/stage4_physical/*
- orchestrator/* (the orchestrator binding is a separate task)
- tests/unit/test_formal_equivalence.py (must not be modified — only run)

## Required tests

1. **Unit.** Stage 1 result whose `final_code` equals `original_code`
   surfaces as `Verdict.UNDETERMINED` until FEC has run (not auto-PASS).
2. **Unit.** Stage 1 result with semantic mutation in `final_code`
   surfaces as `Verdict.NOT_EQUIVALENT` with `CounterexampleRef.exists=True`,
   and the heal is rolled back (`final_code == original_code`).
3. **Unit.** Stage 1 result with compile-clean + FEC-EQUIVALENT
   surfaces as `Verdict.EQUIVALENT` with at least one
   `EvidenceKind.FEC` artifact attached.
4. **Integration.** End-to-end smoke on the smallest FSM fixture: heal,
   FEC-gate, and report the typed `StageResult`. Validate via
   `validate_stage_result` — must return zero issues.
5. **Negative.** A Stage 1 run whose FEC times out at the configured
   wall-clock budget MUST surface as `StageStatus.UNDETERMINED` with
   `timed_out=True`. Never `StageStatus.PASS`.

## Required metrics (in `runs/s1_fec_gate_against_original/results/results.json`)

- `false_equivalent_rate` (over the labeled golden_tests fixture cohort) — MUST be 0.0
- `false_not_equivalent_rate`
- `undetermined_rate`
- `cex_extraction_success_rate`
- `timeout_rate`
- `mean_runtime_s`
- `p95_runtime_s`
- `reproducibility`: `byte_identical` over two runs

## Required artifacts

- runs/s1_fec_gate_against_original/RESULTS.md (with product-readiness verdict)
- runs/s1_fec_gate_against_original/results/results.json
- runs/s1_fec_gate_against_original/artifacts/claim_boundaries.md
- runs/s1_fec_gate_against_original/artifacts/changed_files.txt
- runs/s1_fec_gate_against_original/artifacts/allowed_files.txt
- runs/s1_fec_gate_against_original/logs/pytest_unit.log
- runs/s1_fec_gate_against_original/logs/pytest_integration.log
- runs/s1_fec_gate_against_original/logs/validation.log
- runs/s1_fec_gate_against_original/prompts/next_prompt.md
- python scripts/validate_task_artifacts.py runs/s1_fec_gate_against_original (PASS)
- python scripts/package_task_artifacts.py runs/s1_fec_gate_against_original

## Done criteria

- Stage 1 returns BOTH the legacy `Stage1Result` AND a typed
  `StageResult` (additive — see migration_plan.md row 1).
- All five tests above pass.
- `false_equivalent_rate = 0.0` on the golden_tests + FSM cohort.
- Full unit suite (FEC + contracts + healer-window) still passes
  (222 passed, 1 skipped).
- `RESULTS.md` carries a `product-readiness verdict` line.

## Final summary must answer

1. files changed (paths, one per line)
2. commands run (copy-pasteable, in order)
3. tests run (what passed / what failed)
4. blockers
5. bundle path (absolute) + SHA256
6. validation status (PASS / FAIL from validate_task_artifacts.py)
7. readiness verdict (product-ready / not product-ready)
8. exact next prompt
