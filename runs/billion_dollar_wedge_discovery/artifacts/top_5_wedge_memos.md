# top_5_wedge_memos.md

Detailed memos for the top 5 wedge candidates. Each has: vision, first
product, first demo, exact user workflow, first buyer, pricing path, why
this is not just a feature, why it scales to enterprise, old code that
becomes useful, old code that is irrelevant, what must be built next,
what must be validated before building more, what would make us kill it.

The recommended direction is **Wedge 1: The bundled "AI Hardware Trust
Layer" (A + K + H)**.

---

## Wedge 1 (Recommended): A + K + H bundled — "AI Hardware Trust Layer"

**One-sentence vision.** TapeOut AI is the infrastructure layer every
AI-EDA tool and every chip team will end up depending on for "is this
RTL change actually safe?" — distributed as a GitHub Action, an MCP
server, and a public leaderboard, all wrapping the same proof-sound
FEC engine.

### First product

Three surfaces wrapping one engine, all shipped from one OSS repo:

1. **GitHub Action.** `uses: tapeoutai/check@v1` — one-PR install,
   per-module verdict, counterexample, artifact upload. (Wedge A.)
2. **MCP server.** `tapeout-verify` — exposes
   `formal_equivalence_check(gold, gate, bmc_depth?)` to Claude /
   Cursor / Codex / ChipAgents / Silimate / any AI agent that edits
   RTL. (Wedge K.)
3. **Public leaderboard.** `tapeoutai.dev/leaderboard` — continuously
   re-runs published AI-RTL benchmarks (VerilogEval, CVDP, our own)
   through our proof engine on the output of named AI-RTL tools.
   Publishes `false_equivalent_rate` per tool per cohort. (Wedge H.)

All three share the same `results.json` schema, the same engine, and
the same B9 soundness contract.

### First demo

The 5-minute demo a hardware engineer / VP / investor sees:

1. **Action demo (1 min).** On a public fork of picorv32, three open
   PRs:
   - **PR A:** rename a register in `picorv32_pcpi_div` (behavior-
     preserving). Action posts **EQUIVALENT** under `equiv_induct`,
     0.39 s.
   - **PR B:** swap MUL ↔ MULH funct3 decode (the B9 trigger). Action
     posts **UNDETERMINED** with B9 message. (Most reviewers would
     miss this as cosmetic; TapeOut refuses to call it safe.)
   - **PR C:** `||` → `&&` in `picorv32_axi_adapter`. Action posts
     **NOT_EQUIVALENT** with a counterexample reproducer.
2. **MCP demo (1 min).** Open Claude Code. Ask: "fix this race in
   `axi_adapter`". Claude proposes a patch. *Then Claude calls
   `tapeout-verify`* and either commits (if EQUIVALENT) or iterates
   (if NOT_EQUIVALENT). Demonstrates the agent loop with a
   trustworthy verdict source.
3. **Leaderboard demo (1 min).** Open
   `tapeoutai.dev/leaderboard`. Show three named AI-RTL tools' scores
   on the CVDP cohort. Show how one of them has a higher
   `false_equivalent_rate` than the others.
4. **Trust ledger preview (2 min).** Show a signed `results.json` for
   a regulated buyer (ISO 26262 compliance officer).

### Exact user workflow

```
Engineer (or AI agent) edits an RTL file.
   ↓
On `git push` → PR open:
   GitHub Action runs tapeoutai/check@v1.
   For each changed module: extract gold (base) + gate (head) →
   formal_equivalence_check(gold, gate, frontend="auto") →
   record verdict + (if NOT_EQUIVALENT) counterexample +
   upload results.json + cex/*.
   ↓
PR comment posted: per-module table + counterexample block + artifact links.
   ↓
Reviewer (human or AI) decides: merge ✓ / fix ✗ / escalate ⚠.

In parallel, AI agents (Claude/Cursor/Codex/ChipAgents):
   - Edit RTL.
   - Call `tapeout-verify` MCP tool BEFORE committing.
   - Iterate if NOT_EQUIVALENT.

In parallel, the leaderboard at tapeoutai.dev:
   - Continuously re-runs benchmarks (CVDP, VerilogEval, custom) through
     our engine on the output of named AI-RTL tools.
   - Publishes false_equivalent_rate per tool per cohort.
```

### First buyer

Three tiers, in order:

1. **OSS engineer (free).** Installs the Action. Bottom-up adoption.
2. **Team manager ($20–200/user/mo).** Wants private repos, faster
   runners, hosted artifact archive, basic team-level dashboards.
3. **Enterprise compliance buyer ($100k–$1M/yr).** Signed audit ledger,
   ISO 26262 / DO-254 attestation, custom benchmark, on-prem MCP.

The first paid customer is most likely the *team manager at a chip
startup* who used the OSS Action for 3+ months and wants to enforce
proof-gated merge for the whole team.

### Pricing path

| Tier | Price | What you get |
|---|---|---|
| OSS | $0 | GitHub Action + CLI + MCP, free on public repos |
| Pro (per-user) | $50/user/mo | Private repos, faster runners, hosted artifact archive, basic dashboard, expedited support |
| Team | $1k–$10k/mo | Multiple repos, leaderboard private benchmarks, regression intelligence |
| Enterprise | $100k–$1M/yr | Audit ledger, signed artifacts, ISO 26262 / DO-254 attestation, on-prem MCP, dedicated success |
| API/MCP usage | metered ($/call) | High-volume programmatic access for AI-EDA tool builders |

### Why this is not just a feature

Three independent reasons:

1. **It's three surfaces over one engine.** Removing any one of them
   doesn't make the other two cheaper to copy. A pure Action is a
   feature; an Action + MCP + Leaderboard, all on the same soundness
   contract and artifact format, is *infrastructure*.
2. **The artifact format is the standard play.** `results.json` +
   reproducible-rerun + signed audit-ledger entry becomes the SBOM-
   shape format for AI-touched hardware. Once it's accepted by even
   one regulated buyer, it ratchets.
3. **The leaderboard makes us the neutral oracle.** Every AI-EDA
   vendor that grows feeds our credibility (because we score them).
   Every AI agent that calls our MCP feeds our usage curve. Every PR
   that runs our Action feeds the install base. These flywheels
   compound; a feature doesn't.

### Why this scales to enterprise

The bottom-up motion buys credibility. The leaderboard buys category
ownership. The audit ledger buys compliance budget. Enterprise expansion
is *paved by the OSS adoption funnel*, not bought with a sales team.

Specifically:

- **Compliance buyer (ISO 26262, DO-254, CMMC) pays $100k–$1M/yr** for
  signed audit artifacts that they can show an auditor.
- **IP-protection / governance buyer at a chip company** pays
  $50k–$500k/yr to enforce proof-gated merge.
- **Tool-vendor licensing** (AI-EDA tool calls our MCP at scale) is
  metered API revenue.

A plausible path: 5,000 paid Pro seats × $50 = $250k/mo. 50 enterprise
contracts × $400k avg = $20M/yr. API/MCP usage = $5M/yr at scale.
Total $25M+ ARR within 3 years; $100M+ ARR by year 5–7 if the
leaderboard becomes the standard.

### Old code that becomes useful

| Old surface | How it becomes useful in this wedge |
|---|---|
| `shared/formal_equivalence.py` + tests | The engine. Untouched core. |
| `foundation/sv_converter.py` + `dialect_detector.py` | SV frontend; already in FEC blast radius. |
| `benchmarks/designs/{fsms,picorv32,ibex}` | Eval cohorts. |
| `runs/b9_*` + `runs/b3*` + `runs/b4_*` + `runs/b6_*` | Audit chain — proof of the soundness contract. |
| `.claude/skills/` + `.claude/commands/` | Process discipline; compounds contributor productivity. |
| `docs/{B9,B3,SYSTEMVERILOG_SUPPORT,FEC_FEASIBILITY_AUDIT,STARTUP_STRATEGY,ARCHITECTURE_ROADMAP}` | Audit trail; doubles as marketing. |
| `agents/stage1_healing/` prompts (downsized) | Phase 6 AI-repair seed. |
| `agents/stage2_verification/simulation_agent.py` | Phase 5 CEX-replay seed. |
| `kg/opensource_miner.py` (rewritten) | Phase 5 labeled-corpus assembly (commit walking). |

### Old code that is irrelevant

| Old surface | Why irrelevant |
|---|---|
| `dashboard.py` + `dashboard_preview.html` | Hosted dashboard not in scope. |
| `pd_kg_data.py` + `load_pd_knowledge_graph.py` + Neo4j stack | Physical design + Neo4j substrate both forbidden. |
| `agents/stage3_optimization/` + `stage4_physical/` + `timing/` | Out of scope. |
| `core/` + `orchestrator/pipeline_orchestrator.py` | Pre-pivot pipeline coupling. |
| `kg/{seeder,scraper,neo4j_loader}` | Wrong substrate. |
| `cli.py` (pre-pivot) | Replaced by `tapeoutai check`. |

These follow the matrix in
[repo_capability_inventory.csv](repo_capability_inventory.csv) and
[../../../docs/REPO_REUSE_STRATEGY.md](../../../docs/REPO_REUSE_STRATEGY.md).

### What must be built next (order)

1. **GitHub Action runner** (`tapeoutai/check@v1`) — ~2 weeks.
2. **CLI** (`tapeoutai check`) — ~1 week, after Action.
3. **MCP server** (`tapeout-verify`) — ~1 week, after CLI.
4. **Eval-harness MVP** (`make eval` → combined results.json) —
   ~2 weeks, parallel.
5. **Public README + demo PRs on picorv32 fork** — ~1 week.
6. **Marketplace listing** — ~3 days.
7. **First leaderboard run** on 3 named tools (e.g., GPT-4.1 +
   Claude Sonnet 4 + ChipAgents output) — ~1 week.

### What must be validated before building more

Before Phase 3 (CLI) → Phase 4 (audit ledger) → Phase 5 (full
leaderboard) → Phase 6 (AI repair):

| Validation gate | How to test |
|---|---|
| Real engineers will install the Action without prompting | Outreach to 20 OSS chip teams; track install-after-cold-DM rate. |
| Real AI agents will call the MCP | Talk to Claude Code / Cursor / ChipAgents users; measure MCP install rate. |
| Engineers trust the verdict enough to merge on it | Survey first 50 users: "would you merge a PR based on a green Action without rerunning manually?" Target: >60% yes after 3 weeks. |
| Tool vendors will be benchmarked publicly | Reach out to 5 AI-EDA tool vendors; ask if they'd publish a score. |
| Compliance buyers will pay for signed artifacts | Talk to 3 regulated chip-team compliance officers. |

If any of these fail, that surface gets DEFERRED, not just the
investment dialed down.

### What would make us kill it

Hard kill criteria (any one triggers a reassessment):

- <1,000 GitHub Action installs in 12 months despite free distribution.
- ≥1 reported false `EQUIVALENT` on a real user repo (rollback per
  OSS_RELEASE_GATES.md Tier 3).
- A frontier-lab agent (Claude / Cursor / Codex) ships a built-in
  formal verification primitive that obsoletes our MCP without
  citing us.
- An incumbent (Cadence / Synopsys / Siemens) ships a free GitHub
  Action with comparable soundness within 6 months of our launch
  AND we have no audit-ledger or MCP differentiation.
- After the validation sprint, fewer than 3 of 20 targeted engineers
  say they would install the Action.

Soft kill criteria (causes a pivot, not a shutdown):

- Adoption shape is small-team only and enterprise tier never
  converts → pivot to pure infra-licensing (Wedge B framing).
- Adoption shape is enterprise only and OSS doesn't take off →
  pivot to Wedge L (audit/attestation) with enterprise sales motion.

---

## Wedge 2: A alone — current wedge as written

**Vision.** TapeOut is a one-PR-to-install GitHub Action that proves
RTL change safety. That's the whole company.

**First product.** GitHub Action only.

**Pros vs Wedge 1.**

- Faster to ship.
- Easier to message ("a check").
- Lower scope risk.

**Cons vs Wedge 1.**

- Easier to copy (just an Action + markdown).
- No compounding flywheel (no MCP, no leaderboard).
- Sub-billion-dollar ceiling unless the audit/enterprise tier
  appears organically.
- The "AI-EDA Trust Layer" category does not get named.

**Verdict.** **Continue as the wedge, but bundle K + H from Day 30.**
The MCP server adds little marginal cost (a thin wrapper over the
same engine) and the leaderboard is a publication, not new code. Not
shipping both is leaving the category-creation opportunity on the
table.

---

## Wedge 3: B framing — "Independent verification firewall"

**Vision.** Same engine, repositioned as the third-party oracle every
AI-EDA tool calls.

**First product.** API at `verify.tapeoutai.dev` + MCP + scoreboard.

**Pros.**

- Sharper enterprise / risk-conscious positioning.
- Direct integration story for AI-EDA tool vendors.

**Cons.**

- Without the GitHub Action funnel, top-down distribution.
- AI-EDA vendors may resist being "firewalled" by a third party.

**Verdict.** **Use as defensive positioning frame, not primary
category.** Sell the same engine to chip-co compliance buyers using
the firewall framing. To AI-EDA vendors, sell the same engine as the
"trusted verification primitive you can call." The product is the
same; the wording shifts by buyer.

---

## Wedge 4: H alone — "AI-RTL trust leaderboard"

**Vision.** A public, neutral, continuously-updated leaderboard that
prices every AI-EDA tool against every other AI-EDA tool using our
proof engine.

**First product.** `tapeoutai.dev/leaderboard` with 5 named AI-RTL
tools scored.

**Pros.**

- Category-defining play. Could become "MLPerf for AI hardware."
- High signal; cheap to maintain once the harness is built.

**Cons.**

- No direct revenue path until enterprise / vendor-placement tier.
- Requires the engine + eval harness to be stable first.
- Tool vendors may push back on being scored.

**Verdict.** **Phase 2–3 amplifier of Wedge 1, not standalone.** Ship
after the Action lands and starts having real install signal.

---

## Wedge 5: L — "Enterprise audit / attestation"

**Vision.** A signed proof-ledger every regulated chip program (ISO
26262, DO-254, CMMC) accepts as evidence that AI-touched RTL was
verified.

**First product.** Signed `results.json` + immutable archive + audit UI.

**Pros.**

- Real budget (compliance is a real line item).
- Strong defensibility (audit trail compounds).

**Cons.**

- Enterprise procurement is slow.
- Requires the OSS install funnel to provide pull, otherwise we're
  selling top-down against incumbents who already own these accounts.

**Verdict.** **Phase 3+ expansion of Wedge 1, not standalone.** First
contract drives auth/SSO/RBAC build per
[../../../docs/OSS_RELEASE_GATES.md](../../../docs/OSS_RELEASE_GATES.md).

---

## Convergent recommendation

The five memos above converge on the same answer:

**Wedge 1 is the company.** Wedges 2–5 are framings, sequencing, and
expansion vectors of Wedge 1. The decision is not "which one of these
to pick" but "in what order to ship them inside Wedge 1."

The order:

1. **Now → Day 60.** Ship the GitHub Action (A) + CLI + MCP
   (K, thin) + eval harness MVP. (Phase 2 + 3 + 5 MVP.)
2. **Day 60 → Day 120.** Publish the first leaderboard run (H seed).
3. **Day 120 → Day 240.** Phase 4 audit-ledger spec; first regulated
   buyer pilot (L seed).
4. **Day 240+.** Phase 6 AI repair (G); Phase 8 workflow memory (F).

See [recommended_company_direction.md](recommended_company_direction.md)
for the day-by-day plan.
