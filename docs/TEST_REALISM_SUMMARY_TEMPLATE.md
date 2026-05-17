# TEST_REALISM_SUMMARY_TEMPLATE.md — required realism artifact

Every implementation / evaluation / benchmark task **must** produce a
`test_realism_summary` pair under `runs/<task>/artifacts/`:

- `test_realism_summary.json` — machine-readable, consumed by
  [scripts/validate_test_realism.py](../scripts/validate_test_realism.py).
- `test_realism_summary.md` — human-readable, narrates which tests
  belong to which category and why.

Both files are scaffolded by
[scripts/create_task_skeleton.py](../scripts/create_task_skeleton.py).
Filling them in honestly is the session's responsibility.

Categories are defined in [TEST_REALISM_STANDARD.md](TEST_REALISM_STANDARD.md).

---

## 1. JSON schema

```json
{
  "task_name": "<runs/<task>/ identifier>",
  "task_kind": "implementation | eval | benchmark | audit | docs | planning",
  "surface": "fec | fv | sim | repair | optimization | synthesis | verification | physical | cli | gha | docs | dashboard | other",
  "test_counts_by_category": {
    "toy_unit": 0,
    "synthetic": 0,
    "real_inspired": 0,
    "real_subset": 0,
    "real": 0,
    "negative": 0,
    "mutation": 0,
    "regression": 0,
    "artifact_inspection": 0,
    "reproducibility": 0
  },
  "real_or_real_subset_count": 0,
  "mutation_count": 0,
  "negative_count": 0,
  "regression_count": 0,
  "artifact_inspection_count": 0,
  "reproducibility_runs": 0,
  "synthetic_count": 0,
  "toy_unit_count": 0,
  "behavior_changing_surface": false,
  "proof_or_fec_surface": false,
  "real_fixtures_impossible": false,
  "real_fixtures_impossible_reason": "",
  "product_ready_claimed": false,
  "realism_gate_passed": false,
  "reasons_if_failed": [],
  "notes": ""
}
```

### Field-by-field

| Field | Type | Meaning |
|---|---|---|
| `task_name` | string | Must match the run dir name. |
| `task_kind` | enum | Picks the gate. `docs` / `audit` / `planning` are exempt from F-class checks. |
| `surface` | enum | The product surface the task touches. Drives R2/R3/R8. |
| `test_counts_by_category` | object | Count of tests per category. Must enumerate **every** category, even if zero. |
| `real_or_real_subset_count` | int | Sum of `real` + `real_subset`. Drives R1. |
| `mutation_count` | int | Behavior-changing cases the engine must NOT call `EQUIVALENT`. Drives R3. |
| `negative_count` | int | Malformed/refused-input cases. Drives R2. |
| `regression_count` | int | Prior-bug pins. |
| `artifact_inspection_count` | int | Tests that open and check artifact content. Drives R8/W4. |
| `reproducibility_runs` | int | Number of back-to-back reproducibility passes. Drives W3. |
| `synthetic_count` | int | Generated cases. Drives R4/W1. |
| `toy_unit_count` | int | Isolated-logic units. |
| `behavior_changing_surface` | bool | True for FEC/FV/sim/repair/optimization/synthesis/healer/CLI/GHA. Drives R2. |
| `proof_or_fec_surface` | bool | True for FEC/FV/repair-proof tasks. Drives R3/R7. |
| `real_fixtures_impossible` | bool | Set to true only if real fixtures genuinely cannot exist for this surface. |
| `real_fixtures_impossible_reason` | string | Required when `real_fixtures_impossible = true`. |
| `product_ready_claimed` | bool | Must match the readiness verdict in `RESULTS.md`. |
| `realism_gate_passed` | bool | The session's self-assessment. The validator overrides this from the F/W rules. |
| `reasons_if_failed` | string[] | Human-readable bullets. Empty when `realism_gate_passed = true`. |
| `notes` | string | Free-form. Acknowledge WARN conditions here. |

---

## 2. Markdown companion structure

Use the template below verbatim, replacing the bracketed prompts.

```markdown
# Test realism summary — <task_name>

## What this task tested

<two-sentence prose summary>

## Surface and gate

- **Surface.** <fec | fv | sim | repair | optimization | synthesis | verification | physical | cli | gha | docs | dashboard | other>
- **Task kind.** <implementation | eval | benchmark | audit | docs | planning>
- **Behavior-changing.** <yes/no — and why>
- **Proof / FEC surface.** <yes/no>

## Toy unit tests

- <bullet per test, with path>

## Synthetic tests

- <bullet per test, with path; describe the generator>

## Real-inspired tests

- <bullet per test, with path; cite the upstream pattern it mirrors>

## Real / real-subset tests

- <bullet per test, with path; cite the upstream source>

## Negative tests

- <bullet per test, with path; describe the failure mode it asserts>

## Mutation tests

- <bullet per test, with path; describe the mutation and the expected
  verdict (NOT_EQUIVALENT or UNDETERMINED, never EQUIVALENT)>

## Regression tests

- <bullet per test, with path; cite the original bug>

## Artifact inspection

- <bullet per test, with path; describe which artifact is opened and
  what is asserted>

## Reproducibility runs

- <count, command, observed delta>

## What was NOT tested

- <explicit list — known gaps>

## Allowed claims after this task

- <list — must match runs/<task>/artifacts/claim_boundaries.md>

## Forbidden claims after this task

- <list — phrasings still not licensed by this evidence>

## Realism gate verdict

- **Self-assessed.** <PASS | WARN | FAIL>
- **Validator output.** <paste relevant lines from
  scripts/validate_test_realism.py>
```

---

## 3. Example: minimal "docs-only" task

```json
{
  "task_name": "docs_strategy_pivot",
  "task_kind": "docs",
  "surface": "docs",
  "test_counts_by_category": {
    "toy_unit": 0, "synthetic": 0, "real_inspired": 0, "real_subset": 0,
    "real": 0, "negative": 0, "mutation": 0, "regression": 0,
    "artifact_inspection": 0, "reproducibility": 0
  },
  "real_or_real_subset_count": 0,
  "mutation_count": 0,
  "negative_count": 0,
  "regression_count": 0,
  "artifact_inspection_count": 0,
  "reproducibility_runs": 0,
  "synthetic_count": 0,
  "toy_unit_count": 0,
  "behavior_changing_surface": false,
  "proof_or_fec_surface": false,
  "real_fixtures_impossible": true,
  "real_fixtures_impossible_reason": "docs-only task; no test surface exists",
  "product_ready_claimed": false,
  "realism_gate_passed": true,
  "reasons_if_failed": [],
  "notes": "docs-only; F-class checks do not apply"
}
```

---

## 4. Example: proof / FEC fix task

```json
{
  "task_name": "b9_followup_2_strict_timeout",
  "task_kind": "implementation",
  "surface": "fec",
  "test_counts_by_category": {
    "toy_unit": 12, "synthetic": 0, "real_inspired": 2, "real_subset": 3,
    "real": 1, "negative": 4, "mutation": 6, "regression": 1,
    "artifact_inspection": 5, "reproducibility": 1
  },
  "real_or_real_subset_count": 4,
  "mutation_count": 6,
  "negative_count": 4,
  "regression_count": 1,
  "artifact_inspection_count": 5,
  "reproducibility_runs": 2,
  "synthetic_count": 0,
  "toy_unit_count": 12,
  "behavior_changing_surface": true,
  "proof_or_fec_surface": true,
  "real_fixtures_impossible": false,
  "real_fixtures_impossible_reason": "",
  "product_ready_claimed": true,
  "realism_gate_passed": true,
  "reasons_if_failed": [],
  "notes": "All mutation cases returned UNDETERMINED or NOT_EQUIVALENT — zero false EQUIVALENT."
}
```

---

## 5. Example: weak-tests task that must NOT claim product-ready

```json
{
  "task_name": "stage1_happy_path_only",
  "task_kind": "implementation",
  "surface": "repair",
  "test_counts_by_category": {
    "toy_unit": 5, "synthetic": 0, "real_inspired": 0, "real_subset": 0,
    "real": 0, "negative": 0, "mutation": 0, "regression": 0,
    "artifact_inspection": 0, "reproducibility": 0
  },
  "real_or_real_subset_count": 0,
  "mutation_count": 0,
  "negative_count": 0,
  "regression_count": 0,
  "artifact_inspection_count": 0,
  "reproducibility_runs": 0,
  "synthetic_count": 0,
  "toy_unit_count": 5,
  "behavior_changing_surface": true,
  "proof_or_fec_surface": false,
  "real_fixtures_impossible": false,
  "real_fixtures_impossible_reason": "",
  "product_ready_claimed": false,
  "realism_gate_passed": true,
  "reasons_if_failed": [],
  "notes": "Happy-path only; explicitly NOT product-ready per Rule R5."
}
```

If this task had set `product_ready_claimed = true`, the validator would
have failed with reasons F1 (no real/real_subset), F2 (no negative on a
behavior-changing surface), and F5 hint (lacking artifact_inspection on
a surface that produces artifacts).

---

## 6. See also

- [TEST_REALISM_STANDARD.md](TEST_REALISM_STANDARD.md) — the categories
  and rules this template embodies.
- [scripts/validate_test_realism.py](../scripts/validate_test_realism.py)
  — the validator that consumes this JSON.
- [TESTING_RULES.md](TESTING_RULES.md) — the upstream evidence bar.
