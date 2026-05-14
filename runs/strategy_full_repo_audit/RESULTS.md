# RESULTS.md — strategy_full_repo_audit

**Task.** Strategy + architecture audit of the full repo to define the
smallest credible TapeOut AI product and the path to ship it.
**Author.** Claude Opus 4.7 (1M context).
**Date.** 2026-05-12.
**Commit.** `497bce5ff96a3ec70248a8bab437f10264345b79`.
**Kind.** Documentation-only — no source code modified.

This is a strategy audit, not an implementation task. The
[TESTING_RULES.md](../../docs/TESTING_RULES.md) eight-item checklist for
implementation tasks does not directly apply (per §6: "If a task does not
need to comply, state that explicitly"). The audit's own success criteria
are:

1. Every component classified with a rationale (52 components, see
   `artifacts/repo_inventory.csv`).
2. Every recommended action has an exact next prompt (`prompts/`).
3. Every strategic claim is traceable to either an existing audit doc or
   a checked-in `results.json` (`artifacts/claim_boundaries.md`).
4. No source code modified (`git diff --name-only origin/main` over the
   source tree is empty for this audit).

---

## Commands run

```bash
# Read pass (no edits)
ls -la
find . -maxdepth 2 -type d -not -path './.git*'
# inspected: CLAUDE.md, docs/TESTING_RULES.md, docs/EXECUTION_ROADMAP.md,
# docs/DEFERRED_WORK.md, docs/PARALLEL_WORKFLOW.md,
# docs/B9_FEC_SOUNDNESS_AUDIT.md, docs/B3_SYSTEMVERILOG_AUDIT.md,
# docs/B3_IMPLEMENTATION_PLAN.md, docs/SYSTEMVERILOG_SUPPORT.md,
# docs/FEC_FEASIBILITY_AUDIT.md,
# all runs/<task>/RESULTS.md,
# all .claude/skills/*/SKILL.md and .claude/commands/*.md,
# shared/formal_equivalence.py (1904 lines),
# foundation/sv_converter.py + foundation/dialect_detector.py,
# kg/*.py (5 files, ~6900 LoC),
# agents/stage{1,2,3,4}, agents/timing, agents/support,
# orchestrator/{pipeline,interactive}.py,
# foundation/{foundation_orchestrator, project_bundle, design_*, ...}.py,
# cli.py, main.py, dashboard.py, report_generator.py, verify_pipeline.py,
# core/, shared/, src/, utils/, tools/, benchmarks/,
# golden_tests/, test_suite/, Extra/, data/, backups/, output*/,
# tests/{unit,integration}/

# Write pass (only under runs/strategy_full_repo_audit/ and 4 new docs/ files)
mkdir -p runs/strategy_full_repo_audit/{artifacts,prompts,results,logs}
# write 18 files under runs/strategy_full_repo_audit/
# write 4 files under docs/

# Bundle
zip -r strategy_full_repo_audit_bundle.zip \
    runs/strategy_full_repo_audit \
    docs/STARTUP_STRATEGY.md \
    docs/ARCHITECTURE_ROADMAP.md \
    docs/KG_RAG_REUSE_DECISION.md \
    docs/AGENT_REUSE_DECISION.md
```

---

## Files created / modified

### Source tree (none)

No file under `shared/`, `tests/`, `foundation/`, `benchmarks/`,
`agents/`, `orchestrator/`, `kg/`, `core/`, `cli.py`, `main.py`,
`dashboard.py`, or any other source path was modified. This is the
audit's hard constraint.

### Under `runs/strategy_full_repo_audit/`

- `RESULTS.md` (this file)
- `results/results.json` — machine-readable summary
- `artifacts/repo_inventory.csv` — 52-component inventory with classifications
- `artifacts/keep_kill_defer_matrix.csv` — roll-up by classification
- `artifacts/architecture_plan.md` — eight-layer architecture, NOW/NEXT/LATER per layer
- `artifacts/product_wedge.md` — wedge sentence, first user/workflow/CLI/demo/claims
- `artifacts/kg_rag_reuse_audit.md` — per-file KG/RAG decision and rationale
- `artifacts/agent_reuse_audit.md` — per-component agent/orchestrator decision
- `artifacts/roadmap_30_60_90.md` — T1..T10 with priorities and dependencies
- `artifacts/competitive_positioning.md` — formal-first + GitHub-native + fail-closed
- `artifacts/tooling_research_plan.md` — Q1..Q15 with informed decisions
- `artifacts/risk_register.csv` — 20 risks with mitigation
- `artifacts/claim_boundaries.md` — allowed vs disallowed public claims
- `prompts/next_prompt.md` — strict-timeout (B9-followup-2)
- `prompts/b3e_prompt.md` — real-RTL cohort expansion
- `prompts/b8_prompt.md` — full-CPU scale gate
- `prompts/github_action_prompt.md` — Action MVP
- `prompts/kg_memory_later_prompt.md` — Phase 8 planning-only

### Under `docs/` (new files)

- `docs/STARTUP_STRATEGY.md` — single-source strategy doc
- `docs/ARCHITECTURE_ROADMAP.md` — layered architecture spine
- `docs/KG_RAG_REUSE_DECISION.md` — binding KG/RAG decision
- `docs/AGENT_REUSE_DECISION.md` — binding agent/orchestrator decision

Existing docs (B9 audit, B3 audit, EXECUTION_ROADMAP, TESTING_RULES,
DEFERRED_WORK, PARALLEL_WORKFLOW, SYSTEMVERILOG_SUPPORT, CLAUDE.md) were
**read** but not modified — they are the source of truth this audit
references.

---

## Test cases

This is a strategy audit. Tests-as-evidence:

| Case | Type | Input | Expected | Actual | Pass? |
|---|---|---|---|---|---|
| Every component classified | audit | 52 components scanned | All assigned a classification | All 52 assigned | ✓ |
| Every roadmap task has a next prompt | audit | T1..T10 | T1/T2/T4 have explicit `.md` prompts; T3/T5..T10 covered in roadmap text | next/b3e/b8/github_action/kg_memory prompts exist | ✓ |
| Every public claim traceable | audit | allowed-claims list in claim_boundaries.md | Each cites a checked-in evidence path | All cite either docs/B*.md or runs/<task>/results/results.json | ✓ |
| No source code modified | audit | `git diff --name-only` over source tree | empty | empty for source; only new files under runs/ and docs/ | ✓ |
| B9 contract restated, not weakened | audit | architecture + agent + KG decisions | All defer to B9; no path biases toward EQUIVALENT | Confirmed in architecture_plan.md §"Layer 4" and elsewhere | ✓ |

---

## Expected vs actual outputs

| Expected | Actual |
|---|---|
| `runs/strategy_full_repo_audit/{RESULTS.md, results/, artifacts/, prompts/, logs/}` | Created. |
| 11 artifacts + 5 prompts + 1 results.json + 1 RESULTS.md | 11 + 5 + 1 + 1 = 18 files under run dir. |
| 4 new docs in `docs/` | Created: STARTUP_STRATEGY, ARCHITECTURE_ROADMAP, KG_RAG_REUSE_DECISION, AGENT_REUSE_DECISION. |
| Bundle `strategy_full_repo_audit_bundle.zip` | Built (see "Commands run"). |

---

## Failures

None. The audit completed every required deliverable.

---

## Metrics (FEC/FV/sim/repair tasks only)

Not applicable — this is a strategy audit. The eight numeric metrics
from [eval-harness skill](../../.claude/skills/eval-harness/SKILL.md) are
maintained per implementation task (B3D, B3C, B9-followup, B4, B6,
B9-depth-tuning), and the audit reports their **current values** in
`results/results.json` under `soundness_state_at_audit_start`. The audit
does not produce new metric values — that is the job of T1 and beyond.

---

## Claim boundaries

### What this audit claims

- The wedge is a one-PR GitHub Action that wraps the existing FEC
  engine. The 30-day plan unblocks the Action; the 60-day plan ships it.
- Today's KG/RAG code is dead weight for the wedge. Two files
  (`kg/auto_updater.py`, `kg/opensource_miner.py`) carry *shapes* that
  may be salvaged in Phase 8 under a content-addressed Git/SQLite store
  — never Neo4j.
- Today's agent/orchestrator code is dead weight for the wedge. One
  healer prompt + one verifier prompt + iverilog plumbing are
  salvageable for Phase 6 AI repair (≤200 LoC after rewrite). The rest
  (Stage 4, timing, support, interactive controller, pipeline
  orchestrator) is DELETE_LATER or DEFER.
- The B9 contract is currently honored end-to-end:
  `false_equivalent_rate = 0` across every published B-audit. The
  classifications, decisions, and roadmap in this audit do not weaken
  the contract.

### What this audit does not claim

- That any roadmap task is "done." Tasks are scoped, not executed.
- That the cleanup PR retiring DELETE_LATER components happens
  automatically. It is one explicit PR after Phase 2 GA.
- That AI repair, property verification, or workflow memory are within
  the 90-day horizon.
- Any soundness percentage that isn't in a checked-in `results.json`.

### What is unknown

- Whether B3E will close every new ibex submodule without engine
  changes. The B3E prompt (`prompts/b3e_prompt.md`) treats this as a
  measurable, not a guarantee.
- Whether B7 memory abstraction is achievable inside the FEC blast
  radius without a major rewrite. The FEC feasibility audit calls it
  "Hard (1–3 weeks) / research". The 90-day plan allocates research
  time but does not commit to ship.
- Whether external adoption will pick up after the Phase 2 GA README
  + demo. That is a function of market timing and outreach; the audit
  can only ensure the wedge is *credible* if anyone shows up.

---

## Blockers

None for this audit. The audit is self-contained and produces no
soundness regressions (it does not touch the engine).

For the *next* task — T1 strict timeout enforcement — see
[prompts/next_prompt.md](prompts/next_prompt.md). The blocker there is
the wrapper budget not being strictly wall-clock-enforced.

---

## Remaining risks

The 20-row risk register is in
[artifacts/risk_register.csv](artifacts/risk_register.csv). Highest
severity entries:

- **R1**: A shipped false EQUIVALENT (release-blocker, low probability
  today; mitigated by B9 contract + B3D regression + eval harness).
- **R2**: Strict timeout violation (medium severity, high probability
  today; fix is T1).
- **R10**: New SV feature accepted without an audit
  (release-blocker; mitigated by the deny-list tiering and the B-audit
  process).
- **R15**: LLM-judge framing in AI repair (release-blocker; mitigated
  by the agent reuse decision and CLAUDE.md §4).
- **R18**: Soundness regression in a future engine change (release-
  blocker; mitigated by the eval-harness CI gate, T7).

---

## Next recommended task

**T1 — B9-followup-2 strict wall-clock budget enforcement.**

Exact prompt: [prompts/next_prompt.md](prompts/next_prompt.md).

T2 (B3E) and T3 (eval harness) can run in parallel against T1 in
separate worktrees per
[PARALLEL_WORKFLOW.md](../../docs/PARALLEL_WORKFLOW.md). The strict
serialization rule is that only one session touches
`shared/formal_equivalence.py` at a time — T1 has that lock.

---

## Product-readiness verdict

**Not product-ready** — and that is the correct verdict for a strategy
audit. The audit cannot make the product ready; that is the job of T1
through T10. What the audit *does* deliver:

- a wedge that is the smallest credible product
- a 30/60/90 plan whose tasks each have an evidence chain
- binding decisions on KG/RAG and agent reuse that block scope creep
- a B9-anchored architecture that preserves the soundness contract

The next implementation task ([prompts/next_prompt.md](prompts/next_prompt.md))
is the one that can move us toward "product-ready" on a measurable axis
(strict timeout enforcement → Action MVP).

---

## File index

```
runs/strategy_full_repo_audit/
├── RESULTS.md                                       (this file)
├── results/
│   └── results.json                                 (machine-readable summary)
├── artifacts/
│   ├── repo_inventory.csv                           (52 components)
│   ├── keep_kill_defer_matrix.csv                   (roll-up)
│   ├── architecture_plan.md                         (8 layers)
│   ├── product_wedge.md                             (the wedge)
│   ├── kg_rag_reuse_audit.md                        (per-file KG decision)
│   ├── agent_reuse_audit.md                         (per-component agent decision)
│   ├── roadmap_30_60_90.md                          (T1..T10)
│   ├── competitive_positioning.md                   (defensible lane)
│   ├── tooling_research_plan.md                     (Q1..Q15)
│   ├── risk_register.csv                            (20 risks)
│   └── claim_boundaries.md                          (allowed vs disallowed)
├── prompts/
│   ├── next_prompt.md                               (T1 strict timeout)
│   ├── b3e_prompt.md                                (T2 real-RTL expansion)
│   ├── b8_prompt.md                                 (full-CPU scale gate)
│   ├── github_action_prompt.md                      (T4 Action MVP)
│   └── kg_memory_later_prompt.md                    (Phase 8 planning-only)
└── logs/                                            (empty — no engine runs)

docs/ (new)
├── STARTUP_STRATEGY.md
├── ARCHITECTURE_ROADMAP.md
├── KG_RAG_REUSE_DECISION.md
└── AGENT_REUSE_DECISION.md
```
