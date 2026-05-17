# BILLION_DOLLAR_WEDGE_DISCOVERY.md

**Date.** 2026-05-13.
**Task.** [runs/billion_dollar_wedge_discovery/](../runs/billion_dollar_wedge_discovery/).
**Status.** Recommended direction; supersedes the implicit
"Action-only" framing of [STARTUP_STRATEGY.md](STARTUP_STRATEGY.md)
without invalidating it.

This document is the top-level synthesis of a brutally honest
billion-dollar-wedge audit. It does not default to defending the
current wedge.

---

## TL;DR

1. **The current wedge survives.** "Proof-backed RTL PR review GitHub
   Action" is the right *distribution wedge* — bottom-up, OSS,
   GitHub-native, defensible by the B9 soundness contract.
2. **But it is incomplete as a company.** Action-only is feature-shaped;
   it leaves three compounding flywheels on the table: **MCP** (AI-agent
   integration), **leaderboard** (category credibility), and **audit
   ledger** (enterprise / compliance expansion).
3. **The recommended company is the bundle.** Ship A (GitHub Action) +
   K (MCP server) + H (public leaderboard) from Day 0; add L
   (signed-artifact / audit ledger) at Phase 3+.
4. **The category name is "AI Hardware Trust Layer."** Tagline:
   **"We prove what AI ships."** Defensive sub-frame: "Verification
   Firewall." Developer sub-frame: "RTL Change Safety."
5. **No pivot is recommended.** The strongest non-obvious adjacent
   wedge (HBOM / SLSA-for-hardware spec) embeds into the bundle, it is
   not a substitute.

The detailed reasoning is in
[runs/billion_dollar_wedge_discovery/artifacts/](../runs/billion_dollar_wedge_discovery/artifacts/).
The actionable next steps are in
[PIVOT_DECISION.md](PIVOT_DECISION.md).

---

## What this audit produced

| Question | File |
|---|---|
| What does "billion-dollar wedge" mean for us? | [billion_dollar_wedge_criteria.md](../runs/billion_dollar_wedge_discovery/artifacts/billion_dollar_wedge_criteria.md) |
| What's in the repo and what helps the wedge? | [repo_capability_inventory.csv](../runs/billion_dollar_wedge_discovery/artifacts/repo_capability_inventory.csv) |
| Who are we up against and where are the gaps? | [research_notes.md](../runs/billion_dollar_wedge_discovery/artifacts/research_notes.md) + [competitor_overlap_matrix.csv](../runs/billion_dollar_wedge_discovery/artifacts/competitor_overlap_matrix.csv) + [white_space_map.md](../runs/billion_dollar_wedge_discovery/artifacts/white_space_map.md) |
| What are all the candidate wedges? | [wedge_candidates.md](../runs/billion_dollar_wedge_discovery/artifacts/wedge_candidates.md) (24 candidates A–W) |
| Which wedges score best? | [wedge_scorecard.csv](../runs/billion_dollar_wedge_discovery/artifacts/wedge_scorecard.csv) + [ranked_wedges.csv](../runs/billion_dollar_wedge_discovery/artifacts/ranked_wedges.csv) |
| What category can we name and own? | [category_creation_options.md](../runs/billion_dollar_wedge_discovery/artifacts/category_creation_options.md) → [CATEGORY_CREATION_STRATEGY.md](CATEGORY_CREATION_STRATEGY.md) |
| What does the top-5 detail look like? | [top_5_wedge_memos.md](../runs/billion_dollar_wedge_discovery/artifacts/top_5_wedge_memos.md) |
| Does the current wedge survive? | [current_wedge_verdict.md](../runs/billion_dollar_wedge_discovery/artifacts/current_wedge_verdict.md) |
| What does the company become if everything works? | [one_of_one_company_memo.md](../runs/billion_dollar_wedge_discovery/artifacts/one_of_one_company_memo.md) |
| Best use of legacy KG/RAG? | [kg_rag_wedge_strategy.md](../runs/billion_dollar_wedge_discovery/artifacts/kg_rag_wedge_strategy.md) |
| Best use of legacy agents? | [agent_wedge_strategy.md](../runs/billion_dollar_wedge_discovery/artifacts/agent_wedge_strategy.md) |
| API / MCP strategy? | [api_mcp_strategy.md](../runs/billion_dollar_wedge_discovery/artifacts/api_mcp_strategy.md) |
| Non-obvious adjacent pivots? | [non_obvious_pivots.md](../runs/billion_dollar_wedge_discovery/artifacts/non_obvious_pivots.md) |
| Recommended final direction? | [recommended_company_direction.md](../runs/billion_dollar_wedge_discovery/artifacts/recommended_company_direction.md) |
| 7-day validation sprint? | [validation_sprint.md](../runs/billion_dollar_wedge_discovery/artifacts/validation_sprint.md) |
| What would make us kill it? | [kill_criteria.md](../runs/billion_dollar_wedge_discovery/artifacts/kill_criteria.md) |

---

## The final-summary 12 questions

### 1. Is the current wedge still viable?

**Yes**, but only as the *distribution wedge*, not the *whole company*.
A 1-PR GitHub Action wrapping the FEC engine remains correct; it just
isn't enough on its own. See
[current_wedge_verdict.md](../runs/billion_dollar_wedge_discovery/artifacts/current_wedge_verdict.md).

### 2. What is the strongest billion-dollar wedge?

**The bundled A + K + H wedge:** the same FEC engine shipped as three
surfaces — **GitHub Action** (install motion), **MCP server** (AI-agent
integration), and **public leaderboard** (category credibility) — with
the **signed-artifact audit ledger** (Wedge L) added at Phase 3+. See
[recommended_company_direction.md](../runs/billion_dollar_wedge_discovery/artifacts/recommended_company_direction.md).

### 3. What is the category name?

**"AI Hardware Trust Layer."** Defensive sub-frame: "Verification
Firewall." Developer sub-frame: "RTL Change Safety." Tagline preserved:
**"We prove what AI ships."** See
[CATEGORY_CREATION_STRATEGY.md](CATEGORY_CREATION_STRATEGY.md).

### 4. What makes us different from ChipAgents / Silimate / Bronco / Tattvam / Visibl / etc.?

We do not compete with them on **AI-EDA productivity**. We are the **layer
underneath** every AI-EDA tool: the trusted, measurable, neutral oracle
that returns proof verdicts on RTL changes. Specifically:

- **vs ChipAgents / Silimate / Moores Lab.** They generate; we verify.
  Our soundness is measurable (`false_equivalent_rate = 0`); theirs is
  implicit (LLM judge).
- **vs Bronco / Verisium / ChipStack.** They consume simulation
  outputs; we consume RTL diffs and emit proofs. Different layer of
  the stack — possible integration, not competition.
- **vs Visibl.** Closest direct competitor. Differences: we are OSS +
  GitHub-native + proof-backed; they are on-prem + closed + drift-
  catching workflow.
- **vs Cadence / Synopsys / Siemens.** They cannot ship a free
  GitHub-native Action without cannibalizing their seat licenses; we
  are bottom-up by design.
- **vs MCP4EDA (research) and existing EDA Tools MCP listings.** They
  wrap synthesis / simulation / waveform; we are the **only**
  proof-grade MCP server.

See [COMPETITIVE_POSITIONING.md](COMPETITIVE_POSITIONING.md).

### 5. What old code matters?

- `shared/formal_equivalence.py` — engine core (UNTOUCHED).
- `tests/unit/test_formal_equivalence.py` + integration tests — regression suite.
- `foundation/sv_converter.py` + `dialect_detector.py` — SV frontend.
- `benchmarks/designs/{fsms,picorv32,ibex}` — eval cohorts.
- `runs/b9_*` + `runs/b3*` + `runs/b4_*` + `runs/b6_*` — audit chain.
- `.claude/skills/` + `.claude/commands/` — process discipline.
- `scripts/{validate_task_artifacts,package_task_artifacts,create_task_skeleton,task_status,check_forbidden_files,extract_changed_files}.py` — task lifecycle.
- `docs/{TESTING_RULES,B9_FEC_SOUNDNESS_AUDIT,B3_SYSTEMVERILOG_AUDIT,SYSTEMVERILOG_SUPPORT,STARTUP_STRATEGY,ARCHITECTURE_ROADMAP,EXECUTION_ROADMAP,SCALING_OPERATING_MODEL,OSS_RELEASE_GATES,CLAIM_BOUNDARY_STANDARD}.md` — audit + strategy spine.

Full matrix in
[repo_capability_inventory.csv](../runs/billion_dollar_wedge_discovery/artifacts/repo_capability_inventory.csv)
and reuse plan in [REPO_REUSE_STRATEGY.md](REPO_REUSE_STRATEGY.md).

### 6. What old code should be ignored?

- All Stage 4 / physical / timing agents (`agents/stage4_physical/`,
  `agents/timing/`) — DELETE_LATER.
- KG / Neo4j / scraped knowledge data (`kg/{seeder,scraper,neo4j_loader}`,
  `pd_kg_data.py`, `load_pd_knowledge_graph.py`, `utils/neo4j_client.py`,
  `data/knowledge/`) — DELETE_LATER.
- Pre-pivot pipeline (`core/`, `orchestrator/`, most of `foundation/`,
  `cli.py`, `main.py`, `report_generator.py`, `run_tests.py`,
  `verify_pipeline.py`, `dashboard.py`) — DEFER (or DEFER_AND_REPLACE for
  `cli.py`).
- Build cache (`parser.out`, `parsetab.py`), empty marker files
  (`_762_:` etc.), junk (`backups/`, `golden_tests/`, `test_suite/`,
  `test_output/`, `outputs/`, `output/`, `Extra/`) — DELETE_LATER.

All cleanup is bundled into the Phase 2 GA + 1 cleanup PR per CLAUDE.md
§6 (no side-effect cleanup). See [REPO_REUSE_STRATEGY.md](REPO_REUSE_STRATEGY.md).

### 7. Where do KG / RAG and agents fit?

- **KG / RAG.** Not in MVP. Phase 4–5 as local CEX-shape retrieval;
  Phase 8 as cross-PR workflow memory. Substrate is content-addressed
  Git/SQLite — not Neo4j. See
  [kg_rag_wedge_strategy.md](../runs/billion_dollar_wedge_discovery/artifacts/kg_rag_wedge_strategy.md).
- **Agents.** Maximum three across the company. Phase 6 (AI repair),
  Phase 4 (CEX explainer), Phase 3+ (onboarding). All scoped to one
  contract, all gated by the engine. See
  [agent_wedge_strategy.md](../runs/billion_dollar_wedge_discovery/artifacts/agent_wedge_strategy.md).

### 8. Is API / MCP important?

**Yes — bigger than the current strategy says.** MCP-as-tool-server
(distinct from agent-orchestration-platform) belongs in Phase 2 scope,
not Phase 6+. The MCP server is a single-tool wrapper (`fec_check`)
over the same engine; the marginal effort is small; the strategic
differentiation is large because **no commercial proof-grade MCP server
exists today**. See
[api_mcp_strategy.md](../runs/billion_dollar_wedge_discovery/artifacts/api_mcp_strategy.md)
and [PIVOT_DECISION.md](PIVOT_DECISION.md) for the
amendment to DEFERRED_WORK.md.

### 9. What is the exact 7-day validation sprint?

See
[validation_sprint.md](../runs/billion_dollar_wedge_discovery/artifacts/validation_sprint.md).
Summary:

- **Day 1–3.** Outreach to 20 target users across chip startups,
  scaleups, OSS chip teams, AI-EDA tool vendors, FPGA teams, and
  compliance buyers.
- **Day 4–5.** 30-min discovery interviews on AI-RTL adoption, current
  review pain, install willingness, pricing sensitivity.
- **Day 6.** Pilot install of the Action skeleton on a fixture repo for
  any user who signed up.
- **Day 7.** Synthesize results; decide continue / pivot / kill against
  the thresholds in [kill_criteria.md](../runs/billion_dollar_wedge_discovery/artifacts/kill_criteria.md).

### 10. What is the exact 14-day build plan?

Per
[recommended_company_direction.md §"14-day plan"](../runs/billion_dollar_wedge_discovery/artifacts/recommended_company_direction.md):

1. Run the validation sprint (Days 1–7, parallel to build).
2. MCP server prototype — `tapeout-verify` with one tool `fec_check`.
3. GitHub Action skeleton — `action.yml` + runner + PR comment.
4. Eval-harness MVP scaffolding — `make eval` + combined `results.json`.
5. No edits to `shared/formal_equivalence.py` or its tests during this
   window; engine is stable.

### 11. What are the kill criteria?

Hard kills (any one triggers rollback / shutdown / pivot):

- ≥1 published false `EQUIVALENT` on a real user repo.
- <1,000 OSS installs in 12 months despite free distribution.
- Incumbent ships a free GitHub Action with comparable soundness AND
  we have no MCP / leaderboard / audit-ledger differentiation.
- Validation sprint: <3 of 20 engineers express interest in installing.
- Validation sprint: zero of 5 AI-EDA vendors agree to be benchmarked.
- Validation sprint: zero of 3 compliance buyers sign intent letters
  for the audit tier.

Soft kills (cause a pivot, not shutdown) are in
[kill_criteria.md](../runs/billion_dollar_wedge_discovery/artifacts/kill_criteria.md).

### 12. What should we stop doing immediately?

- **Stop treating MCP as "deferred."** Amend
  [DEFERRED_WORK.md](DEFERRED_WORK.md) to distinguish MCP-as-tool-server
  (in scope) from agent-orchestration-platform (still deferred).
- **Stop framing the wedge as Action-only.** The wedge is Action + CLI
  + MCP + leaderboard, all wrapping the same engine.
- **Stop deferring the category name.** Position as "AI Hardware Trust
  Layer" in every external surface from Day 30.
- **Stop assuming the OSS funnel alone gets us to a billion.** Begin
  seeding the compliance / audit-ledger conversation in parallel with
  the OSS launch (intent-letter prospecting during validation sprint).

---

## Critical notes

- **Not reassuring.** This audit considered pivots and concluded the
  current direction is correct *with amendments*. The amendments are
  non-trivial (MCP into Phase 2; leaderboard into Phase 3; category
  name change).
- **Not sentimental.** The legacy pre-pivot codebase (agents,
  orchestrator, KG, dashboard, Neo4j) is reduced to ~700 LoC of
  salvaged shapes; the rest is parked or DELETE_LATER.
- **Not pre-clean.** No `kg/` or `agents/stage4_*` removal happens as
  a side effect of this audit — all retirement is bundled into the
  Phase 2 GA + 1 cleanup PR per CLAUDE.md §6.
- **Not Action-defaulted.** The recommended wedge is the bundle, not
  the Action alone.
- **Not broad-platform.** The bundle is **three surfaces over one
  engine**, not a multi-product AI-EDA platform.
- **Not enterprise-first.** OSS distribution drives the funnel;
  enterprise is the Phase 3+ expansion.
- **Not over-claiming.** All numbers in this document are framed as
  targets / hypotheses, not as measured outcomes. The validation
  sprint is the first measurement.

The strongest billion-dollar company TapeOut AI can become is the
**AI Hardware Trust Layer** — and the wedge to get there is the
bundled GitHub Action + MCP server + public leaderboard, *built on
the same B9-sound FEC engine we already have*.
