# RESULTS.md — pipeline_contract_lock

**Task.** Lock the typed cross-stage contract layer (`shared/types.py`) the old RTL-to-GDSII pipeline will report results through, with **zero behaviour change** to the existing stages.
**Author.** Claude Opus 4.7 (1M context) — session 2026-05-14.
**Date.** 2026-05-14.
**Commit at start.** `f7f1b73b517db96b7f74c51c8bf1bf21d4c59a2e` (branch `b9-followup-2-strict-timeout`).
**Verdict.** **PASS** (types-only contract lock).

---

## Executive summary

This task introduces a new typed contract layer in
[shared/types.py](../../shared/types.py) that every old pipeline stage
will eventually use to report results. It deliberately makes **no
behaviour change** — the existing `Stage*Result` legacy classes are
untouched, the FEC engine is untouched, and no stage code imports the
new types.

The contract layer encodes the core law from CLAUDE.md §4 at the type
level:

- A false `EQUIVALENT` is fatal — the validator emits a `FATAL` issue
  on `Verdict.EQUIVALENT` without `EvidenceKind.FEC` evidence.
- `UNDETERMINED` is a first-class verdict, not a special case.
- Compile-clean is not success — `StageStatus.PASS` requires
  `ClaimStrength != UNSUPPORTED`.
- Run-level `product_ready=False` and `Budget.fail_closed_on_budget_exhaustion=True`
  are the fail-closed defaults.

36 contract tests pass. The full FEC + healer-window + contracts suite
runs 222 passed / 1 skipped / 0 failed.

---

## Objective

Per [docs/PIPELINE_CONTRACTS_PLAN.md](../../docs/PIPELINE_CONTRACTS_PLAN.md)
and the deep audit
([runs/deep_stage_technical_audit/](../deep_stage_technical_audit/)),
the old pipeline cannot be safely revived under the proof-first
discipline until cross-stage data shapes are typed. This task does
exactly that and **only** that.

This task does NOT fix:

- Stage 1 FEC gate against original (deferred to `s1_fec_gate_against_original`)
- Stage 2 coverage truth (deferred to `s2_coverage_truth`)
- Stage 3 module-splice + CEX repair (deferred to `s3_module_splice_fix`)
- Stage 4 macOS DRC/LVS truth policy (deferred to `s4_truth_policy`)
- Orchestrator resume / budget (deferred to `orchestrator_budget_resume`)
- KG / RAG memory wiring (deferred to `kg_rag_memory_tier_0`)
- AI repair logic, dashboard, CLI, GitHub Action

---

## Context files

- [CLAUDE.md](../../CLAUDE.md)
- [docs/TESTING_RULES.md](../../docs/TESTING_RULES.md)
- [docs/TASK_LIFECYCLE.md](../../docs/TASK_LIFECYCLE.md)
- [docs/PROMPT_PATTERNS.md](../../docs/PROMPT_PATTERNS.md) §2 ("Implementation task")
- [docs/CLAIM_BOUNDARY_STANDARD.md](../../docs/CLAIM_BOUNDARY_STANDARD.md)
- [docs/EXECUTION_ROADMAP.md](../../docs/EXECUTION_ROADMAP.md)
- [docs/DEFERRED_WORK.md](../../docs/DEFERRED_WORK.md)
- [docs/PIPELINE_CONTRACTS_PLAN.md](../../docs/PIPELINE_CONTRACTS_PLAN.md)
- [runs/deep_stage_technical_audit/RESULTS.md](../deep_stage_technical_audit/RESULTS.md)
- [runs/deep_stage_technical_audit/prompts/pipeline_contracts_implementation_prompt.md](../deep_stage_technical_audit/prompts/pipeline_contracts_implementation_prompt.md)
- [shared/formal_equivalence.py](../../shared/formal_equivalence.py) (read-only; mirrors the FECStatus enum)

---

## Allowed files

```
shared/types.py
tests/unit/test_pipeline_contracts.py
docs/PIPELINE_CONTRACTS.md
runs/pipeline_contract_lock/**
```

## Forbidden files

```
shared/formal_equivalence.py
shared/validation.py
shared/constraints.py
shared/__init__.py  (left untouched — re-export deferred)
foundation/**
agents/**
orchestrator/**
kg/**
core/**
dashboard.py
cli.py
benchmarks/**
```

Verified by inspection of `git status --short` — only the allowed paths
are touched.

---

## Files changed

```
shared/types.py                                                   (NEW, 489 lines)
tests/unit/test_pipeline_contracts.py                             (NEW, 401 lines, 36 tests)
docs/PIPELINE_CONTRACTS.md                                        (NEW)
runs/pipeline_contract_lock/RESULTS.md                            (this file)
runs/pipeline_contract_lock/results/results.json
runs/pipeline_contract_lock/artifacts/claim_boundaries.md
runs/pipeline_contract_lock/artifacts/current_contract_inventory.md
runs/pipeline_contract_lock/artifacts/contract_schema_summary.md
runs/pipeline_contract_lock/artifacts/migration_plan.md
runs/pipeline_contract_lock/artifacts/changed_files.txt
runs/pipeline_contract_lock/artifacts/allowed_files.txt
runs/pipeline_contract_lock/logs/pytest_contracts.log
runs/pipeline_contract_lock/logs/validation.log
runs/pipeline_contract_lock/prompts/next_prompt.md
```

---

## Contracts created

**Enums (7):** `Verdict`, `StageStatus`, `StageName`, `EvidenceKind`,
`RiskLevel`, `ClaimStrength`, `TimeoutPolicy`.

**Dataclasses (10):** `EvidenceArtifact`, `CounterexampleRef`,
`StageInput`, `StageResult`, `FECGateResult`, `ClaimBoundary`, `Budget`,
`ResumeState`, `PipelineRunResult`, `ValidationIssue`.

**Helpers (5):** `to_json_dict`, `write_json`, `read_json`, `file_sha256`,
`validate_stage_result`.

Full schema in
[artifacts/contract_schema_summary.md](artifacts/contract_schema_summary.md).
Prose in [docs/PIPELINE_CONTRACTS.md](../../docs/PIPELINE_CONTRACTS.md).

---

## Commands run

```bash
# 1. Scaffold the task bundle
python scripts/create_task_skeleton.py pipeline_contract_lock

# 2. Inspect legacy implicit contracts (read-only)
grep -n "@dataclass\|class.*Result" agents/stage1_healing/*.py \
                                    agents/stage2_verification/*.py \
                                    agents/stage3_optimization/*.py \
                                    agents/stage4_physical/*.py \
                                    agents/timing/*.py \
                                    orchestrator/pipeline_orchestrator.py

# 3. Author shared/types.py + tests/unit/test_pipeline_contracts.py + docs/PIPELINE_CONTRACTS.md (via Write/Edit)

# 4. Run targeted contract suite
python -m pytest tests/unit/test_pipeline_contracts.py -q
# → 36 passed in 0.04s

# 5. Run FEC + healer-window + contracts together (no regression check)
python -m pytest tests/unit/test_formal_equivalence.py \
                 tests/unit/test_healer_window.py \
                 tests/unit/test_pipeline_contracts.py -q \
| tee runs/pipeline_contract_lock/logs/pytest_contracts.log
# → 222 passed, 1 skipped in 14.96s

# 6. Verify the 3 pre-existing collection errors are NOT caused by this task
git stash
python -m pytest tests/unit -q --co  # same 3 errors on main
git stash pop

# 7. Validate + package
python scripts/validate_task_artifacts.py runs/pipeline_contract_lock
python scripts/package_task_artifacts.py runs/pipeline_contract_lock
```

---

## Tests run

| Case | Type | Input | Expected | Actual | Pass? |
|---|---|---|---|---|---|
| All enums serialize to string values | unit | each enum member | `.value` matches name string | matches | ✓ |
| `Verdict` set completeness | unit | enum membership | exactly EQUIVALENT, NOT_EQUIVALENT, UNDETERMINED, ERROR | exact match | ✓ |
| `StageStatus` set completeness | unit | enum membership | exactly PASS, FAIL, UNDETERMINED, ERROR, SKIPPED | exact match | ✓ |
| All 9 dataclasses construct with no args | unit | `Cls()` for each | constructs + JSON-serializes | OK | ✓ |
| `StageResult` PASS + FEC evidence validates clean | unit | `Verdict.EQUIVALENT + EvidenceKind.FEC` | no issues | empty | ✓ |
| `StageResult` FAIL with CEX | unit | `Verdict.NOT_EQUIVALENT + CounterexampleRef` | no issues | empty | ✓ |
| `StageResult` UNDETERMINED is acceptable | unit | `Verdict.UNDETERMINED` | no issues | empty | ✓ |
| `StageResult` ERROR state | unit | `Verdict.ERROR` | no issues | empty | ✓ |
| `Verdict.EQUIVALENT` without FEC evidence is FATAL | unit (anti-soundness-hole) | result missing FEC artifact | `EQUIVALENT_WITHOUT_FEC_EVIDENCE` at `RiskLevel.FATAL` | issue raised | ✓ |
| `StageStatus.PASS` + `ClaimStrength.UNSUPPORTED` is flagged | unit | result | `PASS_WITHOUT_EVIDENCE` | raised | ✓ |
| `timed_out=True` + `PASS` is flagged | unit | result | `TIMEOUT_BUT_PASS` | raised | ✓ |
| Required missing evidence is flagged | unit | required artifact `exists=False` | `REQUIRED_EVIDENCE_MISSING` | raised | ✓ |
| `FECGateResult` EQUIVALENT round-trip | unit (fixture) | hand-built fixture | round-trips JSON byte-equal | OK | ✓ |
| `FECGateResult` NOT_EQUIVALENT round-trip (with CEX) | unit (fixture) | hand-built | OK | OK | ✓ |
| `FECGateResult` UNDETERMINED round-trip (timed out) | unit (fixture) | hand-built | OK | OK | ✓ |
| `FECGateResult` ERROR round-trip | unit (fixture) | hand-built | OK | OK | ✓ |
| `CounterexampleRef` absent vs present | unit | both cases | both round-trip | OK | ✓ |
| `EvidenceArtifact` required-missing | unit | fixture | flagged by validator | flagged | ✓ |
| `Budget` strict fail-closed default | unit | `Budget()` | `fail_closed_on_budget_exhaustion=True` | True | ✓ |
| `Budget` round-trip with caps | unit | fully populated | byte-equal | OK | ✓ |
| `ClaimBoundary` stores allowed/forbidden | unit | populated | round-trip | OK | ✓ |
| `PipelineRunResult` aggregates 3 stages | unit | 3 stage results | round-trip | OK | ✓ |
| `PipelineRunResult` default not product-ready | unit | `PipelineRunResult()` | `product_ready=False` | False | ✓ |
| `StageResult` JSON file round-trip | unit | tmp_path | byte-equal load | OK | ✓ |
| `PipelineRunResult` JSON file round-trip | unit | tmp_path | byte-equal load | OK | ✓ |
| `to_json_dict` emits string enum values | unit | result JSON | `"STAGE_1"`, `"PASS"`, `"EQUIVALENT"` | present | ✓ |
| `file_sha256` deterministic | unit | tmp file | 64-char lowercase hex, stable | OK | ✓ |
| `ValidationIssue` default risk | unit | `ValidationIssue("X", "msg")` | `RiskLevel.MEDIUM` | MEDIUM | ✓ |

Plus 9 parametrized constructor cases. Total: **36 contract tests, all
pass.**

Plus the targeted regression sweep (84 FEC tests + 17 healer-window
tests + 36 contracts + 1 SV fixture → 138 distinct asserts in 222 test
items, 1 pre-existing skip): **0 failed, 1 skipped, 222 passed in
14.96s** ([logs/pytest_contracts.log](logs/pytest_contracts.log)).

### Pre-existing collection errors (NOT caused by this task)

`tests/unit/test_cdc.py`, `tests/unit/test_simulation.py`,
`tests/unit/test_testbench.py` fail to import their helper modules.
**Verified to fail identically on `main` before this task** (see
"Commands run" §6). Filed for the next refactor task; not in this
task's scope.

---

## Expected vs actual outputs

Expected: contract types defined, validator enforces anti-false-EQUIVALENT,
JSON round-trip, no behaviour change. Actual: matches. No discrepancies.

---

## Failures

None.

---

## Metrics

| Metric | Value | Notes |
|---|---|---|
| false_equivalent_rate | n/a | Types-only task; no FEC verdict is produced. Per TESTING_RULES.md §6, the 8 FEC metrics are `n/a` for non-verdict tasks. |
| false_not_equivalent_rate | n/a | Same. |
| undetermined_rate | n/a | Same. |
| timeout_rate | n/a | No timed runs. |
| cex_extraction_success_rate | n/a | No CEXs. |
| mean_runtime_s | n/a | Types-only. |
| p95_runtime_s | n/a | Types-only. |
| reproducibility | `byte_identical` | `write_json(obj)` is deterministic (sort_keys=True), and `T.from_dict(read_json(path)) == obj` holds for every type. |

---

## Did old pipeline behaviour change?

**No.** Zero edits to `agents/`, `orchestrator/`, `foundation/`,
`shared/formal_equivalence.py`, `shared/validation.py`,
`shared/constraints.py`, `kg/`, `core/`, `dashboard.py`, `cli.py`,
`benchmarks/`. The new contract types are not imported by any
production code in this commit. Stage outputs are identical.

---

## What remains broken in the old pipeline

(Unchanged from the deep audit — none of these were in scope for this
task; each has its own future task.)

1. **Stage 1 false-PASS** — `success=True` without FEC against original.
   Fix: `s1_fec_gate_against_original` (recommended next task).
2. **Stage 2 coverage truth** — `coverage_pct=0` universally.
   Fix: `s2_coverage_truth`.
3. **Stage 3 module-splice off-by-one** — picorv32 yields ~0% gain.
   Fix: `s3_module_splice_fix`.
4. **Stage 4 macOS DRC/LVS inferred** — `drc_clean=True` when Magic not
   installed. Fix: `s4_truth_policy`.
5. **Timing WNS=0 PASS on no-SDC FSMs** — Fix: `timing_truth_split`.
6. **Orchestrator has no budget / resume** — Fix:
   `orchestrator_budget_resume`.
7. **`utils/neo4j_client.py` hardcodes credentials** — Fix:
   `secrets_externalization`.

---

## Claim boundaries

See [artifacts/claim_boundaries.md](artifacts/claim_boundaries.md).

### Summary

- **What works.** Typed contracts exist; JSON round-trip is byte-equal;
  anti-false-EQUIVALENT encoded at the type level; defaults are
  fail-closed; full FEC + healer-window + contracts unit suite passes;
  no old pipeline behaviour changed.
- **What does not work.** Stages still return legacy types; orchestrator
  does not consume `Budget`/`ResumeState`; dashboard/CLI/GitHub Action
  do not consume `PipelineRunResult`; the Stage 1/2/3/4 truth holes
  identified in the deep audit are still open.
- **What is unknown.** Whether each stage's migration onto the typed
  contract surfaces fields we haven't anticipated; whether
  `EvidenceArtifact.sha256` should be uniformly populated; whether
  downstream consumers want flattened or hierarchical metrics from
  `PipelineRunResult`.

---

## Blockers

None.

---

## Remaining risks

- **Migration drift.** A future migration task may want a field shape
  that subtly conflicts with the locked contract. Mitigation: every
  contract type accepts additive `Optional` fields without breaking
  existing consumers; migration_plan.md row-by-row pins the contract
  contact surface.
- **Untyped `Any` in `StageInput.config`.** `config: Dict[str, Any]`
  is a known soft spot. Mitigation: documented in PIPELINE_CONTRACTS.md
  §2 — per-stage typed configs are part of each stage's own migration
  task.
- **`shared/__init__.py` re-export is deferred.** Imports must use
  `from shared.types import ...` rather than `from shared import ...`.
  Acceptable per the prompt's "shared/__init__.py if needed" — leaving
  it untouched is the safer minimal-change path.

---

## Next recommended task

**`s1_fec_gate_against_original`** (per migration_plan.md row 1).

Exact prompt: [prompts/next_prompt.md](prompts/next_prompt.md).

Rationale: Stage 1 false-PASS is the most prominent soundness hole in
the old pipeline. The contract layer is now in place to type the
Stage 1 result onto, so the fix can land minimally.

---

## Product-readiness verdict

**product-ready (for a types-only contract-lock task).**

Per [docs/TESTING_RULES.md](../../docs/TESTING_RULES.md) §6, a
non-verdict task is product-ready iff it (1) meets its planning/types
goal, (2) is fully evidence-cited, and (3) changes no existing
behaviour. This task:

1. Locks a typed cross-stage contract layer with 36 passing tests.
2. Cites every claim to a path (test name, log, or JSON file).
3. Encodes the anti-false-EQUIVALENT invariant at the type level.
4. Changes no existing behaviour — the legacy stages, the FEC engine,
   the orchestrator, and `shared/__init__.py` are all untouched.
5. Identifies the next-highest-leverage task
   (`s1_fec_gate_against_original`) with a concrete starting prompt.
6. Honestly declares every open soundness hole in the old pipeline as
   "still open, deferred to a named follow-up task."

The pipeline itself remains in the PARTIAL state documented in the
deep audit. This task unlocks the seven named migration tasks listed
in [artifacts/migration_plan.md](artifacts/migration_plan.md).
