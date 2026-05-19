# Next prompt — after stage4_typed_contract_migration

Use this exact text as the next Claude CLI session's starting prompt.

---

# end_to_end_real_corpus_validation

This task is the natural follow-up to
`stage4_typed_contract_migration`. All five stages (S1, S2, S3,
Timing, S4) now publish typed `StageResult` entries into
`PipelineRunResult.stages`, and `product_ready` rolls up across all
five. The next gap is: **none of the prior tasks ran the full
pipeline end-to-end on a real upstream module with sign-off Magic
DRC + netgen LVS verification.** This task closes that gap.

Read first:

- CLAUDE.md
- docs/TESTING_RULES.md
- docs/TASK_LIFECYCLE.md
- docs/TEST_REALISM_STANDARD.md
- docs/PIPELINE_CONTRACTS.md
- docs/PROMPT_PATTERNS.md §2 "Implementation task"
- shared/types.py (PipelineRunResult / product_ready)
- orchestrator/pipeline_orchestrator.py (END-TO-END entry point)
- runs/stage4_typed_contract_migration/RESULTS.md
- runs/stage4_typed_contract_migration/artifacts/claim_boundaries.md
- runs/stage4_typed_contract_migration/results/real_corpus.json
- benchmarks/designs/ (the real RTL corpus — FSMs, picorv32, ibex)

## Goal

Run the complete pipeline (`PipelineOrchestrator.run`) end-to-end
on a sampled batch of REAL upstream modules, with REAL Magic DRC +
REAL netgen LVS (Linux host), and emit a single
`PipelineRunResult` JSON dump per module + a corpus-level rollup
that records:

  - per-module typed status across S1+S2+S3+Timing+S4
  - per-module `product_ready` and `final_verdict`
  - the exact reason for any non-PASS verdict
  - sign-off-tool verification status
    (drc_verified_by_magic / lvs_verified_by_netgen)

The classification columns mandated by the REAL RTL CORPUS GATE
are the SAME as in `stage4_typed_contract_migration` — see
`runs/stage4_typed_contract_migration/scripts/run_real_corpus.py`.

This task does NOT modify the typed surfaces of any stage. It does
NOT modify orchestrator publication logic. It is a *validation*
task — running what's been built against real RTL and reporting
the truth.

## Allowed files

- runs/end_to_end_real_corpus_validation/**
- tests/integration/test_end_to_end_real_corpus.py (NEW)

ENVIRONMENT HONESTY RULE

Before running the corpus, record:
- OS
- Docker available? yes/no
- yosys available? yes/no
- iverilog available? yes/no
- verilator available? yes/no
- OpenROAD available? yes/no
- Magic available? yes/no
- netgen available? yes/no
- required PDK available? yes/no

If any required tool is missing, do not fake success.
Classify affected modules as ERROR or UNDETERMINED with tool_missing reason.
Broad product_ready must be false unless real signoff tools actually ran.

## Forbidden files

- shared/formal_equivalence.py (FEC engine — frozen)
- shared/types.py (locked contract layer)
- agents/stage1_healing/*, agents/stage2_verification/*,
  agents/stage3_optimization/*, agents/timing/*,
  agents/stage4_physical/* (frozen — all typed surfaces stable)
- orchestrator/pipeline_orchestrator.py (no modifications — pure validation)
- foundation/*, kg/*, core/*, dashboard.py, cli.py

## Required tests (REALISM GATE)

- `real` — at least 10 sampled real modules from
  `benchmarks/designs/` driven through `PipelineOrchestrator.run`
  end-to-end.
- `real_subset` — at least 1 case on a real upstream module
  (picorv32 small register / ibex submodule).
- `negative` — at least 2 cases (a module known to fail synthesis;
  a module that hits Stage 4 with no Docker available).
- `regression` — pin the macOS-shortcut case at the END-TO-END
  level: a real module that synth-passes, route-passes, but Magic
  was skipped MUST surface `product_ready=False`.
- `reproducibility` — every per-module run twice; assert
  byte-identical `PipelineRunResult.stages` status sequences.

Required required tests (named):

1. **Integration.** ≥10 real modules driven end-to-end; the
   aggregate report records per-module typed status across all 5
   stages.
2. **Integration (regression).** The macOS-shortcut case end-to-end
   surfaces `product_ready=False`.
3. **Integration (negative).** A module known to fail synthesis →
   pipeline terminates at Stage 1 / 3 with typed ERROR; Stage 4
   never publishes.
4. **Integration.** When all 5 stages PASS on a real module,
   `pipeline_run_result.product_ready=True` AND
   `final_verdict=UNDETERMINED` (the worst verdict across the chain
   is UNDETERMINED, because Timing + Stage 4 both contribute
   UNDETERMINED to the rollup; Stage 3 contributes EQUIVALENT).
5. **Integration.** `false_pass_rate=0.0` and
   `false_equivalent_rate=0.0` on the real corpus.

## Required metrics (in runs/end_to_end_real_corpus_validation/results/results.json)

- `n_modules_sampled` (target ≥ 10)
- `n_modules_can_run_stage_4` (records how many actually reached S4)
- `product_ready_rate` (fraction of sampled modules with product_ready=True)
- `false_pass_rate` (MUST be 0.0)
- `false_equivalent_rate` (MUST be 0.0)
- `mean_runtime_s_per_module` / `p95_runtime_s_per_module`
- `reproducibility` (byte_identical across two runs)
- `n_modules_with_verified_drc_lvs` (how many had Magic + netgen
  actually verify the layout)

## Required artifacts

- runs/end_to_end_real_corpus_validation/RESULTS.md
- runs/end_to_end_real_corpus_validation/results/results.json
- runs/end_to_end_real_corpus_validation/results/per_module/
  (one PipelineRunResult JSON dump per sampled module)
- runs/end_to_end_real_corpus_validation/artifacts/claim_boundaries.md
- runs/end_to_end_real_corpus_validation/artifacts/changed_files.txt
- runs/end_to_end_real_corpus_validation/artifacts/allowed_files.txt
- runs/end_to_end_real_corpus_validation/artifacts/test_realism_summary.json
- runs/end_to_end_real_corpus_validation/artifacts/test_realism_summary.md
- runs/end_to_end_real_corpus_validation/logs/integration.log
- runs/end_to_end_real_corpus_validation/logs/per_module/*.log
- runs/end_to_end_real_corpus_validation/logs/validation.log
- runs/end_to_end_real_corpus_validation/scripts/run_corpus.py
- runs/end_to_end_real_corpus_validation/prompts/next_prompt.md
- python scripts/validate_task_artifacts.py runs/end_to_end_real_corpus_validation (PASS)
- python scripts/validate_test_realism.py runs/end_to_end_real_corpus_validation (PASS)
- artifacts/tool_availability.json
- artifacts/file_classification.csv
- artifacts/stage_reachability.csv
- artifacts/failure_taxonomy.csv

## Done criteria

- Sample at least 10 real or real-subset modules from `benchmarks/designs/`.
- Attempt the full pipeline on every sampled module that is eligible to run.
- For every sampled module, record stage reachability across:
  - Stage 1
  - Stage 2
  - Stage 3
  - Timing
  - Stage 4
- If a module does not reach all stages, classify the exact exit point and reason:
  - parse_error
  - compile_error
  - synthesis_error
  - timing_tool_missing
  - docker_missing
  - magic_missing
  - netgen_missing
  - pdk_missing
  - unsupported_language
  - missing_dependency
  - stage_error
  - undetermined
- Do not treat skipped, unsupported, or tool-missing cases as PASS.
- Do not treat inability to reach Stage 4 as task failure if the reason is typed, classified, and fail-closed.
- All five required tests above must pass.
- Full unit + integration suites should remain green, or any pre-existing failures must be documented as unchanged.
- `false_pass_rate = 0.0` and `false_equivalent_rate = 0.0` on the sampled corpus.
- Reproducibility must be byte-identical across two runs for stable fields, excluding timestamps, absolute temp paths, and nondeterministic tool log ordering if documented.
- Produce these additional artifacts:
  - `artifacts/tool_availability.json`
  - `artifacts/file_classification.csv`
  - `artifacts/stage_reachability.csv`
  - `artifacts/failure_taxonomy.csv`
- For broad claims like “TapeOut AI ships product-ready GDSII,” the claim is valid only if at least one real module reports:
  - `product_ready=True`
  - `drc_verified_by_magic=True`
  - `lvs_verified_by_netgen=True`
  - real Stage 4 artifacts exist and are inspected
- If no module satisfies real DRC + real LVS verification, `RESULTS.md` must explicitly state:
  - broad_product_ready=false
  - end_to_end_validation_product_ready=false
  - typed_pipeline_reporting_ready=true, if the typed reporting and fail-closed behavior work correctly

## Final summary must answer

create end_to_end_real_corpus_validation_bundle.zip

1. files changed (paths, one per line)
2. commands run (copy-pasteable, in order)
3. tests run (what passed / what failed)
4. per-module typed status across all 5 stages (table)
5. blockers
6. bundle path (absolute) + SHA256
7. validation status (validate_task_artifacts.py + validate_test_realism.py)
8. readiness verdict (scoped to end-to-end real corpus validation;
   AND scoped to broad TapeOut AI product-ready claim)
9. exact next prompt
