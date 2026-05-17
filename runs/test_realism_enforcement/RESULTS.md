# RESULTS.md — test_realism_enforcement

**Task.** Build a persistent repo-level system that prevents future Claude
tasks from claiming strong readiness from toy / synthetic / happy-path
tests. Add a test-realism standard, machine-checkable summary artifact,
validator, lifecycle hooks, and Claude commands.
**Author.** Claude Opus 4.7 (1M context).
**Date.** 2026-05-14.
**Commit.** baseline `f7f1b73…` (branch `test-realism-enforcement`).

## Objective

Future Claude tasks must not be able to claim "product-ready" while
leaning on toy / synthetic / happy-path tests. The fix is workflow-only:
a documented standard, a required artifact
(`test_realism_summary.json`), a heuristic validator, lifecycle wiring,
and reusable Claude commands. No production code changes.

## Context files

- [CLAUDE.md](../../CLAUDE.md)
- [docs/TESTING_RULES.md](../../docs/TESTING_RULES.md)
- [docs/TASK_LIFECYCLE.md](../../docs/TASK_LIFECYCLE.md)
- [docs/PROMPT_PATTERNS.md](../../docs/PROMPT_PATTERNS.md)
- [docs/CLAIM_BOUNDARY_STANDARD.md](../../docs/CLAIM_BOUNDARY_STANDARD.md)
- [docs/OSS_RELEASE_GATES.md](../../docs/OSS_RELEASE_GATES.md)
- [docs/CLAUDE_WORKFLOW_AUTOMATION.md](../../docs/CLAUDE_WORKFLOW_AUTOMATION.md)
- [docs/HOOKS_PLAN.md](../../docs/HOOKS_PLAN.md)
- [scripts/validate_task_artifacts.py](../../scripts/validate_task_artifacts.py)
- [scripts/package_task_artifacts.py](../../scripts/package_task_artifacts.py)
- [scripts/create_task_skeleton.py](../../scripts/create_task_skeleton.py)
- existing `.claude/commands/*`
- recent `runs/*/RESULTS.md` (especially `b9_followup_2_strict_timeout`,
  `smoke_test_task`)

## Allowed files

```
docs/TEST_REALISM_STANDARD.md           (new)
docs/TEST_REALISM_SUMMARY_TEMPLATE.md   (new)
docs/PROMPT_PATTERNS.md                 (edit — add realism gate block)
docs/HOOKS_PLAN.md                      (edit — add H7 / H8 / update rollout)
scripts/validate_test_realism.py        (new)
scripts/validate_task_artifacts.py      (edit — wire realism check)
scripts/create_task_skeleton.py         (edit — scaffold realism files)
.claude/commands/test-realism-review.md (new)
.claude/commands/realism-gate.md        (new)
.claude/commands/validate-realism.md    (new)
runs/test_realism_enforcement/**        (run bundle)
```

## Forbidden files

```
shared/formal_equivalence.py
foundation/**
agents/**
orchestrator/**
kg/**
core/**
dashboard.py
cli.py, main.py
benchmarks/**
tests/**
```

This is workflow / test-infra only. No production behavior changes.

## Commands run

```bash
# 1. New branch (per the user instruction).
git checkout -b test-realism-enforcement

# 2. Scaffold the run dir.
python3 scripts/create_task_skeleton.py test_realism_enforcement

# 3. Smoke tests: build three test cases and run the new validator
#    against each. (Scratch dir at /tmp/realism_smoke/ — not bundled.)
mkdir -p /tmp/realism_smoke/case_a/{artifacts,results,logs,prompts}
mkdir -p /tmp/realism_smoke/case_b/{artifacts,results,logs,prompts}
mkdir -p /tmp/realism_smoke/case_c/{artifacts,results,logs,prompts}
# (RESULTS.md + test_realism_summary.json written for each)

python3 scripts/validate_test_realism.py /tmp/realism_smoke/case_a   # expect FAIL
python3 scripts/validate_test_realism.py /tmp/realism_smoke/case_b   # expect PASS
python3 scripts/validate_test_realism.py /tmp/realism_smoke/case_c   # expect PASS

# 4. Validate the task's OWN run bundle.
python3 scripts/validate_test_realism.py runs/test_realism_enforcement
python3 scripts/validate_task_artifacts.py runs/test_realism_enforcement

# 5. Write changed_files.txt.
git diff --name-only main...HEAD > runs/test_realism_enforcement/artifacts/changed_files.txt

# 6. Package the bundle.
python3 scripts/package_task_artifacts.py runs/test_realism_enforcement
```

## Tests run

| Case | Type | Input | Expected | Actual | Pass? |
|---|---|---|---|---|---|
| smoke A | negative (toy/synthetic + product-ready) | `/tmp/realism_smoke/case_a` | `FAIL` (F1, F2, F3, F4) | `FAIL` (F1, F2, F3, F4 + W1, W3, W4) | yes |
| smoke B | toy_unit (toy/synthetic + not product-ready) | `/tmp/realism_smoke/case_b` | `PASS` | `PASS` | yes |
| smoke C | real_subset (real + mutation + negative + repro + product-ready) | `/tmp/realism_smoke/case_c` | `PASS` | `PASS` | yes |
| self A | artifact_inspection (run on own task) | `runs/test_realism_enforcement` | `PASS` (workflow task, product_ready=false) | `PASS` | yes |
| self B | artifact_inspection (structural) | `runs/test_realism_enforcement` | `PASS` | `PASS` | yes |

See [logs/realism_validator_smoke.log](logs/realism_validator_smoke.log) and
[logs/validation.log](logs/validation.log) for the raw outputs.

## Metrics

| Metric | Value |
|---|---|
| false_equivalent_rate | n/a (no FEC behavior change) |
| false_not_equivalent_rate | n/a |
| undetermined_rate | n/a |
| timeout_rate | n/a |
| cex_extraction_success_rate | n/a |
| mean_runtime_s | n/a |
| p95_runtime_s | n/a |
| reproducibility | validator output is deterministic (no clock-/random-dependent state). Two back-to-back runs of `validate_test_realism.py` on each smoke case produced byte-identical text output. |
| smoke_pass_rate | 3/3 |
| structural_validator_pass | yes |

## Claim boundaries

See [artifacts/claim_boundaries.md](artifacts/claim_boundaries.md).

- **What works.** A standalone validator detects four classes of weak
  evidence (no real, no negative on behavior-changing, no mutation on
  proof, missing claim_boundaries) and three advisory conditions
  (synthetic dominance, no reproducibility runs, no artifact
  inspection). The skeleton generator scaffolds the required summary
  files. The structural validator is wired to delegate to the realism
  validator and propagate FAILs. Three Claude commands surface the
  workflow.
- **What does not work.** The validator is a heuristic over a
  self-reported JSON artifact. A dishonest summary (e.g. a session that
  marks `mutation_count = 5` without writing five mutation tests) will
  still pass. This is the same trust model as the rest of the
  lifecycle (TESTING_RULES.md is honor-system; the validator is a
  speed-bump, not a proof).
- **What is unknown.** Whether this changes day-to-day behavior depends
  on whether future sessions read `docs/TEST_REALISM_STANDARD.md` and
  whether H7 in HOOKS_PLAN.md is eventually wired. The current evidence
  is that the validator correctly classifies the three smoke cases —
  that is necessary but not sufficient for behavior change in
  production.

## Blockers

None.

## Remaining risks

- **Honor-system summary.** A session can claim `real_subset_count = 1`
  with no real_subset test. Mitigation: `/test-realism-review` reads
  RESULTS.md test tables and cross-checks against the summary;
  inconsistencies surface in review. Not enforced by the validator.
- **Regex drift on product-ready detection.** The validator's
  `_detect_product_ready_in_results_md` heuristic looks for
  "Product-readiness verdict" headings and bold variants. New
  `RESULTS.md` template variants could slip past. Acceptable today;
  revisit if a false PASS surfaces in review.
- **Backward compat.** Existing `runs/*/` folders that pre-date this
  task do not have `test_realism_summary.json`. The validator emits W2
  (WARN) for missing summaries on non-product-ready tasks; product-ready
  tasks without a summary are F5 (FAIL). No existing run was modified
  by this task.

## Next recommended task

See [prompts/next_prompt.md](prompts/next_prompt.md). Short answer: run
`/test-realism-review` against the three most recent product-ready
runs (`b9_followup_2_strict_timeout`, `s1_fec_gate_against_original`,
`pipeline_contract_lock`) and either backfill the summary or downgrade
the readiness claim. That converts the gate from "active for new tasks"
to "consistent across the existing corpus."

## Product-readiness verdict

**not product-ready** — this task is workflow infrastructure, not a
product surface. There is no FEC, sim, repair, or pipeline behavior to
benchmark. The realism summary correctly sets `task_kind = "audit"` and
`surface = "docs"` so the F-class gate is waived by exemption (per
docs/TEST_REALISM_STANDARD.md §6, worked example D). The realism gate
PASSes by exemption. The work is **landed**, not **product-ready** —
those are different bars.
