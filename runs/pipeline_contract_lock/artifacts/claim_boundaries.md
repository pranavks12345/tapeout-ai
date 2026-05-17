# claim_boundaries.md — pipeline_contract_lock

Per [docs/CLAIM_BOUNDARY_STANDARD.md](../../../docs/CLAIM_BOUNDARY_STANDARD.md).

---

## What works

- **Typed contracts exist.** [shared/types.py](../../../shared/types.py)
  defines 7 enums, 9 dataclasses, 4 helpers, and a contract validator,
  all JSON-serializable. Evidence: file present, 36/36 contract tests
  pass.
- **JSON round-trip is byte-equivalent for the major types.** Evidence:
  `tests/unit/test_pipeline_contracts.py::test_stage_result_json_roundtrip`
  and `test_pipeline_run_json_roundtrip` pass.
- **Anti-false-EQUIVALENT invariant encoded at the type level.**
  `validate_stage_result` emits `EQUIVALENT_WITHOUT_FEC_EVIDENCE` at
  `RiskLevel.FATAL` when a `StageResult` claims `Verdict.EQUIVALENT`
  without any `EvidenceKind.FEC` artifact. Evidence:
  `test_equivalent_without_fec_evidence_is_fatal`.
- **Empty-input defaults are safe.** Every typed dataclass constructs
  with no args and serializes to valid JSON. Evidence:
  `test_dataclasses_construct_with_no_args` (parametrized over 9
  classes).
- **Defaults are fail-closed.** `PipelineRunResult.product_ready=False`,
  `Budget.fail_closed_on_budget_exhaustion=True`,
  `FECGateResult.false_equivalent_risk=True`,
  `FECGateResult.equivalent_allowed=False`. Evidence:
  `test_budget_strict_fail_closed_default`,
  `test_pipeline_run_default_is_not_product_ready`.
- **Full unit suite still passes.** 222 unit tests across FEC +
  contracts + healer-window pass (1 pre-existing skip). Evidence:
  [logs/pytest_contracts.log](../logs/pytest_contracts.log).
- **No old pipeline behaviour changed.** Evidence: zero edits to
  `agents/`, `orchestrator/`, `foundation/`, `kg/`, `core/`,
  `shared/formal_equivalence.py`, `shared/validation.py`,
  `shared/constraints.py`, `dashboard.py`, `cli.py`. See
  [changed_files.txt](changed_files.txt) for the full delta.

---

## What does not work

- **Stages still return legacy types.** No `agents/*` file imports
  `shared.types` yet. The contract layer is scaffolding, not delivery.
- **Orchestrator does not consume `Budget` or `ResumeState`.** Both are
  defined but unread.
- **Dashboard / CLI / GitHub Action do not consume `PipelineRunResult`.**
- **Stage 1 false-PASS still exists.** Fixing it is the next task
  (`s1_fec_gate_against_original`).
- **Stage 4 macOS DRC/LVS inference truth-hole still exists.** Fixing
  it is `s4_truth_policy`.
- **Three pre-existing test-collection errors** in
  `tests/unit/test_cdc.py`, `test_simulation.py`, `test_testbench.py`
  (verified to exist on `main` too, unrelated to this task).

---

## What is unknown

- Whether the existing stage migrations land cleanly onto these contract
  shapes without surfacing fields we haven't anticipated. We will know
  after `s1_fec_gate_against_original` lands.
- Whether `EvidenceArtifact.sha256` will be populated uniformly by every
  stage or only by the orchestrator's bundle step. Policy decision
  deferred to `canonical_pipeline_bundle`.
- Whether downstream consumers (dashboard, GitHub Action) want a
  flattened or hierarchical view from `PipelineRunResult.metrics`.
  Deferred until a consumer is built.

---

## Evidence trail

| Claim | Evidence path |
|---|---|
| "36/36 contract tests pass" | [runs/pipeline_contract_lock/logs/pytest_contracts.log](../logs/pytest_contracts.log), [runs/pipeline_contract_lock/results/results.json](../results/results.json) |
| "Anti-false-EQUIVALENT invariant enforced" | [tests/unit/test_pipeline_contracts.py::test_equivalent_without_fec_evidence_is_fatal](../../../tests/unit/test_pipeline_contracts.py) |
| "No behaviour change to old pipeline" | [artifacts/changed_files.txt](changed_files.txt) — only `shared/types.py`, `tests/unit/test_pipeline_contracts.py`, `docs/PIPELINE_CONTRACTS.md`, and `runs/pipeline_contract_lock/**` touched |
| "Full FEC suite still passes" | [logs/pytest_contracts.log](../logs/pytest_contracts.log) — `222 passed, 1 skipped` |

---

## Allowed external claims after this task

- "Typed cross-stage contracts are defined in `shared/types.py` and
  unit-tested." (Bounded to type layer; stages have not migrated.)
- "The contract validator surfaces a FATAL issue when a `StageResult`
  claims `Verdict.EQUIVALENT` without FEC evidence." (Bounded to the
  type validator; consumers do not call it yet.)
- "Pipeline run defaults are fail-closed: `product_ready=False`,
  `fail_closed_on_budget_exhaustion=True`."

## Forbidden external claims after this task

- "TapeOut is contract-stable." — only the type layer is stable; stages
  have not migrated.
- "Anti-false-EQUIVALENT is enforced everywhere." — only at the type
  validator; stages do not yet call it.
- "Pipeline is product-ready." — pipeline remains in the PARTIAL state
  per the deep audit.
- "Coverage / DRC / LVS truth holes are closed." — they are not. The
  types simply make them representable.
- Any quantitative claim about the eight FEC metrics from this task —
  this is a types-only task, so they are `n/a` per
  [TESTING_RULES.md](../../../docs/TESTING_RULES.md) §6.
