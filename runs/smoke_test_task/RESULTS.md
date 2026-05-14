# RESULTS.md — smoke_test_task

**Task.** <one-sentence statement of what this task set out to do>
**Author.** <model / session>
**Date.** 2026-05-12
**Commit.** <git sha at start of task>

## Objective

<what this task is trying to achieve, and why now>

## Context files

- CLAUDE.md
- docs/TESTING_RULES.md
- docs/TASK_LIFECYCLE.md
- <other docs read>

## Allowed files

```
<paths or glob patterns this task is allowed to touch>
```

## Forbidden files

```
<paths or glob patterns this task must NOT touch>
```

## Commands run

```bash
# exact, copy-pasteable, in order
```

## Tests run

| Case | Type | Input | Expected | Actual | Pass? |
|---|---|---|---|---|---|
| ... | unit | ... | ... | ... | ✓ / ✗ |
| ... | integration | ... | ... | ... | ✓ / ✗ |
| ... | real RTL | ... | ... | ... | ✓ / ✗ |
| ... | negative | ... | ... | ... | ✓ / ✗ |

## Metrics

| Metric | Value |
|---|---|
| false_equivalent_rate | n/a |
| false_not_equivalent_rate | n/a |
| undetermined_rate | n/a |
| timeout_rate | n/a |
| cex_extraction_success_rate | n/a |
| mean_runtime_s | n/a |
| p95_runtime_s | n/a |
| reproducibility | n/a |

## Claim boundaries

See [artifacts/claim_boundaries.md](artifacts/claim_boundaries.md).

- **What works.** <bullets>
- **What does not work.** <bullets>
- **What is unknown.** <bullets>

## Blockers

<anything that stopped progress or needs a user decision>

## Remaining risks

<known-unknowns — what could go wrong in production that this run did not exercise>

## Next recommended task

See [prompts/next_prompt.md](prompts/next_prompt.md).

## Product-readiness verdict

**not product-ready**

<explain why; this is the default until every TESTING_RULES.md §2 box is checked>
