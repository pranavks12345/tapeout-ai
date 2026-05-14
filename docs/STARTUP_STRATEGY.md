# STARTUP_STRATEGY.md — TapeOut AI

Single-source strategy doc. Sits beside [CLAUDE.md](../CLAUDE.md),
[TESTING_RULES.md](TESTING_RULES.md), and
[EXECUTION_ROADMAP.md](EXECUTION_ROADMAP.md). This file states *what the
company is*; the others state *what the engineer does*.

Last reviewed: 2026-05-12 (strategy_full_repo_audit).

---

## 1. The company in one sentence

**TapeOut AI is the proof-backed RTL review layer for AI-era hardware
development — a GitHub Action that, for every changed module, returns
`EQUIVALENT`, `NOT_EQUIVALENT` with a re-simulatable counterexample, or
`UNDETERMINED` when confidence is insufficient.**

Tagline: **"We prove what AI ships."**

## 2. The wedge

The smallest credible product is the
[github-native check flow](../.claude/skills/github-native-distribution/SKILL.md):

```yaml
- uses: tapeoutai/check@v1
```

That single line, on a PR, returns a per-module verdict + counterexample
+ artifact bundle. No account, no backend, no API key.

See [runs/strategy_full_repo_audit/artifacts/product_wedge.md](../runs/strategy_full_repo_audit/artifacts/product_wedge.md)
for first user / workflow / CLI / demo / claim boundaries.

## 3. The non-negotiable contract

The B9 contract dominates every layer of the product:

> **Bounded BMC success alone NEVER implies forever-equivalence.**
> A `false EQUIVALENT` is fatal. `UNDETERMINED` is acceptable.

Encoded in [shared/formal_equivalence.py](../shared/formal_equivalence.py).
Audited end-to-end across
[docs/B9_FEC_SOUNDNESS_AUDIT.md](B9_FEC_SOUNDNESS_AUDIT.md),
[docs/B3_SYSTEMVERILOG_AUDIT.md](B3_SYSTEMVERILOG_AUDIT.md),
[docs/SYSTEMVERILOG_SUPPORT.md](SYSTEMVERILOG_SUPPORT.md), and
[runs/](../runs/) for every B-number.

## 4. The wedge defenses

| Defense | What it protects | Where |
|---|---|---|
| The B9 contract | False-EQUIVALENT failure mode | Engine code + unit test `TestB9MiterBmcDoesNotImplyForeverEquivalence` |
| B3D / B3E real-RTL regression cohorts | Engine soundness on real industry RTL | `tests/integration/test_sv_real_rtl_benchmark.py`; digest pinned in `runs/b3d_real_rtl_benchmark/results/results.json` |
| Hard / sv2v-required / safe-subset SV deny-list | Silent semantic loss in SV elaboration | `foundation/dialect_detector.py` + `shared/formal_equivalence.py:_preelaborate_sv` |
| B6 strict module resolver | Wrong-module silent EQUIVALENT | `shared/formal_equivalence.py:_resolve_module` |
| Eval-harness JSON schema | Unsupported public claims | [.claude/skills/eval-harness/](../.claude/skills/eval-harness/SKILL.md) + every `runs/<task>/results/results.json` |
| CLAUDE.md hard rules | Scope creep + side-effect refactors | [CLAUDE.md §4](../CLAUDE.md) |
| The audit chain (B1 → B4 → B5 → B6 → B9 → B3A–D) | "But did anyone check?" | `docs/B*` |

## 5. What we are explicitly **not** building

Forbidden (CLAUDE.md hard rule):

- Stage 4 / physical design
- Dashboards / KG / MCP unless the user explicitly asks
- Multi-agent orchestration platforms
- Autonomous tapeout / RTL-to-GDS
- Hosted SaaS backend before a paying contract requires it
- Marketing-grade benchmarks without `results.json`

See [DEFERRED_WORK.md](DEFERRED_WORK.md) for the full list and revival
process.

## 6. Distribution philosophy

OSS-first, GitHub-native, bottom-up. Per
[github-native-distribution skill](../.claude/skills/github-native-distribution/SKILL.md):

1. GitHub Action — primary install.
2. CLI (`tapeoutai check`) — fallback for non-GitHub CI.
3. Library — Python import for power users.

No enterprise sprawl. Auth / billing / SSO / on-prem are deferred until
contract-driven.

## 7. The legacy repo question

The repo carries ~30 kLoC of pre-pivot code (`agents/`, `orchestrator/`,
`kg/`, `core/`, `dashboard.py`, most of `foundation/`). The
strategy audit classifies:

- ~15 components **KEEP_NOW** (the wedge surface)
- ~17 components **DEFER** (pipeline scaffolding; do not touch)
- ~16 components **DELETE_LATER** (dead weight; cleanup PR after Phase 2 GA)
- ~2 components **DEFER_OR_REWRITE_LATER** for Phase 8 workflow memory
- 1 component **UNKNOWN_NEEDS_AUDIT** (`shared/temp_manager.py`)

Full matrix in
[runs/strategy_full_repo_audit/artifacts/keep_kill_defer_matrix.csv](../runs/strategy_full_repo_audit/artifacts/keep_kill_defer_matrix.csv).

Detailed reuse audits:

- [KG_RAG_REUSE_DECISION.md](KG_RAG_REUSE_DECISION.md)
- [AGENT_REUSE_DECISION.md](AGENT_REUSE_DECISION.md)

## 8. Roadmap

Phases 0–8 per [EXECUTION_ROADMAP.md](EXECUTION_ROADMAP.md). The 30/60/90
plan is in
[runs/strategy_full_repo_audit/artifacts/roadmap_30_60_90.md](../runs/strategy_full_repo_audit/artifacts/roadmap_30_60_90.md).

Headline sequence (compressed):

1. **30 days** — B9-followup-2 strict timeout + B3E expansion + eval harness MVP.
2. **60 days** — GitHub Action MVP + CEX quality + CLI.
3. **90 days** — CI eval gate + public README + B7 memory abstraction (research).

## 9. Competitive lane

> **Formal-first + GitHub-native + fail-closed proof artifacts.**

Per [competitive_positioning.md](../runs/strategy_full_repo_audit/artifacts/competitive_positioning.md):

- Commercial FEC can't follow without abandoning enterprise sales motion.
- AI copilots can't follow without a proof primitive (and the audit chain).
- EDA dashboards can't follow because they don't gate merges.
- OSS FEC primitives are *our substrate*, not our competitors.

The moat is the audit trail.

## 10. Standing rules (binding on every session)

From [CLAUDE.md §4](../CLAUDE.md):

- No unsupported claims.
- No speculative benchmark claims.
- Evals before features.
- No new agents without an evaluation plan.
- No Stage 4 / physical design work.
- No dashboard / KG / MCP unless explicitly requested.
- Stay inside the FEC blast radius for FEC tasks.
- Bounded BMC success NEVER implies forever-equivalence.

If a feature request contradicts any of these, push back and cite the
section.
