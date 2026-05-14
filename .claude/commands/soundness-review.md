---
description: Review a runs/<task>/ bundle against the B9 + TESTING_RULES + eval-harness gates. Surface any false-EQUIVALENT risk, missing metric, or unsupported claim.
---

# /soundness-review

Review a `runs/<task>/` bundle as if you were the soundness reviewer
on a PR. The output is a verdict (PASS / WARN / FAIL) plus a punch
list of changes required before the bundle is publishable.

Anchored in:

- [docs/TESTING_RULES.md](../../docs/TESTING_RULES.md)
- [docs/B9_FEC_SOUNDNESS_AUDIT.md](../../docs/B9_FEC_SOUNDNESS_AUDIT.md)
- [.claude/skills/fec-soundness/SKILL.md](../skills/fec-soundness/SKILL.md)
- [.claude/skills/eval-harness/SKILL.md](../skills/eval-harness/SKILL.md)

**Inputs you need from the user:**

- the run directory (e.g. `runs/<task_name>`)
- (optional) the parent task this run is a follow-up to

---

## Checks (in order)

For each check, report PASS / WARN / FAIL with a one-line citation.

### 1. Structural

- `python scripts/validate_task_artifacts.py runs/<task>` → PASS
- `runs/<task>/RESULTS.md` contains a readiness verdict line
- `runs/<task>/results/results.json` parses

### 2. B9 contract

- If `RESULTS.md` mentions `EQUIVALENT` verdicts, are they backed by
  an unbounded primitive (`equiv_induct`, `tempinduct`, or
  `equiv_status -assert`)?
- If any case shows BMC SUCCESS surfaced as `EQUIVALENT`, that is a
  **FAIL**. Quote the line.
- If any case has `UNDETERMINED` collapsed into `EQUIVALENT` between
  reruns with looser settings, that is a **FAIL** (B9 failure mode).

### 3. Eight required metrics

Parse `results.json` `.metrics`. Each of these must be present:

- `false_equivalent_rate`
- `false_not_equivalent_rate`
- `undetermined_rate`
- `cex_extraction_success_rate`
- `timeout_rate`
- `mean_runtime_s`
- `p95_runtime_s`
- `repair_success_rate` (may be `null` if repair is out of scope; not
  `0` — `null` means "did not run", `0` means "ran and failed")

Missing keys → WARN. Wrong types or fabricated values → FAIL (cite).

### 4. Soundness gate

- `false_equivalent_rate` must be exactly `0.0`. Any other value =
  FAIL.

### 5. Counterexample quality

- For any `NOT_EQUIVALENT` case, `cex_reproduces` must be `true`.
  If not, WARN (and link to the CEX-quality follow-up).
- A `cex_extraction_success_rate` below `0.8` on a cohort with at
  least one `NOT_EQUIVALENT` case → WARN.

### 6. Reproducibility

- Look for a "reproducibility" line in RESULTS.md or a soak digest in
  the artifacts. If absent → WARN.

### 7. Claim boundaries

- `runs/<task>/artifacts/claim_boundaries.md` must exist.
- Cross-check each claim against
  [docs/CLAIM_BOUNDARY_STANDARD.md](../../docs/CLAIM_BOUNDARY_STANDARD.md):
  - forbidden phrases (`production-ready`, `safe`, `clean`, ...) → FAIL
  - claims missing a `results.json` citation → FAIL
  - "what does not work" empty → WARN

### 8. Blast radius

- Cross-check `runs/<task>/artifacts/changed_files.txt` against the
  declared allow-list (`runs/<task>/artifacts/allowed_files.txt` if
  present) via `python scripts/check_forbidden_files.py`.
- If the change touches `shared/formal_equivalence.py` without being
  on an FEC-blast-radius branch → FAIL.

---

## Output format

Final summary block:

```
SOUNDNESS REVIEW — runs/<task>
  validator           : PASS / FAIL
  B9 contract         : PASS / WARN / FAIL  (citation)
  eight metrics       : PASS / WARN  (which missing)
  false_equivalent    : 0.0  ✓  / not 0.0  ✗  (cite case)
  cex quality         : PASS / WARN  (rate / cases)
  reproducibility     : PASS / WARN
  claim boundaries    : PASS / WARN / FAIL  (which clauses)
  blast radius        : PASS / FAIL  (file)
VERDICT: PASS / WARN / FAIL
```

Plus a "Required before publish" punch list of every FAIL, in
priority order, with the smallest fix per item.

---

## Hard constraints

- The reviewer must not invent metric values, mutation counts, or
  cohort sizes. Cite the run dir for every claim.
- A false `EQUIVALENT` is the cardinal sin. It overrides everything
  else and produces a `FAIL` verdict.
- WARN is not FAIL. A WARN is "should improve before public release";
  a FAIL is "do not publish this bundle".
