# SCALING_OPERATING_MODEL.md — how TapeOut scales as it grows

This is a company-thinking doc. It says what must change about *how we
work* as TapeOut grows from one founder + Claude CLI to a public OSS
alpha, then to external contributors, then to a small team, then
(eventually) to a hosted/enterprise surface.

Anchored in [STARTUP_STRATEGY.md](STARTUP_STRATEGY.md) and
[EXECUTION_ROADMAP.md](EXECUTION_ROADMAP.md). It does **not** widen the
product surface. It widens the *process* surface as needed.

---

## Five stages

| Stage | Who works on the repo | What is the unit of work? | Where do bundles go? |
|---|---|---|---|
| 1. Solo Claude-assisted | founder + Claude CLI sessions | one task per worktree, one bundle per task | local zip + GitHub PR |
| 2. Reproducible local tasks | founder + Claude, with hardened scripts | as 1, plus `validate_task_artifacts.py` gating | zip uploaded with PR |
| 3. Public OSS alpha | external users (install the Action) | one PR on a *user's* repo per check run | GitHub Action artifacts |
| 4. External contributors | external developers (PRs to *our* repo) | per [CONTRIBUTOR_OPERATING_MODEL.md](CONTRIBUTOR_OPERATING_MODEL.md) | PR + bundle attached |
| 5. Small team / hosted-or-enterprise | TapeOut hires + contracted customers | dual-track: OSS as before, hosted with SLAs | Action artifacts + customer dashboards |

We are at **Stage 1 → Stage 2** today. Stage 3 unlocks at Phase 2 GA of
[EXECUTION_ROADMAP.md](EXECUTION_ROADMAP.md). Stage 4 unlocks once Stage 3
has been stable for at least 4 weeks. Stage 5 unlocks only behind a
signed contract.

---

## Stage gates — what must be true before moving up

### → Stage 2 (reproducible local tasks)

- [x] `CLAUDE.md` is in place and read by every session
- [x] `docs/TESTING_RULES.md` defines the eight-item required-evidence list
- [x] `docs/TASK_LIFECYCLE.md` defines the 18-step lifecycle
- [x] `scripts/{create_task_skeleton, validate_task_artifacts, package_task_artifacts, extract_changed_files, check_forbidden_files, task_status, bootstrap_worktree}.py|.sh` exist
- [x] `.claude/commands/{new-task, validate-task, package-task, task-status, soundness-review, claim-boundary-check, next-prompt, forbidden-file-check, bundle-review}.md` exist
- [x] every `runs/<task>/` is bundled before handoff
- [ ] every task on the last 5 PRs has a bundle attached (lagging indicator)

**Status:** in flight. This document and the operating-system-v2 task
land most of the missing pieces.

---

### → Stage 3 (public OSS alpha)

Before turning the GitHub Action public:

- **Tests.**
  - `false_equivalent_rate = 0.0` on FSM + picorv32 + B3D + B3E
    benchmarks, reproducible across 5 passes.
  - Strict wall-clock budget enforced (T1).
  - Eval-harness MVP (T3) emits the eight metrics per `results.json` schema.
- **Docs.**
  - Public `README.md` with the install YAML block + claim boundaries
    + supported SystemVerilog construct list.
  - `docs/SYSTEMVERILOG_SUPPORT.md` current as of the released SHA.
  - `docs/OSS_RELEASE_GATES.md` (this file's sibling) used to compute
    "are we ready" — public release requires every box ticked.
- **Failure UX.**
  - Every classified failure mode (`ERROR` for unsupported macro/SV,
    `UNDETERMINED` for budget hit, Yosys crash → red with log) has a
    one-line user-facing explanation.
- **Distribution.**
  - GitHub marketplace listing prepared.
  - Sample fixture repo with three demo PRs (EQUIVALENT /
    NOT_EQUIVALENT / UNDETERMINED).
- **Trust boundary.**
  - The README states explicitly what the OSS check does **not** prove
    (system-level behavior, timing, area, power, formal properties).

We do not turn the marketplace listing on until *every* box above is
ticked.

---

### → Stage 4 (external contributors)

Before opening the doors to PRs from outside:

- [docs/CONTRIBUTOR_OPERATING_MODEL.md](CONTRIBUTOR_OPERATING_MODEL.md)
  exists and is linked from the README.
- A `CONTRIBUTING.md` file references the same lifecycle scripts.
- The CI gate from
  [EXECUTION_ROADMAP.md](EXECUTION_ROADMAP.md) Phase 5 (T7) is wired:
  `false_equivalent_rate > 0 → CI fail`.
- A "good first issue" set exists, none of which touches
  `shared/formal_equivalence.py`.
- Issue templates require attaching a `runs/<task>/` bundle or a clear
  rationale for the absence of one.
- A code-of-conduct file is in place.
- The founder has merged at least one PR from a third party (even a
  doc-only one) to prove the workflow.

---

### → Stage 5 (small team / hosted-or-enterprise)

Before any hire or hosted offer:

- A signed contract or term sheet justifies the cost.
- An on-call rotation plan exists for the hosted surface.
- Auth / SSO / RBAC are *requested in the contract* — not built
  speculatively.
- A separate `tapeoutai-hosted/` repo or workspace exists; the OSS
  repo stays clean.

We don't pre-build for Stage 5. We pre-build only the OSS surface.

---

## What must be automated before each stage

| Automation | Stage gate |
|---|---|
| Task skeleton generator (`create_task_skeleton.py`) | 2 |
| Artifact validator (`validate_task_artifacts.py`) | 2 |
| Bundle packager (`package_task_artifacts.py`) | 2 |
| Changed-file extractor (`extract_changed_files.py`) | 2 |
| Forbidden-file checker (`check_forbidden_files.py`) | 2 |
| Eval-harness MVP (`results.json` schema enforced) | 3 |
| CI gate: false_equivalent_rate > 0 → fail | 3 (recommended), 4 (required) |
| Action artifact upload | 3 |
| PR-comment generator | 3 |
| Marketplace listing | 3 |
| Contributor onboarding script | 4 |
| Issue / PR templates that prompt for a bundle | 4 |
| Reproducibility soak runner (5+ passes byte-stable) | 4 |
| Hosted backend, auth, billing | 5 (contract-driven only) |

---

## What must be documented before each stage

| Doc | Stage gate |
|---|---|
| CLAUDE.md, TESTING_RULES.md, TASK_LIFECYCLE.md | 2 |
| PROMPT_PATTERNS.md, CLAIM_BOUNDARY_STANDARD.md | 2 |
| CLAUDE_WORKFLOW_AUTOMATION.md, HOOKS_PLAN.md, WORKTREE_PLAYBOOK.md | 2 |
| Public README + claim boundaries + supported SV list | 3 |
| OSS_RELEASE_GATES.md (filled in, not just template) | 3 |
| CONTRIBUTOR_OPERATING_MODEL.md, CONTRIBUTING.md | 4 |
| Code of conduct | 4 |
| Hosted-product spec, SLA, support runbook | 5 |

---

## What must be benchmark-gated before each claim

| Claim type | Stage gate | Required cohort |
|---|---|---|
| "supports module-level FEC on Verilog-2001" | 2 | unit + FSM (100) + picorv32 modules |
| "supports a bounded SV subset via sv2v" | 3 | B3D + B3E cohorts |
| "false_equivalent_rate is 0 on labeled cohort" | 2 | the named cohort, reproducibility checked |
| "verified at scale" | 5 | >100-case labeled real-RTL corpus |
| "faster than commercial FEC" | (never, until apples-to-apples) | head-to-head benchmark |
| "AI repair is sound" | post-Phase 6 | measured `repair_success_rate` + verified-EQUIVALENT patches |
| "production-ready" | (never as a blanket claim) | each surface is judged by OSS_RELEASE_GATES.md |

Marketing-grade claims without the corresponding cohort never ship.

---

## What cannot be scaled yet

Some operating-model patterns are tempting but premature. These are
**deferred** until the corresponding stage gate opens:

- **Multiple FEC code-editors in parallel.** Even at Stage 4, only one
  external contributor at a time touches `shared/formal_equivalence.py`
  in a merged branch — the contract is too load-bearing to allow
  freebies. Plans, fixtures, frontends can be parallelized.
- **Heavy review automation.** Bot-driven reviews on contributor PRs
  before the OSS distribution is mature would burn out third parties.
  Stage 4 review is human-led; Stage 5 may add automation.
- **Continuous publication of benchmark numbers.** Until Stage 5, every
  number is published by the founder, citing a checked-in `results.json`.
  Auto-publication risks unsupported claims (the cardinal sin).
- **Multiple distribution channels.** GitHub Action + CLI is the
  channel. We do not add Docker Hub, PyPI publish, npm, or a Homebrew
  tap until the basic surface has measurable adoption.

---

## What should stay manual for now

These are *manual on purpose*; automation would either be premature or
worse than the human read:

- **Strategy docs.** Every change to `STARTUP_STRATEGY.md`,
  `EXECUTION_ROADMAP.md`, `DEFERRED_WORK.md`, or `CLAUDE.md` is hand-typed
  by the founder.
- **Claim-boundary review.** A machine cannot tell whether a claim is
  defensible. A human must read each new line of public copy against
  [CLAIM_BOUNDARY_STANDARD.md](CLAIM_BOUNDARY_STANDARD.md).
- **OSS release decision.** "Are we ready?" is a human gate, not a
  script gate, even after every checkbox in OSS_RELEASE_GATES.md is
  green. The founder signs off.
- **First three contributor PRs.** Manual review by the founder on
  every line. Cap the volume; turn up automation only after the
  cadence is known.

---

## See also

- [docs/EXECUTION_ROADMAP.md](EXECUTION_ROADMAP.md) — the phase plan.
- [docs/STARTUP_STRATEGY.md](STARTUP_STRATEGY.md) — what we are
  building and why.
- [docs/OSS_RELEASE_GATES.md](OSS_RELEASE_GATES.md) — the boxes that
  must be ticked at each release tier.
- [docs/CONTRIBUTOR_OPERATING_MODEL.md](CONTRIBUTOR_OPERATING_MODEL.md)
  — once Stage 4 opens.
