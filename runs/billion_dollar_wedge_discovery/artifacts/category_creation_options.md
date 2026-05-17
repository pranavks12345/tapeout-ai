# category_creation_options.md

A category we can name and own. Six candidates, each with: name, meaning,
why-now, why-different-from-AI-EDA, who-buys-it, what-first-product-proves-it,
how-it-expands, why-it-could-become-a-standard.

The recommended category is at the end.

---

## C1. "AI Hardware Trust Layer" (recommended)

- **What it means.** Infrastructure that proves which AI-touched RTL is
  safe to merge, and which is not. Sits *underneath* every AI-EDA tool
  (ChipAgents, Silimate, Cursor, Bronco, Verisium, ChipStack) as the
  oracle they all call.
- **Why now.** AI-generated and AI-assisted RTL is rising fast and there
  is no trustworthy verdict source. Every AI-EDA vendor is currently
  self-judging; the first credible neutral oracle becomes the default.
- **Why different from AI-EDA.** "AI-EDA" is the lane every startup is
  racing into. "AI Hardware Trust Layer" is the lane *underneath* — the
  primitive every AI-EDA tool depends on. We're not competing with
  ChipAgents on agent productivity; we're the verification API
  ChipAgents (and everyone else) calls.
- **Who buys it.**
  - OSS chip teams (free, but high signal).
  - Mid-market chip teams ($20–$200/user/mo for richer surfaces).
  - AI-EDA tool vendors (metered API for proof verdicts).
  - Enterprise / regulated (audit + attestation tier).
- **First product that proves it.** Proof-backed GitHub Action + CLI
  + MCP server + public leaderboard, all wrapping the same engine.
- **How it expands.**
  - Phase 0–2: distribution (Action + CLI + MCP + Marketplace listing).
  - Phase 3: AI-RTL trust leaderboard becomes the canonical benchmark.
  - Phase 4: enterprise audit ledger.
  - Phase 5: AI repair loop with `repair_success_rate`.
  - Phase 6: workflow memory.
  - Phase 7: property-verification + security pattern integration.
- **Why a standard.** Owning the *artifact format* (`results.json`
  schema + CEX reproducer + audit-ledger entry) is the standard play.
  Like how SPDX became the standard for SBOM, or how SARIF became the
  standard for static-analysis output.
- **Tagline.** **"We prove what AI ships."**

## C2. "Verification Firewall for AI-Edited RTL"

- **What it means.** A safety layer between AI-edits and merge —
  every AI-touched diff passes through us before it enters main.
- **Why now.** Same as C1.
- **Why different.** Firewall framing is more *defensive* than C1's
  *oracle* framing. Sells better to risk-averse buyers; sells worse to
  AI-EDA tool vendors who would rather call us a "helpful tool" than a
  "firewall on their output."
- **Who buys it.** Same buyer profile as C1; slightly stronger pull
  from enterprise / regulated.
- **First product that proves it.** Same as C1.
- **How it expands.** Same as C1.
- **Why a standard.** Less standard-shape than C1; firewalls sell
  per-customer.
- **Verdict.** Good secondary positioning frame for compliance-conscious
  buyers; not the primary category name.

## C3. "Proof Memory for Hardware Teams"

- **What it means.** A team workspace that remembers every proof
  verdict across every PR + commit + AI-edit, queryable across history.
- **Why now.** Phase 8 — only after enough verdicts exist.
- **Why different.** Memory framing is data-layer, not gate-layer.
  Sells better as enterprise; weaker as developer.
- **Who buys it.** Enterprise / verification lead.
- **First product that proves it.** Hosted artifact archive.
- **How it expands.** Workflow memory → regression intelligence → audit
  trail.
- **Verdict.** Phase 3+ expansion frame. Subsumed by C1 as a feature.

## C4. "RTL Change Safety"

- **What it means.** Category framing focused on the diff: every RTL
  change is either safe or not, and we tell you which.
- **Why now.** Same as C1.
- **Why different.** Narrower than C1 — doesn't naturally include the
  MCP / agent-oracle dimension.
- **Verdict.** Useful sub-positioning for the GitHub Action; not the
  whole category.

## C5. "Zero-Trust RTL Development"

- **What it means.** Adopt the zero-trust framing from software security
  — no AI-edit is trusted until it's been proved.
- **Why now.** Resonates with security-conscious teams.
- **Why different.** Sharp but narrow; doesn't include the leaderboard
  or MCP-as-oracle dimensions.
- **Verdict.** Useful brand-adjacent term; not the category name.

## C6. "SemVer for Silicon" / "Sentry for RTL Correctness"

- **What it means.** Versioned proof-backed verdicts on RTL changes
  ("this minor change is safe; this major change requires re-validation").
- **Why now.** Phase 3+ when audit ledger lands.
- **Verdict.** Catchy framing for one feature, not the category.

---

## Recommended category

**C1 — AI Hardware Trust Layer.** With **"Verification Firewall"** as the
*defensive* sub-frame for compliance-conscious buyers, and **"RTL Change
Safety"** as the developer-facing sub-frame.

Tagline: **"We prove what AI ships."** (Already in
[STARTUP_STRATEGY.md](../../../docs/STARTUP_STRATEGY.md) — preserved.)

## Why this beats the alternatives

| Question | Answer with C1 |
|---|---|
| Is this a real category, or is it AI-EDA with a label? | Real — it's a *layer* (the trust layer) that sits underneath the AI-EDA lane. The competitors above us are AI-EDA tools that call us; the competitors beside us are formal-tool incumbents who can't ship our distribution shape. |
| What's the analogy a buyer would understand? | "Stripe for AI-EDA trust" — every other AI-EDA tool integrates with us for the proof part of their loop. Or "Anthropic-style soundness for chips" — measurable `false_equivalent_rate` is to TapeOut what measured eval-set accuracy is to a frontier LLM lab. |
| What's the unit of trust the buyer pays for? | A `results.json` artifact backed by a soundness contract. |
| What can we be the *only* one of? | The only OSS, GitHub-native, MCP-accessible, formally-sound RTL verdict layer. |
| What's the standard play? | The artifact format. `results.json` schema + CEX reproducer + audit-ledger entry become the SBOM-shape standard for AI-touched hardware. |

## How we make this category real, in order

1. **Phase 0–2.** Ship the GitHub Action + CLI + MCP server.
   Distribution-first.
2. **Phase 3.** Publish the leaderboard. Score 3–5 AI-EDA tools on a
   public set. Force the conversation.
3. **Phase 4.** Author the audit-ledger spec. Get one regulated buyer
   to use it. Publish the spec on `tapeoutai.dev/spec`.
4. **Phase 5+.** Position the category at DAC / DVCon / OSDA / FOSS
   conferences.
5. **Phase 6+.** Coin the term in vendor partnerships ("integrated
   with the AI Hardware Trust Layer").
6. **Stage 5.** Enterprise tier wins compliance / IP-protection budgets.
