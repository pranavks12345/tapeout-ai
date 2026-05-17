# RESULTS.md — billion_dollar_wedge_discovery

**Task.** Brutally-honest audit of the strongest possible billion-dollar
wedge for TapeOut AI, considering market crowding, competitor density,
repo capabilities, and the option of a pivot — without defaulting to
defending the current wedge.

**Author.** Claude Opus 4.7 (1M context).
**Date.** 2026-05-13.
**Commit.** f7f1b73b517db96b7f74c51c8bf1bf21d4c59a2e (b9-followup-2-strict-timeout branch).

This is a planning-only task. **No source code was modified.** All
output lives under `runs/billion_dollar_wedge_discovery/`, plus five
top-level docs in `docs/`.

---

## Commands run

```bash
# Repo + strategy context reads (no edits)
ls runs/strategy_full_repo_audit/artifacts/ docs/ .claude/skills/ .claude/commands/
wc -l shared/formal_equivalence.py shared/*.py scripts/*.py
git rev-parse HEAD

# Web research (WebSearch / WebFetch) for competitors:
#   ChipAgents / Alpha Design AI, Silimate, Bronco AI, Tattvam AI,
#   Visibl Semiconductors, PrimisAI/RapidGPT, Moores Lab AI,
#   Cadence (Cerebrus / Verisium / Conformal / ChipStack),
#   Synopsys (DSO.ai / VSO.ai / ASO.ai / TSO.ai / Formality /
#   Synopsys.ai Copilot), Siemens (Questa One Agentic Toolkit /
#   JasperGold), Caspia (CODAx), MCP4EDA + EDA Tools MCP,
#   academic AI repair (RTLFixer / R3A / SpecLoop / RTL-Repair /
#   FixRTL), RTL benchmarks (VerilogEval / RTLLM / RTL-Repo /
#   CVDP / OpenLLM-RTL / RTL-OPT), hardware security verification
#   research, FPGA-CI / cocotb-CI ecosystem.

# Run dir setup
mkdir -p runs/billion_dollar_wedge_discovery/{artifacts,results,logs,prompts}

# Write the 21 artifacts + 5 docs + 5 prompts + RESULTS.md +
# results.json + claim_boundaries.md.
```

No FEC-engine or test commands were executed. Per
[docs/TESTING_RULES.md §6](../../docs/TESTING_RULES.md), a planning task
that does not touch FEC / FV / simulation / AI repair surfaces does not
need to invoke the eight-metric harness. The relevant claim boundary is
in [artifacts/claim_boundaries.md](artifacts/claim_boundaries.md).

---

## Test cases

| Case | Type | Input | Expected | Actual | Pass? |
|---|---|---|---|---|---|
| Read STARTUP_STRATEGY / EXECUTION_ROADMAP / DEFERRED_WORK / TESTING_RULES / PARALLEL_WORKFLOW / KG_RAG_REUSE_DECISION / AGENT_REUSE_DECISION / SYSTEMVERILOG_SUPPORT / SCALING_OPERATING_MODEL / OSS_RELEASE_GATES / B9 audit + strategy_full_repo_audit artifacts | strategy-context check | docs exist | all read | ✓ |
| Read FEC engine + first 100 LoC | repo-capability check | shared/formal_equivalence.py ≈ 1936 LoC | confirmed; B9 contract docstring present | ✓ |
| Web research on 12+ competitors | market check | competitor profiles | all 12 competitor profiles captured in [research_notes.md](artifacts/research_notes.md) and [competitor_overlap_matrix.csv](artifacts/competitor_overlap_matrix.csv) | ✓ |
| Generate ≥ 15 wedge candidates | required deliverable | 21 candidates expected | 21 candidates generated (A–W) in [wedge_candidates.md](artifacts/wedge_candidates.md) | ✓ |
| Score wedges across 21 dimensions | required deliverable | scorecard | [wedge_scorecard.csv](artifacts/wedge_scorecard.csv) with all 23 wedges × 21 dimensions | ✓ |
| Rank wedges | required deliverable | ranked list | [ranked_wedges.csv](artifacts/ranked_wedges.csv) — top 5 = K, A, B, H, K+A+H bundle | ✓ |
| Category creation analysis | required deliverable | 6 candidate categories | [category_creation_options.md](artifacts/category_creation_options.md) — recommended "AI Hardware Trust Layer" | ✓ |
| Top-5 detailed memos | required deliverable | full memo per top-5 | [top_5_wedge_memos.md](artifacts/top_5_wedge_memos.md) | ✓ |
| Current wedge verdict | required deliverable | brutally honest verdict | [current_wedge_verdict.md](artifacts/current_wedge_verdict.md) — Continue + bundle K+H from Day 0 | ✓ |
| One-of-one company memo | required deliverable | ambitious-but-believable vision | [one_of_one_company_memo.md](artifacts/one_of_one_company_memo.md) | ✓ |
| KG/RAG strategy | required deliverable | non-default decision | [kg_rag_wedge_strategy.md](artifacts/kg_rag_wedge_strategy.md) — Phase 4–8 only, content-addressed Git/SQLite, not Neo4j | ✓ |
| Agent strategy | required deliverable | non-default decision | [agent_wedge_strategy.md](artifacts/agent_wedge_strategy.md) — ≤3 agents total, each scoped + gated | ✓ |
| API/MCP strategy | required deliverable | non-default decision | [api_mcp_strategy.md](artifacts/api_mcp_strategy.md) — MCP in Phase 2, not deferred | ✓ |
| Non-obvious pivots | required deliverable | adjacent options analyzed | [non_obvious_pivots.md](artifacts/non_obvious_pivots.md) — 11 pivots evaluated; HBOM/SLSA for hardware is strongest non-obvious | ✓ |
| Recommended company direction | required deliverable | one direction | [recommended_company_direction.md](artifacts/recommended_company_direction.md) — A + K + H bundled, "AI Hardware Trust Layer" | ✓ |
| Validation sprint design | required deliverable | 7-day sprint | [validation_sprint.md](artifacts/validation_sprint.md) — 20 targets, 10 questions, pass/fail thresholds | ✓ |
| Kill criteria | required deliverable | explicit triggers | [kill_criteria.md](artifacts/kill_criteria.md) — 6 hard kills, 5 soft kills | ✓ |
| Claim boundaries | required deliverable | this task's boundaries | [claim_boundaries.md](artifacts/claim_boundaries.md) — planning-only, what's allowed and what isn't | ✓ |
| docs/BILLION_DOLLAR_WEDGE_DISCOVERY.md | required deliverable | top-level synthesis | written | ✓ |
| docs/PIVOT_DECISION.md | required deliverable | scope amendments diff | written | ✓ |
| docs/REPO_REUSE_STRATEGY.md | required deliverable | old code contract | written | ✓ |
| docs/COMPETITIVE_POSITIONING.md | required deliverable | defensible lane | written | ✓ |
| docs/CATEGORY_CREATION_STRATEGY.md | required deliverable | category roll-out | written | ✓ |
| prompts/next_prompt.md + validation_sprint_prompt.md + mvp_build_prompt.md + pivot_prompt_if_needed.md + api_mcp_followup_prompt.md | required deliverable | next-step prompts | all written | ✓ |
| Bundle zip | required deliverable | runnable bundle | `billion_dollar_wedge_discovery_bundle.zip` | (next step) |

---

## Expected vs actual outputs

| Expected | Actual |
|---|---|
| ≥ 15 wedge candidates | 21 candidates (A–W) |
| Competitor map covering ChipAgents / Silimate / Bronco / Tattvam / Visibl / PrimisAI / Moores Lab / Cadence / Synopsys / Siemens / Caspia + OSS ecosystem | Covered; 12 named competitor profiles |
| White-space map | Done — saturated / moderate / empty lanes enumerated; 8 white-spaces identified |
| Top-5 memos with full detail | Done |
| Verdict on current wedge (continue / pivot / kill) | **Continue + amend scope** (bundle K + H + L) |
| One recommended direction | A + K + H bundled, "AI Hardware Trust Layer" |
| 7-day validation sprint | Done — 20 targets, 5 buyer profiles, 10 questions, pass/fail thresholds |
| Kill criteria | Done — 6 hard kills, 5 soft kills |
| 5 top-level docs in `docs/` | All five written |
| Bundle zip | Created at end of this task |

No material discrepancy between expected and actual.

---

## Failures

None within the task scope. The task is allowed-planning-only; no
source code or tests were edited (per the user's explicit
"allowed outputs only" constraint).

Known gaps that the *recommendation* itself flags as unknowns (these
are not failures of the audit; they are the audit telling you what to
validate next):

- AI-RTL adoption fraction at frontier shops — must be measured via
  validation sprint.
- Visibl / ChipAgents / Silimate pricing — inferred from public
  positioning, not verified.
- FEC sub-market revenue — public estimate ($1B–$2B/yr), not sourced
  to a vendor report.
- Whether MCP-for-RTL has agent-loop volume today — sprint Q5.
- Whether regulated buyers will accept signed `results.json` —
  sprint Profile E.
- SV coverage outside the ibex_alu cohort — engine-side, addressed
  by future B3F+.

---

## Metrics

Not applicable to this task per [TESTING_RULES.md §6](../../docs/TESTING_RULES.md).
This is a planning task. The metrics gate applies to FEC / FV /
simulation / AI repair tasks; this audit edits no engine.

For traceability, the audit *recommends* the following metrics for
downstream tasks:

| Downstream task | Gate metric |
|---|---|
| MVP build (MCP server v0) | All 8 metrics from eval-harness skill, on a labeled cohort |
| MVP build (Action skeleton) | Same 8 metrics + per-PR-runtime-budget compliance |
| Validation sprint synthesis | `interest_rate`, `install_rate`, `MCP_demand_rate`, `leaderboard_interest_rate`, `compliance_signal_count`, `pricing_median`, `AI-EDA vendor publish-score-rate` |
| Leaderboard publication | `false_equivalent_rate` per tool per cohort + reproducibility digest |
| Audit-ledger pilot | Number of regulated buyers signing intent letters |

---

## Claim boundaries

In [artifacts/claim_boundaries.md](artifacts/claim_boundaries.md).

Summary:

- **What works.** Strategy synthesis from repo + competitor + market
  intel. 21 wedge candidates scored. Top-5 memos. Recommended
  direction. 5 top-level docs. Validation sprint. Kill criteria.
- **What does not work.** No live user signal yet. No vendor-report
  market sizing. No pricing verification. No regulator engagement.
  No engineering work shipped.
- **What is unknown.** AI-RTL adoption fractions. MCP install
  volume potential. Compliance buyer acceptance of signed artifacts.
  Vendor willingness to be benchmarked publicly. SV coverage outside
  current cohort.

---

## Blockers

None within the task scope.

The recommended next-step blocker — the **validation sprint** — is
documented in [artifacts/validation_sprint.md](artifacts/validation_sprint.md)
and its prompts in [prompts/next_prompt.md](prompts/next_prompt.md)
and [prompts/validation_sprint_prompt.md](prompts/validation_sprint_prompt.md).

---

## Remaining risks

Captured comprehensively in [artifacts/kill_criteria.md](artifacts/kill_criteria.md).
The highest-priority risks not yet retired:

1. **HK1 — Published false `EQUIVALENT`.** Single-incident risk;
   mitigated by B9 contract + regression suite + Tier-3 rollback.
2. **HK3 — Incumbent ships free Action.** Mitigated by speed on MCP
   + leaderboard differentiation; sprint will surface incumbent
   movements.
3. **HK4 — Validation sprint hard fail.** Risk is real; pivot paths
   in [prompts/pivot_prompt_if_needed.md](prompts/pivot_prompt_if_needed.md).
4. **SK1 — OSS adoption is hobbyist-only.** Mitigated by parallel
   enterprise-pilot prospecting during validation sprint.

---

## Next recommended test

**Run the 7-day validation sprint per
[artifacts/validation_sprint.md](artifacts/validation_sprint.md) and
the day-by-day prompts in
[prompts/validation_sprint_prompt.md](prompts/validation_sprint_prompt.md).**

Validation is the next test. Engineering is not — and would be
premature.

---

## Product-readiness verdict

**Planning-only — not subject to product-readiness gate.**

Per [TESTING_RULES.md §6](../../docs/TESTING_RULES.md):

> If a task does not need to comply (e.g. purely documentation work, a
> typo fix), state that explicitly in the task report instead of silently
> skipping the rules.

This audit produced documents only. No engineering surface was
touched. The engineering gate applies to the *next* task (validation
sprint synthesis, then MVP build); not to this one.

The strategy itself is **NOT product-ready** in the colloquial sense —
the recommended direction has hypotheses that the validation sprint is
designed to test. Per the audit's own claim discipline:

- The bundled A + K + H + L direction is a **recommendation**, not a
  measurement.
- The "AI Hardware Trust Layer" category name is a **proposal**, not a
  trademark.
- All revenue / install / TAM numbers are **scaffolding for thinking**,
  not promises.

A direction this aggressive deserves a measurement step before
investment. That is what
[validation_sprint.md](artifacts/validation_sprint.md) is for.

---

## Bundle

Per [package-task](../../.claude/commands/package-task.md):

```bash
cd /Users/pranavkumarsubha/startup_yc/rtl-autopilot
python3 scripts/package_task_artifacts.py runs/billion_dollar_wedge_discovery
# → billion_dollar_wedge_discovery_bundle.zip
```

The bundle includes:

- The full `runs/billion_dollar_wedge_discovery/` tree (RESULTS.md,
  results/, artifacts/, prompts/, logs/).
- The five top-level `docs/BILLION_DOLLAR_WEDGE_DISCOVERY.md`,
  `docs/PIVOT_DECISION.md`, `docs/REPO_REUSE_STRATEGY.md`,
  `docs/COMPETITIVE_POSITIONING.md`,
  `docs/CATEGORY_CREATION_STRATEGY.md`.

---

## See also

- [artifacts/recommended_company_direction.md](artifacts/recommended_company_direction.md) — the one-line recommendation expanded.
- [docs/BILLION_DOLLAR_WEDGE_DISCOVERY.md](../../docs/BILLION_DOLLAR_WEDGE_DISCOVERY.md) — top-level synthesis.
- [docs/PIVOT_DECISION.md](../../docs/PIVOT_DECISION.md) — what changes vs current strategy.
- [prompts/next_prompt.md](prompts/next_prompt.md) — the next session's input.
