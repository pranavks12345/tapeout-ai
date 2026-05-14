# CONTRIBUTOR_OPERATING_MODEL.md — for external contributors

This document is for someone who is not the founder, opening a PR to
the TapeOut AI repo for the first time. It is conservative on purpose:
the wedge depends on `false_equivalent_rate = 0`, and a single rogue PR
that lowers that bar is the failure we cannot afford.

It is **not yet binding** — it activates when [STARTUP_STRATEGY.md](STARTUP_STRATEGY.md)
flips us into Stage 4 of [SCALING_OPERATING_MODEL.md](SCALING_OPERATING_MODEL.md).
Until then it is the contract we will hold contributors to once we
publish a `CONTRIBUTING.md`.

---

## Welcome

TapeOut AI is **proof-backed RTL review for GitHub**. The product
promise is: every changed module returns `EQUIVALENT`,
`NOT_EQUIVALENT`, or `UNDETERMINED`. A false `EQUIVALENT` is fatal —
not a bug, a release-blocker.

Contributions that strengthen this promise are welcome. Contributions
that weaken it — even unintentionally — will be reverted, with a
note explaining why.

---

## Before you start

Read these in order:

1. [CLAUDE.md](../CLAUDE.md) — the company thesis and hard rules.
2. [docs/TESTING_RULES.md](TESTING_RULES.md) — what evidence is
   required before a feature counts.
3. [docs/TASK_LIFECYCLE.md](TASK_LIFECYCLE.md) — the standard task
   shape (every PR follows this).
4. [docs/CLAIM_BOUNDARY_STANDARD.md](CLAIM_BOUNDARY_STANDARD.md) —
   what TapeOut is and is not allowed to claim.
5. [docs/PROMPT_PATTERNS.md](PROMPT_PATTERNS.md) — the closest
   template to your task.

If you skip any of these, your PR will be closed with a pointer back
here.

---

## Where to start (good first issues)

The following contribution shapes are most welcome and easiest to
review:

| Shape | Allowed blast radius | Example |
|---|---|---|
| Add a new RTL fixture | `tests/fixtures/**`, `tests/integration/test_*.py` | new module + 5 mutations from an OSS picorv32 fork |
| Add a unit test for a known bug | `tests/unit/test_formal_equivalence.py` only | a small synthetic gold/gate pair |
| Add docs / examples | `docs/**`, `examples/**` | clarify a construct in `SYSTEMVERILOG_SUPPORT.md` |
| Improve a script | `scripts/**` | better error messages in `validate_task_artifacts.py` |
| Add a SystemVerilog frontend test | `foundation/sv_converter.py` only with explicit sign-off | a new accepted construct + positive/negative test |

Discouraged for first contributions:

- Edits to `shared/formal_equivalence.py`. The B9 contract is
  load-bearing; engine PRs need significant lead-time review and a
  full benchmark rerun.
- Edits to `CLAUDE.md`, `EXECUTION_ROADMAP.md`, `DEFERRED_WORK.md`.
  These are coordination files; the founder owns them.
- New "agent" or "orchestrator" code. See
  [docs/DEFERRED_WORK.md](DEFERRED_WORK.md) — agents are not the
  product.

---

## How to add tests

Every test must:

1. Live in `tests/unit/`, `tests/integration/`, or
   `tests/fixtures/`. Choose by scope.
2. Be deterministic. No reliance on network, wall-clock thresholds, or
   randomness without a seed.
3. Assert the *contract*, not a specific runtime. Example:
   `assert result.status != FECStatus.EQUIVALENT` (good)
   `assert result.runtime_s < 1.0` (bad — flaky).
4. Have a docstring referencing the contract or audit it encodes
   (e.g. "B9: bounded BMC success must not imply forever-equivalence").
5. Pass on a clean clone:
   `python3 -m pytest tests/unit/<your_test_file>.py -q`.

A test that requires a non-default toolchain (alternative SAT solver,
proprietary EDA tool) is not yet accepted — we ship on Yosys + sv2v +
iverilog.

---

## How to add RTL fixtures

Fixtures live under `tests/fixtures/<cohort>/<module>.{v,sv}`. To add
one:

1. Choose a real-RTL source (preferred) or a small synthetic case.
2. Place the **gold** (reference) under `tests/fixtures/<cohort>/`.
3. Place each **gate** (mutation) under
   `tests/fixtures/<cohort>/mutations/<module>_<mutation_name>.{v,sv}`.
4. Label each mutation as `EQUIVALENT` or `NOT_EQUIVALENT` in
   `tests/fixtures/<cohort>/labels.csv` (`module,mutation,label,why`).
5. Add an integration test that drives the cohort and emits
   `runs/<task>/results/results.json` matching the eval-harness JSON
   schema.

A fixture without labels is not a fixture — it is unlabelled data,
and the eval-harness skill refuses unlabeled cohorts.

---

## How to add frontend support

Adding a SystemVerilog construct (e.g. tagged unions, a `interface`
form) is in scope but high-risk: the frontend lives in the FEC blast
radius via `_preelaborate_sv`. Required artifacts:

1. A positive test: a tiny SV file using the construct that should
   elaborate cleanly.
2. A negative test: a related construct we explicitly refuse, with the
   expected `ERROR` reason.
3. An update to [docs/SYSTEMVERILOG_SUPPORT.md](SYSTEMVERILOG_SUPPORT.md)
   adding the construct to the supported subset (and stating any
   sub-construct still not supported).
4. A rerun of the B3D + B3E cohorts showing `false_equivalent_rate = 0`
   and no regression in `cex_extraction_success_rate`.
5. A `runs/<task>/RESULTS.md` with the readiness verdict.

A frontend PR without all five will be deferred until they are
attached.

---

## How to add proof engines (later)

Adding a new proof primitive (beyond `equiv_induct`, `tempinduct`,
`equiv_status -assert`) is **research-grade work**. Today it is
deferred until:

- A planning doc exists at `docs/PROOF_ENGINE_<name>_PLAN.md`.
- The doc proves the primitive is unbounded (not BMC) and explains
  the soundness argument.
- The doc proposes a regression-test plan that exercises the new
  primitive *and* every existing benchmark cohort.

PRs that introduce a proof primitive without this prep will be
closed with a pointer back to the planning doc requirement.

---

## Required artifacts for any benchmark claim

If your PR adds a benchmark or a new cohort, attach (in `runs/<task>/`):

- `results/results.json` matching the eval-harness JSON schema.
- All eight required metrics in `metrics` (or `null` for
  `repair_success_rate` if repair is out of scope).
- A `RESULTS.md` with the product-readiness verdict line.
- A `claim_boundaries.md` per
  [CLAIM_BOUNDARY_STANDARD.md](CLAIM_BOUNDARY_STANDARD.md).
- The runner script in `runs/<task>/scripts/` (or in `benchmarks/`),
  re-runnable from a clean clone.
- A reproducibility note: confirm two back-to-back runs produced
  byte-identical `results.json` modulo timestamps.

A benchmark PR without a reproducibility note will be deferred.

---

## How to avoid unsupported claims

The most common failure mode for contributor PRs is to overclaim in
the PR body or the README. To stay safe:

- Numbers in commits / PR bodies must point to a `results.json` in
  this PR.
- Phrases like "should work", "expected to be", "in general" are
  forbidden in any user-facing copy. If you have not measured it, say
  so.
- "Fixes a bug" is a measurable claim — there must be a regression
  test in `tests/unit/` that *fails before* and *passes after* the
  patch. Cite the test in the PR body.
- "Adds support for X" is a measurable claim — there must be a
  positive and negative test in `tests/`.

Read [docs/CLAIM_BOUNDARY_STANDARD.md](CLAIM_BOUNDARY_STANDARD.md)
once, and check your PR body against it before opening.

---

## How to mark experimental vs supported

If a contribution adds a feature that is genuinely useful but not yet
benchmark-gated:

- Place it under `experimental/<name>/` (top-level), not under
  `shared/` or `tests/`.
- Add a `experimental/<name>/README.md` stating "experimental — no
  benchmark backing".
- Do not reference it in the public README.
- Do not add it to the GitHub Action's default flow.

When the feature earns benchmark backing, the founder will move it
into the main tree in a separate PR. Do not promote your own
experimental feature.

---

## PR checklist

Before opening a PR:

- [ ] you have read CLAUDE.md, TESTING_RULES.md, TASK_LIFECYCLE.md,
      CLAIM_BOUNDARY_STANDARD.md
- [ ] you followed the relevant pattern in PROMPT_PATTERNS.md
- [ ] `python3 -m pytest tests/unit -q` passes
- [ ] `python3 -m pytest tests/integration -q` passes (or you state
      which tests are out of scope and why)
- [ ] if you touched the engine or frontend, the B3D + B3E benchmarks
      were rerun and `false_equivalent_rate = 0`
- [ ] `runs/<task>/RESULTS.md` exists with the readiness verdict
- [ ] `python scripts/validate_task_artifacts.py runs/<task>` is PASS
- [ ] `python scripts/package_task_artifacts.py runs/<task>` ran and
      the bundle SHA256 is in the PR body
- [ ] no public claim in the PR body is missing a citation

---

## Review SLA (forward-looking)

We aim for:

- first response on a contributor PR: within 3 business days
- soundness-relevant PRs: review by the founder, comment within 7 days
- non-soundness PRs (fixtures, docs, scripts): review by any maintainer,
  comment within 5 days

These are aspirational while we are at Stage 3-4 transition. They will
become contractual at Stage 5.

---

## See also

- [docs/SCALING_OPERATING_MODEL.md](SCALING_OPERATING_MODEL.md) — the
  stage this doc activates in.
- [docs/OSS_RELEASE_GATES.md](OSS_RELEASE_GATES.md) — the release
  tiers contributors are upstreamed into.
- [docs/CLAIM_BOUNDARY_STANDARD.md](CLAIM_BOUNDARY_STANDARD.md) — the
  bar for any claim contributors put in their PR body.
- [docs/PROMPT_PATTERNS.md](PROMPT_PATTERNS.md) — templates that
  expedite contributor onboarding.
