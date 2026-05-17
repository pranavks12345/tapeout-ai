# Claim boundaries — test_realism_enforcement

Anchored in [docs/CLAIM_BOUNDARY_STANDARD.md](../../../docs/CLAIM_BOUNDARY_STANDARD.md)
and [docs/TESTING_RULES.md](../../../docs/TESTING_RULES.md).

## What this task *claims*

- A repo-level **test realism standard** now exists at
  [docs/TEST_REALISM_STANDARD.md](../../../docs/TEST_REALISM_STANDARD.md)
  with ten categories (toy_unit, synthetic, real_inspired, real_subset,
  real, negative, mutation, regression, artifact_inspection,
  reproducibility) and eight readiness rules (R1–R8).
- A **machine-checkable artifact** (`artifacts/test_realism_summary.json`)
  is required for every implementation / eval / benchmark task; its
  schema is documented in
  [docs/TEST_REALISM_SUMMARY_TEMPLATE.md](../../../docs/TEST_REALISM_SUMMARY_TEMPLATE.md).
- A **validator** at
  [scripts/validate_test_realism.py](../../../scripts/validate_test_realism.py)
  classifies tasks as PASS / WARN / FAIL against five F-class rules and
  four W-class advisories. The classifier exits 1 on FAIL, 0 otherwise.
- The **task-artifact validator**
  ([scripts/validate_task_artifacts.py](../../../scripts/validate_task_artifacts.py))
  now delegates to the realism validator. A FAIL from the realism check
  propagates as a structural FAIL; a WARN is surfaced but non-blocking.
- The **skeleton generator**
  ([scripts/create_task_skeleton.py](../../../scripts/create_task_skeleton.py))
  scaffolds `artifacts/test_realism_summary.json` and
  `artifacts/test_realism_summary.md` for every new run.
- Three new Claude commands —
  [/test-realism-review](../../../.claude/commands/test-realism-review.md),
  [/realism-gate](../../../.claude/commands/realism-gate.md),
  [/validate-realism](../../../.claude/commands/validate-realism.md) —
  expose the workflow.
- The **REALISM GATE block** is documented in
  [docs/PROMPT_PATTERNS.md](../../../docs/PROMPT_PATTERNS.md) and is
  marked required on patterns §2, §3, §4 (and applicable to §5–§8, §10,
  §12-implementation).
- Patterns §1, §9, §11, §13, §14, §15 (audit / planning / strategy)
  remain **exempt** from F-class checks via `task_kind` in the realism
  summary.
- A non-blocking **Stop-hook plan** (H7 / H8) is added to
  [docs/HOOKS_PLAN.md](../../../docs/HOOKS_PLAN.md) with phased rollout.

## What this task does **not** claim

- The validator does not detect dishonest summaries. A session that
  marks `mutation_count = 5` without writing five mutation tests will
  pass the gate. Realism remains an honor-system contract reinforced by
  prompt discipline and review.
- The validator does not run the tests themselves. It reads the
  self-reported summary plus RESULTS.md text patterns.
- No FEC, FV, sim, repair, optimization, synthesis, or pipeline
  behavior was changed. No tests under `tests/`, `benchmarks/`,
  `agents/`, `orchestrator/`, `kg/`, `core/`, `foundation/`,
  `shared/formal_equivalence.py`, `dashboard.py`, `cli.py`, or `main.py`
  were touched.
- This task does NOT retroactively classify or downgrade existing runs.
  Existing `runs/*/` folders without a realism summary will produce a
  W2 (WARN) — not a FAIL — when validated. The next task can backfill
  summaries for the most important runs.
- This task does NOT install any blocking Claude hook. The Stop-hook
  reminder is planned in HOOKS_PLAN.md H7 but not enabled.

## What is unknown

- Whether future Claude sessions will read
  `docs/TEST_REALISM_STANDARD.md` without being explicitly pointed at
  it. The standard is referenced from CLAUDE.md only indirectly via
  PROMPT_PATTERNS.md and HOOKS_PLAN.md updates; whether a session
  picks it up depends on prompt discipline.
- Whether the heuristic regex for "Product-readiness verdict"
  detection is robust against every RESULTS.md variant in the existing
  corpus. The validator handles the standard template and the bullet
  variant; emoji prefixes or restructured headings could slip past.
- Whether the realism gate's W1 (synthetic > real) threshold is
  calibrated correctly. Future runs may justify tightening it (require
  a 2:1 real:synthetic ratio for product-ready claims, for example).

## Evidence trail

| Claim | Evidence path |
|---|---|
| Standard exists with 10 categories and 8 rules | [docs/TEST_REALISM_STANDARD.md](../../../docs/TEST_REALISM_STANDARD.md) §2 + §3 |
| Schema is documented | [docs/TEST_REALISM_SUMMARY_TEMPLATE.md](../../../docs/TEST_REALISM_SUMMARY_TEMPLATE.md) §1 |
| Validator FAILs on weak product-ready claim | [logs/realism_validator_smoke.log](../logs/realism_validator_smoke.log) "Case A" |
| Validator PASSes on honest not-product-ready | [logs/realism_validator_smoke.log](../logs/realism_validator_smoke.log) "Case B" |
| Validator PASSes on strong evidence | [logs/realism_validator_smoke.log](../logs/realism_validator_smoke.log) "Case C" |
| Skeleton generator emits realism files | [logs/validation.log](../logs/validation.log) "scaffold output" |
| Structural validator integrates realism check | [scripts/validate_task_artifacts.py](../../../scripts/validate_task_artifacts.py) `_check_test_realism` |

## Allowed external claims after this task

- "Every new task scaffolded with `create_task_skeleton.py` is
  pre-loaded with a realism summary."
- "The realism validator detected all four F-class conditions on the
  smoke benchmark (3/3 smoke cases classified as expected)."
- "Future tasks claiming product-readiness without real_subset evidence
  on a behavior-changing surface will fail
  `scripts/validate_task_artifacts.py`."

## Forbidden external claims after this task

- "The realism gate prevents Claude from writing toy tests." It does
  not. It prevents Claude from *claiming product-readiness* on toy
  tests. Toy tests remain freely writable.
- "All existing runs are now realism-validated." They are not. Existing
  runs predate the standard.
- "The validator detects dishonest summaries." It does not. Honor
  system + review.
- "We now have automatic enforcement on Stop." We do not. H7 is planned,
  not enabled.
