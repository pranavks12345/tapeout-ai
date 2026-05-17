# contract_schema_summary.md

One-page summary of every type added by this task in
[shared/types.py](../../../shared/types.py). For prose context see
[docs/PIPELINE_CONTRACTS.md](../../../docs/PIPELINE_CONTRACTS.md).

---

## Enums

| Name | Members |
|---|---|
| `Verdict` | EQUIVALENT, NOT_EQUIVALENT, UNDETERMINED, ERROR |
| `StageStatus` | PASS, FAIL, UNDETERMINED, ERROR, SKIPPED |
| `StageName` | STAGE_1, STAGE_2, STAGE_3, STAGE_4, ORCHESTRATOR, FEC, FV, SIM, FRONTEND, REPAIR, MEMORY |
| `EvidenceKind` | COMPILE, SIMULATION, FEC, FV, DRC, LVS, COVERAGE, COUNTEREXAMPLE, LOG, ARTIFACT, WAIVER, UNKNOWN |
| `RiskLevel` | LOW, MEDIUM, HIGH, FATAL |
| `ClaimStrength` | PROVEN, COUNTEREXAMPLE, INCONCLUSIVE, UNSUPPORTED, ERROR |
| `TimeoutPolicy` | STRICT, BEST_EFFORT, NOT_APPLICABLE |

Every enum is a `str` enum — JSON serializes directly to the member name.

---

## Dataclasses

### `EvidenceArtifact`

| Field | Type | Default | Notes |
|---|---|---|---|
| kind | EvidenceKind | UNKNOWN | |
| path | str | "" | |
| description | str | "" | |
| required | bool | False | gating flag |
| exists | bool | False | set by writer |
| sha256 | Optional[str] | None | |
| metadata | Dict[str,Any] | {} | |

### `CounterexampleRef`

| Field | Type | Default |
|---|---|---|
| exists | bool | False |
| path | Optional[str] | None |
| cycle | Optional[int] | None |
| signal_count | Optional[int] | None |
| summary | Optional[str] | None |
| raw_path | Optional[str] | None |
| metadata | Dict[str,Any] | {} |

### `StageInput`

| Field | Type | Default |
|---|---|---|
| stage | StageName | ORCHESTRATOR |
| repo_root | str | "" |
| input_files | List[str] | [] |
| module | Optional[str] | None |
| top_module | Optional[str] | None |
| config | Dict[str,Any] | {} |
| run_id | str | "" |
| artifacts_dir | str | "" |

### `StageResult`

| Field | Type | Default | Notes |
|---|---|---|---|
| stage | StageName | ORCHESTRATOR | |
| status | StageStatus | UNDETERMINED | runner-level |
| verdict | Optional[Verdict] | None | proof-level |
| claim_strength | ClaimStrength | UNSUPPORTED | |
| message | str | "" | |
| started_at | Optional[str] | None | ISO8601 |
| finished_at | Optional[str] | None | ISO8601 |
| runtime_seconds | Optional[float] | None | |
| timed_out | bool | False | |
| timeout_seconds | Optional[float] | None | |
| evidence | List[EvidenceArtifact] | [] | |
| counterexample | Optional[CounterexampleRef] | None | |
| metrics | Dict[str,Any] | {} | |
| warnings | List[str] | [] | |
| errors | List[str] | [] | |
| next_recommended_action | Optional[str] | None | |

### `FECGateResult`

| Field | Type | Default |
|---|---|---|
| verdict | Verdict | UNDETERMINED |
| false_equivalent_risk | bool | True |
| equivalent_allowed | bool | False |
| counterexample | Optional[CounterexampleRef] | None |
| b9_contract_preserved | bool | True |
| timeout_seconds | Optional[float] | None |
| runtime_seconds | Optional[float] | None |
| timed_out | bool | False |
| timeout_policy | TimeoutPolicy | STRICT |
| artifacts | List[EvidenceArtifact] | [] |
| message | str | "" |
| metrics | Dict[str,Any] | {} |

Defaults are deliberately conservative: `false_equivalent_risk=True` and
`equivalent_allowed=False` — a stage must affirmatively flip these
before publishing EQUIVALENT.

### `ClaimBoundary`

| Field | Type | Default |
|---|---|---|
| allowed_claims | List[str] | [] |
| forbidden_claims | List[str] | [] |
| unknowns | List[str] | [] |
| limitations | List[str] | [] |

### `Budget`

| Field | Type | Default |
|---|---|---|
| max_runtime_seconds | Optional[float] | None |
| max_llm_calls | Optional[int] | None |
| max_repair_attempts | Optional[int] | None |
| max_stage_retries | Optional[int] | None |
| fail_closed_on_budget_exhaustion | bool | True |

### `ResumeState`

| Field | Type | Default |
|---|---|---|
| run_id | str | "" |
| completed_stages | List[StageName] | [] |
| current_stage | Optional[StageName] | None |
| artifacts_dir | str | "" |
| checkpoint_path | Optional[str] | None |
| can_resume | bool | False |
| reason_if_not | Optional[str] | None |

### `PipelineRunResult`

| Field | Type | Default |
|---|---|---|
| run_id | str | "" |
| status | StageStatus | UNDETERMINED |
| stages | List[StageResult] | [] |
| final_verdict | Optional[Verdict] | None |
| product_ready | bool | False |
| claim_boundaries | ClaimBoundary | empty |
| artifacts | List[EvidenceArtifact] | [] |
| metrics | Dict[str,Any] | {} |
| next_recommended_action | Optional[str] | None |
| budget | Optional[Budget] | None |
| resume_state | Optional[ResumeState] | None |

### `ValidationIssue`

| Field | Type | Default |
|---|---|---|
| code | str | (required) |
| message | str | (required) |
| risk | RiskLevel | MEDIUM |

---

## Helper functions

| Function | Purpose |
|---|---|
| `to_json_dict(obj)` | Recursive conversion to JSON-safe primitives. |
| `write_json(obj, path)` | `to_json_dict` + write to disk; creates parents. |
| `read_json(path)` | Read a JSON file written by `write_json`. |
| `file_sha256(path)` | Hex digest convenience for `EvidenceArtifact.sha256`. |
| `validate_stage_result(result)` | Returns `List[ValidationIssue]` (empty = OK). |

---

## Validator invariants (enforced by `validate_stage_result`)

| Code | Risk | Trigger |
|---|---|---|
| `PASS_WITHOUT_EVIDENCE` | HIGH | `status=PASS` AND `claim_strength=UNSUPPORTED` |
| `EQUIVALENT_WITHOUT_FEC_EVIDENCE` | **FATAL** | `verdict=EQUIVALENT` AND no `EvidenceKind.FEC` artifact |
| `TIMEOUT_BUT_PASS` | HIGH | `timed_out=True` AND `status=PASS` |
| `NOT_EQUIVALENT_WITHOUT_CEX` | MEDIUM | `verdict=NOT_EQUIVALENT` AND `counterexample is None` |
| `REQUIRED_EVIDENCE_MISSING` | HIGH | any `EvidenceArtifact.required=True` AND `exists=False` |

`EQUIVALENT_WITHOUT_FEC_EVIDENCE` is the type-level encoding of CLAUDE.md
§4 "false EQUIVALENT is fatal".
