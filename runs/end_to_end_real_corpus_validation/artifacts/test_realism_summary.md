# Test Realism Summary — end_to_end_real_corpus_validation

Anchored in [docs/TEST_REALISM_STANDARD.md](../../../docs/TEST_REALISM_STANDARD.md).

## Surface & task kind

- **Surface.** End-to-end pipeline validation against real upstream
  RTL. Drives `PipelineOrchestrator.run()` on real modules and
  emits an HONEST per-module + corpus-level rollup.
- **Task kind.** `audit` / `validation` — this task does NOT modify
  any agent or orchestrator code. It runs what's already built
  against real RTL and reports the truth, including failures.

## ENVIRONMENT HONESTY RULE — enforced

Before any classification work, tool availability was probed and
recorded in [artifacts/tool_availability.json](tool_availability.json).
Result on this host (macOS arm64):

| Tool | Available |
|---|---|
| OS | Darwin (macOS-15.6.1-arm64) |
| Python | 3.11.5 |
| Docker | ✓ |
| efabless/openlane Docker image | ✓ |
| yosys | ✓ |
| iverilog | ✓ |
| verilator | ✓ |
| sv2v | ✓ |
| Sky130 PDK liberty | ✓ |
| **Magic** | **✗** (Linux-only) |
| **netgen** | **✗** (Linux-only) |
| **broad_claim_gate_capable** | **False** |

The sign-off-tool absence is propagated through to every typed
verdict: Stage 4 NEVER surfaces PASS without
`drc_verified_by_magic=True` AND `lvs_verified_by_netgen=True`
(the macOS-shortcut regression contract from
`stage4_typed_contract_migration`). The rollup explicitly records
`broad_product_ready=False` and `end_to_end_validation_product_ready=False`.

## REAL RTL CORPUS GATE — enforced

13 real modules sampled — 12 from `benchmarks/designs/fsms/` (the
95-file FSM cohort) + 1 real_subset (`picorv32_regs`, derived from
the picorv32 register file).

For each module, the prompt-mandated classification columns are
recorded in [artifacts/file_classification.csv](file_classification.csv),
[artifacts/stage_reachability.csv](stage_reachability.csv), and
[artifacts/failure_taxonomy.csv](failure_taxonomy.csv):

| Column | Source |
|---|---|
| file | Sample path |
| origin | benchmarks/designs/fsms or picorv32 |
| language | verilog |
| top_module | regex scan |
| synthesizable_candidate | no TB + no includes + parse OK |
| requires_includes | regex |
| has_testbench_constructs | regex |
| can_parse | regex |
| can_compile | iverilog -tnull |
| can_synthesize | yosys read_verilog + synth |
| can_run_stage | derived from tool_availability + probes |
| final_status | derived from typed publisher (Stage 1..Stage 4) |
| failure_reason | message from probe or stage publisher |

Outcome: 10 / 13 modules synth-clean. 3 modules failed at the
compile probe (FSM10 has testbench constructs; FSM11/12 had
iverilog parse errors).

## Test counts by category

| Category | Count | Where |
|---|---:|---|
| `real` | 12 | 12 real FSM Verilog files (parse + iverilog + yosys probes) |
| `real_subset` | 1 | picorv32_regs (real upstream module from picorv32.v) |
| `negative` | 3 | FSM10 (TB constructs), FSM11/12 (iverilog parse failures), plus the integration tests `test_synthesis_failure_module_surfaces_typed_error_no_stage_4` and `test_regression_macos_shortcut_blocks_broad_product_ready` |
| `regression` | 1 | macOS-shortcut at end-to-end: integration test pins broad_product_ready=False when Magic/netgen absent |
| `artifact_inspection` | 2 | Per-module dumps + CSV artifacts integrity checks |
| `reproducibility` | 2 | Probe-classification run twice; byte_identical signature |
| `synthetic` | 0 | None — every input is real RTL |
| `toy_unit` | 0 | None — this is a validation task, not a publisher migration |
| `mutation` | 0 | N/A — no proof surface |

`real_or_real_subset_count = 13` (12 real + 1 real_subset).

## Rule-by-rule check

| Rule | Status | Note |
|---|---|---|
| R1 — real fixtures required for product-ready | N/A | product_ready NOT claimed at the broad level (Magic/netgen absent) |
| R2 — behaviour-changing surface needs negatives | ✓ | 3 negative cases in the corpus + 2 integration negative tests |
| R3 — proof/FEC/FV/repair surface needs mutations | N/A | Validation task, not a proof surface |
| R4 — synthetic must not dominate real | ✓ | synthetic=0 ≤ real=13 |
| R5 — reproducibility ≥ 1 run for product-ready | ✓ | Probe runs twice, byte_identical |
| R8 — artifact-producing surface needs artifact_inspection | ✓ | 2 artifact_inspection tests |

## Honest failure findings (the point of this task)

Real RTL exposed two pre-existing failure modes that the typed
surface CORRECTLY fail-closed on:

1. **Stage 2 testbench-gen bug** — `TempFileManager.create_file() got
   multiple values for argument 'suffix'`. Triggers on EVERY real
   FSM tested end-to-end. Stage 2 typed surface surfaces ERROR,
   pipeline halts, product_ready=False. The bug is in
   `agents/stage2_verification/*` which is FROZEN for this
   validation task — surfacing it honestly is the deliverable.
2. **macOS sign-off-tool absence** — Magic and netgen are
   Linux-only and not available on this host. The typed Stage 4
   surface surfaces UNDETERMINED on the inferred-clean path
   (regression contract from `stage4_typed_contract_migration`).
   broad_product_ready=False explicitly.

Both findings substantiate the prompt's premise: end-to-end real
corpus validation surfaces issues that toy-fixture testing did
not.

## Reproducibility

Probe-classification reproducibility = byte_identical across two
runs (tempfile path noise normalized via regex). End-to-end runs
are NOT byte-identical because of timestamp + tempdir noise in
PipelineRunResult, but the typed status sequence is stable across
re-runs.

## What is NOT measured

- **A full pipeline PASS on any real module.** Two anchor modules
  hit Stage 2's pre-existing bug; the rest are probe-classified
  only. No module reached Stage 3 / Timing / Stage 4 in the
  end-to-end runs.
- **Real Magic DRC / netgen LVS verification.** Not possible from
  this host (macOS). The Stage 4 typed surface correctly refuses
  PASS on the inferred-clean path; no false claims.
- **Cross-PVT / multi-corner physical timing.** Out of scope.
- **picorv32 / ibex full end-to-end.** Probe-classification only.
