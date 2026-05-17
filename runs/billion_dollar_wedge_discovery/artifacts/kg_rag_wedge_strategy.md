# kg_rag_wedge_strategy.md

Best use of the repo's existing KG / RAG code (`kg/`, `pd_kg_data.py`,
`utils/neo4j_client.py`, `data/knowledge/scraped_knowledge_golden/`) given
the recommended A + K + H wedge.

This file does not default to "defer." It asks the harder question: can
KG/RAG make the wedge meaningfully more unique, and if so, where exactly?

The existing decision is in
[../../../docs/KG_RAG_REUSE_DECISION.md](../../../docs/KG_RAG_REUSE_DECISION.md);
this doc revisits it given the bundled wedge.

---

## Can KG/RAG make the wedge meaningfully more unique?

**Yes, but only in three narrow places, and only after the wedge ships
its first version.**

### Place 1 — Counterexample shape retrieval (Phase 4–5)

When the engine returns `NOT_EQUIVALENT`, today the reviewer gets a CEX
block. A retrieval layer over **historical proof-verified CEXes from
prior PRs** can surface "this looks like the off-by-one your team saw
in Q3 on `picorv32_pcpi_div`" — and link to that PR.

This is *advisory*, not verdict-input. The verdict comes from the engine.
Retrieval just makes the human reviewer's life easier.

**Substrate.** Content-addressed `.tapeoutai/memory/<sha>.json` inside
the user's own repo — *not* Neo4j. Optional SQLite when scale grows.

**Old code reuse.** `kg/opensource_miner.py` has the right *shape* —
walk commits, classify changes, extract before/after — but the Neo4j
storage is wrong. Salvage the commit-walk + iverilog/Verilator
classification logic; rewrite the store.

### Place 2 — Mutation-class taxonomy for the leaderboard (Phase 3)

The leaderboard reports `false_equivalent_rate` per AI-RTL tool per
mutation family (B3D already enumerates 10 families: assignment_target_flip,
bit_slice_flip, branch_condition_flip, case_arm_swap, comparison_flip,
constant_flip, enable_signal_flip, operator_flip, reset_polarity_flip,
state_transition_flip). A retrieval-style layer can surface
"this AI tool tends to make X-shape mutations" — a *characteristic
profile* of each tool.

This is a marketing/credibility asset more than a product feature.
Useful for category-creation; not critical to the engine.

### Place 3 — Repair-loop hint retrieval (Phase 6)

When the AI repair agent gets a CEX, retrieving prior repairs of
similar-shape CEXes gives the agent a *starting template*. This is
hint-shape retrieval — feeds the agent's prompt, never the engine's
verdict.

The B9 contract dominates: the engine re-verifies the patch regardless
of how the agent arrived at it. Retrieval is upstream of the verifier,
not parallel to it.

**Old code reuse.** `kg/auto_updater.py` writes successful Stage-1
fixes back to Neo4j. The *idea* (proof-verified pair store) is correct
substrate; the *implementation* (Neo4j) is wrong substrate. Rewrite.

---

## Where KG/RAG explicitly cannot help

1. **It cannot bias the verdict.** Any retrieval substrate that
   influences `EQUIVALENT` vs `UNDETERMINED` is the B9 failure mode
   in a different shape. Retrieval lives *outside* the verdict path.
2. **It cannot replace the proof primitive.** The engine is the
   ground truth. Retrieval is advisory context.
3. **It cannot be a backend dependency.** A KG in Neo4j makes us a
   hosted service. The OSS Action runs entirely in the user's runner.
   Adding a backend dependency kills bottom-up adoption.
4. **It cannot live outside the user's repo for OSS users.** The
   memory store is *in their repo* (`.tapeoutai/memory/`), not in
   our cloud. Enterprise contracts can opt-in to centralized
   storage; OSS does not.

---

## Should old KG be rewritten into proof / workflow memory?

**Yes — into a content-addressed Git/SQLite store, in Phase 8 (maybe).**

Specifically:

| Old file | Salvage shape, rewrite substrate |
|---|---|
| `kg/auto_updater.py` (795 LoC) | Salvage: "store proof-verified pair (counterexample → repair → reverified-EQUIVALENT)". Rewrite: content-addressed JSON files in `.tapeoutai/memory/<sha>.json`. No Neo4j. |
| `kg/opensource_miner.py` (999 LoC) | Salvage: commit-walk + iverilog/Verilator classification. Rewrite: produces a labeled `(repo, commit, module, gold, gate, label)` corpus for Phase 5 eval-harness — *not* a KG. |
| `kg/deterministic_seeder.py` (2789 LoC) | DELETE. Wrong substrate (lint patterns, not proofs). |
| `kg/knowledge_scraper.py` (1568 LoC) | DELETE. StackOverflow LLM-classifier output is unverifiable. |
| `kg/neo4j_loader.py` (769 LoC) | DELETE. Loads a dataset we are retiring. |
| `pd_kg_data.py` + `load_pd_knowledge_graph.py` | DELETE. Physical-design (forbidden). |
| `utils/neo4j_client.py` + `test_neo4j.py` | DELETE. No Neo4j dependency in the wedge. |
| `data/knowledge/scraped_knowledge_golden/` | MOVE OFF-REPO or DELETE. Unverifiable. |

This matches [../../../docs/KG_RAG_REUSE_DECISION.md](../../../docs/KG_RAG_REUSE_DECISION.md) — the recommendation is unchanged.

---

## Should old RAG become counterexample / failure retrieval?

**Yes, but as a Phase 4–5 enhancement, not a Phase 0–2 dependency.**

The retrieval substrate is:

```
.tapeoutai/memory/<sha>.json
   {
     "schema_version": "1",
     "commit": "abc1234",
     "module": "picorv32_pcpi_mul",
     "verdict": "NOT_EQUIVALENT",
     "primitive": "bmc_seq75",
     "runtime_s": 27.4,
     "cex_signature": "<hash of canonicalized CEX>",
     "cex_path": "cex/picorv32_pcpi_mul.v",
     "mutation_class": "case_arm_swap",
     "repair_attempt_count": 0,
     "verified_repair_diff": null
   }
```

Retrieval over this is local-first: when CEX shape S appears, find
prior entries whose `cex_signature` is close. Surface them in the PR
comment as "similar CEXes seen before."

Tools:

- For OSS: SQLite + content-addressed JSON. Zero infrastructure.
- For Enterprise: optionally centralize across repos with permission.

## Should KG/RAG be part of MVP, v2, or enterprise?

| Tier | KG/RAG role |
|---|---|
| MVP (Phase 0–2) | **None.** No KG/RAG dependency in the wedge. |
| v2 (Phase 4–5, CEX quality + eval harness) | **Local CEX-shape retrieval.** Powers "similar bugs seen before" hint in PR comment. Optional. |
| v3 (Phase 6, AI repair) | **Repair-hint retrieval.** Feeds the agent's prompt with prior verified-EQUIVALENT pairs. |
| v4 (Phase 8, workflow memory) | **Cross-PR workflow memory.** Becomes a queryable team-level intelligence layer. Compound asset. |
| Enterprise tier | **Centralized memory (opt-in).** Cross-repo, cross-team retrieval; powers audit-ledger search. |

## What exact schema would matter

```
ProofRecord:
  commit_sha: str
  module_name: str
  gold_text_hash: str
  gate_text_hash: str
  verdict: enum(EQUIVALENT, NOT_EQUIVALENT, UNDETERMINED, ERROR)
  primitive: str  # e.g., "equiv_induct", "bmc_seq75", "miter+sat"
  runtime_s: float
  budget_s: int
  cex:
    cycle: int
    inputs: dict
    canonical_signature: str  # for retrieval
  mutation_class: optional[enum]  # B3D taxonomy
  repair:
    attempted: bool
    diff_text: optional[str]
    verified: bool  # repair re-verified to EQUIVALENT
  ai_tool:
    name: optional[str]  # if the change came from a known AI-EDA tool
    version: optional[str]
  signature:
    signed_by: optional[str]  # for audit-ledger entries (Phase 4+)
    sig: optional[bytes]
```

## What old code should be salvaged

| Old file | Salvage |
|---|---|
| `kg/opensource_miner.py` | Commit-walk + classification shape (~300 LoC after rewrite). |
| `kg/auto_updater.py` | Successful-fix-write-back shape (~200 LoC after rewrite). |
| `agents/stage1_healing/{healer,verifier}` prompts | Phase 6 AI-repair prompts (~100 LoC of prompts). |
| `agents/stage2_verification/{simulation,testbench}_agent.py` | CEX-replay subprocess plumbing (~100 LoC after rewrite). |

Total salvage: ~700 LoC of *patterns*, not direct code. Everything else
under `kg/`, `agents/`, `core/`, `dashboard.py` stays parked or gets
retired in the Phase 2 GA + 1 cleanup PR.

## What new data sources should exist

For the leaderboard (Phase 3):

- The current AI-RTL benchmarks: VerilogEval, RTLLM, RTL-Repo, CVDP,
  OpenLLM-RTL, RTL-OPT.
- Outputs from named AI-RTL tools (GPT-4.1, Claude Sonnet 4 /
  Opus 4.x, Gemini, ChipAgents output, Silimate output where
  publishable, Verisium output where publishable, Cursor + Claude
  Code session traces with consent).
- Our own canonical cohort (FSM + picorv32 + ibex + B3D + B3E
  successors).

Each run is a `ProofRecord` cohort; the leaderboard aggregates
`false_equivalent_rate`, `undetermined_rate`, `mean_runtime_s`,
`p95_runtime_s` per tool per cohort.

## Summary recommendation

| Question | Answer |
|---|---|
| Can KG/RAG make the wedge more unique? | Yes — narrowly, in retrieval-hint roles (CEX similarity, repair hints, leaderboard mutation profiles). |
| Should old KG be rewritten into proof/workflow memory? | Yes — at Phase 8, as a content-addressed Git/SQLite store; not Neo4j. |
| Should old RAG become CEX/failure retrieval? | Yes — at Phase 4–5, local-first. |
| Part of MVP? | No. Phase 4+ only. |
| What schema would matter? | The `ProofRecord` schema above. |
| What old code to salvage? | `kg/opensource_miner` + `kg/auto_updater` *shape* (not Neo4j store); ~500–700 LoC after rewrite. |
| New data sources needed? | Public AI-RTL benchmarks (CVDP / VerilogEval / RTLLM); outputs from named AI-RTL tools. |

This matches and refines the existing [../../../docs/KG_RAG_REUSE_DECISION.md](../../../docs/KG_RAG_REUSE_DECISION.md). No
material change to the KG/RAG decision; the addition is the
**leaderboard data substrate** in Phase 3, which becomes a stronger
case for salvaging `kg/opensource_miner`'s shape later.
