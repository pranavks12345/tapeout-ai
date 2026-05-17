# recommended_company_direction.md

The single recommended direction for TapeOut AI, derived from
[top_5_wedge_memos.md](top_5_wedge_memos.md),
[one_of_one_company_memo.md](one_of_one_company_memo.md), and
[current_wedge_verdict.md](current_wedge_verdict.md).

## Direction (in one line)

**Continue the proof-backed PR review wedge AND bundle an MCP server + a
public AI-RTL leaderboard with it from Day 0. Position as "AI Hardware
Trust Layer."**

## Company one-liner

**TapeOut AI is the AI Hardware Trust Layer — proof-backed verification
infrastructure for AI-era hardware development, distributed as a GitHub
Action, an MCP server, and a public leaderboard.**

## Category

**AI Hardware Trust Layer.** Tagline: **"We prove what AI ships."**
Defensive sub-frame: "Verification Firewall." Developer sub-frame: "RTL
Change Safety."

## Exact first product

| Surface | What it is | Status today |
|---|---|---|
| **GitHub Action** (`tapeoutai/check@v1`) | One-PR-install Action that returns per-module `EQUIVALENT` / `NOT_EQUIVALENT` / `UNDETERMINED` with counterexample + artifact. | Engine ready (B9/B3D shipped). Action runner not built. |
| **CLI** (`tapeoutai check`) | Same engine, local + non-GitHub CI. | Not built (legacy `cli.py` to be replaced). |
| **MCP server** (`tapeout-verify`) | Single MCP tool `fec_check(gold, gate, ...)` for Claude / Cursor / Codex / ChipAgents / Silimate / Verisium agents. | Not built. |
| **Eval harness MVP** (`make eval`) | Canonical FSM + picorv32 + B3D cohorts → combined `results.json`. | Not built; cohorts ready. |
| **Public leaderboard** (`tapeoutai.dev/leaderboard`) | First-page scores for 3–5 named AI-RTL tools on the canonical cohort. | Not built; data path is "publish results.json artifacts to a static site." |

All five surfaces wrap the same `formal_equivalence.py` engine. The
marginal cost of MCP + leaderboard *on top of* the Action is small.

## Exact first demo

The 5-minute demo from
[top_5_wedge_memos.md §"First demo"](top_5_wedge_memos.md#first-demo):

1. Three open PRs on a public picorv32 fork (EQUIVALENT, UNDETERMINED-on-B9-trigger, NOT_EQUIVALENT).
2. Claude Code in a Cursor pane editing RTL with `tapeout-verify` MCP call in the loop.
3. The leaderboard at `tapeoutai.dev/leaderboard` showing three named AI-RTL tools' soundness scores.
4. (For enterprise audience) A signed `results.json` viewer.

Recorded, posted on Hacker News + the OSS chip community channels.

## Exact first user

A single hardware engineer at an OSS or internal Verilog/SV repo who is
using Claude Code / Cursor / Copilot / ChipAgents / Silimate / Verisium
to edit RTL and is already nervous about reviewing AI-generated diffs.

Validation-sprint persona profile in
[validation_sprint.md](validation_sprint.md).

## Exact first buyer

Three buyer profiles, in funnel order:

1. **OSS engineer.** Free. Installs the Action. Becomes the funnel.
2. **Team manager at a chip startup or scaleup.** $50/user/mo (Pro)
   or $1k–$10k/mo (Team). Wants private repos + dashboards + faster runners.
3. **Compliance buyer at a regulated chip program** (automotive ISO 26262,
   aerospace DO-254, defense CMMC). $100k–$1M/yr (Enterprise). Wants
   signed audit artifacts + on-prem MCP.

## 14-day plan (Day 1–14)

1. **Validation sprint** (per [validation_sprint.md](validation_sprint.md)).
2. **MCP server prototype** — single-file Python; one tool `fec_check`;
   tested with Claude Code locally.
3. **GitHub Action skeleton** — `action.yml` + runner Python script
   that calls the engine; minimal PR comment template.
4. **Eval harness MVP scaffolding** — `make eval` target; emits
   combined `results.json` from FSM + picorv32 + B3D cohorts.

Files allowed (per CLAUDE.md hard rules + parallel workflow):

- `cli/` (new dir) or `tapeoutai/` (new package) — for MCP server + new
  CLI.
- `action/` (new dir) — for `action.yml` + runner.
- `runs/` — per-task evidence.
- `docs/` — README placeholder + amended STARTUP_STRATEGY + amended
  DEFERRED_WORK.

NOT allowed:

- Editing `shared/formal_equivalence.py` (engine is stable; do not
  destabilize during MVP).
- Editing `tests/unit/test_formal_equivalence.py` (regression suite is
  load-bearing).

## 30-day plan (Day 15–30)

5. **Action MVP shipped.** Tested on a public picorv32 fork. Three
   demo PRs work.
6. **MCP server v1.** Published to Anthropic + Cursor MCP catalogs.
7. **First 10 OSS users** via validation-sprint outreach.
8. **Public README** with the install YAML + bounded claim language
   per [CLAIM_BOUNDARY_STANDARD.md](../../../docs/CLAIM_BOUNDARY_STANDARD.md).
9. **Marketplace listing draft.**

## 90-day plan (Day 31–90)

10. **GitHub Marketplace v1.**
11. **CLI v1.** Same engine, byte-identical `results.json`.
12. **Eval-harness CI gate** in our own repo (Phase 5 T7).
13. **First leaderboard publication** — 3–5 named AI-RTL tools scored
    on CVDP + our canonical cohort.
14. **First 100 OSS users.** Bug reports → B3F+ planning.
15. **First Pro tier signup** if validation sprint pricing held.
16. **Amend the docs (KG/RAG, agents, MCP, scaling, OSS-release-gates)
    based on real adoption data.**

## 1-year vision

By Day 365:

- ~5,000 GitHub Action installs.
- MCP server installed by at least one frontier-lab AI tool (Claude,
  Cursor, or an AI-EDA tool).
- 3–5 AI-RTL tools on the public leaderboard.
- 10–20 paying Pro / Team customers.
- 1–2 enterprise pilots underway (compliance / regulated).
- B-number audit chain at B12+; cohort grown to 60+ mutations.
- One incident-survival story (≥1 reported false EQUIVALENT
  reproduced, fixed, regression-tested, shipped).
- One named DAC / DVCon talk slot.

## What to build

In order:

1. GitHub Action runner + PR comment template + artifact upload.
2. CLI (`tapeoutai check`) — pip-installable wrapper.
3. MCP server (`tapeout-verify`) — single tool `fec_check`.
4. Eval harness MVP (`make eval`) — combined `results.json`.
5. Public README + three demo PRs on picorv32 fork.
6. Marketplace listing.
7. CEX quality fix (Phase 4 down-payment).
8. Public leaderboard at `tapeoutai.dev/leaderboard`.
9. Signed `results.json` artifact + audit-ledger spec (Phase 4+).
10. AI repair loop (Phase 6) — only after Phase 5 eval harness is stable.

## What to stop building

Continue stopping (no change vs current DEFERRED_WORK.md):

- Stage 4 / physical design.
- Hosted dashboard (until Phase 4+ enterprise tier pulls it).
- Knowledge-graph / Neo4j stack.
- Multi-agent orchestration platform.
- Custom on-prem deployments (until contract-driven).

What's *newly* off the stop-list:

- **MCP-as-tool-server is NOT deferred.** Amend DEFERRED_WORK.md to
  distinguish MCP-as-tool-server (in scope) from agent-orchestration-
  platform (still deferred). See
  [api_mcp_strategy.md](api_mcp_strategy.md).

## What old code to reuse

| Old surface | Reuse plan |
|---|---|
| `shared/formal_equivalence.py` + tests | UNTOUCHED. Engine core. |
| `foundation/sv_converter.py` + `dialect_detector.py` | Already in FEC blast radius. KEEP. |
| `benchmarks/designs/{fsms,picorv32,ibex}` | Eval cohorts. KEEP. |
| `runs/b3*` + `runs/b9_*` + `runs/b4_*` + `runs/b6_*` | Audit chain. KEEP. |
| `.claude/skills/` + `.claude/commands/` | Process discipline. KEEP. |
| `agents/stage1_healing/{healer,verifier}` prompts | Salvage ~200 LoC of prompts for Phase 6 AI-repair. |
| `agents/stage2_verification/{simulation,testbench}_agent.py` | Salvage ~100 LoC of subprocess plumbing for Phase 5 CEX-replay. |
| `kg/opensource_miner.py` | Salvage commit-walk + classification shape for Phase 5 labeled-corpus assembly; rewrite store (no Neo4j). |
| `kg/auto_updater.py` | Salvage proof-verified-pair-store shape for Phase 8 workflow memory; rewrite store. |

## What old code to delete/defer

| Old surface | Action |
|---|---|
| `agents/stage4_physical/` + `agents/timing/` + `agents/support/` | DELETE in Phase 2 GA + 1 cleanup PR. |
| `dashboard.py` + `dashboard_preview.html` | DEFER (no extension; do not delete sentiment yet). |
| `kg/{seeder,scraper,neo4j_loader}` | DELETE in Phase 2 GA + 1 cleanup PR. |
| `pd_kg_data.py` + `load_pd_knowledge_graph.py` | DELETE in Phase 2 GA + 1 cleanup PR. |
| `utils/neo4j_client.py` + `test_neo4j.py` | DELETE in Phase 2 GA + 1 cleanup PR. |
| `cli.py` (pre-pivot) | DEFER_AND_REPLACE by new `tapeoutai check`. |
| `main.py` | DELETE in cleanup PR. |
| `report_generator.py` + `run_tests.py` + `verify_pipeline.py` | DEFER. |
| `core/` + `orchestrator/` (mostly) | DEFER. |
| `data/knowledge/scraped_knowledge_golden/` | MOVE OFF-REPO or DELETE in cleanup PR. |
| `_762_:` + `_771_:` + `_812_:` + `_816_:` + empty README.md | DELETE in cleanup PR (junk). |
| `parser.out` + `parsetab.py` | DELETE in cleanup PR (build cache; should never be committed). |
| `backups/stage1_originals/` + `golden_tests/` + `test_suite/` + `test_output/` + `output/` + `outputs/` + `Extra/` | DEFER or DELETE in cleanup PR (case-by-case grep for usage). |

The Phase 2 GA + 1 cleanup PR is a single explicit commit per cohesive
group, each green on the full test suite, with grep evidence of zero
use. Per CLAUDE.md §6 — no side-effect cleanup.

## Validation plan

Detailed in [validation_sprint.md](validation_sprint.md). Summary:

- 7-day sprint.
- 20 target users from chip / FPGA / AI-EDA / regulated verticals.
- Discovery interviews + install pilots.
- Pass/fail thresholds (≥3 of 20 install the Action; ≥1 of 5 AI-EDA
  vendors agrees to leaderboard placement; ≥1 of 3 compliance buyers
  signs intent letter).
- Pivot triggers vs continuation triggers.

## Kill criteria

In [kill_criteria.md](kill_criteria.md). Hard kills:

- ≥1 published false `EQUIVALENT` on a real user repo (rollback per
  OSS_RELEASE_GATES.md Tier 3).
- <1,000 OSS installs in 12 months despite free distribution.
- Incumbent ships a free GitHub Action with comparable soundness AND
  we have no MCP / leaderboard / audit-ledger differentiation.

## Biggest unknowns

1. Exact AI-RTL adoption fraction at our first-100 users — drives
   urgency.
2. Whether AI-EDA tool vendors will agree to be benchmarked publicly.
3. Whether compliance buyers will accept signed `results.json` as
   audit evidence.
4. Whether the MCP-as-distribution channel actually pulls Claude /
   Cursor users in volume.
5. SV coverage outside the ibex_alu cohort.
6. Whether the picorv32_regs__B (memory abstraction) case can ever
   close — pulls future eval-set rates.

Each unknown has at least one validation-sprint question targeting it.

## Why this can be billion-dollar scale

Three independent paths to scale, each plausible:

1. **The OSS funnel scales linearly with engineer adoption** (Pro / Team
   tier at $50–$10k/mo).
2. **The MCP install base scales linearly with agent ecosystem growth**
   (metered API).
3. **The audit / attestation layer scales as regulated industries
   start requiring evidence for AI-touched IP** (enterprise $100k–$1M/yr).

If any *one* of these reaches scale, the company is $50M+ ARR. If all
three compound, $100M+ is realistic by Year 5–7 and $250M+ by Year 7–10.

The category (AI Hardware Trust Layer) is large enough that even a
single-digit market share is a billion-dollar company.

## See also

- [docs/BILLION_DOLLAR_WEDGE_DISCOVERY.md](../../../docs/BILLION_DOLLAR_WEDGE_DISCOVERY.md) — top-level synthesis.
- [docs/PIVOT_DECISION.md](../../../docs/PIVOT_DECISION.md) — what changes vs current STARTUP_STRATEGY.md.
- [docs/REPO_REUSE_STRATEGY.md](../../../docs/REPO_REUSE_STRATEGY.md) — old code reuse contract.
- [docs/COMPETITIVE_POSITIONING.md](../../../docs/COMPETITIVE_POSITIONING.md) — defensive lane.
- [docs/CATEGORY_CREATION_STRATEGY.md](../../../docs/CATEGORY_CREATION_STRATEGY.md) — category naming + roll-out.
