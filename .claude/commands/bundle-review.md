---
description: Unzip a <task>_bundle.zip into a temp dir and validate it as a standalone artifact — as if you'd just received it from a contributor with no other context.
---

# /bundle-review

Review a packaged bundle as if you'd just received it cold. The bundle
is the handoff unit; if it's not self-sufficient, the task isn't done.

**Inputs you need from the user:**

- the path to the bundle (e.g. `<task>_bundle.zip` at repo root)

---

## Steps

1. Confirm the bundle exists at the given path.
2. Create a temp directory and unzip the bundle into it:

   ```bash
   tmp=$(mktemp -d)
   unzip -q "<bundle-path>" -d "$tmp"
   ```

3. Locate the `runs/<task>/` directory inside the temp dir.
4. Run the validator against that path:

   ```bash
   python scripts/validate_task_artifacts.py "$tmp/runs/<task>"
   ```

5. Check:
   - Does `RESULTS.md` answer the eight questions the standard final-
     summary block (PROMPT_PATTERNS.md) asks?
   - Does `results.json` contain all eight required metrics from
     [.claude/skills/eval-harness/SKILL.md](../skills/eval-harness/SKILL.md)?
   - Does `artifacts/claim_boundaries.md` exist and is it consistent
     with [docs/CLAIM_BOUNDARY_STANDARD.md](../../docs/CLAIM_BOUNDARY_STANDARD.md)?
   - Does `prompts/next_prompt.md` say something actionable?
   - Are there log artifacts under `logs/` for any test run referenced
     in `RESULTS.md`?
6. If the bundle includes source files (referenced via
   `artifacts/changed_files.txt`), spot-check that the paths exist
   inside the bundle.
7. Re-zip-and-rehash sanity: compare the SHA256 of the input bundle
   against the one the producing task printed in its final summary (if
   provided).
8. Clean up: `rm -rf "$tmp"`.

---

## Output format

```
BUNDLE REVIEW — <bundle-path>
  unzipped to       : <tmp>
  validator         : PASS / FAIL
  eight metrics     : PASS / WARN  (which missing)
  RESULTS.md format : PASS / WARN  (which sections missing)
  claim boundaries  : PASS / WARN / FAIL
  next prompt       : PASS / WARN  (concrete vs TODO-placeholders)
  SHA256 reproduced : PASS / WARN / N/A
VERDICT: ACCEPT / REQUEST_CHANGES / REJECT
```

For each `WARN` / `FAIL`, propose the smallest fix and the command
that produces it.

---

## Hard constraints

- This command treats the bundle as the source of truth. Do not pull
  context from the live repo — a bundle must stand alone.
- Do not modify the bundle. If changes are needed, request them from
  the producer; the next bundle is the deliverable.
- If the validator FAILs, the bundle is REJECT.
- If the claim-boundary check FAILs, the bundle is REJECT (claims
  are the thing we can't get wrong).
