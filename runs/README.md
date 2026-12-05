# runs/ — the evidence log

Every non-trivial change to this repo is done as a scoped **task** with its own
folder here. A task declares up front which files it may touch, then records
what it actually did and what it proved. Numbers quoted anywhere else in the
repo should trace back to a `results.json` in one of these folders.

## Anatomy of a task

```
runs/<task>/
├── RESULTS.md                 # objective, commands run, tests, metrics, verdict
├── results/results.json       # machine-readable metrics (the source of truth)
├── artifacts/
│   ├── allowed_files.txt      # declared blast radius
│   ├── changed_files.txt      # what actually changed (checked against the above)
│   ├── claim_boundaries.md    # what works / what doesn't / what's unknown
│   └── test_realism_summary.* # proof the tests used real RTL, not only toys
├── prompts/next_prompt.md     # the exact next task, so work resumes cleanly
├── scripts/                   # task-specific drivers / harnesses
└── logs/                      # raw tool output (mostly git-ignored)
```

Scaffold with `make new-task TASK=<name>`, check with `make validate-task`,
`make forbidden-file-check`, and package with `make package-task` (zip lands in
[`../bundles/`](../bundles/)). Full lifecycle: [docs/TASK_LIFECYCLE.md](../docs/TASK_LIFECYCLE.md).

## Index (chronological within each group)

### Formal-equivalence engine soundness (May 2026)

| Task | What it did | Result |
|---|---|---|
| [b9_fec_soundness_audit](b9_fec_soundness_audit/) | Raw evidence for the B9 audit: FEC returned `EQUIVALENT` on a picorv32 multiplier mutation (MUL↔MULH decode swap) | Root cause: 50-cycle BMC success was treated as a proof. Write-up in [docs/B9_FEC_SOUNDNESS_AUDIT.md](../docs/B9_FEC_SOUNDNESS_AUDIT.md) |
| [b9_followup_picorv32](b9_followup_picorv32/) | Re-audited picorv32 after the B9 fix | 0 false `EQUIVALENT` across 12 cases × 2 reps |
| [b9_depth_budget_tuning](b9_depth_budget_tuning/) | Swept BMC depth / budgets to cut noisy `UNDETERMINED` | All configs sound; recommends `bmc_depth=75` |
| [b9_followup_2_strict_timeout](b9_followup_2_strict_timeout/) | Hard wall-clock budget on every FEC call | Over-budget calls return `UNDETERMINED`, never a verdict |
| [b4_macro_support](b4_macro_support/) | `` `define `` / macro plumbing for real RTL | 4/4 labelled cases correct, false-equivalent rate 0 |
| [b6_module_selection](b6_module_selection/) | Correct top-module selection on multi-module files | 8/8 labelled cases correct (fixed silent wrong-top picks) |

### SystemVerilog support (May 2026)

| Task | What it did | Result |
|---|---|---|
| [b3_sv_audit](b3_sv_audit/) | Audit of SystemVerilog paths (Yosys `-sv`, sv2v) | Not product-ready; gaps catalogued |
| [b3b_sv_integration](b3b_sv_integration/) | Safe-subset SV with an unsafe-construct deny-list | false-equivalent rate 0; deny-list detection 1.0 |
| [b3c_sv_production](b3c_sv_production/) | sv2v front-end on a production-SV cohort | false-equivalent count 0 |
| [b3d_real_rtl_benchmark](b3d_real_rtl_benchmark/) | 8 real modules × 12 behaviour-changing mutations | false-equivalent count 0 across two reproducibility passes |
| [b3e_deeper_sv_benchmark](b3e_deeper_sv_benchmark/) | 12-module deeper SV cohort + semantic-loss traps | false-equivalent count 0 over 5 passes |

### Strategy, audits and repo operating system (May 2026)

| Task | What it did |
|---|---|
| [strategy_full_repo_audit](strategy_full_repo_audit/) | Full strategy + architecture audit |
| [tapeout_operating_system_v2](tapeout_operating_system_v2/) | Turned audit conclusions into rules, skills and commands |
| [billion_dollar_wedge_discovery](billion_dollar_wedge_discovery/) | Market-wedge analysis (the pivot later reversed) |
| [deep_stage_technical_audit](deep_stage_technical_audit/) | Stage-by-stage technical audit of the full pipeline |
| [original_rtl_to_gdsii_operating_system](original_rtl_to_gdsii_operating_system/) | Reset the repo back to the RTL→GDSII direction; file inventory + subsystem audit |
| [test_realism_enforcement](test_realism_enforcement/) | Validator that rejects toy-only test evidence |
| [smoke_test_task](smoke_test_task/) | Smoke test of the task-lifecycle tooling itself |

### Typed pipeline contracts and stage fixes (May 2026)

| Task | What it did | Result |
|---|---|---|
| [pipeline_contract_lock](pipeline_contract_lock/) | Typed contract layer in `shared/types.py` (`StageResult`, `Verdict`, evidence kinds) | Contract forbids `EQUIVALENT` without FEC evidence |
| [s1_fec_gate_against_original](s1_fec_gate_against_original/) | Stage 1 healing must prove FEC against the user's original RTL before success | PASS |
| [orchestrator_s1_typed_binding](orchestrator_s1_typed_binding/) | Orchestrator consumes Stage 1's typed gate | PASS |
| [orchestrator_reheal_loop_typed_binding](orchestrator_reheal_loop_typed_binding/) | Same gate enforced inside the outer re-heal loop | Product-ready, scoped to this change |
| [stage2_typed_contract_migration](stage2_typed_contract_migration/) | Typed result surface for Stage 2 (verification) | Product-ready, scoped to this change |
| [stage3_typed_contract_migration](stage3_typed_contract_migration/) | Typed result surface for Stage 3 (optimization) | Product-ready, scoped to this change |
| [timing_typed_contract_migration](timing_typed_contract_migration/) | Typed result surface for timing analysis | Product-ready, scoped to this change |
| [stage4_typed_contract_migration](stage4_typed_contract_migration/) | Typed result surface for Stage 4 (physical design) | Product-ready, scoped to this change |
| [end_to_end_real_corpus_validation](end_to_end_real_corpus_validation/) | Full pipeline on 13 sampled real modules | 10/13 synth-clean; both end-to-end runs stopped at a Stage 2 bug; `product_ready=False` (reported honestly) |
| [stage2_testbench_gen_fix](stage2_testbench_gen_fix/) | Fixed that Stage 2 bug | Real FSMs now publish S1 → S2 → S3 → Timing (Stage 4 stubbed for runtime) |
| [linux_signoff_preflight_pack](linux_signoff_preflight_pack/) | Preflight scripts for a Linux host with Magic + netgen | Pack done; on macOS the preflight is PARTIAL by design (no Magic/netgen). Real DRC/LVS sign-off is the next task |

### Repository housekeeping (Dec 2026)

| Task | What it did |
|---|---|
| [repo_organization](repo_organization/) | README + indexes, secrets moved to env vars, bundles and legacy code moved out of the root, `pytest.ini` |
