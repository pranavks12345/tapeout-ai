# STAGE_FIX_ROADMAP.md

Stage-by-stage prioritized fix roadmap for RTL-AUTOPILOT. Canonical version: [runs/deep_stage_technical_audit/artifacts/prioritized_fix_roadmap.md](../runs/deep_stage_technical_audit/artifacts/prioritized_fix_roadmap.md). Sequencing relative to the 90-day plan: [docs/ORIGINAL_PIPELINE_EXECUTION_ROADMAP.md](ORIGINAL_PIPELINE_EXECUTION_ROADMAP.md).

---

## Stage fix order (top down)

| # | Task | Stage | Difficulty | Dependency |
|---|---|---|---|---|
| 1 | `pipeline_contract_lock` | cross-stage | M | — |
| 2 | `s1_fec_gate_against_original` | Stage 1 + FEC | M | (helpful: 1) |
| 3 | `s3_module_splice_fix` | Stage 3 | M | (helpful: 1) |
| 4 | `foundation_unified_db_typed_schema` | Foundation | L | 1 |
| 5 | `orchestrator_runstate_persist` | Orchestrator | M | 1 |
| 6 | `memory_tier0_jsonl` | Memory | L | 1 |
| 7 | `s2_coverage_real_numbers` | Stage 2 | M | — |
| 8 | `stage4_linux_real_drc_lvs` | Stage 4 | MH | 1 |
| 9 | `s3_cex_replay_loop` | Stage 3 + FEC | M | 2 + 3 |
| 10 | `mutation_seeder_fix` | Benchmark | M | 4 |
| 11 | `output_canonical_bundle` | Output | M | 1 + 5 |
| 12 | `eval_harness_e2e_v1` | Eval | M | 1 + 7 + 8 |
| 13 | `timing_sanity_tiny_designs` | Timing | L | 1 |
| 14 | `s1_legacy_duplicate_cleanup` | Stage 1 cleanup | L | — |
| 15 | `memory_credential_rotation` | Memory / security | L | — |

---

## Per-stage state at this audit

| Stage | Status | Soundness | Next stage fix |
|---|---|---|---|
| Foundation | WORKING on most; SV pre-elab fragile on ibex | OK | task 4 |
| Stage 1 | PARTIAL; no FEC against original | **HOLE** | task 2 |
| Stage 2 | PARTIAL; coverage=0.0 | OK (no verdict) | task 7 |
| Stage 3 | PARTIAL; splice bug → 0 % gain on picorv32 | OK (FEC catches) | task 3 |
| Timing | PARTIAL; WNS=0 PASS on sub-cell | **HOLE** (misleading) | task 13 |
| Stage 4 | PARTIAL; DRC/LVS inferred on macOS | **HOLE** | task 8 |
| Pipeline FEC (Gate F) | MISSING | n/a | (folded into task 1 + 2) |

---

## What this roadmap is NOT

- Not a 6-month plan. (See [docs/ORIGINAL_PIPELINE_EXECUTION_ROADMAP.md](ORIGINAL_PIPELINE_EXECUTION_ROADMAP.md) for the 90-day full plan.)
- Not a sequence we will not revisit. After each task lands, re-run `/next-step` and re-evaluate.
- Not a wishlist. Every entry is bounded with allowed files + tests + done criterion + next prompt path.
