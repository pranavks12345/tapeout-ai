# agent_wedge_strategy.md

Where AI agents fit inside the bundled A + K + H wedge, and how we
avoid becoming "another generic agentic EDA company."

The existing decision is in
[../../../docs/AGENT_REUSE_DECISION.md](../../../docs/AGENT_REUSE_DECISION.md);
this doc refines it given the bundled wedge.

---

## Can agents make the wedge unique?

**Yes — but only after proof gates are in place, and only in narrow
scoped jobs.**

The trap is exactly what the pre-pivot codebase fell into: a multi-stage
agent platform with no measurable verdict. We are *not* repeating that.

Specifically, agents are useful in the wedge in three places, in order:

### Place 1 — AI repair loop (Phase 6)

**Job.** Consume a `NOT_EQUIVALENT` counterexample. Propose a patch.
Re-verify with the FEC engine. Iterate up to 3 times. Only surface
proof-verified patches.

**Why this is unique to us.** ChipAgents / Silimate / Verisium ship
AI-generated patches *without a proof gate*. We're the first that ships
patches with a measurable `repair_success_rate` and `false_equivalent_rate
of repair-verified patches = 0`.

**Proof gate.** Phase 5 eval-harness must exist first. The agent's
output is only as good as the re-verifier — which is the engine, under
the unchanged B9 contract.

### Place 2 — Counterexample explanation (Phase 4)

**Job.** Take a raw Yosys CEX. Render it in plain language ("on cycle
53, when input X = ...; the gold returns Y; the gate returns Z because
of the case-arm swap in line ..."). Link to the offending RTL line.

**Why this is unique to us.** Reviewing a Yosys CEX is brutal. A
plain-language render makes the verdict actionable. *But the engine
still owns the verdict.* The agent only explains; it does not judge.

### Place 3 — Onboarding / migration agent (Phase 3+)

**Job.** Help a new chip team install the Action — analyze their repo,
generate the workflow YAML, configure `include_dirs` + `sv_defines`,
flag SV constructs we refuse. One-time per repo.

**Why this is unique to us.** Lowers the install-friction tax. *Does
not enter the verdict path.*

---

## What agents should NEVER do

These are non-negotiable, regardless of how attractive the surface looks:

1. **Make the verdict.** The engine makes the verdict. Agents propose,
   the engine disposes. Anything else reintroduces the B9 failure mode.
2. **Bypass `UNDETERMINED`.** No agent gets to escalate `UNDETERMINED`
   to `EQUIVALENT` by re-running with looser settings or by "judging
   the diff looks safe."
3. **Run inside the engine's hot path.** Agents are pre-call (suggesting
   a patch) or post-call (explaining a CEX) — never inside
   `formal_equivalence_check`.
4. **Generate marketing claims.** Numbers in public docs come from
   `results.json`. No agent gets to ship a claim like "TapeOut handles
   97% of real-world SV designs" — that violates CLAIM_BOUNDARY_STANDARD.md.
5. **Replace humans on the soundness audits.** Every soundness incident
   gets a human-written B-number audit doc. Agents may draft; humans
   sign off.

---

## When should we add a new agent

Add a new agent **only when**:

1. The job is **scoped to one input/output contract** (e.g., "given
   CEX, propose patch").
2. **A measurable success metric** is defined *before* writing the
   agent (e.g., `repair_success_rate`).
3. The job lives **outside the verdict path** (agents are not in
   `formal_equivalence_check`).
4. The **eval harness** can measure the agent's success on a labeled
   set (Phase 5 prerequisite).
5. The job **cannot be done deterministically** by code under the
   existing engine.

CLAUDE.md §4 hard rule: "No new agents without evaluation plans."
This stays in force.

---

## Old agent code reuse plan

| Old surface | Action |
|---|---|
| `agents/stage1_healing/{healer,verifier}_agent.py` | Salvage: ~100 LoC of healer prompt template + ~100 LoC of verifier-loop shape for Phase 6 AI-repair. Discard the rest. |
| `agents/stage1_healing/ultimate_*.py` | DELETE. LLM-as-judge variants contradict the proof-first wedge. |
| `agents/stage2_verification/simulation_agent.py` + `testbench_agent.py` | Salvage: ~100 LoC of iverilog/Verilator subprocess plumbing for Phase 5 CEX-replay step. Discard the rest. |
| `agents/stage2_verification/{cdc,coverage,verilator_coverage}.py` | DEFER. Not wedge-relevant. |
| `agents/stage3_optimization/` | DEFER. The wedge proves what AI ships; optimization is downstream. |
| `agents/stage4_physical/` | DELETE (Phase 2 GA + 1 cleanup). CLAUDE.md §4 hard rule. |
| `agents/timing/` | DELETE (Phase 2 GA + 1 cleanup). |
| `agents/support/` | DELETE (Phase 2 GA + 1 cleanup). Empty placeholder. |
| `orchestrator/pipeline_orchestrator.py` | DEFER as reference. Do not import. The Phase 6 repair loop is a ≤200 LoC inner loop, not a pipeline. |
| `orchestrator/interactive_controller.py` | DEFER. Human-in-the-loop wizards are the wrong UX for PR-native. |

The total salvage is **~200–300 LoC of prompts + ~100 LoC of subprocess
plumbing**. Everything else stays parked until the Phase 2 GA + 1
cleanup PR.

---

## How do we avoid becoming "another generic agentic EDA company"

The trap shape:

- Build a multi-agent orchestrator.
- Add agents for design / verification / optimization / repair / debug.
- Pitch "agents for chip design."
- Compete head-on with ChipAgents / Silimate / Moores Lab.
- Lose because we lack their team, capital, and enterprise sales motion.

We avoid this by:

1. **Only one agent at a time.** Phase 6 ships *one* agent (repair).
   Phase 4 may ship *one* agent (CEX explainer). Phase 3+ may ship *one*
   agent (onboarding). Total agents in the company ≤ 3 even at Year 3.
2. **Every agent has a proof gate.** Repair → engine re-verifies.
   Explainer → human reviews. Onboarder → user reviews YAML.
3. **No agent is the verdict.** The engine is the verdict. The agent
   is the assistant.
4. **No multi-agent orchestrator.** Each agent is a thin loop calling
   the engine. They do not call each other.
5. **Agents are scoped to one contract.** Defined inputs, defined
   outputs, defined success metric.
6. **Marketing never says "agents."** It says "proofs." Agents are
   internal implementation detail of certain surfaces.

These rules together keep us positioned as the **trust layer underneath
AI-EDA**, not another AI-EDA application.

---

## Should agents do benchmark generation or customer migration?

**No on benchmark generation.** Benchmarks are *labeled*; agent-
generated labels are unverifiable. Use real RTL + human-applied
mutations (B3D shape) instead.

**Yes on customer migration / onboarding** (Place 3 above). One agent,
scoped to "help a new team install the Action," does not touch the
verdict path.

---

## Summary recommendation

| Question | Answer |
|---|---|
| Can agents make the wedge unique? | Yes — at Phase 6 (repair) and Phase 4 (CEX explainer) and possibly Phase 3 (onboarding). Maximum 3 agents in the company. |
| What proof gates first? | Phase 5 eval harness MVP before any agent ships. |
| What should agents never do? | Make the verdict; bypass UNDETERMINED; run in the verdict path; generate marketing claims; replace human soundness audits. |
| Old code reuse? | ~200–300 LoC of prompts (healer + verifier) + ~100 LoC of subprocess plumbing (CEX replay). Everything else parked or DELETE_LATER. |
| How do we avoid being "another agentic EDA company"? | One agent per scoped job, each gated by the engine. Marketing says "proofs," never "agents." |

This refines and stays compatible with
[../../../docs/AGENT_REUSE_DECISION.md](../../../docs/AGENT_REUSE_DECISION.md).
