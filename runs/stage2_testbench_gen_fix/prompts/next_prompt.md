# Next prompt — after stage2_testbench_gen_fix

Use this exact text as the next Claude CLI session's starting prompt.

---

# linux_sign_off_validation

This task is the natural follow-up to `stage2_testbench_gen_fix`.
With the Stage 2 kwarg-collision fixed, the pipeline now advances
past Stage 2 on real FSM RTL — the post-fix end-to-end run on
FSM1/2012_q2b.v reached Stage 4 OpenROAD synthesis. The remaining
broad-claim gate is the one the previous `end_to_end_real_corpus_validation`
explicitly named: **Magic DRC + netgen LVS sign-off**, which is
Linux-only.

This task runs the complete pipeline end-to-end on a sampled
batch of REAL upstream modules on a Linux host with Magic +
netgen installed AND emits per-module verified DRC + LVS reports.
This is the only path to a substantiated `broad_product_ready=True`
claim.

Read first:

- CLAUDE.md
- docs/TESTING_RULES.md
- docs/TEST_REALISM_STANDARD.md
- runs/stage2_testbench_gen_fix/RESULTS.md (the Stage 2 fix that
  enabled this task)
- runs/stage4_typed_contract_migration/RESULTS.md (Stage 4's typed
  surface — drc_verified_by_magic / lvs_verified_by_netgen flags)
- runs/end_to_end_real_corpus_validation/RESULTS.md (the methodology
  + the macOS-shortcut regression that this task closes)
- agents/stage4_physical/{drc_agent.py, lvs_agent.py}

## Goal

On a Linux host with the full toolchain (Docker + OpenROAD +
yosys + iverilog + verilator + sv2v + Sky130 PDK + Magic + netgen):

1. Probe tool_availability HONESTLY first (the ENVIRONMENT
   HONESTY RULE from `end_to_end_real_corpus_validation` still
   applies — record what's actually available before any claim).
2. Sample ≥10 real modules from `benchmarks/designs/` (FSMs +
   picorv32_regs + at least one ibex submodule if available).
3. Drive each module through `PipelineOrchestrator.run()`
   end-to-end with a generous wall-clock budget per module
   (~30 min — OpenROAD synth+PnR + Magic DRC + netgen LVS each
   take minutes on real RTL).
4. Capture per-module `PipelineRunResult` JSON dumps + sign-off
   report excerpts (Magic DRC log, netgen LVS log, GDS path).
5. Emit a corpus-level rollup recording per-module:
   - typed status across S1+S2+S3+Timing+S4
   - `drc_verified_by_magic` / `lvs_verified_by_netgen` flags
   - product_ready + final_verdict
   - GDS file path + SHA256

## Allowed files

- runs/linux_sign_off_validation/**
- tests/integration/test_linux_sign_off_validation.py (NEW)

## Forbidden files

- shared/formal_equivalence.py
- shared/types.py
- agents/* (all stages frozen — validation only)
- orchestrator/pipeline_orchestrator.py
- foundation/*, kg/*, core/*, dashboard.py, cli.py

## Required tests (REALISM GATE)

- `real` — at least 10 sampled real modules driven end-to-end
  through `PipelineOrchestrator.run()` with verified Magic DRC +
  netgen LVS.
- `real_subset` — at least 1 case on a real upstream module
  (picorv32 register slice or ibex submodule).
- `negative` — at least 2 cases: a module known to fail DRC; a
  module known to fail LVS.
- `regression` — pin the
  `stage4_typed_contract_migration::test_regression_macos_inferred_drc_lvs_does_not_surface_pass`
  contract: a module that bypasses Magic (e.g. by stubbing
  drc_verified_by_magic=False) MUST surface UNDETERMINED, never
  PASS.
- `reproducibility` — each per-module run twice; byte-identical
  on stable fields (verdicts, evidence kinds, DRC violation
  counts; allow timestamp + GDS hash drift).

## Required metrics

- `n_modules_sampled` (target ≥ 10)
- `n_modules_product_ready` (target ≥ 1 — at least one all-PASS
  end-to-end)
- `n_modules_with_verified_drc_lvs` (target ≥ 1)
- `false_pass_rate` (MUST be 0.0)
- `false_equivalent_rate` (MUST be 0.0)
- `mean_runtime_s_per_module` / `p95_runtime_s_per_module`
- `reproducibility` (byte_identical on stable fields)

## Required artifacts

- runs/linux_sign_off_validation/RESULTS.md
- runs/linux_sign_off_validation/results/results.json
- runs/linux_sign_off_validation/results/per_module/*.json
- runs/linux_sign_off_validation/artifacts/{claim_boundaries.md,
  allowed_files.txt, changed_files.txt, test_realism_summary.json,
  test_realism_summary.md, tool_availability.json}
- runs/linux_sign_off_validation/artifacts/gds_sha256.csv (one
  row per module with verified DRC + LVS + GDS)
- runs/linux_sign_off_validation/logs/per_module/*.log
- runs/linux_sign_off_validation/logs/validation.log
- runs/linux_sign_off_validation/scripts/run_corpus.py
- runs/linux_sign_off_validation/prompts/next_prompt.md
- python scripts/validate_task_artifacts.py runs/linux_sign_off_validation (PASS)
- python scripts/validate_test_realism.py runs/linux_sign_off_validation (PASS)

## Done criteria

- Tool availability recorded honestly. `broad_claim_gate_capable=True`
  required for product-ready claims; if False (sign-off tools
  absent), task surfaces broad_product_ready=False explicitly
  same as `end_to_end_real_corpus_validation`.
- At least one real module reaches all five stages PASS with
  `drc_verified_by_magic=True` AND `lvs_verified_by_netgen=True`
  AND GDS file exists on disk with recorded SHA256.
- All five required tests pass.
- Full unit + integration suites remain green.
- `false_pass_rate = 0.0` and `false_equivalent_rate = 0.0`.

## Final summary must answer

create linux_sign_off_validation_bundle.zip

1. files changed (paths, one per line)
2. commands run (copy-pasteable, in order)
3. tests run (what passed / what failed)
4. per-module typed status table (all 5 stages, with verified
   DRC/LVS flags + GDS SHA256)
5. blockers
6. bundle path (absolute) + SHA256
7. validation status (validate_task_artifacts.py + validate_test_realism.py)
8. readiness verdict (scoped to Linux sign-off validation;
   AND scoped to broad TapeOut AI product-ready claim — this
   is the task that can finally substantiate the latter)
9. exact next prompt
