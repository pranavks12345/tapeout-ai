# TESTING_RULES.md — CRITICAL TESTING RULES

The TapeOut AI product depends entirely on **deterministic trust and proof
credibility**. A single shipped false `EQUIVALENT` is fatal, not just a bug.
Every Claude Code session in this repo must operate as if a published
verdict will end up in front of a hardware engineer who will rely on it.

This document is binding. It is referenced from
[CLAUDE.md](../CLAUDE.md) and from every skill and command in
[.claude/](../.claude/).

---

## 1. Core principles

- **No feature counts unless it survives real evaluation.** Compilation,
  toy tests, happy-path demos, and "looks plausible" are not completion.
- **False `EQUIVALENT` is fatal.** Producing one silently endorses a
  behavior-changing RTL change. Every change to FEC, FV, simulation, or
  AI repair must be evaluated explicitly against this failure mode.
- **`UNDETERMINED` is acceptable.** Honest "I can't prove this" preserves
  trust. Quiet over-confidence destroys it.
- **Unsupported claims are forbidden.** Any number, rate, or comparison
  in a doc, README, commit message, PR body, or Action output must be
  traceable to a checked-in run log.
- **If evidence is weak, the output must explicitly say "not
  product-ready."** Silence is not allowed.
- **Conservative output is the default.** When the engine is uncertain,
  return `UNDETERMINED` with a clear reason. Never bias toward
  `EQUIVALENT` to make a benchmark look better.

---

## 2. Every major feature requires all of

1. **Unit tests** — small, fast, deterministic, asserting the contract
   (not a specific runtime).
2. **Integration tests** — exercising the feature through its real entry
   point with realistic inputs.
3. **At least one real RTL case** — drawn from `benchmarks/designs/` or
   a real OSS Verilog repo. Synthetic cases alone do not count.
4. **At least one negative / broken case** — a case the feature must
   *not* claim to handle. Verify the failure mode is graceful and
   correctly classified (`UNDETERMINED` or `NOT_EQUIVALENT` as
   appropriate).
5. **Runtime measurements** — mean and p95 wall-clock on the test set.
6. **Failure-mode documentation** — at least one paragraph listing
   what is known to break the feature and how it surfaces.
7. **JSON benchmark / result artifact** when relevant — see the schema
   in [.claude/skills/eval-harness/SKILL.md](../.claude/skills/eval-harness/SKILL.md).
8. **Explicit claim boundary** — three bullets:
   - what works
   - what does not work
   - what is unknown

Anything missing one of these is not "done"; it is "in progress."

---

## 3. FEC / FV / simulation / AI repair — required metrics

Any task touching these surfaces must explicitly measure and report:

- **false safe rate** (false `EQUIVALENT` — release-blocker if non-zero)
- **false unsafe / noisy rate** (false `NOT_EQUIVALENT`)
- **undetermined rate**
- **timeout rate**
- **counterexample quality** — fraction of `NOT_EQUIVALENT` cases whose
  counterexample re-simulates and reproduces divergence end-to-end
- **reproducibility** — running the harness twice produces equivalent
  `results.json` (modulo timestamps)
- **runtime** — mean and p95 wall-clock

These are the eight numbers from
[.claude/skills/eval-harness/SKILL.md](../.claude/skills/eval-harness/SKILL.md).
A task that doesn't report them is not done.

---

## 4. Required `runs/<task_name>/RESULTS.md`

**Every major implementation task must produce** a `RESULTS.md` file in
its run directory. Without it, the task is incomplete regardless of
whether the code works.

### Template

```markdown
# RESULTS.md — <task_name>

**Task.** <one-sentence statement of what this task set out to do>
**Author.** <model / session>
**Date.** <YYYY-MM-DD>
**Commit.** <git sha at start>

## Commands run

```bash
# exact, copy-pasteable, in order
```

## Test cases

| Case | Type | Input | Expected | Actual | Pass? |
|---|---|---|---|---|---|
| ... | unit | ... | ... | ... | ✓ / ✗ |
| ... | integration | ... | ... | ... | ✓ / ✗ |
| ... | real RTL | ... | ... | ... | ✓ / ✗ |
| ... | negative | ... | ... | ... | ✓ / ✗ |

## Expected vs actual outputs

<for each material discrepancy: what was expected, what happened, why>

## Failures

<list every test that failed, with cause>

## Metrics (FEC/FV/sim/repair tasks only)

| Metric | Value |
|---|---|
| false_equivalent_rate | 0.00 |
| false_not_equivalent_rate | ... |
| undetermined_rate | ... |
| timeout_rate | ... |
| cex_extraction_success_rate | ... |
| mean_runtime_s | ... |
| p95_runtime_s | ... |
| reproducibility | byte-identical / drifted |

## Claim boundaries

- **What works.** <bullets>
- **What does not work.** <bullets>
- **What is unknown.** <bullets>

## Blockers

<anything that prevented completion or needs a user decision>

## Remaining risks

<known-unknowns — what could go wrong in production that this run did
not exercise>

## Next recommended test

<one concrete prompt or command for the next session>

## Product-readiness verdict

One of:
- **product-ready** — all eight items in TESTING_RULES.md §2 satisfied;
  metrics within accepted bounds; reproducibility verified.
- **not product-ready** — at least one item missing or at least one
  metric out of bounds. State which.
```

The "product-readiness verdict" line is mandatory. **The default is
"not product-ready"** unless every box in §2 is checked.

---

## 5. Anti-patterns Claude Code must refuse

- Marking a task "done" because `pytest` exits 0 on a single happy-path
  test.
- Quoting a metric (`"~95% sound"`, `"about 10s on average"`) without a
  checked-in `results.json`.
- Tuning per-case knobs (BMC depth, timeout, init policy) until a
  specific benchmark passes. Tune the contract; benchmarks follow.
- Collapsing `UNDETERMINED` into `EQUIVALENT` for the sake of a cleaner
  table.
- Reporting an aggregate rate over an unlabeled set.
- Re-running with looser settings until the verdict flips. This is the
  B9 failure mode.
- Skipping the negative / broken case because "the feature handles
  those gracefully." Prove it.
- Skipping the real RTL case because "the synthetic cases cover it."
  They don't.
- Omitting the claim boundary because "everything works." Then the
  boundary is easy to write — write it.

---

## 6. When to invoke this doc

- Before declaring any task complete that involves FEC, FV, simulation,
  AI repair, the GitHub Action, the CLI, or any eval.
- When a user asks "is this ready?" or "can we ship this?"
- When writing any number into a doc, README, PR body, or Action output.

If a task does not need to comply (e.g. purely documentation work, a
typo fix), state that explicitly in the task report instead of silently
skipping the rules.
