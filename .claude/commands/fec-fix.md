---
description: Reusable minimal-fix workflow for an FEC bug already diagnosed by /b9-diagnose. Adds a failing regression test first, then the smallest possible fix to shared/formal_equivalence.py, then full validation per docs/TESTING_RULES.md.
---

# /fec-fix

Apply the **minimal** fix for a previously diagnosed FEC bug.

**Inputs you need from the user before starting:**

- pointer to the diagnosis doc (`docs/B<N>_*.md`) or the audit dir
  (`runs/<audit_name>/`)
- the contract being violated (one sentence — e.g. "BMC SUCCESS mapped to
  EQUIVALENT on a sequential design")
- the recommended fix sketch from the diagnosis

If any are missing, ask once and stop. **Never invent the fix from scratch
here** — that's `/b9-diagnose`'s job.

---

## Steps

### 1. Write the failing regression test FIRST

Add a test to `tests/unit/test_formal_equivalence.py` that:

- Uses the smallest possible synthetic pair that exercises the contract.
  Falls back to the carved gold/gate from the audit if a synthetic case
  cannot reproduce.
- Asserts the **contract**, not a specific runtime or specific verdict.
  Example: `assert result.status != FECStatus.EQUIVALENT`, leaving both
  `NOT_EQUIVALENT` and `UNDETERMINED` as acceptable.
- Has a descriptive class name keyed to the audit
  (e.g. `TestB9MiterBmcDoesNotImplyForeverEquivalence`).

Run the suite. The new test **must fail** before the fix is applied. If it
passes already, the bug isn't reproduced and you're done in the wrong way.

```bash
python3 -m pytest tests/unit/test_formal_equivalence.py -q
```

### 2. Apply the minimal fix

Edit only `shared/formal_equivalence.py`. Smallest possible diff. No
drive-by cleanup, no refactors, no new abstractions unless the fix
literally cannot be expressed without one.

If the fix requires touching any other file, **stop and escalate to the
user** — the FEC blast radius from
[.claude/skills/fec-soundness/SKILL.md](../skills/fec-soundness/SKILL.md)
is binding.

### 3. Re-run validation per docs/TESTING_RULES.md

Mandatory checks before declaring done:

```bash
# Unit tests
python3 -m pytest tests/unit/test_formal_equivalence.py -q

# Re-run the original audit harness
python3 runs/<audit_name>/scripts/01_reproduce_*.py

# Re-run any benchmarks the change might affect
python3 benchmarks/run_10_fsms_full.py     # if FSM-related
# (add others as relevant)
```

For each, confirm:

- the previously-failing audit case now returns the correct verdict
  (`NOT_EQUIVALENT` or `UNDETERMINED`, never the false `EQUIVALENT`)
- no previously-passing test regresses
- aggregate metrics from any rerun benchmark are written to JSON
  (see [.claude/skills/eval-harness/SKILL.md](../skills/eval-harness/SKILL.md))

### 4. Write `runs/<task_name>/RESULTS.md`

Per [docs/TESTING_RULES.md](../../docs/TESTING_RULES.md). The file is
**required** — a task is not complete without it. Template lives in that
doc; copy it.

### 5. Update the audit writeup

Append a "Post-fix verification" section to `docs/B<N>_*.md` containing:

- the unified diff of `shared/formal_equivalence.py`
- the new test class added
- the verdict flip on the original audit case
- the eight metrics from any benchmark rerun (see
  [.claude/skills/eval-harness/SKILL.md](../skills/eval-harness/SKILL.md))

### 6. Standard task report

Output the five-section report. Include explicit **claim boundaries**:

- what is now proven not to happen (e.g. "false `EQUIVALENT` from bounded
  BMC on this pair")
- what is still not proven (e.g. "soundness on async resets, multi-clock
  designs")
- what is unknown (e.g. "runtime impact on the full benchmark set —
  needs broader rerun")

---

## Hard constraints

- One bug per `/fec-fix` invocation. If a second bug is discovered
  mid-fix, stop and escalate.
- The new test must fail without the fix. Skipping that check is how
  unsound fixes ship.
- A green test suite alone is not "done". `RESULTS.md` + claim boundaries
  + benchmark JSON (when relevant) are the bar.
- Bounded BMC success → `UNDETERMINED`, never `EQUIVALENT`. Restated.
