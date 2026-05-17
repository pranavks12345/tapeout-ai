# RESULTS.md — deep_stage_technical_audit

**Task.** Deep stage-by-stage technical audit of the original RTL-to-GDSII pipeline: map every subsystem, surface what works / partial / broken / missing, and produce 10 bounded next-implementation prompts. Planning/audit only.
**Author.** Claude Opus 4.7 (1M context) — session 2026-05-13.
**Date.** 2026-05-13.
**Commit at start.** `f7f1b73` (branch `b9-followup-2-strict-timeout`).
**Verdict.** **PARTIAL** for the pipeline (with audit deliverables being **product-ready (for a planning-only task)**).

---

## Pipeline summary

This audit did **not** run the RTL-to-GDSII pipeline; it inspected the code + benchmark JSONs and produced a planning bundle. The pipeline state is unchanged from before this audit.

| Deliverable | Status | Path |
|---|---|---|
| Top-level deep audit doc | DONE | [docs/DEEP_STAGE_TECHNICAL_AUDIT.md](../../docs/DEEP_STAGE_TECHNICAL_AUDIT.md) |
| Subsystem map (18 subsystems) | DONE | [artifacts/subsystem_map.md](artifacts/subsystem_map.md) |
| Subsystem matrix (CSV) | DONE | [artifacts/subsystem_matrix.csv](artifacts/subsystem_matrix.csv) |
| Foundation deep audit | DONE | [artifacts/foundation_deep_audit.md](artifacts/foundation_deep_audit.md) |
| FEC deep audit | DONE | [artifacts/fec_deep_audit.md](artifacts/fec_deep_audit.md) |
| Stage 1 deep audit | DONE | [artifacts/stage1_healing_deep_audit.md](artifacts/stage1_healing_deep_audit.md) |
| Stage 2 deep audit | DONE | [artifacts/stage2_verification_deep_audit.md](artifacts/stage2_verification_deep_audit.md) |
| Stage 3 deep audit | DONE | [artifacts/stage3_optimization_deep_audit.md](artifacts/stage3_optimization_deep_audit.md) |
| Timing deep audit | DONE | [artifacts/timing_deep_audit.md](artifacts/timing_deep_audit.md) |
| Stage 4 deep audit | DONE | [artifacts/stage4_physical_deep_audit.md](artifacts/stage4_physical_deep_audit.md) |
| Orchestrator deep audit | DONE | [artifacts/orchestrator_deep_audit.md](artifacts/orchestrator_deep_audit.md) |
| Memory / KG / RAG deep audit | DONE | [artifacts/memory_kg_rag_deep_audit.md](artifacts/memory_kg_rag_deep_audit.md) |
| Dashboard / output deep audit | DONE | [artifacts/dashboard_output_deep_audit.md](artifacts/dashboard_output_deep_audit.md) |
| Eval / benchmark deep audit | DONE | [artifacts/eval_benchmark_deep_audit.md](artifacts/eval_benchmark_deep_audit.md) |
| Cross-stage contracts plan | DONE | [artifacts/pipeline_contracts_plan.md](artifacts/pipeline_contracts_plan.md) |
| Prioritized fix roadmap (15 tasks) | DONE | [artifacts/prioritized_fix_roadmap.md](artifacts/prioritized_fix_roadmap.md) |
| Foundation hardening plan | DONE | [docs/FOUNDATION_HARDENING_PLAN.md](../../docs/FOUNDATION_HARDENING_PLAN.md) |
| FEC integration plan | DONE | [docs/FEC_INTEGRATION_PLAN.md](../../docs/FEC_INTEGRATION_PLAN.md) |
| Memory reboot plan | DONE | [docs/MEMORY_REBOOT_PLAN.md](../../docs/MEMORY_REBOOT_PLAN.md) |
| Eval harness plan | DONE | [docs/EVAL_HARNESS_PLAN.md](../../docs/EVAL_HARNESS_PLAN.md) |
| Pipeline contracts plan (top-level) | DONE | [docs/PIPELINE_CONTRACTS_PLAN.md](../../docs/PIPELINE_CONTRACTS_PLAN.md) |
| Stage fix roadmap (top-level) | DONE | [docs/STAGE_FIX_ROADMAP.md](../../docs/STAGE_FIX_ROADMAP.md) |
| 10 next-step prompts | DONE | [prompts/](prompts/) |
| Claim boundaries | DONE | [artifacts/claim_boundaries.md](artifacts/claim_boundaries.md) |
| Changed files | DONE | [artifacts/changed_files.txt](artifacts/changed_files.txt) |

---

## Commands run

```bash
# Repo inspection (read-only)
ls -la
ls foundation/ agents/ orchestrator/ kg/ shared/ core/ scripts/ benchmarks/ tests/ golden_tests/
wc -l foundation/*.py agents/stage1_healing/*.py agents/stage2_verification/*.py \
      agents/stage3_optimization/*.py agents/stage4_physical/*.py agents/timing/*.py \
      orchestrator/*.py shared/*.py core/*.py kg/*.py

# Code inspection (read-only)
grep -n "_split_modules\|FEC\|equivalence\|drc_clean\|hardcoded\|state.json" \
     agents/stage3_optimization/*.py agents/stage4_physical/*.py orchestrator/*.py utils/*.py

# Tool availability check
which yosys iverilog verilator sv2v docker

# Benchmark inspection (read-only)
ls benchmarks/results/ benchmarks/results/fsm_full_pipeline/ benchmarks/results/fsm_mutation/
cat benchmarks/results/picorv32_20260416_012534.json
cat benchmarks/results/fsm_full_pipeline/summary_1778545889.json
cat benchmarks/results/fsm_full_pipeline/FSM29/metrics.json
cat benchmarks/results/fsm_full_pipeline/FSM88/metrics.json
cat benchmarks/results/fsm_mutation/mutation_run_1777181694.json

# Bundle assembly
mkdir -p runs/deep_stage_technical_audit/{artifacts,results,logs,prompts}
# (every artifact + prompt + doc written via the Edit/Write tool)

# Validate + package (run at handoff)
make validate-task TASK=deep_stage_technical_audit
make package-task TASK=deep_stage_technical_audit
```

---

## Test cases

| Case | Type | Input | Expected | Actual | Pass? |
|---|---|---|---|---|---|
| Every audit doc opens standalone | structural | each `.md` written | renders + cross-links resolve | OK | ✓ |
| `subsystem_matrix.csv` parses as CSV | structural | the CSV | parses with `csv.reader` | OK | ✓ |
| Every claim cites a path / benchmark JSON | claim-boundary | every audit doc | each "Evidence works" / "Evidence fails" row has a path | OK | ✓ |
| 10 next-step prompts present | structural | `prompts/` | 10 files | 10 files | ✓ |
| Every prompt declares allowed_files + tests + done | structural | each prompt | required sections present | OK | ✓ |
| Top-level audit doc cross-links every artifact | structural | `docs/DEEP_STAGE_TECHNICAL_AUDIT.md` | every artifact reachable | OK | ✓ |
| Pipeline behaviour unchanged | code | `agents/`, `orchestrator/`, `foundation/`, `shared/`, `core/`, `kg/`, `utils/`, `cli.py`, `dashboard.py`, `benchmarks/`, `tests/` | unmodified | unmodified | ✓ |
| `forbidden-file-check` semantically passes for a planning task | structural | written files | only `docs/` + `runs/deep_stage_technical_audit/` files written | OK | ✓ |

---

## Expected vs actual outputs

The audit's expected output was a self-describing planning bundle that makes the next implementation task obvious. The actual output matches: the deep audit + the prioritized roadmap + 10 next-prompt files together identify `pipeline_contract_lock` as the single highest-leverage implementation task, with `s1_fec_gate_against_original` as the alternative if soundness-first ordering is preferred.

No material discrepancies.

---

## Failures

None.

---

## Metrics (planning-only task — 8 FEC metrics largely N/A per TESTING_RULES.md §3 / §6)

| Metric | Value | Notes |
|---|---|---|
| `false_safe_rate` | n/a | No FEC verdicts produced. Justified per TESTING_RULES.md §6 (this is a documentation/audit task). |
| `false_unsafe_rate` | n/a | Same. |
| `undetermined_rate` | n/a | Same. |
| `timeout_rate` | n/a | No timed runs. |
| `cex_extraction_success_rate` | n/a | No CEXs. |
| `mean_runtime_s` | n/a | Planning task, not measured. |
| `p95_runtime_s` | n/a | Same. |
| `reproducibility` | not_measured | Audit output is deterministic given the same prompts; not formally measured here. |

The FEC-touching follow-up tasks (`pipeline_contract_lock`, `s1_fec_gate_against_original`, `s3_module_splice_fix`, etc.) MUST populate all eight metrics in their own RESULTS.md.

---

## Claim boundaries

See [artifacts/claim_boundaries.md](artifacts/claim_boundaries.md).

### Summary

**What works (this audit):**
- Comprehensive subsystem map (18) with per-subsystem maturity + evidence.
- Per-stage deep audit with code references + benchmark JSON references for every claim.
- Cross-stage contracts plan with full dataclass definitions.
- 15-task prioritized roadmap with allowed-files + tests + done criteria per entry.
- 10 next-step implementation prompts, each scoped, allowed-files-bounded, tests-required, claim-boundary-required.
- Companion docs in `docs/` for every cross-cutting concern.

**What does not work (this audit):**
- No implementation code changed; every pipeline gap remains.
- No tests were re-run by this audit.
- No `RunState`/`Budget`/`FECGateResult`/`DRCResult` code exists yet.
- Reproducibility of the audit's output is not formally measured.

**What is unknown:**
- Whether the pipeline-contract lock task lands without behaviour regression (type-only is low-risk but touches many files).
- Whether the Stage 1 FEC gate produces `false_safe_rate=0.0` on the mutation cohort post-mutation-seeder-fix.
- Whether the splice fix is sufficient to make picorv32 yield measurable optimization gain.
- Whether ibex parses end-to-end through hardened SV pre-elab.
- Whether memory Tier 1 retrieval will show `retrieval_assist_rate ≥ 0.3` once Tier 1 is populated.

---

## Blockers

None for the audit. The 10 next-step prompts are queued and ready to start.

---

## Remaining risks

- **Drift risk.** This audit doc set is the second large planning addition in this branch (the first was `runs/original_rtl_to_gdsii_operating_system/`). Future sessions could re-litigate priority. Mitigation: this audit's top-level doc + `docs/STAGE_FIX_ROADMAP.md` name task 1 (`pipeline_contract_lock`) as the entry point with explicit rationale.
- **Scope creep risk.** A session running task 1 may be tempted to "fix the splice while I'm here". The prompt explicitly forbids agent-implementation edits.
- **Tool-version drift risk.** No `tools.yaml` exists yet. Roadmap covers it (Foundation hardening + toolchain plan), but not in this audit.

---

## Next recommended test

1. Optional sanity: `pytest tests/unit -q` to confirm the 84 FEC tests still pass (no behavioural change expected — this is a pure docs/runs task).
2. Start the next implementation task. Recommended: **`pipeline_contract_lock`** per [prompts/pipeline_contracts_implementation_prompt.md](prompts/pipeline_contracts_implementation_prompt.md). Alternative (soundness-first): `s1_fec_gate_against_original` per [prompts/stage1_fec_gating_prompt.md](prompts/stage1_fec_gating_prompt.md).

---

## Product-readiness verdict

**product-ready (for a planning-only task).**

Per [docs/TESTING_RULES.md](../../docs/TESTING_RULES.md) §6, a planning/documentation task is product-ready iff it meets its planning goal AND honestly declares the pipeline state. This audit:

1. Produced a complete deep map of 18 subsystems.
2. Cited every claim to a path or benchmark JSON.
3. Identified the single highest-leverage next implementation task.
4. Produced 10 bounded next-step prompts.
5. Did NOT silently change implementation code (every change is in `docs/` + `runs/deep_stage_technical_audit/`).
6. Surfaced every known soundness hole (Stage 1 no-FEC-vs-original, Stage 4 inferred DRC/LVS, Timing WNS=0 PASS, hardcoded Neo4j credentials).
7. Refused to overclaim ("not measured" over speculated; the pipeline is **PARTIAL** with documented holes).

The pipeline itself remains in the partial state documented in the audit and will become product-ready only after the 15-task roadmap is executed task-by-task with each task's own `RESULTS.md`.
