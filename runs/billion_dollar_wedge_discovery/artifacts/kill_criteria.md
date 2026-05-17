# kill_criteria.md

Explicit conditions that trigger a re-evaluation, pivot, or shutdown.
These bind every Claude Code session, every release decision, and every
roadmap doc.

Two tiers: **hard kills** (any one triggers shutdown / rollback / pivot)
and **soft kills** (cause scope amendment, not company shutdown).

---

## Hard kills

### HK1. Published false `EQUIVALENT` on a real user repo

**Trigger.** Any reported, reproducible case where the engine returns
`EQUIVALENT` on a behavior-changing RTL change on an OSS or paying-user
repo.

**Action.**

1. Withdraw the marketplace listing per
   [OSS_RELEASE_GATES.md §Tier 3 rollback](../../../docs/OSS_RELEASE_GATES.md).
2. Public incident post in the repo README + a GitHub issue.
3. Add the case as a B-number regression test before re-release.
4. The marketplace version is pinned (e.g., `@v1.x.y` → `@v1.x.{y+1}`)
   with the fix. `@v1` does not advance until the regression test is
   in CI.
5. Treat the incident as a B-number audit (full
   [B9_FEC_SOUNDNESS_AUDIT.md](../../../docs/B9_FEC_SOUNDNESS_AUDIT.md)-
   shape audit doc).

**Why this kills.** The entire defensive lane depends on
`false_equivalent_rate = 0`. One published false EQUIVALENT is
asymmetric — recovers trust slower than it loses it.

### HK2. Adoption stall

**Trigger.** Fewer than **1,000** GitHub Action installs **OR** fewer
than **100** MCP server installs in the 12 months following the Phase 2
GA release, despite OSS distribution being free.

**Action.**

1. Re-run the validation sprint.
2. If the install-rate-per-outreach is similar to or worse than the
   first sprint, pivot to one of:
   - **Compliance-first** (Pivot 1 in
     [non_obvious_pivots.md](non_obvious_pivots.md)).
   - **HBOM-spec-first** (Pivot 11).
3. Stop investing in the marketplace push; refocus on direct
   enterprise pilots.

**Why this kills.** Bottom-up adoption is the *thesis*. Without it,
the company is enterprise-sales-only, which we are not equipped to
run as a small team.

### HK3. Incumbent ships a comparable free GitHub Action

**Trigger.** Cadence, Synopsys, or Siemens (or a well-funded AI-EDA
startup) ships a free GitHub Action with comparable soundness (i.e.,
they publish a `false_equivalent_rate = 0` on a comparable cohort) AND
we have not yet shipped MCP + leaderboard + audit-ledger differentiation.

**Action.**

1. Accelerate MCP + leaderboard + audit-ledger spec to 6-week
   delivery.
2. Engage the incumbent for partnership / acquisition discussions.
3. Pivot to the enterprise tier (Wedge L / Pivot 1 / Pivot 11).

**Why this kills.** Action-only is feature-shaped. If an incumbent
beats us to a comparable free Action, we have to compound on the
bundle's other surfaces or exit.

### HK4. Validation sprint hard fail

**Trigger.** ≥ 3 of the kill triggers in
[validation_sprint.md §"Kill triggers"](validation_sprint.md#kill-triggers)
fire simultaneously. In short:

- `interest_rate < 0.10` (fewer than 2 of 20 will install) AND
- `compliance_signal_count = 0` AND
- `AI-EDA vendor publish-score-rate = 0`.

**Action.**

1. Pause the build.
2. Re-run the sprint with a different target list (focus on regulated
   verticals; focus on FPGA / OSS chip projects).
3. If the re-run still hard-fails, pivot to one of the
   [non_obvious_pivots.md](non_obvious_pivots.md) plan-Bs or wind down.

**Why this kills.** No buyer demand = no company.

### HK5. AI-RTL adoption stalls broadly

**Trigger.** A specific external event — e.g., a major chip company
publicly announces it is rolling back AI-assisted RTL editing because
of trust failures, AND the broader AI-EDA market falls off the
investment curve, AND none of our prospective users mentions AI-edits
as a pain point in the sprint.

**Action.**

1. Reframe the wedge to cover **all RTL changes** (the proof
   primitive doesn't care who wrote the diff — humans included).
2. Re-target to compliance / regulated verticals which need proof
   regardless of author.

**Why this kills (or doesn't).** The "AI is editing RTL" trend is
load-bearing for the urgency narrative. If it reverses, urgency
weakens. But the underlying proof primitive is still useful for
human-authored RTL — so this is more "pivot" than "kill."

### HK6. Soundness contract becomes uncopyable in the legal / business sense

**Trigger.** Incumbent files a patent claim or trade-secret action
that meaningfully restricts our ability to ship the soundness
contract OR a regulatory action restricts OSS proof-tool distribution.

**Action.**

1. Legal review.
2. If contestable: defend.
3. If not: pivot to a license / API-only model.

**Why this kills (rarely).** The soundness *primitives* (Yosys + sv2v
+ iverilog) are OSS; the *contract* (B9) is a method, not a
patentable invention in most jurisdictions. Low probability but
worth naming.

---

## Soft kills

These cause **scope amendment**, not shutdown.

### SK1. OSS adoption is hobbyist-only (no paying tier converts)

**Trigger.** 5,000+ OSS Action installs but 0 paying Pro / Team /
Enterprise contracts after 12 months.

**Action.** Reframe Pro / Team / Enterprise pricing; potentially
free Pro tier permanently and monetize only via Enterprise + API.

### SK2. Enterprise interest is real but procurement cycle is too slow

**Trigger.** 5+ compliance buyer conversations underway, none signed
by Month 12.

**Action.** Slow the enterprise spend; refocus on the API / MCP
metered tier; let OSS funnel grow another 6 months before retrying
enterprise.

### SK3. MCP demand is real but Anthropic / Cursor restrict catalog growth

**Trigger.** Anthropic MCP catalog policy or Cursor MCP catalog
policy changes in ways that reduce our discoverability.

**Action.** Self-distribute the MCP server via `pip install
tapeoutai-mcp`; provide install scripts; reduce dependence on
catalogs.

### SK4. Leaderboard is rejected by AI-EDA vendors

**Trigger.** Vendors publicly disengage from being benchmarked.

**Action.** Continue scoring from publicly-available outputs anyway;
publish even when vendors decline.

### SK5. Audit-ledger format is not accepted by regulators

**Trigger.** First regulator engagement says "we won't accept this
spec because <reason>."

**Action.** Iterate the spec; engage another regulator; partner with
an audit firm (TÜV / UL / Exida) that has regulator pull.

---

## What never gets killed by anything

These commitments hold under every kill scenario:

1. **The B9 soundness contract.** Bounded BMC success NEVER implies
   forever-equivalence. Engine-side. Non-negotiable.
2. **`false_equivalent_rate = 0` on labeled cohorts.** The metric we
   publish.
3. **`UNDETERMINED` is acceptable.** No quietly upgrading to
   EQUIVALENT under any kill pressure.
4. **No published claim without a checked-in `results.json`.**
   [CLAIM_BOUNDARY_STANDARD.md](../../../docs/CLAIM_BOUNDARY_STANDARD.md).
5. **No side-effect cleanup of legacy code.** CLAUDE.md §6.
6. **No Stage 4 / physical-design work.** CLAUDE.md §4.

These are the **invariants under all uncertainty**. Anything that
would require relaxing them is the wrong move, regardless of
financial pressure.

---

## Review cadence

This document is reviewed:

- After each validation sprint.
- After each release tier (per
  [OSS_RELEASE_GATES.md](../../../docs/OSS_RELEASE_GATES.md)).
- On any incident matching HK1.
- On any first published claim by a comparable competitor (HK3
  candidate event).
- Quarterly otherwise.

The reviewer is the founder. Updates land as commits on `main` with a
short rationale paragraph; no quiet drift.

---

## See also

- [validation_sprint.md](validation_sprint.md) — pre-launch validation
  thresholds.
- [recommended_company_direction.md](recommended_company_direction.md) — the plan being validated.
- [non_obvious_pivots.md](non_obvious_pivots.md) — plan-B options.
- [docs/OSS_RELEASE_GATES.md](../../../docs/OSS_RELEASE_GATES.md) — tier rollback criteria.
- [docs/CLAIM_BOUNDARY_STANDARD.md](../../../docs/CLAIM_BOUNDARY_STANDARD.md) — what we cannot promise.
