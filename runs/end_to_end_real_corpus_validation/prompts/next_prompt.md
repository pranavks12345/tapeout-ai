# Next prompt — after end_to_end_real_corpus_validation

Use this exact text as the next Claude CLI session's starting prompt.

---

# stage2_testbench_gen_fix

This task is the natural follow-up to
`end_to_end_real_corpus_validation`. The end-to-end real corpus
validation surfaced a HARD blocker: every real FSM module driven
through `PipelineOrchestrator.run()` surfaces typed Stage 2 ERROR
with the message:

```
Testbench: TempFileManager.create_file() got multiple values for
argument 'suffix'
```

This is a kwarg-collision bug in `agents/stage2_verification/*`'s
testbench-generation path. It prevents Stage 3 / Timing / Stage 4
from ever being reached on real RTL via the orchestrator chain.

This task fixes the bug AND adds a regression test so it cannot
silently regress.

Read first:

- CLAUDE.md
- docs/TESTING_RULES.md
- docs/TEST_REALISM_STANDARD.md
- docs/PIPELINE_CONTRACTS.md
- agents/stage2_verification/testbench_agent.py (READ — locate the bug)
- agents/stage2_verification/stage2_orchestrator.py
- agents/stage2_verification/simulation_agent.py
- shared/* (TempFileManager — likely shared/utils/tempfile_manager.py)
- runs/end_to_end_real_corpus_validation/RESULTS.md (the finding)
- runs/end_to_end_real_corpus_validation/logs/per_module/2012_q2b.log
  (the stack trace context)

## Goal

1. Reproduce the failure with a unit test that drives the affected
   code path on a real FSM RTL fixture (FSM1/2012_q2b.v).
2. Locate the call site where `TempFileManager.create_file()` is
   invoked with `suffix=` duplicated (likely a caller passing
   `suffix` as a kwarg AND the manager defaulting another `suffix`).
3. Fix the SMALLEST possible change to resolve the kwarg collision.
4. Re-run the end_to_end_real_corpus_validation harness on the
   same FSM modules and confirm Stage 3 / Timing / Stage 4 are
   reached (or surface typed UNDETERMINED for an honest reason —
   not for a Python error).

## Allowed files

- agents/stage2_verification/* (the bug lives here; minimal diff)
- shared/utils/* (if TempFileManager itself needs the signature fix)
- tests/unit/test_stage2_testbench_gen_fix.py (NEW — regression test)
- runs/stage2_testbench_gen_fix/**

## Forbidden files

- shared/formal_equivalence.py
- shared/types.py
- agents/stage1_healing/*, agents/stage3_optimization/*,
  agents/timing/*, agents/stage4_physical/* (frozen)
- orchestrator/pipeline_orchestrator.py
- foundation/*, kg/*, core/*, dashboard.py, cli.py

## Required tests

- `regression` — a unit test that reproduces the kwarg-collision
  failure on a real FSM RTL fixture WITHOUT the fix; with the fix
  applied, the test passes (Stage 2 surfaces typed PASS or a
  typed-honest UNDETERMINED — NOT a Python TypeError).
- `negative` — a unit test that the typed Stage 2 surface still
  surfaces ERROR when a genuinely-broken testbench-gen path is
  triggered (so we don't fix the bug by silently swallowing all
  errors).
- `real_subset` — re-run the end_to_end_real_corpus_validation
  harness on at least one real FSM and confirm the pipeline
  advances past Stage 2.

## Done criteria

- The kwarg-collision exception no longer fires on the affected
  RTL fixtures.
- The Stage 2 typed surface contract is unchanged (PASS / FAIL /
  UNDETERMINED / ERROR mapping rules from
  `stage2_typed_contract_migration` remain authoritative).
- `runs/end_to_end_real_corpus_validation` harness re-run shows
  the same modules now advancing further (Stage 3 / Timing
  reached, even if those surface their own honest UNDETERMINED).
- Full unit + integration suites remain green.

## Final summary must answer

create stage2_testbench_gen_fix_bundle.zip

1. files changed (paths, one per line)
2. commands run (copy-pasteable, in order)
3. tests run (what passed / what failed)
4. before/after end-to-end behaviour on the FSM corpus
5. blockers
6. bundle path (absolute) + SHA256
7. validation status (validate_task_artifacts.py + validate_test_realism.py)
8. readiness verdict (scoped to Stage 2 testbench-gen fix)
9. exact next prompt — likely `linux_sign_off_validation` (run the
   full pipeline on a Linux host with Magic + netgen installed to
   close the broad_product_ready gate)
