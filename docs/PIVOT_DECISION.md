# PIVOT_DECISION.md

**Date.** 2026-05-13.
**Status.** Recommended amendments to [STARTUP_STRATEGY.md](STARTUP_STRATEGY.md),
[DEFERRED_WORK.md](DEFERRED_WORK.md), [EXECUTION_ROADMAP.md](EXECUTION_ROADMAP.md),
and [SCALING_OPERATING_MODEL.md](SCALING_OPERATING_MODEL.md) based on the
billion-dollar-wedge audit at
[runs/billion_dollar_wedge_discovery/](../runs/billion_dollar_wedge_discovery/).

This file is the **diff** between the current strategy and the
recommended strategy. It is intentionally short and concrete.

---

## Is there a pivot?

**No company pivot.** The proof-backed FEC wedge survives.

**Yes scope amendment.** The wedge scope widens from "GitHub Action
only" to "GitHub Action + MCP server + public leaderboard, all wrapping
the same engine, with audit ledger at Phase 3+."

The category framing changes from implicit "AI-EDA tool" to explicit
"AI Hardware Trust Layer."

---

## What changes vs the current strategy

### 1. STARTUP_STRATEGY.md §1 ("The company in one sentence")

**Current:** "TapeOut AI is the proof-backed RTL review layer for AI-era
hardware development — a GitHub Action that, for every changed module,
returns `EQUIVALENT`, `NOT_EQUIVALENT` with a re-simulatable
counterexample, or `UNDETERMINED` when confidence is insufficient."

**Recommended:** "TapeOut AI is the **AI Hardware Trust Layer** — proof-
backed verification infrastructure for AI-era hardware development,
distributed as a **GitHub Action**, an **MCP server**, and a **public
AI-RTL trust leaderboard**, all wrapping the same B9-sound FEC engine."

Tagline preserved: **"We prove what AI ships."**

### 2. STARTUP_STRATEGY.md §2 ("The wedge")

**Current:** the GitHub-native check flow as the smallest credible
product.

**Recommended:** the GitHub-native check flow remains the smallest
credible product, but **bundle the MCP server and the public
leaderboard with it from Day 0**. The check flow is the install
moment; the MCP server is the AI-agent moment; the leaderboard is
the category moment.

### 3. STARTUP_STRATEGY.md §5 ("What we are explicitly not building")

**Current:** forbids dashboards / KG / MCP unless the user explicitly
asks.

**Recommended:** keep the dashboard + KG bans. **Split "MCP" into
two:**

- **Forbidden:** "agent-orchestration platform" (no multi-agent
  runtime).
- **Allowed and in Phase 2 scope:** "MCP server (`tapeout-verify`)
  exposing a single tool `fec_check` over the existing engine."

### 4. DEFERRED_WORK.md §"MCP / agent orchestration platform"

**Current:** all of MCP is deferred.

**Recommended amendment:** clarify the distinction:

```
### MCP / agent orchestration platform (still deferred)

Files: orchestrator/, agents/, foundation/

Why deferred: TapeOut is not a "broad agent platform". The repair loop
(Phase 6) will use exactly one agent, scoped to one job, verified by
the engine. Generic orchestration is a category mistake.

### MCP server as tool exposure (in scope, Phase 2)

What this means: a single MCP tool `fec_check(gold, gate, ...)` over the
same engine, exposed for AI agents (Claude, Cursor, ChipAgents,
Silimate, etc.) to call. It is a thin wrapper, not an agent
orchestrator. See runs/billion_dollar_wedge_discovery/artifacts/api_mcp_strategy.md.
```

### 5. EXECUTION_ROADMAP.md Phase 2

**Current scope:** GitHub Action only.

**Recommended scope addition:** add **T4-B: MCP server**.

```
### Phase 2 — OSS GitHub Action + MCP server + Eval-harness MVP

In scope.
- action.yml + runner entrypoint (T4)
- MCP server `tapeout-verify` exposing `fec_check` (T4-B, NEW)
- PR summary comment per formal-review skill
- artifact upload per eval-harness JSON schema
- marketplace listing (Action + MCP catalog listings)

Exit criteria.
- Action runs green end-to-end on a fixture repo with one EQUIVALENT /
  NOT_EQUIVALENT / UNDETERMINED PR each.
- MCP server installed by ≥10 users via Anthropic / Cursor MCP catalogs.
- Documented one-block install in the public README.
```

### 6. EXECUTION_ROADMAP.md Phase 3

**Current scope:** CLI.

**Recommended scope addition:** add **T6-B: first leaderboard
publication** (target Phase 3 GA).

```
### Phase 3 — CLI + first leaderboard publication

In scope.
- cli.py rewrite (or new package) wrapping the same engine (T6)
- exit-code contract from github-native-distribution skill
- pip-installable distribution
- First public leaderboard at tapeoutai.dev/leaderboard (T6-B, NEW)
  with 3 named AI-RTL tools scored on CVDP + canonical cohort

Exit criteria.
- CLI and Action produce byte-identical results.json on the same input.
- Leaderboard live and reproducible from checked-in run scripts.
- First named AI-EDA tool publicly agrees to be benchmarked.
```

### 7. EXECUTION_ROADMAP.md Phase 4

**Current scope:** richer PR review surface.

**Recommended scope addition:** add **T-Audit: signed `results.json` +
audit-ledger spec** (target Phase 4 GA).

```
### Phase 4 — Proof-backed PR review + audit-ledger spec

In scope.
- richer summary comments (counterexample blocks, primitive details)
- per-module inline annotations
- linked artifacts (waveforms, reproducer commands)
- Signed results.json artifact (Ed25519) + HBOM-shape audit-ledger
  entry spec at tapeoutai.dev/spec/audit-ledger-v1 (T-Audit, NEW)
- First regulated pilot user signs intent letter for the ledger format

Exit criteria.
- a reviewer can act on the review without leaving GitHub
- counterexamples re-simulate from the artifact alone
- audit-ledger spec is published and verified against one regulated
  buyer's compliance workflow
```

### 8. SCALING_OPERATING_MODEL.md Stage 3 gates

**Recommended addition:** add MCP catalog listing as a Stage 3 gate.

```
### → Stage 3 (public OSS alpha)

[existing gates ...]
- [ ] MCP server `tapeout-verify` listed in the Anthropic MCP catalog
      and Cursor MCP catalog
- [ ] At least 10 MCP server installs from the validation sprint cohort
```

### 9. CLAUDE.md §3 ("Current Priority Order")

**Current order:**

1. FEC soundness + correctness
2. B4 macro / `define` support
3. B6 module selection
4. B3 SystemVerilog / sv2v support
5. OSS GitHub-native check flow
6. CLI: `tapeoutai check`
7. Proof-backed PR review
8. Eval harness
9. AI repair loop
10. Formal property verification
11. Workflow memory / regression intelligence

**Recommended order:**

1. FEC soundness + correctness
2. ~~B4 macro / `define` support~~ (DONE — keep regression tests green)
3. ~~B6 module selection~~ (DONE)
4. ~~B3 SystemVerilog / sv2v support~~ (DONE through B3D)
5. **OSS GitHub-native check flow (Action) — primary install surface**
6. **MCP server (`tapeout-verify`) — AI-agent integration surface (NEW POSITION)**
7. CLI: `tapeoutai check`
8. Eval harness MVP
9. **Public AI-RTL trust leaderboard — category-creation surface (NEW POSITION)**
10. Proof-backed PR review (richer surface)
11. **Signed-artifact audit-ledger spec (NEW POSITION)**
12. AI repair loop
13. Formal property verification
14. Workflow memory / regression intelligence

### 10. Add new doc references in CLAUDE.md §6 ("Repository Layout")

Under "Audits and strategy":

```
- [docs/BILLION_DOLLAR_WEDGE_DISCOVERY.md](docs/BILLION_DOLLAR_WEDGE_DISCOVERY.md)
  — most recent strategy audit; recommended direction with amendments
- [docs/PIVOT_DECISION.md](docs/PIVOT_DECISION.md)
  — diff vs prior strategy
- [docs/REPO_REUSE_STRATEGY.md](docs/REPO_REUSE_STRATEGY.md)
  — old code reuse contract
- [docs/COMPETITIVE_POSITIONING.md](docs/COMPETITIVE_POSITIONING.md)
  — defensive lane vs AI-EDA + EDA incumbents
- [docs/CATEGORY_CREATION_STRATEGY.md](docs/CATEGORY_CREATION_STRATEGY.md)
  — AI Hardware Trust Layer category roll-out
```

---

## What does NOT change

- **The B9 soundness contract.** Untouched. Bounded BMC success NEVER
  implies forever-equivalence. Encoded in
  [shared/formal_equivalence.py](../shared/formal_equivalence.py).
- **TESTING_RULES.md.** Eight-metric requirement on every FEC change.
  Default verdict "not product-ready."
- **CLAIM_BOUNDARY_STANDARD.md.** Every public claim cites a checked-in
  `results.json`.
- **CLAUDE.md hard rules** (§4) except as amended in §5 above.
- **FEC engine + tests + benchmark cohorts + audit chain.** The
  technical wedge is unchanged.
- **No new agents without an evaluation plan.** Unchanged.
- **No Stage 4 / physical-design work.** Unchanged.
- **OSS-first, GitHub-native, bottom-up distribution.** Unchanged
  primary distribution motion.

---

## Why this is not a pivot

A pivot would mean: discard the FEC engine; discard the B9 contract;
discard the audit chain; switch buyer persona; switch distribution
motion.

The recommendation does **none** of those:

- Engine: untouched.
- B9 contract: untouched.
- Audit chain: continued.
- Buyer persona: same (hardware engineer → team manager → compliance
  officer).
- Distribution motion: same (OSS, GitHub-native, bottom-up); the MCP
  catalog is an *additional* OSS bottom-up channel, not a different
  motion.

What's added:

- MCP server in Phase 2 instead of "never" / Phase 6+.
- Public leaderboard in Phase 3 instead of "implicit."
- Signed-artifact audit-ledger spec in Phase 4 instead of "deferred to
  contract."
- Explicit category name ("AI Hardware Trust Layer") instead of
  implicit "AI-EDA tool."

These are scope amendments, not strategy changes.

---

## Required follow-up actions

In order (each is a separate task):

1. **Amend [STARTUP_STRATEGY.md](STARTUP_STRATEGY.md)** with the §1 +
   §2 + §5 changes above. *(One commit; planning doc; no code.)*
2. **Amend [DEFERRED_WORK.md](DEFERRED_WORK.md)** with the MCP split
   (§4 above).
3. **Amend [EXECUTION_ROADMAP.md](EXECUTION_ROADMAP.md)** Phase 2 / 3
   / 4 with the new T4-B / T6-B / T-Audit additions.
4. **Amend [SCALING_OPERATING_MODEL.md](SCALING_OPERATING_MODEL.md)
   Stage 3** with the MCP catalog gate.
5. **Amend [CLAUDE.md](../CLAUDE.md)** §3 priority order + §6 repo
   layout.
6. **Run the 7-day validation sprint** per
   [runs/billion_dollar_wedge_discovery/artifacts/validation_sprint.md](../runs/billion_dollar_wedge_discovery/artifacts/validation_sprint.md).
7. **Begin Phase 2 build** per
   [runs/billion_dollar_wedge_discovery/prompts/mvp_build_prompt.md](../runs/billion_dollar_wedge_discovery/prompts/mvp_build_prompt.md).

Each amendment is a small, separately-reviewable PR. None edits
`shared/formal_equivalence.py`.

---

## When this decision gets revisited

The next strategy audit happens at the end of the 7-day validation
sprint. If validation results fall below the thresholds in
[runs/billion_dollar_wedge_discovery/artifacts/kill_criteria.md](../runs/billion_dollar_wedge_discovery/artifacts/kill_criteria.md):

- **Soft fail (1–2 thresholds missed):** revisit individual scope items
  (e.g., delay MCP to Phase 3 if AI-agent demand is weak).
- **Hard fail (≥3 thresholds missed):** revisit
  [non_obvious_pivots.md](../runs/billion_dollar_wedge_discovery/artifacts/non_obvious_pivots.md) for plan-B
  (compliance / audit-first; HBOM spec; FPGA CI; etc.).

This is the explicit pivot trigger. Until that gate, we **execute the
recommendation as written**.
