# CATEGORY_CREATION_STRATEGY.md

**Date.** 2026-05-13.
**Status.** How TapeOut AI creates and owns the **AI Hardware Trust Layer**
category.

Derived from
[runs/billion_dollar_wedge_discovery/artifacts/category_creation_options.md](../runs/billion_dollar_wedge_discovery/artifacts/category_creation_options.md).

---

## The category in one sentence

**The AI Hardware Trust Layer is the verification infrastructure that
sits underneath every AI-EDA tool, every chip team's CI, and every
regulated chip program — proving what AI ships.**

## Why we name it

Categories without names get fought over inside larger categories. The
implicit "AI-EDA" category is where ChipAgents / Silimate / Visibl /
Bronco / Verisium / ChipStack / Moores Lab / Tattvam all play. We do
not want to compete there. We want to name a *layer* underneath that
they all depend on.

Without a name, we are "another AI-EDA company." With a name, we are
"the trust layer below AI-EDA." Different conversation, different
buyer, different defensibility.

## The naming hierarchy

| Level | Name | Audience |
|---|---|---|
| Category | **AI Hardware Trust Layer** | Investors; analysts; chip-co VPs; the AI-EDA ecosystem |
| Defensive sub-frame | **Verification Firewall** | Compliance officers; risk-conscious buyers |
| Developer sub-frame | **RTL Change Safety** | Hardware engineers (the install moment) |
| Tagline | **"We prove what AI ships."** | Marketing surfaces; demo intro |
| Brand alt for enterprise | **"The trust layer for AI-era hardware."** | Enterprise / compliance audiences |

All four levels reference the same product (the bundled wedge from
[recommended_company_direction.md](../runs/billion_dollar_wedge_discovery/artifacts/recommended_company_direction.md));
the wording shifts by audience.

## How we make the category real, in sequence

### Step 1 — Ship the wedge (Phase 2)

- GitHub Action on the marketplace.
- MCP server on the Anthropic + Cursor catalogs.
- README + three demo PRs on a public picorv32 fork.

The first proof of the category is **the install moment** working at
all. No marketing language until the install works.

### Step 2 — Publish the leaderboard (Phase 3)

- `tapeoutai.dev/leaderboard` — three named AI-RTL tools scored on
  the canonical cohort + CVDP.
- Each score is reproducible from a checked-in `results.json`.
- Methodology page links to the eval-harness skill + B9 audit chain.

The leaderboard makes the category **measurable**. Tool vendors will
either engage or be conspicuously absent.

### Step 3 — Publish the artifact spec (Phase 4)

- `tapeoutai.dev/spec/audit-ledger-v1` — signed `results.json` schema
  + canonical CEX reproducer format + commit-SHA + verdict + primitive
  + AI-tool attribution fields.
- Reference implementation in `tapeoutai/audit/`.
- First regulated buyer pilot (ISO 26262 / DO-254 / CMMC) using the
  spec.

The spec makes the category **adopt-able**. Other vendors can emit
the format (cross-compatibility) or argue for theirs.

### Step 4 — Conference presence (Phase 3+)

- DVCon (March / April) talk: "What does it mean for an AI-touched
  RTL change to be safe? A measurable standard."
- DAC (June) booth + talk: live leaderboard demo.
- FOSDEM hardware track / ORConf: bottom-up OSS narrative.
- OSDA: position with the open-source EDA community.

Conference visibility makes the category **discussable**. We let the
audit chain + leaderboard + spec do the talking.

### Step 5 — Vendor co-branding (Phase 3–5)

- "Integrated with the AI Hardware Trust Layer" badge program: any
  AI-EDA tool that publishes a soundness score on our leaderboard
  qualifies.
- Joint blog posts with the first few participating vendors.
- The badge becomes a category signal that buyers look for.

Co-branding makes the category **adopted as language** by the
ecosystem.

### Step 6 — Regulator engagement (Phase 4–6)

- Submit the audit-ledger spec to NIST / SAE / ISO TC22-SC32
  (automotive functional safety) / RTCA (DO-254) as a draft format.
- Pursue official inclusion as accepted compliance evidence for
  AI-touched IP.

Regulator engagement makes the category **load-bearing**. Once a
regulated industry references the spec, it ratchets.

### Step 7 — Standards body sponsorship (Year 2+)

- Sponsor an OASIS / Linux Foundation / Accellera working group on
  AI-touched hardware verification trust.
- Publish the spec as a formal standard.

This is the SBOM / SPDX-shape standardization play.

---

## What the category needs to feel real

A category is real when:

1. **Buyers ask for it by name.** A chip-co VP says "we need an AI
   Hardware Trust Layer" without us telling them.
2. **Vendors position into or against it.** ChipAgents publishes a
   blog: "How ChipAgents integrates with the AI Hardware Trust
   Layer."
3. **Analysts name the lane.** Gartner / Forrester / CB Insights
   publish a category map with our name on it.
4. **Investors pattern-match.** "Trust layer for AI-era hardware"
   becomes a known shape.
5. **Conference panels invite us.** DAC / DVCon / OSDA / FOSDEM panel
   slot specifically about the category.
6. **Regulators reference the spec.** A compliance guidance document
   cites our audit-ledger format.

We do not have all six on Day 0. The sequence above is designed to
get us to all six by Year 3.

---

## What kills the category

| Failure mode | Mitigation |
|---|---|
| Nobody picks up the name; we are still "another AI-EDA tool" at Year 1 | Make the bundle obvious by Day 60 (Action + MCP + Leaderboard all live). The name follows the bundle. |
| The name is too narrow and locks us out of compliance buyers | The two sub-frames (Verification Firewall + RTL Change Safety) handle this. |
| Incumbent (Cadence / Synopsys / Siemens) names a competing category first | Move first on the spec + leaderboard. Names follow whoever is first credible, not whoever announces first. |
| Tool vendors refuse to be benchmarked publicly | Score them anyway from their public outputs. If they refuse to participate, that is a public signal. |
| A frontier AI lab ships a built-in formal verifier in their agent without naming us | Joint blog post / acquisition discussion; or publish their independent score on our leaderboard. |

---

## Discipline rules (binding)

To avoid the trap of *announcing a category without backing it up*:

1. **The category name is never used in a public surface that lacks an
   underlying checked-in artifact.** No "AI Hardware Trust Layer
   announces..." without a measurable `results.json` to point at.
2. **The category name is never used to over-claim.** All claims still
   route through [CLAIM_BOUNDARY_STANDARD.md](CLAIM_BOUNDARY_STANDARD.md).
3. **The leaderboard is run on the same engine the OSS uses.** No
   private benchmark for marketing; everything is reproducible from
   the public repo.
4. **The audit-ledger spec versions explicitly.** No quiet schema
   migrations.
5. **The first vendor co-brand is genuinely opt-in.** We never label
   a tool with our badge without their written consent.

---

## See also

- [BILLION_DOLLAR_WEDGE_DISCOVERY.md](BILLION_DOLLAR_WEDGE_DISCOVERY.md)
  — top-level synthesis.
- [PIVOT_DECISION.md](PIVOT_DECISION.md)
  — diff vs prior strategy.
- [COMPETITIVE_POSITIONING.md](COMPETITIVE_POSITIONING.md)
  — defensive lane.
- [STARTUP_STRATEGY.md](STARTUP_STRATEGY.md)
  — company in one sentence (will be amended per PIVOT_DECISION.md).
- [CLAIM_BOUNDARY_STANDARD.md](CLAIM_BOUNDARY_STANDARD.md)
  — what we can and cannot say publicly.
