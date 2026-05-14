# CLAIM_BOUNDARY_STANDARD.md — what TapeOut is and is not allowed to claim

A false claim is more dangerous than a missing feature. A user who installs
TapeOut on a hardware repo and reads our README needs to know exactly what
the tool proves — and exactly what it does not. This document is the
binding standard for every claim TapeOut publishes anywhere: README,
PR comment, Action output, marketing site, demo deck, conference talk,
hiring page, or VC pitch.

Anchored in [CLAUDE.md](../CLAUDE.md) §4 and [TESTING_RULES.md](TESTING_RULES.md).

---

## Three-part claim test

Every claim must pass all three:

1. **Traceability.** Every quantitative claim must point to a checked-in
   `results.json` (or a doc that does). A claim without a path to evidence
   is folklore.
2. **Boundedness.** Every claim must state its scope. "Across this
   benchmark cohort, X" is allowed; "in general, X" is not.
3. **Reversibility.** Every claim must be one you can defend if a user
   sends you the counterexample tomorrow. If you would have to walk it
   back, do not publish it.

---

## Allowed claims (examples)

These are forms — fill in the specifics from your `results.json`.

- "Across this benchmark cohort, `false_equivalent_rate` was 0.0."
- "TapeOut supports a bounded tested SystemVerilog subset via sv2v.
  Supported constructs are documented in [docs/SYSTEMVERILOG_SUPPORT.md](SYSTEMVERILOG_SUPPORT.md)."
- "TapeOut fails closed to `ERROR` or `UNDETERMINED` when confidence is
  insufficient."
- "TapeOut provides proof-backed RTL review for tested flows."
- "For module-level changes within the supported subset, TapeOut returns
  one of `EQUIVALENT`, `NOT_EQUIVALENT`, or `UNDETERMINED`."
- "TapeOut never collapses bounded BMC success into `EQUIVALENT`."
- "The OSS check runs entirely inside the user's GitHub Action runner;
  no account, no backend, no API key."
- "Counterexamples are re-simulatable: the artifact contains an iverilog
  testbench that reproduces the divergence end-to-end on the cases the
  engine reports as `NOT_EQUIVALENT`."

Each of these is paired with a specific evidence path in
`runs/*/results/results.json` or a specific doc citing one.

---

## Forbidden claims (examples)

These are forbidden either because they are unsupported by current
evidence, or because they describe a property TapeOut cannot have.

- "TapeOut fully supports SystemVerilog."  *(B3D / B3E document a bounded
  subset, not "full" support.)*
- "TapeOut proves arbitrary RTL changes safe."  *(We prove module-level
  equivalence within a supported subset.)*
- "TapeOut is production-ready for all chip teams."  *(Phase 2 is not
  complete.)*
- "AI fixes are safe without FEC/FV re-verification."  *(The repair loop
  surfaces nothing without verification — that is the entire point.)*
- "TapeOut supports all EDA flows."  *(GitHub Actions + local CLI is the
  scope; on-prem ports are deferred.)*
- "Soundness rate of N% on production RTL."  *(We have a soundness floor
  on a labeled cohort, not a rate over production. A floor is not a rate.)*
- "Faster than commercial FEC."  *(No apples-to-apples benchmark exists.)*
- "TapeOut catches all RTL bugs."  *(We catch equivalence-violating
  bugs at the module level; functional bugs that match between gold
  and gate are not in scope.)*
- "Verified at scale."  *(Until Phase 5 publishes >100-case numbers,
  this is folklore.)*

---

## Tiered language

Pick the right tier for the evidence behind the claim. Higher tiers
require stronger evidence.

| Tier | When to use | Example phrasing |
|---|---|---|
| **proved** | An unbounded proof primitive closed (induction, tempinduct, full equiv_status). | "Proved equivalent under `equiv_induct`." |
| **measured** | A labeled benchmark with a `results.json`. | "Measured `false_equivalent_rate = 0.0` across the B3D cohort (12 mutations)." |
| **observed** | A repeatable run, but not yet a labeled benchmark. | "Observed across 5 reproducibility passes." |
| **supported** | A construct list TapeOut accepts and tests for. | "Supports a documented subset of SystemVerilog via sv2v." |
| **bounded** | A scope statement (per-module, per-cohort, per-construct). | "Bounded to module-level equivalence." |
| **deferred** | An item explicitly outside scope. | "Property verification beyond accepted assertion shims is deferred to Phase 7." |

Forbidden tiers in TapeOut copy: **safe**, **clean**, **production-grade**,
**enterprise-ready**, **the best**, **state-of-the-art**, **AI-native**,
**autonomous**.

---

## Claim ownership

Every claim has an owner:

- Per-task claims live in `runs/<task>/artifacts/claim_boundaries.md`.
  Owner = the task author.
- Project-wide claims live in [docs/STARTUP_STRATEGY.md](STARTUP_STRATEGY.md)
  or [docs/SYSTEMVERILOG_SUPPORT.md](SYSTEMVERILOG_SUPPORT.md). Owner =
  the founder.
- Action / CLI / README claims live in the public README. Owner = the
  founder; sign-off is required for any change.

When in doubt about whether a claim is publishable, defer to the
strictest layer (per-task < project-wide < public).

---

## Pre-publish checklist

Before any claim goes onto a public surface (PR body, README, demo
video, conference talk), the publisher MUST be able to point to:

- [ ] the specific `results.json` (or doc citing one) backing it
- [ ] the scope statement (cohort, module list, construct list, version)
- [ ] the corresponding `claim_boundaries.md` entry
- [ ] a contingency: "if a user sends a counterexample, here is how we
      respond"

If any box is empty, the claim does not ship.

---

## How to retire a claim

Claims rot. A claim that was true at SHA `abc123` may be false at SHA
`def456` after an engine change. When you change the engine:

1. Re-run the eval that backed the claim.
2. If the number changed, update the claim source (`STARTUP_STRATEGY.md`,
   `SYSTEMVERILOG_SUPPORT.md`, the README).
3. If you cannot re-run, mark the claim **stale** in the source file
   until you can.

A stale claim is still better than a wrong claim — but only briefly.
Either re-measure or retract.

---

## See also

- [docs/TESTING_RULES.md](TESTING_RULES.md) — the evidence bar that
  feeds claim boundaries.
- [docs/STARTUP_STRATEGY.md](STARTUP_STRATEGY.md) — the strategic claim
  layer.
- [docs/OSS_RELEASE_GATES.md](OSS_RELEASE_GATES.md) — claim thresholds
  by release tier.
- [.claude/skills/eval-harness/SKILL.md](../.claude/skills/eval-harness/SKILL.md)
  — the JSON schema every quantitative claim must point to.
