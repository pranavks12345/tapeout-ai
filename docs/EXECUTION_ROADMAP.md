# EXECUTION_ROADMAP.md

Phase plan for TapeOut AI. Top-down. No phase starts until the prior phase
has a `RESULTS.md` with passing claim boundaries (see
[TESTING_RULES.md](TESTING_RULES.md)).

---

## Phase 0 — FEC correctness  *(current)*

**Goal.** A formal-equivalence primitive that never produces a false
`EQUIVALENT`, and surfaces `UNDETERMINED` cleanly whenever it cannot prove.

**In scope.**

- `shared/formal_equivalence.py` correctness
- B1 (Phase 0 fix), B9 soundness contract (done)
- B4 macro / `` `define`` support
- B6 module selection
- B3 SystemVerilog / `sv2v` support
- regression tests + benchmark JSON for each

**Exit criteria.**

- `false_equivalent_rate = 0` on the labeled FSM + picorv32 benchmark set
- counterexample re-simulation rate = 1.0 on `NOT_EQUIVALENT` cases
- `RESULTS.md` for each subtask under `runs/<task_name>/`

---

## Phase 1 — Real RTL support

**Goal.** The engine works on real open-source designs without surgery.

**In scope.**

- B3 / B4 / B6 hardening on a target set of 5–10 real OSS Verilog/SV repos
- macro expansion, include resolution, parameter overrides
- multi-module designs with non-trivial top-selection

**Exit criteria.**

- engine returns a non-`UNDETERMINED` verdict on ≥ X% of synthetic
  mutations against the target repos (X to be set after a pilot run,
  not invented up front)
- timeout rate ≤ Y% (Y likewise pilot-driven)

---

## Phase 2 — OSS GitHub Action

**Goal.** One PR installs us on any supported repo.

**In scope.**

- `action.yml` and runner entrypoint
- PR summary comment per [formal-review skill](../.claude/skills/formal-review/SKILL.md)
- artifact upload per [eval-harness JSON schema](../.claude/skills/eval-harness/SKILL.md)
- marketplace listing

**Out of scope.** Auth, hosted backend, dashboard.

**Exit criteria.**

- Action runs green end-to-end on a fixture repo with one synthetic
  equivalent / not-equivalent / undetermined PR each
- documented one-block install in the public README

---

## Phase 3 — CLI check flow

**Goal.** `tapeoutai check` works locally and in non-GitHub CI.

**In scope.**

- `cli.py` rewrite (or a new package) wrapping the same engine
- exit-code contract from
  [github-native-distribution skill](../.claude/skills/github-native-distribution/SKILL.md)
- pip-installable distribution

**Exit criteria.**

- CLI and Action produce byte-identical `results.json` on the same input
- documented in the public README

---

## Phase 4 — Proof-backed PR review

**Goal.** A review surface that goes beyond green/red — surfaces the
*evidence* and the *next action*.

**In scope.**

- richer summary comments (counterexample blocks, primitive details)
- per-module inline annotations on changed lines
- linked artifacts (waveforms, reproducer commands)

**Exit criteria.**

- a reviewer can act on the review without leaving GitHub
- counterexamples re-simulate from the artifact alone

---

## Phase 5 — Eval harness

**Goal.** Continuous measurement of the eight required metrics from
[eval-harness skill](../.claude/skills/eval-harness/SKILL.md) on a
canonical benchmark set, on every change to `shared/formal_equivalence.py`.

**In scope.**

- a `make eval` (or equivalent) entry point
- a `results.json` historized per commit
- CI guardrail: false-equivalent rate > 0 fails the build

**Exit criteria.**

- the harness has caught at least one real regression in development
- false-equivalent guardrail is wired into CI

---

## Phase 6 — AI repair loop

**Goal.** When the engine says `NOT_EQUIVALENT`, an AI agent proposes a
patch that the engine then verifies. Only proof-verified patches surface
to the user.

**In scope.**

- a repair agent that consumes a counterexample
- a verify-after-patch loop with bounded retries
- `repair_success_rate` measured per eval-harness skill

**Out of scope until this phase.** Any "AI suggests changes" UX before
the repair loop is sound. Suggestions without verification are exactly
the failure mode we're built to prevent.

**Exit criteria.**

- `repair_success_rate` measured and reported on a labeled set
- false-equivalent rate of repair-verified patches = 0

---

## Phase 7 — Formal property verification

**Goal.** Beyond equivalence: verify user-written SVA / properties.

Detail deferred — first pass of planning happens at end of Phase 5.

---

## Phase 8 — Workflow memory / regression intelligence

**Goal.** Learn from prior PR reviews: which mutations recur, which
classes of bug AI tends to introduce, which counterexamples generalize.

Detail deferred — first pass of planning happens at end of Phase 6.

---

## Non-goals (every phase)

- Stage 4 / physical design
- Dashboard / KG / MCP product surfaces
- Autonomous tapeout
- Auth, billing, hosted backend (until contract-driven)
- Generic agent orchestration

See [DEFERRED_WORK.md](DEFERRED_WORK.md) for the full list and rationale.

---

## Testing discipline (applies every phase)

Binding on every phase: [TESTING_RULES.md](TESTING_RULES.md).

A phase is not "done" because the code compiles or a demo works. Each
phase exit requires:

- `runs/<task_name>/RESULTS.md` for every major implementation task in
  the phase, with the product-readiness verdict line
- the eight metrics from
  [.claude/skills/eval-harness/SKILL.md](../.claude/skills/eval-harness/SKILL.md)
  where applicable, checked in as `results.json`
- explicit claim boundaries — what works / what does not work / what
  is unknown
- `false_equivalent_rate = 0` on the labeled benchmark set

If any of these are missing or out of bounds, the phase's verdict is
**"not product-ready"** and the next phase does not start.
