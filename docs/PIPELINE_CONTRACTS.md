# PIPELINE_CONTRACTS.md

Typed cross-stage contracts for the RTL-AUTOPILOT pipeline.

This document is **binding** for every future stage migration. It defines
the shape of the data that flows between Stage 1 / Stage 2 / Stage 3 /
Timing / Stage 4 and the orchestrator, and the invariants every stage
result must satisfy before a pipeline run is allowed to publish a verdict
to a user.

Anchored in:

- [CLAUDE.md](../CLAUDE.md) — the operating manual.
- [docs/TESTING_RULES.md](TESTING_RULES.md) — the evidence bar.
- [docs/CLAIM_BOUNDARY_STANDARD.md](CLAIM_BOUNDARY_STANDARD.md) — what we
  are and are not allowed to claim from a run.
- [shared/formal_equivalence.py](../shared/formal_equivalence.py) — the
  proof primitive; this contract layer mirrors but does not modify it.
- [shared/types.py](../shared/types.py) — the canonical implementation
  this document describes.

Status as of 2026-05-14: contract types **exist** in `shared/types.py`
with 36 contract-layer tests; the old stages have **not yet** migrated
their return types. The migration plan is in §6.

---

## 1. Why the old pipeline needed contracts

The legacy `agents/stage1_healing/`, `agents/stage2_verification/`,
`agents/stage3_optimization/`, `agents/timing/`, `agents/stage4_physical/`,
and `orchestrator/pipeline_orchestrator.py` each define their own
`Stage*Result` dataclass. They overlap, they disagree on what `success`
means, and they conflate proof-level outcomes with runner-level status.

Concretely, the deep-stage audit
([runs/deep_stage_technical_audit/](../runs/deep_stage_technical_audit/))
found:

- **Stage 1** returns `success=True` when RTL **compiles cleanly**, even
  when it has been silently semantically altered. There is no FEC gate
  against the original RTL.
- **Stage 2** returns coverage numbers that are universally `0.0` in
  the checked-in benchmark JSONs — the field exists but isn't measured.
- **Stage 3** has an FEC gate wired but the module-splice bug means
  picorv32 yields ~0% optimization gain, and the counterexample → re-prompt
  loop is not wired.
- **Timing** returns `WNS=0, freq=100MHz, pass=True` on FSMs in benchmark
  JSONs because the clock-name detection collapses to defaults when no
  SDC is found. That is **no-data**, not **proven-clean** — but the API
  shape doesn't distinguish.
- **Stage 4** infers `drc_clean=True` and `lvs_match=True` on macOS where
  Magic and netgen are not installed.
- **Orchestrator** types `stage4` and `timing` as `Optional[Any]`.

Each of these is the same bug class: **runner-level status conflated
with proof-level verdict**. The contract layer in
[shared/types.py](../shared/types.py) separates them and adds the
fields needed to express "tool ran cleanly but cannot prove correct" —
the `UNDETERMINED` state that the core law requires every uncertain
case to take.

The contract layer **does not** fix the underlying bugs. It establishes
the type-level scaffolding so that the subsequent fix tasks (listed in
§6) have somewhere to write their typed results.

---

## 2. The seven core enums

All defined in [shared/types.py](../shared/types.py):

| Enum | Members | Purpose |
|---|---|---|
| `Verdict` | EQUIVALENT, NOT_EQUIVALENT, UNDETERMINED, ERROR | Proof-level outcome. Mirrors `FECStatus` minus SKIPPED. |
| `StageStatus` | PASS, FAIL, UNDETERMINED, ERROR, SKIPPED | Runner-level status (did the tool run?). |
| `StageName` | STAGE_1, STAGE_2, STAGE_3, STAGE_4, ORCHESTRATOR, FEC, FV, SIM, FRONTEND, REPAIR, MEMORY | Canonical stage IDs. |
| `EvidenceKind` | COMPILE, SIMULATION, FEC, FV, DRC, LVS, COVERAGE, COUNTEREXAMPLE, LOG, ARTIFACT, WAIVER, UNKNOWN | Type of artifact backing a claim. |
| `RiskLevel` | LOW, MEDIUM, HIGH, FATAL | Shared (cross-stage) risk grading. |
| `ClaimStrength` | PROVEN, COUNTEREXAMPLE, INCONCLUSIVE, UNSUPPORTED, ERROR | Evidence-tier behind a claim, mapping to CLAIM_BOUNDARY_STANDARD tiers. |
| `TimeoutPolicy` | STRICT, BEST_EFFORT, NOT_APPLICABLE | How to handle wall-clock exhaustion (default STRICT). |

`Verdict` and `StageStatus` are **independent**. A stage can return
`StageStatus.PASS` (the tool ran cleanly) and `Verdict.UNDETERMINED`
(no proof closed). The orchestrator's "is this run product-ready"
decision is the conjunction of both.

---

## 3. How stages should report results

Every stage produces a `StageResult` (the contract for "I ran"). The
core invariants enforced by `validate_stage_result(...)`:

1. **`PASS` requires evidence.** `status == PASS` with
   `claim_strength == UNSUPPORTED` is rejected.
2. **`EQUIVALENT` requires FEC evidence.** A `StageResult` whose
   `verdict == EQUIVALENT` must carry at least one `EvidenceArtifact`
   with `kind == FEC`. This is the type-level anti-false-EQUIVALENT
   guard.
3. **Timeout cannot PASS.** `timed_out=True` is incompatible with
   `status == PASS`.
4. **Required evidence must exist.** Any `EvidenceArtifact` with
   `required=True` must have `exists=True` at result-publish time.
5. **`NOT_EQUIVALENT` SHOULD carry a `CounterexampleRef`.** If no
   counterexample is available, pass `CounterexampleRef(exists=False)`
   explicitly — leaving the field `None` is flagged as MEDIUM risk.

These invariants are unit-tested in
[tests/unit/test_pipeline_contracts.py](../tests/unit/test_pipeline_contracts.py)
across all five `Verdict`/`StageStatus` permutations a stage can take.

---

## 4. Why compile-clean is not enough

The legacy Stage 1 collapsed "Verilator did not lint" into
`success=True`. The new contract layer makes this impossible at the
type level:

- `StageStatus.PASS` is allowed only if `claim_strength != UNSUPPORTED`.
- `Verdict.EQUIVALENT` is allowed only if backed by an `EvidenceKind.FEC`
  artifact.
- `ClaimStrength.PROVEN` requires an **unbounded** proof primitive
  closed in `shared/formal_equivalence.py`; bounded BMC success maps to
  `ClaimStrength.INCONCLUSIVE`, not `PROVEN`.

A migrated Stage 1 reporting "compile-clean" today MUST surface as:

```python
StageResult(
    stage=StageName.STAGE_1,
    status=StageStatus.PASS,          # tool ran cleanly
    verdict=Verdict.UNDETERMINED,     # we did not prove equivalence
    claim_strength=ClaimStrength.INCONCLUSIVE,
    evidence=[EvidenceArtifact(kind=EvidenceKind.COMPILE, ...)],
    ...
)
```

This is intentional. Bias to `UNDETERMINED` over false PASS.

---

## 5. How FEC gates should be represented

Every FEC checkpoint a stage runs returns a `FECGateResult`. The fields
that gate downstream consumption:

```python
FECGateResult(
    verdict=Verdict.EQUIVALENT,
    false_equivalent_risk=False,        # did the engine encounter conditions that could yield a false EQUIVALENT?
    equivalent_allowed=True,            # is the engine's confidence high enough for the consumer to act on EQUIVALENT?
    b9_contract_preserved=True,         # bounded BMC was NOT collapsed into EQUIVALENT
    counterexample=None,                # populated on NOT_EQUIVALENT
    timeout_policy=TimeoutPolicy.STRICT,
    timed_out=False,
    artifacts=[...],
    message="equiv_status closed",
)
```

A consumer (Stage 3 optimization re-prompt, Stage 1 heal-then-FEC,
orchestrator final verdict) MUST treat:

- `verdict == EQUIVALENT` AND `equivalent_allowed == True` AND
  `b9_contract_preserved == True` AND `false_equivalent_risk == False`
  → safe to publish EQUIVALENT.
- Any other combination → publish UNDETERMINED.

`FECGateResult` is **not** a replacement for `FECResult` in
`shared.formal_equivalence` — it is an envelope around it that the
stage wraps with its gate-policy fields.

---

## 6. How Stage 4 DRC/LVS truth policy will use these contracts

The audit calls out that Stage 4 on macOS infers
`drc_clean=True`/`lvs_match=True` when Magic / netgen are not installed.
The contract layer makes the truth split explicit:

- `EvidenceKind.DRC` and `EvidenceKind.LVS` artifacts carry `required=True`
  on the Stage 4 result.
- If the tool was not run, the artifact is not added, and
  `validate_stage_result` flags `REQUIRED_EVIDENCE_MISSING`.
- The stage's `claim_strength` falls back to `INCONCLUSIVE`, and the
  pipeline run's `product_ready` stays `False`.

The Stage 4 truth-policy fix (`s4_truth_policy` in §7) will populate
these artifacts and update the validator to map "tool unavailable" to
`StageStatus.UNDETERMINED` rather than `StageStatus.PASS`.

---

## 7. How orchestrator resume / budget will use these contracts

`Budget` and `ResumeState` are present in the type layer but no
orchestrator code reads or writes them yet. The migration in §8 (item
5) will:

- Construct a `Budget` from CLI / Action inputs.
- After every stage, persist `ResumeState` to `runs/<run_id>/state.json`
  via `write_json(...)`.
- On budget exhaustion, surface `StageStatus.UNDETERMINED` with
  `Budget.fail_closed_on_budget_exhaustion=True` — never PASS.

`fail_closed_on_budget_exhaustion` defaults to `True` in `Budget()` so
a stage cannot accidentally publish PASS on an exhausted budget.

---

## 8. Future migrations

This section is **binding** ordering. Each entry is its own task with
its own `runs/<task>/RESULTS.md`. None of them are implemented yet.

1. **`s1_fec_gate_against_original`** — Stage 1 must invoke
   `shared.formal_equivalence` against the original RTL after every
   heal cycle and store the result in a new `Stage1Result.fec_against_original:
   Optional[FECGateResult]` field. On `NOT_EQUIVALENT`, the heal is
   rolled back. On `UNDETERMINED`, `claim_strength=INCONCLUSIVE`.
2. **`s2_coverage_truth`** — Stage 2 must replace the always-zero
   coverage number with a real `EvidenceKind.COVERAGE` artifact, and
   surface `Verdict.UNDETERMINED` when coverage is below a configurable
   floor.
3. **`s3_module_splice_fix`** — fix the `_split_modules` off-by-one,
   carry per-module verdicts in `metrics["fec_per_module"]`, and wire
   the counterexample → re-prompt loop. Repair attempts that don't close
   FEC stay `UNDETERMINED`.
4. **`s4_truth_policy`** — Stage 4 must require `EvidenceKind.DRC` and
   `EvidenceKind.LVS` artifacts; absence on macOS surfaces as
   `StageStatus.UNDETERMINED`.
5. **`orchestrator_budget_resume`** — read `Budget`, persist `ResumeState`,
   enforce `fail_closed_on_budget_exhaustion`.
6. **`canonical_pipeline_bundle`** — finalize the per-run artifact
   bundle format using `PipelineRunResult.to_json_dict()` as the
   canonical manifest.
7. **`kg_rag_memory_tier_0`** — write per-run JSON memory in the same
   shape (the `runs/<run_id>/state.json` is already JSON, so Tier 0 is
   "do nothing new"); a future Tier 1 SQLite store ingests the same
   `PipelineRunResult` payload.

Each migration may **add fields** to the contract types (Optional, with
defaults), but MUST NOT change existing field semantics without bumping
the contract version.

---

## 9. What is not implemented yet

- The stages still return their legacy result types. The new contract
  types are not threaded through.
- The proof primitive (`shared/formal_equivalence.py`) is untouched in
  this task. It already enforces the B9 soundness contract; the new
  `FECGateResult` mirrors but does not replace `FECResult`.
- The orchestrator does not yet enforce `Budget` or
  `fail_closed_on_budget_exhaustion`.
- The dashboard / CLI / GitHub Action do not yet consume
  `PipelineRunResult`.
- KG / RAG / memory Tier 1+ is not implemented; the contract layer is a
  pre-condition, not a delivery.

---

## 10. JSON wire format

Every contract type is JSON-serializable via `to_json_dict` /
`write_json` / `read_json` in [shared/types.py](../shared/types.py).
Enums serialize to their `.value` string. Reconstruction uses
per-class `from_dict` constructors, which call `_coerce_enum` to
accept either the enum instance or the string value.

A `PipelineRunResult` JSON document looks like:

```jsonc
{
  "run_id": "run-2026-05-14-001",
  "status": "UNDETERMINED",
  "final_verdict": "UNDETERMINED",
  "product_ready": false,
  "stages": [
    {
      "stage": "STAGE_1",
      "status": "PASS",
      "verdict": "UNDETERMINED",
      "claim_strength": "INCONCLUSIVE",
      "evidence": [
        {
          "kind": "COMPILE",
          "path": "logs/iverilog.log",
          "required": true,
          "exists": true,
          "sha256": "...",
          "metadata": {}
        }
      ],
      "counterexample": null,
      "metrics": {"errors_fixed": 3},
      "timed_out": false
    }
  ],
  "claim_boundaries": {
    "allowed_claims": ["..."],
    "forbidden_claims": ["EQUIVALENT (no proof recorded)"],
    "unknowns": []
  },
  "budget": {"max_runtime_seconds": 900.0, "fail_closed_on_budget_exhaustion": true},
  "metrics": {}
}
```

This shape is stable for the lifetime of this contract version. Future
fields are additive (`Optional`, default-None) — never breaking.

---

## See also

- [shared/types.py](../shared/types.py) — implementation.
- [tests/unit/test_pipeline_contracts.py](../tests/unit/test_pipeline_contracts.py)
  — 36 tests covering enum coverage, defaults, all `Verdict`/`StageStatus`
  permutations, anti-false-EQUIVALENT, JSON round-trip.
- [runs/pipeline_contract_lock/RESULTS.md](../runs/pipeline_contract_lock/RESULTS.md)
  — the run bundle for this contract-lock task.
- [runs/pipeline_contract_lock/artifacts/current_contract_inventory.md](../runs/pipeline_contract_lock/artifacts/current_contract_inventory.md)
  — the read-only inventory of legacy implicit contracts.
- [runs/pipeline_contract_lock/artifacts/migration_plan.md](../runs/pipeline_contract_lock/artifacts/migration_plan.md)
  — per-stage migration steps.
- [docs/PIPELINE_CONTRACTS_PLAN.md](PIPELINE_CONTRACTS_PLAN.md) — the
  prior planning doc.
- [docs/CLAIM_BOUNDARY_STANDARD.md](CLAIM_BOUNDARY_STANDARD.md) — how
  the typed claims map to public-surface language.
