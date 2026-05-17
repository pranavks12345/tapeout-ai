# claim_boundaries.md — billion_dollar_wedge_discovery

This task is **strategy / planning**, not implementation. The claim
boundary contract for *engineering* tasks is in
[../../../docs/CLAIM_BOUNDARY_STANDARD.md](../../../docs/CLAIM_BOUNDARY_STANDARD.md);
this file scopes what *this specific audit* is allowed to claim and
what it explicitly does not claim.

---

## What works (the deliverables)

- **Repo + competitor + market intel synthesized into a single
  decision.** Coverage of ChipAgents, Silimate, Bronco, Tattvam,
  Visibl, PrimisAI, Moores Lab, Caspia, Cadence (Conformal +
  Cerebrus + Verisium + ChipStack), Synopsys (Formality + DSO/VSO/
  ASO/TSO + Copilot), Siemens (Questa One + JasperGold), and the
  OSS ecosystem (Yosys / EQY / SymbiYosys / sv2v / Surelog / yosys-
  slang / Verilator / cocotb / OpenROAD / OpenLane / TinyTapeout) +
  the MCP-for-EDA niche + academic AI-repair research +
  RTL-eval-benchmark research + hardware-security research.
- **24 wedge candidates generated**, scored across 21 dimensions,
  ranked, with a top-5 detailed memo and a single recommended
  direction.
- **Top-level docs/ files**:
  [docs/BILLION_DOLLAR_WEDGE_DISCOVERY.md](../../../docs/BILLION_DOLLAR_WEDGE_DISCOVERY.md),
  [docs/PIVOT_DECISION.md](../../../docs/PIVOT_DECISION.md),
  [docs/REPO_REUSE_STRATEGY.md](../../../docs/REPO_REUSE_STRATEGY.md),
  [docs/COMPETITIVE_POSITIONING.md](../../../docs/COMPETITIVE_POSITIONING.md),
  [docs/CATEGORY_CREATION_STRATEGY.md](../../../docs/CATEGORY_CREATION_STRATEGY.md).
- **Validation sprint** designed (20 targets, outreach copy, 10
  discovery questions, demo script, pass/fail thresholds).
- **Kill criteria** explicitly enumerated.
- **Next-prompt + MVP-build prompt + pivot prompt + MCP follow-up
  prompt** drafted under `prompts/`.

---

## What does not work / does not exist yet

- **No live install signal.** Zero of the recommendations have been
  validated with a real user yet; the validation sprint is the
  proposed mechanism.
- **No measured market sizes** from vendor reports — research notes
  flag this as a research gap. The "$1B–$2B FEC sub-market" is a
  rough public-data estimate, not a sourced figure.
- **No Visibl / Silimate / ChipAgents pricing data.** Inferred from
  positioning; not verified by direct sales-call conversations.
- **No regulator engagement** on the audit-ledger spec — the spec
  itself is unwritten.
- **No commitment letters from buyers** of any tier; the sprint is
  designed to generate signal, not deals.
- **No engineering work shipped from this audit.** The Action, CLI,
  MCP server, eval harness MVP, leaderboard, and audit ledger
  *are all still unbuilt*. This audit is allowed-only-planning
  scope.

---

## What is unknown

Listed in
[research_notes.md §16 ("Research gaps")](research_notes.md#16-research-gaps--what-we-still-need-to-validate)
and summarized:

- **Formal-EDA segment revenue precisely** — public figures suggest
  $1B–$2B/yr, not confirmed against a vendor report.
- **Closed-source FEC tool pricing (Conformal / Formality / OneSpin /
  JasperGold)** — public anecdotes suggest $50k–$500k/seat/year;
  not confirmed.
- **Real AI-RTL editing fractions at frontier chip shops** — the
  validation sprint will produce the first measurement.
- **Whether tool vendors will accept being benchmarked publicly** —
  unknown until Profile C interviews run.
- **Whether MCP-for-RTL has volume traction with Claude / Cursor /
  Codex users today** — unknown; sprint asks question 5.
- **Whether regulated verticals will accept signed `results.json`
  as compliance evidence** — unknown; Profile E asks this directly.

---

## Allowed claims at this stage

- "After auditing 24 candidate wedges against repo capability +
  competitor density + market sizing intuition, the recommended
  direction is to continue the proof-backed PR review wedge while
  bundling MCP + leaderboard + audit-ledger surfaces, positioned as
  the **AI Hardware Trust Layer**."
- "The current wedge survives the audit, with material scope
  amendments captured in [docs/PIVOT_DECISION.md](../../../docs/PIVOT_DECISION.md)."
- "No commercial proof-grade MCP server exists in the public 2026
  landscape; this is a low-effort high-differentiation addition."
- "Visibl Semiconductors is the closest direct competitor; differs on
  distribution (on-prem closed-source vs OSS GitHub-native) and on
  verdict type (workflow gate vs proof gate)."
- "Validation must precede further build investment beyond the engine."

---

## Disallowed claims at this stage

- "TapeOut AI will achieve $100M ARR in N years." (Forward-looking
  number; no commitment.)
- "Visibl charges $X per deployment." (Not verified.)
- "The FEC sub-market is $X billion." (Approximated; not sourced.)
- "Cadence / Synopsys will be forced to acquire us." (Speculation.)
- "AI-RTL is already N% of frontier-shop PRs." (Unmeasured.)
- "Regulated buyers will sign signed-artifact contracts within Y
  months." (Hypothesis to test, not claim.)
- "The audit-ledger spec will become an OASIS standard by year Z."
  (Aspirational.)

Any of these surfacing in `docs/` or external surfaces should be
flagged and trimmed per
[../../../docs/CLAIM_BOUNDARY_STANDARD.md](../../../docs/CLAIM_BOUNDARY_STANDARD.md).

---

## Remaining risks

- This audit relies on **web research as of 2026-05-13**. Competitor
  positions move month to month. By the validation sprint, some
  competitor profiles will have updated; outreach should refresh
  the matrix.
- The **MCP catalog policies** (Anthropic, Cursor) may change in a
  way that changes the distribution math for Wedge K. Soft kill
  trigger SK3 captures this.
- **No author of this audit has yet held a discovery call with a
  prospective user.** All the buyer logic is a hypothesis until the
  sprint runs.
- **Pricing tiers and TAM logic are first-principles**, not
  triangulated against vendor reports. The first paying customer
  will set the real price; this doc's numbers are scaffolding.

---

## Product-readiness verdict (per TESTING_RULES.md)

This is a planning task. Per
[../../../docs/TESTING_RULES.md §6 ("When to invoke this doc")](../../../docs/TESTING_RULES.md):

> If a task does not need to comply (e.g. purely documentation work, a
> typo fix), state that explicitly in the task report instead of silently
> skipping the rules.

This task is **planning + documentation only**. No source code was
modified. No engineering claim is made.

Verdict: **"planning-only — not subject to product-readiness gate."**

The engineering gate applies to the **next** task (the validation
sprint synthesis, then the MVP build), not to this one.
