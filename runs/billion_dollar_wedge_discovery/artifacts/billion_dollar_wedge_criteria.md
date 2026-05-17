# billion_dollar_wedge_criteria.md

What "billion-dollar wedge" means for TapeOut AI, and what disqualifies a
candidate.

## Operational definition

A wedge is **billion-dollar** if it can plausibly support:

1. **$100M+ ARR within ~7 years** at gross margins ≥ 70%.
2. **A defensible position** (technical or distribution moat) that survives
   incumbent + startup attack.
3. **Multiple expansion vectors** — the wedge is not the whole company; it
   opens a category.
4. **Customer pull rather than push** — install motion is bottom-up enough
   that adoption can outpace a sales team's capacity.
5. **A pricing path** — willingness to pay is measurable now or visible
   within 18 months.

Equivalent framing: this is the smallest defensible product surface from
which a *category-defining infrastructure company* can grow.

## Required attributes — every wedge candidate must satisfy

| # | Attribute | Why |
|---|---|---|
| 1 | Painful problem **today**, not "soon" | Anything depending on "when AI generates more RTL" is fragile; the wedge must work on the existing PR/edit volume already touched by AI tools (Cursor, Copilot, ChipAgents, Silimate, Verisium, Bronco, internal copilots). |
| 2 | Buyer + user clarity within one or two interviews | If we can't draw the buyer in one sentence, the wedge is fuzzy. |
| 3 | Distribution path that does NOT require enterprise sales for the first 100 users | Otherwise we're competing with Synopsys/Cadence on their own field. |
| 4 | A measurable success metric the customer believes | A number we can publish that a buyer can verify (e.g., `false_equivalent_rate`, `repair_success_rate`, `mean_time_to_root_cause`). |
| 5 | Compounding asset — every customer makes the next customer easier | E.g., labeled benchmark cohort, public eval leaderboard, MCP install base, audit trail format adoption. |
| 6 | Defensible against ChipAgents / Silimate / Bronco / Verisium / ChipStack | Not "we are also building this" — explicitly *why our position is hard to copy*. |
| 7 | A credible AI moment — "why now" must be stronger than "AI is hot" | Specific cause: e.g., "AI-generated RTL is now a meaningful share of PRs and there is no verification layer for it." |
| 8 | Real founder/repo fit | The code/contract we already have (B9-sound FEC, sv2v, B3D benchmark, eval-harness discipline) maps to the wedge naturally. |

## Disqualifiers — automatic reject

| Disqualifier | Why |
|---|---|
| Requires Stage 4 / physical-design work | CLAUDE.md §4 hard rule. We have neither code nor expertise nor moat there. |
| Requires a hosted backend before a paying contract | Adds availability dependency, kills bottom-up adoption (DEFERRED_WORK.md). |
| Requires enterprise procurement for the first 10 users | Sales cycle longer than our runway-to-prove-it window. |
| Is feature-shaped, not category-shaped | If a $20B incumbent can ship the feature in a quarter, we're not a company — we're a roadmap item. |
| Has no measurable metric the customer believes | Subjective "AI improved my workflow" claims compete with ChipAgents on their own marketing turf. |
| Defends only on "first to market" | Speed is not a moat. Defensibility must come from the audit trail, soundness contract, distribution flywheel, or data asset. |
| Requires LLM judgment as the verdict | That's exactly the failure mode B9 forbids. Any wedge whose verdict is "the LLM said it's fine" inherits the same trust problem we're built to escape. |
| Is purely an AI repair / generation play | Saturated; we don't differentiate on generation; ChipAgents/Silimate/PrimisAI/Moores Lab already populate that lane. |

## Sizing logic — how do we get to $100M+ ARR

Three pricing tiers that compound:

1. **OSS distribution (free).** Every chip engineer running the GitHub
   Action is a future buyer. Cost basis: zero. This is the funnel.

2. **Team / Pro tier ($20–200/user/mo).** Private repos, faster runners,
   benchmark dashboards, hosted artifact archive, audit trail UI.
   - 5,000 paying engineers × $100/mo = $6M/yr. Easy at 1% of OSS reach.

3. **Enterprise / Trust Layer (contract-driven, $50k–$1M/yr).** Audit /
   attestation for AI-touched IP — sold to compliance + IP-protection
   buyers at chip companies, plus to the automotive (ISO 26262) /
   aerospace (DO-254) / defense (CMMC, ITAR-adjacent) verticals.
   - 50 customers × $500k avg = $25M/yr. Plausible at year 3–4.

4. **API / MCP usage tier.** AI-EDA tools, agents, foundry-level partners
   pay for proof verdicts via API. Usage-priced.
   - The compounding play: this becomes infrastructure pricing
     (Stripe / Snowflake shape).

Total $100M+ ARR target is plausible **only if** all three tiers
materialize from the same OSS substrate.

## What makes the wedge a "platform" rather than a "tool"

A platform requires:

- A first-class **interface** other tools depend on (GitHub Action, CLI,
  MCP, Python library, REST API — all wrapping the same engine).
- A **public artifact format** (`results.json`, CEX reproducer, audit
  ledger entry) that becomes a de facto standard.
- A **benchmark substrate** (eval-harness JSON schema + canonical cohort)
  that other tools cite — even competitively.
- A **certification / attestation** layer that regulated industries
  accept as evidence.

A tool has none of these. The current wedge can grow into a platform; a
new wedge has to bake them in.

## Why incumbents cannot immediately crush us

| Incumbent | What they would have to give up to ship our wedge |
|---|---|
| Cadence (Conformal) | Their RTL-signoff seat license. Going GitHub-native + free undercuts their per-seat $50k–$500k revenue model. |
| Synopsys (Formality, VSO.ai) | Same — enterprise sales motion vs PR-native install. |
| Siemens (Questa One) | Same — and they've just spun up agentic with sales overlay. |
| ChipAgents / Silimate | Their "AI agent productivity" framing — proof-backed verdict is not what they sell. To pivot they'd have to publish soundness numbers, which their LLM-judge architecture makes painful. |
| Visibl | Their on-prem closed-source enterprise positioning. Going OSS would torpedo their sales pipeline. |

The structural answer: **the company built around proof-backed OSS
GitHub-native distribution has a position incumbents cannot copy without
giving up their existing margin pool**.

## What would make it too small or feature-like

The wedge fails the "billion-dollar" bar if **any** of the following is true:

- It only catches the trivial mutations that a careful human review
  catches anyway (then we're a linter, not a verification firewall).
- The customer base is just hobbyists / TinyTapeout / FPGA teaching —
  real-money buyers don't show up.
- The OSS adoption stalls under 1,000 active users in 12 months despite
  free / one-PR-install distribution.
- Incumbents ship a free GitHub Action with comparable soundness
  within 6 months — and we have no audit trail / no MCP / no certifying
  partnership to differentiate.
- Hardware engineers stop using AI to edit RTL (very unlikely but
  worth naming as a kill criterion).
- Regulated verticals (automotive / aerospace / defense) decide that
  AI-touched RTL isn't a thing they need attestation for — kills the
  enterprise tier.

These are the **kill criteria** explicitly tracked in
[kill_criteria.md](kill_criteria.md).
