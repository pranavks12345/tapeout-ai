---
description: Audit a RESULTS.md + claim_boundaries.md (or any user-facing doc) against docs/CLAIM_BOUNDARY_STANDARD.md. Flag unsupported, overreaching, or unbounded claims.
---

# /claim-boundary-check

Audit a doc (`RESULTS.md`, `claim_boundaries.md`, README, PR body,
release note) against
[docs/CLAIM_BOUNDARY_STANDARD.md](../../docs/CLAIM_BOUNDARY_STANDARD.md).
Report which claims are publishable, which need a citation, and which
must be retracted.

**Inputs you need from the user:**

- the file (or files) to audit
- the SHA at which the claims are being made (so the evidence
  lookup is anchored)

---

## Steps

1. Read [docs/CLAIM_BOUNDARY_STANDARD.md](../../docs/CLAIM_BOUNDARY_STANDARD.md).
2. Read the target file(s).
3. For each non-trivial sentence, classify:
   - **proved / measured / observed / supported / bounded / deferred**
     — allowed if the cited evidence exists
   - **safe / clean / production-grade / enterprise-ready / the best /
     state-of-the-art / autonomous / AI-native** — forbidden words
   - rate quoted without a results.json path → unsupported
   - any quantity referenced without a `runs/*/results/results.json`
     citation → unsupported
4. For each claim that *is* publishable but is missing a citation,
   propose the exact path to insert.
5. For each claim that is *not* publishable, propose either:
   - the smaller, scoped claim that *is* publishable, or
   - the retraction wording.

---

## Output format

```
CLAIM BOUNDARY CHECK — <file>
  publishable claims        : <count>
  publishable-with-citation : <count>  (list)
  unsupported claims        : <count>  (list, with proposed fix)
  forbidden-language claims : <count>  (list, with proposed fix)
VERDICT: PUBLISHABLE / NEEDS_FIXES / RETRACT_REQUIRED
```

For each `NEEDS_FIXES` or `RETRACT_REQUIRED` finding, quote the
offending sentence verbatim and propose the replacement.

---

## Hard constraints

- The checker may not invent evidence to defend a claim. If no
  `results.json` exists for it, the claim is unsupported, even if it
  sounds true.
- The checker may not loosen the standard. The standard is in
  [docs/CLAIM_BOUNDARY_STANDARD.md](../../docs/CLAIM_BOUNDARY_STANDARD.md);
  edits to the standard happen there, not here.
- If the file is a README or any other public surface, default to the
  *stricter* allowed phrasing. Conservative copy that is true beats
  expansive copy that breaks on the first counterexample.
