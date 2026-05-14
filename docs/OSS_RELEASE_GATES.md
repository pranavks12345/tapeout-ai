# OSS_RELEASE_GATES.md — release-tier gates for TapeOut AI

A release is a set of promises. Each promise needs evidence. This doc
defines the evidence required at each release tier, and the gates we
will not slip on.

This doc is **conservative by design**. A release tier is named when
every box for that tier is ticked. We do not name a tier
aspirationally.

Anchored in [TESTING_RULES.md](TESTING_RULES.md),
[CLAIM_BOUNDARY_STANDARD.md](CLAIM_BOUNDARY_STANDARD.md), and
[SCALING_OPERATING_MODEL.md](SCALING_OPERATING_MODEL.md).

---

## Five tiers

| Tier | Audience | Distribution | Promise |
|---|---|---|---|
| 1. Internal prototype | founder only | local zips | "this proves equivalence on hand-picked cases" |
| 2. Private alpha | a handful of named friendlies | direct invite + bundle handoff | "this is real on a labeled cohort; you'll see undetermined often" |
| 3. Public OSS alpha | anyone on GitHub | GitHub Action + marketplace listing | "module-level FEC for a documented Verilog/SV subset, no false EQUIVALENT on tested cohorts" |
| 4. GitHub Action beta | active OSS users | marketplace v1 | "the install is one PR; we will not break it on a minor version bump" |
| 5. Hosted / enterprise (later) | paying customers under contract | a separate workspace, contract-driven | per the contract |

We are at **Tier 1** today. Tiers 3 and 4 are the next two upgrades.
Tier 5 is contract-driven and does not happen on a self-imposed
timeline.

---

## Tier 1 — internal prototype (where we are today)

The bar is "does this work on the cases the founder picks?"

Required:

- [x] Unit tests pass: `python3 -m pytest tests/unit -q`
- [x] Integration tests pass on at least one real RTL design
- [x] FSM benchmark suite has `false_equivalent_rate = 0`
- [x] picorv32 mutation set has `false_equivalent_rate = 0`
- [x] B3D + B3E cohorts have `false_equivalent_rate = 0`
- [x] B9 soundness contract is encoded in `shared/formal_equivalence.py`
- [x] CLAUDE.md, TESTING_RULES.md, TASK_LIFECYCLE.md exist
- [x] Every task produces a bundle

**Allowed claims at this tier.** "Across the listed cohorts,
`false_equivalent_rate` is 0." No general statements.

**Rollback.** Not applicable (no public users).

---

## Tier 2 — private alpha (next, before public)

The bar is "this is real enough for a friendly to install and not feel
that they wasted their time."

Required:

- [ ] All Tier 1 boxes still ticked at the candidate SHA
- [ ] Strict wall-clock budget enforced (T1 from the roadmap):
      no case exceeds `timeout_seconds`, ever
- [ ] Eval-harness MVP (T3): a single `make eval` (or
      `python -m tapeoutai.eval`) entry point that emits one combined
      `results.json` for FSM + picorv32 + B3D + B3E cohorts
- [ ] `results.json` reproducibility: two back-to-back runs are
      byte-identical modulo timestamps
- [ ] `cex_extraction_success_rate ≥ 0.8` on the cohort with at least
      one `NOT_EQUIVALENT` case per cohort
- [ ] A README placeholder describing the install (CLI only,
      pre-Action)
- [ ] A list of three named friendlies who agreed to try it
- [ ] An issue-template repo (private) for friendlies to file
      regressions

**Allowed claims at this tier.** Same as Tier 1, plus: "Across the
listed cohort, mean runtime is X / p95 is Y, with reproducibility
verified by 5-pass soak."

**Rollback.** If any friendly reports a false EQUIVALENT, the alpha is
withdrawn until a fix lands with regression test + benchmark rerun.

---

## Tier 3 — public OSS alpha

The bar is "any hardware engineer can install this on their repo in
one PR and get a useful verdict on a real change."

Required:

- [ ] All Tier 2 boxes still ticked at the candidate SHA
- [ ] GitHub Action implementation:
  - the minimal install YAML block from `product_wedge.md` works
    against a fixture repo
  - PR-summary comment generation per
    [.claude/skills/formal-review/SKILL.md](../.claude/skills/formal-review/SKILL.md)
  - artifact upload via `actions/upload-artifact@v4`
  - exit-code contract per
    [.claude/skills/github-native-distribution/SKILL.md](../.claude/skills/github-native-distribution/SKILL.md)
- [ ] CLI (`tapeoutai check`) wrapping the same engine, byte-identical
      `results.json` vs the Action
- [ ] CI gate in this repo: `false_equivalent_rate > 0` fails the build
      on any PR to `shared/formal_equivalence.py`
- [ ] Public README with:
  - the install YAML block
  - the supported SystemVerilog construct list (link to
    SYSTEMVERILOG_SUPPORT.md)
  - the explicit claim boundaries (link to CLAIM_BOUNDARY_STANDARD.md)
  - a trust-boundary section: what we do NOT prove
  - a "report a missed EQUIVALENT" path (an issue template)
- [ ] A demo: a public fork of picorv32 with three PRs
      (EQUIVALENT / NOT_EQUIVALENT / UNDETERMINED), each linked
      from the README
- [ ] All TESTING_RULES.md §2 boxes ticked on the eval-harness MVP
- [ ] At least one friendly from Tier 2 has merged a working PR after
      Tier 2 testing
- [ ] CONTRIBUTOR_OPERATING_MODEL.md and CONTRIBUTING.md published

**Allowed claims at this tier.** Same as Tier 2, plus the bounded
language from [CLAIM_BOUNDARY_STANDARD.md](CLAIM_BOUNDARY_STANDARD.md):

- "TapeOut AI runs formal equivalence checking on RTL pull requests."
- "For every changed module, it returns `EQUIVALENT`, `NOT_EQUIVALENT`
  with a re-simulatable counterexample, or `UNDETERMINED`."
- "Supports a documented subset of SystemVerilog via sv2v."
- "The check runs entirely inside your GitHub Action runner."

Forbidden at this tier (still): "production-ready", "verified at
scale", "supports all SV", "faster than commercial FEC", any rate over
unlabeled corpora.

**Failure modes (must each have a user-visible behavior).**

| Failure | Behavior |
|---|---|
| Unsupported macro / `` `define`` | `UNDETERMINED` with reason: "macro context required" |
| Unsupported SV construct | `ERROR` with reason naming the construct |
| Module-selection ambiguity | `UNDETERMINED` with "B6 known-gap" pointer |
| Yosys crash / OOM | Action exits non-zero, log uploaded as artifact |
| Wall-clock exceeded | `UNDETERMINED` with "timeout (Xs budget)" |

**Rollback criteria.**

A Tier 3 release is rolled back (marketplace listing withdrawn) if
**any** of the following is reported and reproduced:

- a single false `EQUIVALENT` on a user's real RTL
- the Action's install block stops working on a fresh repo
- a runtime regression > 3× p95 on any cohort
- a counterexample that does not re-simulate

The roll-back path is a marketplace version pin, a public incident
post on the repo's README, and a planned re-release with a regression
test for the failure.

---

## Tier 4 — GitHub Action beta

The bar is "we will not break this on a minor version bump."

Required:

- [ ] All Tier 3 boxes still ticked
- [ ] At least four weeks of public alpha with no rollback
- [ ] Versioned action.yml (`@v1` is a stable tag, `@v1.x.y` is the
      moving pointer)
- [ ] At least three external OSS repos have the Action installed and
      green on their main branch
- [ ] At least one (1) reported false `EQUIVALENT` has been
      reproduced, fixed, and shipped with a regression test
- [ ] An eval-harness regression run is in CI on every PR to this repo
- [ ] A reproducible bundle for every published release tag, attached
      to the GitHub release page
- [ ] OPS doc: a one-page "what to do when a user reports an incident"
      runbook

**Allowed claims at this tier.** Same as Tier 3, plus:

- "Used in production at <named repos>" (only if those repos consent).
- "Reproducibility verified across N back-to-back passes on the
  canonical eval cohort."

**Rollback criteria.** Same as Tier 3, plus:

- the eval-harness CI gate produced more than one false positive in a
  release window — investigate before continuing

---

## Tier 5 — hosted / enterprise (much later)

This tier is contract-driven. We do not pre-build for it. When a
contract is signed contingent on it:

Required:

- [ ] Signed term sheet or contract listing the specific surface(s)
      requested
- [ ] A hosted-product spec doc
- [ ] Auth / SSO / RBAC as written into the contract
- [ ] Customer support SLA + on-call rotation
- [ ] A separate workspace / repo for the hosted code; the OSS repo
      stays OSS-only

**Allowed claims at this tier.** Specific to the contract. The OSS
README does not change wording.

**Rollback.** Per the contract.

---

## What is the same at every tier

These are non-negotiable, regardless of tier:

- `false_equivalent_rate = 0` on every labeled benchmark cohort.
- No claim is published without a checked-in `results.json`.
- Bounded BMC success NEVER implies forever-equivalence (B9).
- `UNDETERMINED` and `ERROR` are valid, useful outputs. We never
  collapse them into `EQUIVALENT`.
- Every release tag has a runnable, reproducible bundle.

If a tier requires you to weaken any of these, the tier is wrong, not
the rule.

---

## See also

- [docs/SCALING_OPERATING_MODEL.md](SCALING_OPERATING_MODEL.md) — the
  stages that map to these tiers.
- [docs/TESTING_RULES.md](TESTING_RULES.md) — the per-task evidence
  bar.
- [docs/CLAIM_BOUNDARY_STANDARD.md](CLAIM_BOUNDARY_STANDARD.md) — the
  per-claim language bar.
- [docs/CONTRIBUTOR_OPERATING_MODEL.md](CONTRIBUTOR_OPERATING_MODEL.md)
  — activates at Tier 3.
