# current_wedge_verdict.md

Is "proof-backed RTL PR review for GitHub" — the wedge defined in
[../../../docs/STARTUP_STRATEGY.md](../../../docs/STARTUP_STRATEGY.md) and
[../../strategy_full_repo_audit/artifacts/product_wedge.md](../../strategy_full_repo_audit/artifacts/product_wedge.md) —

* strong enough as the wedge?
* too narrow?
* too easy to copy?
* better as part of another wedge?
* a distribution wedge but not the final company?
* a component of a larger "verification firewall" platform?
* something we should pivot away from?

This document is brutally honest. The verdict is at the bottom.

---

## What the current wedge gets right

1. **Soundness contract.** The B9 contract is the load-bearing
   differentiator. No other commercial player publishes a
   `false_equivalent_rate = 0` evidence chain. This is rare and
   defensible.
2. **Bottom-up distribution.** GitHub Action + free + one-PR install
   sidesteps the procurement cycle that protects Cadence/Synopsys.
3. **Audit trail.** Every B-number audit doc + `runs/<task>/` bundle
   is a soft moat against "but did anyone check?"
4. **Real RTL evidence.** B3D cohort (8 modules / 12 mutations) with
   reproducible digest `3de14b25fcd835ee` is genuinely real evidence
   — not a synthetic demo.
5. **Process discipline.** `.claude/skills/` + `.claude/commands/` +
   `docs/TESTING_RULES.md` compounds contributor productivity in a
   way most chip startups don't have. This is the soft moat.

These are real, measurable advantages. They do not, by themselves,
make a billion-dollar company.

## What the current wedge gets wrong (or insufficient)

1. **Action-only positioning is too narrow.**
   - An Action is a *check*. A check is a *feature*. Features get
     copied (the surface clone takes a weekend) or commoditized.
   - To be a *company*, the same engine has to ship multiple
     surfaces that cross-pollinate: Action + CLI + MCP +
     leaderboard + audit ledger. The Action alone leaves
     compounding flywheels on the table.

2. **No category name.**
   - The current wedge's tagline ("we prove what AI ships") is
     good. But the *category* isn't named. Without a category, we
     compete in "AI-EDA" where ChipAgents / Silimate / Visibl /
     Bronco / Verisium / ChipStack all already play.
   - Adopt "AI Hardware Trust Layer" (or "Verification Firewall" for
     defensive framing) to own a *layer* underneath AI-EDA.

3. **MCP is not in the current wedge.**
   - The AI-RTL editor (Claude, Cursor, ChipAgents, etc.) is the
     fastest-growing buyer surface, and they have no oracle. The
     MCP server is the **single highest-leverage addition we can
     make** for almost zero marginal effort.
   - The current wedge defers MCP to "later." This is a mistake.

4. **No leaderboard / benchmark dimension.**
   - The eval-harness JSON schema is internal. Publishing scores
     against named AI-RTL tools is what makes the *category* real.
   - Phase 5 (eval-harness) currently lands as an internal CI gate,
     not a public flywheel.

5. **Enterprise tier is in the right place but invisible.**
   - The audit / attestation tier is the highest-revenue surface
     and is barely mentioned in the current wedge documents.
   - Compliance buyers (ISO 26262 / DO-254) won't find us; we have
     to seed the conversation early via signed `results.json` and
     a published audit-ledger spec.

## Direct answers to the framing questions

### Q1. Strong enough as the wedge?

**No, not as written. Yes, if A + K + H are bundled into a single
day-zero scope.**

The current wedge ("Action only") is the *correct* distribution
front door, but it under-claims the company. The same engine ships
three surfaces from day zero:

- **A.** GitHub Action — the install wedge.
- **K.** MCP server — the AI-agent integration wedge.
- **H.** Public leaderboard — the credibility / category wedge.

All three wrap `formal_equivalence_check`. The marginal effort to
add K + H to A is small relative to the differentiation they buy.

### Q2. Too narrow?

**Narrow as written; correct as the bundled A + K + H.**

The current wording emphasizes the developer / engineer install
moment. That's the right *first* moment, but it omits the AI-agent
moment (K) and the category-credibility moment (H). With those, the
scope is correct.

### Q3. Too easy to copy?

**The Action surface is easy to copy. The soundness contract +
audit chain + reproducible cohort + leaderboard + MCP install base
together are hard to copy.**

The mitigation is:

- Ship the MCP first (so we have an install base on Claude/Cursor
  catalogs before any clone exists).
- Publish the leaderboard (so any clone has to match our soundness
  numbers publicly).
- Sign and publish the audit-ledger spec (so any clone has to either
  adopt our format or argue why theirs is better).

These are *together* hard to copy. The Action alone is not.

### Q4. Better as part of another wedge?

**Yes — as part of A + K + H + L bundle, where L is the enterprise
tier seeded after the OSS funnel.**

Not "another wedge" — the same wedge with three more surfaces.

### Q5. A distribution wedge but not final company?

**Yes — exactly that.**

The Action is the *install moment*. The MCP is the *AI-agent moment*.
The leaderboard is the *category moment*. The audit ledger is the
*enterprise moment*. The first three are the wedge; the fourth is
the expansion vector that takes us to $100M ARR.

### Q6. A component of a larger "verification firewall" platform?

**Yes — "verification firewall" is the right defensive sub-frame for
compliance / risk-conscious buyers. "AI Hardware Trust Layer" is the
right primary frame for the broader category.**

Same product; different wording per buyer.

### Q7. Should we pivot away from it?

**No. Pivot would discard the strongest assets we have: the B9
soundness contract, the B3D real-RTL cohort, the audit chain, the
process discipline, and a working FEC engine that no other startup
in the AI-EDA space has built.**

Any pivot to:

- Generic AI-EDA copilot — saturated; we don't differentiate.
- Stage 4 / physical design — forbidden; no expertise.
- Pure AI repair — Phase 6 of the bundled wedge, not a pivot.
- Post-silicon debug — out of scope; no substrate.
- Generic AI-EDA orchestration platform — exactly the trap the
  pre-pivot codebase fell into.

...would throw away the unique assets we have. The right move is to
**widen the surface around the same engine**, not change the engine.

## Verdict

**Continue the wedge.** Widen it from Day 0 to bundle A + K + H. Plan
L for Phase 3+.

The current STARTUP_STRATEGY.md wedge ("proof-backed RTL PR review
GitHub Action") survives — but it is *one of three surfaces*, not the
whole product. The category framing ("AI Hardware Trust Layer") is
new and replaces the implicit "AI-EDA tool" framing.

Specifically:

- Keep [../../../shared/formal_equivalence.py](../../../shared/formal_equivalence.py) under the B9 contract — unchanged.
- Keep the GitHub Action as the install surface — exactly as planned
  in [../../../docs/EXECUTION_ROADMAP.md](../../../docs/EXECUTION_ROADMAP.md) Phase 2.
- **Add MCP server (`tapeout-verify`) to Phase 2 scope** — it is the
  single highest-leverage low-effort addition.
- **Add public leaderboard to Phase 3 scope** — it is the
  category-creation play.
- **Add signed-`results.json` audit-ledger spec to Phase 4 scope** —
  it seeds the enterprise tier.
- Do not pivot. Do not narrow. Do not widen into AI-EDA generally.

The full pivot-or-not analysis is captured at the top-level in
[../../../docs/PIVOT_DECISION.md](../../../docs/PIVOT_DECISION.md).
The validation that should precede any of this is in
[validation_sprint.md](validation_sprint.md).
