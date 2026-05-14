# CLAUDE.md — TapeOut AI repo operating manual

This file is the single source of truth for how Claude Code should operate in this
repository. Read it before doing anything. If a request appears to contradict it,
push back and cite the section.

---

## 1. Company Thesis

**TapeOut AI is the formal verification and review layer for AI-era hardware
development.**

AI will increasingly edit RTL. Hardware teams cannot trust AI-generated or
AI-assisted RTL changes without deterministic validation. TapeOut AI exists to
prove behavior preservation, detect unsafe changes, extract counterexamples,
support proof-backed repair, and integrate directly into CI/PR workflows.

We are building:

- proof-backed RTL review
- formal CI for RTL changes
- proof artifacts and counterexamples
- deterministic validation infrastructure
- AI repair backed by verification
- eventually, workflow memory / regression intelligence

We are **NOT** building:

- a generic AI workflow platform
- a broad AI copilot
- a dashboard-first SaaS
- an autonomous tapeout system
- a KG-first product
- random multi-agent orchestration

Tagline: **"We prove what AI ships."**

---

## 2. Strategic Positioning

Every AI-EDA company can generate or reason. TapeOut differentiates by *proving*.

Core philosophy:

- **A false `EQUIVALENT` is fatal.** It silently endorses a behavior-changing
  RTL change. The B9 audit (see [docs/B9_FEC_SOUNDNESS_AUDIT.md](docs/B9_FEC_SOUNDNESS_AUDIT.md))
  documents one such miss and the contract that now prevents it.
- **`UNDETERMINED` is acceptable.** Honest "I cannot prove this" is a feature,
  not a bug. It is what makes the rest of the product trustworthy.
- **Every major claim must be backed by deterministic evidence.** No
  speculative benchmark numbers, no "this should work", no marketing-grade
  rates without a JSON run log behind them.

Differentiators (do not blur these):

1. **Formal-first architecture.** Proofs and counterexamples are the primary
   output. Everything else is scaffolding around them.
2. **GitHub-native OSS distribution.** Frictionless install, GitHub Action
   first, CLI second. Bottom-up adoption, not enterprise sprawl.

---

## 3. Current Priority Order

Work the list top-down. Do not jump ahead without explicit user direction.

1. FEC soundness + correctness
2. B4 macro / `` `define`` support
3. B6 module selection
4. B3 SystemVerilog / `sv2v` support
5. OSS GitHub-native check flow
6. CLI: `tapeoutai check`
7. Proof-backed PR review
8. Eval harness
9. AI repair loop
10. Formal property verification
11. Workflow memory / regression intelligence

---

## 4. Hard Rules

These are non-negotiable. If a task seems to require breaking one, stop and ask.

- **No unsupported claims.** Numbers in docs, READMEs, or commit messages must
  be traceable to a checked-in run log.
- **No speculative benchmark claims.** If a benchmark hasn't been run, the
  result is "not measured", not "expected to be ~X".
- **Evals before features.** New verification capability ships with the eval
  that would have caught its absence.
- **No new agents without evaluation plans.** Adding an agent costs more than
  it appears to; specify how its behavior is measured before writing it.
- **No Stage 4 / physical-design work.** Out of scope.
- **No dashboard / KG / MCP work unless the user explicitly requests it.**
  These subsystems exist in the repo for historical reasons; do not extend
  them as a side effect of other work.
- **Stay inside the FEC blast radius for FEC tasks.** See
  [.claude/skills/fec-soundness/SKILL.md](.claude/skills/fec-soundness/SKILL.md)
  for the allowed-file list.
- **Bounded BMC success alone NEVER implies forever-equivalence.** This is
  the B9 contract. Encoded in [shared/formal_equivalence.py](shared/formal_equivalence.py).
  Do not weaken it.

### Every major task must output

A task is not "done" until the report exists. Format:

1. **Files changed** — paths only, one per line
2. **Commands run** — copy-pastable, in order
3. **Tests run** — what was executed, what passed, what failed
4. **Blockers** — anything that stopped progress or needs a decision
5. **Next prompt** — the exact prompt the next Claude Code session should run

For any **major implementation** task, the report alone is not enough.
A `runs/<task_name>/RESULTS.md` file is also required — see
[CRITICAL TESTING RULES](#5-critical-testing-rules) below and the
canonical reference at [docs/TESTING_RULES.md](docs/TESTING_RULES.md).

---

## 5. CRITICAL TESTING RULES

The full spec lives at [docs/TESTING_RULES.md](docs/TESTING_RULES.md).
Summary, binding on every Claude Code session in this repo:

### Core principles

- **No feature counts unless it survives real evaluation.** Code
  compiling, a toy test passing, a happy-path demo working, or output
  that "looks plausible" are not completion.
- **False `EQUIVALENT` is fatal.** Every change to FEC / FV / simulation
  / AI repair must explicitly evaluate against this failure mode.
- **`UNDETERMINED` is acceptable.** Honest uncertainty preserves trust.
- **Unsupported claims are forbidden.** Any number in any doc / PR /
  README / commit / Action output must be traceable to a checked-in
  run log.
- **If evidence is weak, output must explicitly say "not product-ready."**
  Silence is not allowed.
- **Conservative output is the default.** When uncertain, return
  `UNDETERMINED`. Never bias toward `EQUIVALENT` for a cleaner table.

### Every major feature requires all of

1. unit tests
2. integration tests
3. at least one real RTL case
4. at least one negative / broken case
5. runtime measurements (mean and p95)
6. failure-mode documentation
7. JSON benchmark / result artifact when relevant
8. explicit claim boundaries: **what works / what does not work / what is unknown**

Missing one of these = not done.

### FEC / FV / simulation / AI repair tasks must explicitly measure

- false safe rate (false `EQUIVALENT` — release-blocker if non-zero)
- false unsafe / noisy rate
- undetermined rate
- timeout rate
- counterexample quality (CEX re-simulation success)
- reproducibility
- runtime (mean and p95)

See [.claude/skills/eval-harness/SKILL.md](.claude/skills/eval-harness/SKILL.md)
for the JSON schema.

### Every major implementation task produces `runs/<task_name>/RESULTS.md`

Required contents (template in [docs/TESTING_RULES.md](docs/TESTING_RULES.md)):

- commands run
- test cases (unit / integration / real RTL / negative)
- expected vs actual outputs
- failures
- blockers
- claim boundaries (what works / does not work / unknown)
- remaining risks
- next recommended test
- **product-readiness verdict**: "product-ready" or "not product-ready".
  Default is **"not product-ready"** unless all eight items above are
  satisfied.

### Anti-patterns Claude Code must refuse

- "Done because `pytest` exited 0 on one happy-path test."
- Quoting a metric without a checked-in `results.json`.
- Tuning per-case knobs until a benchmark passes.
- Collapsing `UNDETERMINED` into `EQUIVALENT` for a cleaner table.
- Re-running with looser settings until the verdict flips (the B9
  failure mode).
- Skipping the negative case because "it handles those gracefully."
- Skipping the real RTL case because "synthetics cover it."

---

## 6. Repository Layout (read-only summary)

Authoritative formal engine:

- [shared/formal_equivalence.py](shared/formal_equivalence.py) — FEC engine,
  Yosys-based, with the B9 soundness contract applied
- [tests/unit/test_formal_equivalence.py](tests/unit/test_formal_equivalence.py)
  — FEC unit tests including the B9 regression

Benchmarks:

- [benchmarks/](benchmarks/) — FSM and RTL benchmark designs and harnesses
- [runs/](runs/) — run logs, JSON results, audit artifacts (gitignored or
  per-audit subdirs)

Audits and strategy:

- [docs/B9_FEC_SOUNDNESS_AUDIT.md](docs/B9_FEC_SOUNDNESS_AUDIT.md) — most
  recent soundness audit; reference for any FEC change
- [docs/FEC_FEASIBILITY_AUDIT.md](docs/FEC_FEASIBILITY_AUDIT.md) — feasibility
  bounds for current FEC primitive
- [docs/EXECUTION_ROADMAP.md](docs/EXECUTION_ROADMAP.md) — phase plan
- [docs/DEFERRED_WORK.md](docs/DEFERRED_WORK.md) — explicit non-goals
- [docs/PARALLEL_WORKFLOW.md](docs/PARALLEL_WORKFLOW.md) — worktree and
  parallel session rules

Deferred / legacy (do NOT extend unless explicitly asked):

- [dashboard.py](dashboard.py), [kg/](kg/), [orchestrator/](orchestrator/),
  [agents/](agents/), [foundation/](foundation/) — pre-pivot scaffolding.
  Leave intact, do not refactor as a side effect.

---

## 7. Claude Code skills and commands available here

Skills (invoke implicitly when the task matches):

- [.claude/skills/fec-soundness/](.claude/skills/fec-soundness/SKILL.md) —
  diagnosing and fixing FEC soundness bugs
- [.claude/skills/formal-review/](.claude/skills/formal-review/SKILL.md) —
  how proof-backed PR review should work
- [.claude/skills/eval-harness/](.claude/skills/eval-harness/SKILL.md) —
  metrics, JSON schema, what counts as a real result
- [.claude/skills/github-native-distribution/](.claude/skills/github-native-distribution/SKILL.md)
  — OSS / GitHub Action strategy

Reusable commands:

- [.claude/commands/b9-diagnose.md](.claude/commands/b9-diagnose.md) —
  soundness diagnosis workflow
- [.claude/commands/fec-fix.md](.claude/commands/fec-fix.md) — minimal-fix
  workflow for FEC bugs
- [.claude/commands/build-check-flow.md](.claude/commands/build-check-flow.md)
  — design the OSS GitHub-native check flow

---

## 8. When in doubt

- Prefer reading [docs/EXECUTION_ROADMAP.md](docs/EXECUTION_ROADMAP.md) over
  guessing what's next.
- Prefer surfacing `UNDETERMINED` over claiming `EQUIVALENT`.
- Prefer a smaller diff with a regression test over a larger diff without one.
- Prefer asking the user over silently expanding scope.
