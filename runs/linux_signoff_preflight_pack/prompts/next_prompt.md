# Next prompt — after linux_signoff_preflight_pack (PASS path)

⚠️  Only use this prompt if
`bash scripts/linux_signoff_preflight.sh --smoke` returned
**FINAL: PASS** (exit code 0) on the target host. If it returned
PARTIAL or FAIL, use `env_fix_prompt.md` instead.

---

# linux_sign_off_validation

This task is the natural follow-up to `linux_signoff_preflight_pack`.
The preflight has confirmed the host has Docker + `efabless/openlane:latest`
+ Sky130 PDK + `PDK_ROOT` env var, and a tiny Docker smoke test
verified Magic + netgen are reachable inside the image.

Now drive the complete pipeline end-to-end on a sampled batch of
real upstream modules WITH VERIFIED Magic DRC + netgen LVS, and
emit a per-module + corpus-level rollup.

Read first:

- CLAUDE.md
- docs/TESTING_RULES.md
- docs/TEST_REALISM_STANDARD.md
- docs/CLAIM_BOUNDARY_STANDARD.md
- docs/PIPELINE_CONTRACTS.md
- docs/LINUX_SIGNOFF_SETUP.md
- runs/linux_signoff_preflight_pack/RESULTS.md
- runs/linux_signoff_preflight_pack/artifacts/tool_availability.json
- runs/end_to_end_real_corpus_validation/RESULTS.md (the gap this task closes)
- runs/stage4_typed_contract_migration/RESULTS.md (Stage 4 typed contract)
- agents/stage4_physical/{drc_agent,lvs_agent,openroad_client}.py

## Goal

On the Linux x86_64 host where preflight returned PASS:

1. Re-probe the environment (run `bash scripts/linux_signoff_preflight.sh --smoke`)
   and commit `tool_availability.json` into this task's artifacts.
2. Sample ≥10 real upstream modules from `benchmarks/designs/`
   (FSMs + picorv32_regs + at least one ibex submodule if
   available).
3. For each module, drive `PipelineOrchestrator.run()` end-to-end
   with a per-module wall-clock budget of ~30 min (OpenROAD synth
   + PnR + Magic DRC + netgen LVS each take minutes on real RTL).
4. Capture per-module `PipelineRunResult` JSON dumps + Magic DRC
   logs + netgen LVS logs + GDS path + GDS SHA256.
5. Emit a corpus-level rollup with:
   - per-module typed status across S1+S2+S3+Timing+S4
   - per-module `drc_verified_by_magic` / `lvs_verified_by_netgen`
   - per-module `product_ready` and `final_verdict`
   - per-module GDS file path + SHA256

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
  with verified Magic DRC + netgen LVS.
- `real_subset` — at least 1 case on a real upstream module
  (picorv32 register slice or ibex submodule).
- `negative` — at least 2 cases:
  - a module known to fail DRC.
  - a module that fails synthesis (already classified by the
    `end_to_end_real_corpus_validation` taxonomy).
- `regression` — pin the
  `stage4_typed_contract_migration::test_regression_macos_inferred_drc_lvs_does_not_surface_pass`
  contract: a module that bypasses Magic (e.g. by setting
  `drc_verified_by_magic=False` via test injection) MUST surface
  UNDETERMINED, never PASS.
- `reproducibility` — each per-module run twice; byte-identical
  on stable fields (verdicts, evidence kinds, DRC violation
  counts; allow timestamp + GDS hash drift if the build
  isn't deterministic).
- `artifact_inspection` — open the Magic DRC log, netgen LVS log,
  and GDS path on at least one PASS module; assert each
  artifact's content matches the typed Stage 4 evidence.

Required required tests (named):

1. **Integration.** ≥10 real modules driven end-to-end on the
   Linux host; per-module typed status across all 5 stages.
2. **Integration.** At least one module reaches all-5-PASS with
   `drc_verified_by_magic=True` AND `lvs_verified_by_netgen=True`
   AND GDS file exists on disk.
3. **Integration (negative).** A module known to fail synthesis
   → pipeline terminates at Stage 3 with typed ERROR; Stage 4
   never publishes.
4. **Integration (regression).** A module with simulated
   `drc_verified_by_magic=False` (via test stubbing of the
   provenance flag) MUST surface UNDETERMINED, never PASS.
5. **Integration.** `false_pass_rate=0.0` and
   `false_equivalent_rate=0.0` on the real corpus.

## Required metrics

- `n_modules_sampled` (target ≥ 10)
- `n_modules_attempted_e2e`
- `n_modules_product_ready` (target ≥ 1)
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
- runs/linux_sign_off_validation/artifacts/gds_sha256.csv
  (one row per module with verified DRC+LVS+GDS)
- runs/linux_sign_off_validation/artifacts/magic_drc_summary.csv
- runs/linux_sign_off_validation/artifacts/netgen_lvs_summary.csv
- runs/linux_sign_off_validation/logs/per_module/*.log
- runs/linux_sign_off_validation/logs/validation.log
- runs/linux_sign_off_validation/scripts/run_corpus.py
- runs/linux_sign_off_validation/prompts/next_prompt.md
- python scripts/validate_task_artifacts.py runs/linux_sign_off_validation (PASS)
- python scripts/validate_test_realism.py runs/linux_sign_off_validation (PASS)

## Done criteria

- At least one real module reaches all-5-stages PASS with
  `drc_verified_by_magic=True` AND `lvs_verified_by_netgen=True`
  AND GDS file exists on disk with recorded SHA256.
- All five required tests pass.
- Full unit + integration suites remain green.
- `false_pass_rate = 0.0` and `false_equivalent_rate = 0.0`.
- Reproducibility byte_identical on stable fields.

## Final summary must answer

create linux_sign_off_validation_bundle.zip

1. files changed (paths, one per line)
2. commands run (copy-pasteable, in order)
3. tests run (what passed / what failed)
4. per-module typed status table across all 5 stages
   (with verified DRC/LVS flags + GDS SHA256)
5. blockers
6. bundle path (absolute) + SHA256
7. validation status (validate_task_artifacts.py + validate_test_realism.py)
8. readiness verdict (scoped to Linux sign-off validation;
   AND scoped to broad TapeOut AI product-ready claim — this
   is the task that finally substantiates the latter)
9. exact next prompt
