# AGENT_REUSE_DECISION.md

**Decision date.** 2026-05-12 (strategy_full_repo_audit).
**Decision owner.** TapeOut AI strategy audit.
**Supersedes.** Implicit "keep all the agents for later" posture in
`DEFERRED_WORK.md`.

This file is the binding decision on what happens to the repo's existing
agent and orchestrator code. The detailed audit is at
[runs/strategy_full_repo_audit/artifacts/agent_reuse_audit.md](../runs/strategy_full_repo_audit/artifacts/agent_reuse_audit.md);
this file states the *decision* and the *enforcement rule*.

---

## Decision

| Component | Classification | Action |
|---|---|---|
| `agents/stage1_healing/` (~3500 LoC; healer/designer/reasoner/verifier + "ultimate" variants) | DEFER_AND_DOWNSIZE | Do not extend. **One** healer prompt + **one** verifier prompt are salvageable for Phase 6 AI repair; discard the rest. |
| `agents/stage2_verification/simulation_agent.py` + `testbench_agent.py` | DEFER | Subprocess plumbing salvageable for Phase 5 CEX-replay. Rewrite as a 100–200 LoC module under `shared/`. |
| `agents/stage2_verification/{cdc,coverage,verilator_coverage}.py` | DEFER | Not wedge-relevant. |
| `agents/stage3_optimization/` (~2500 LoC) | DEFER | The wedge proves what AI ships; optimization is downstream. |
| `agents/stage4_physical/` (~3000 LoC) | DELETE_LATER | CLAUDE.md §4 hard rule: no Stage 4. Dead weight. |
| `agents/timing/` (~800 LoC) | DELETE_LATER | OpenSTA timing closure; not a wedge surface. |
| `agents/support/` | DELETE_LATER | Empty placeholder. |
| `orchestrator/pipeline_orchestrator.py` (1259 LoC) | DEFER | Couples Stages 1–4. Reference for multi-step glue; do not import. |
| `orchestrator/interactive_controller.py` (559 LoC) | DEFER | Human-in-the-loop wizard is the wrong UX for PR-native review. |
| `foundation/foundation_orchestrator.py` + `project_bundle.py` + `design_*` + `query_interface.py` + parsers | DEFER | Pipeline scaffolding. Useful design templates but do not import for the wedge. |
| `foundation/sv_converter.py` + `foundation/dialect_detector.py` | **KEEP_NOW** | Already inside the FEC blast radius (imported by `shared/formal_equivalence.py:_preelaborate_sv`). Not legacy. |
| `core/` | DEFER | Pipeline coupling. |
| `dashboard.py` + `dashboard_preview.html` | DEFER | Hosted dashboard is deferred per DEFERRED_WORK.md. |

## What this means **right now**

- **No new imports from `agents/` or `orchestrator/`** into the wedge
  surface.
- **No "let's add an agent for X" PRs.** CLAUDE.md §4 hard rule: no new
  agents without an evaluation plan.
- **No revival of the pipeline_orchestrator** to drive multi-stage glue
  in the Action runner. The Action is a ~200 LoC inner loop, not a
  pipeline.
- **No human-in-the-loop wizards** in the user-facing surface. PR
  comments are the UX.

## What this means **for Phase 6 (AI repair)**

Exactly one agent. Scoped to one job. The agent's contract:

```
Input:  (gold_text, gate_text, FECResult.counterexample)
Output: a proposed patch over gate_text
Verify: re-run formal_equivalence_check(gold, gate_with_patch)
Bound:  ≤3 retries per CEX
Fail:   surface UNDETERMINED-with-repair-attempted; never EQUIVALENT
```

Salvageable from existing code:

- **`agents/stage1_healing/{healer,verifier}_agent.py`** — the prompt
  template shape and the verifier-loop shape. Extract ~100 LoC of
  prompts.
- **`agents/stage2_verification/{simulation,testbench}_agent.py`** —
  iverilog/Verilator subprocess plumbing for the CEX-replay step.
  Extract ~100 LoC of plumbing.

Discarded:

- The "ultimate_*" LLM-as-judge variants. Contradict the proof-first wedge.
- The Stage-1 orchestrator. Replaced by the ≤200-LoC repair inner loop.
- The Neo4j writeback. Phase 8 workflow memory (if it earns its way in)
  uses a content-addressed Git store.

Phase 6 cannot start until **all** of the following are true:

1. Phase 5 eval harness exists and emits `repair_success_rate = null`
   today (per eval-harness skill — null means not attempted).
2. A labeled set of `(NOT_EQUIVALENT, gold_repair_patch)` triples
   exists, sized to support a meaningful `repair_success_rate`
   measurement.
3. EXECUTION_ROADMAP.md Phase 6 exit criteria are written and approved.

## What this means **for Phase 5 (eval harness)**

The CEX-replay step can salvage iverilog plumbing from
`agents/stage2_verification/{simulation,testbench}_agent.py` (~100 LoC
after rewrite). Everything else in `agents/stage2_verification/` stays
deferred.

## Why not "delete all agents today"

CLAUDE.md §6 forbids side-effect cleanup. The cleanup PR after Phase 2
GA retires the DELETE_LATER components (Stage 4, timing, support,
dashboard) in one explicit commit with grep evidence of zero use.

## Enforcement

- Any PR that adds an import from `agents/` or `orchestrator/` to a new
  file outside those directories must be rejected and the author
  redirected to this doc.
- Any PR that adds a Stage 4 / physical / timing surface is rejected
  citing CLAUDE.md §4.
- Any "let's spin up an agent platform" suggestion is redirected to
  this doc.
- The Phase 6 AI-repair PR must explicitly cite this doc and explain
  what it salvages and what it doesn't.

## See also

- [runs/strategy_full_repo_audit/artifacts/agent_reuse_audit.md](../runs/strategy_full_repo_audit/artifacts/agent_reuse_audit.md)
  — full audit.
- [DEFERRED_WORK.md](DEFERRED_WORK.md) — standing non-goals.
- [STARTUP_STRATEGY.md](STARTUP_STRATEGY.md) — wedge framing.
- [ARCHITECTURE_ROADMAP.md](ARCHITECTURE_ROADMAP.md) — Layer 7 contract.
