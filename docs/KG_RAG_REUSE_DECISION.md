# KG_RAG_REUSE_DECISION.md

**Decision date.** 2026-05-12 (strategy_full_repo_audit).
**Decision owner.** TapeOut AI strategy audit.
**Supersedes.** Implicit "keep KG around for later" posture in `DEFERRED_WORK.md`.

This file is the binding decision on what happens to the repo's existing
KG / RAG code (`kg/`, `pd_kg_data.py`, `load_pd_knowledge_graph.py`,
`utils/neo4j_client.py`, `test_neo4j.py`, `data/knowledge/`). The detailed
audit lives at
[runs/strategy_full_repo_audit/artifacts/kg_rag_reuse_audit.md](../runs/strategy_full_repo_audit/artifacts/kg_rag_reuse_audit.md);
this file states the *decision* and the *enforcement rule*.

---

## Decision

| File / dir | Classification | Action |
|---|---|---|
| `kg/auto_updater.py` | DEFER_OR_REWRITE_LATER | Do not extend. Shape salvageable for Phase 8 workflow memory (content-addressed Git/SQLite store, **not** Neo4j). |
| `kg/opensource_miner.py` | DEFER_OR_REWRITE_LATER | Do not extend. Shape (clone + commit walk + before/after diff + iverilog/Verilator classification) salvageable for Phase 5 labeled-corpus assembly. |
| `kg/deterministic_seeder.py` | DELETE_LATER | Wedge does not need a Verilog-lint pattern corpus. Wrong substrate (Neo4j) and wrong content (lint, not proofs). |
| `kg/knowledge_scraper.py` | DELETE_LATER | StackOverflow + LLM-classifier output is unverifiable. Cost-heavy. Substrate wrong. |
| `kg/neo4j_loader.py` | DELETE_LATER | Loads a dataset we are retiring. |
| `pd_kg_data.py` | DELETE_LATER | Sky130 / PD data; physical design out of scope (CLAUDE.md §4). |
| `load_pd_knowledge_graph.py` | DELETE_LATER | PD KG loader; same. |
| `test_neo4j.py` | DELETE_LATER | Wedge has no Neo4j dependency. |
| `utils/neo4j_client.py` | DELETE_LATER | Same. |
| `data/knowledge/scraped_knowledge_golden/` | DELETE_LATER (or move off-repo) | Unverifiable; not part of the wedge. |

## What this means **right now**

- **No new code under `kg/`.** No imports of `kg/*` from any new product
  surface.
- **No Neo4j dependency in the wedge.** The product (FEC engine + GitHub
  Action + CLI + eval harness) runs entirely without Neo4j.
- **No KG/RAG references in user-facing docs.** README, marketplace
  listing, and any external claim are KG-free.
- **No PRs reviving `kg/*` without an explicit pivot decision** (CLAUDE.md §6).

## What this means **for Phase 8 (maybe)**

A workflow-memory layer is the only path back. Even then it is rebuilt,
not reused:

- **Substrate:** content-addressed JSON files in
  `.tapeoutai/memory/<sha>.json` inside the user's own repo. Optional
  SQLite when it grows. **No Neo4j.**
- **Records:** proof-verified `(repo, commit, module, verdict,
  primitive, runtime, CEX, repair_attempt, mutation_class)` tuples.
- **Retrieval:** advisory input to the AI repair loop (Phase 6) only.
  **Never an input to the engine's verdict.**
- **Privacy:** the memory lives inside the user's repo. TapeOut does
  not centralize customer data.

Even Phase 8 requires:

1. Phase 6 (AI repair) shipped and producing verified pairs.
2. A measured `retrieval_assist_rate` on a labeled set before
   shipping.
3. A new B-number audit doc.
4. Updates to [EXECUTION_ROADMAP.md](EXECUTION_ROADMAP.md).

## Why not "C: reuse now"

Five reasons, in order of severity:

1. **Wedge mismatch.** The wedge is proof per PR. A KG hint cannot prove
   anything. It is information, not safety.
2. **Trust mismatch.** A false `EQUIVALENT` is fatal. Any retrieval
   substrate that biases the engine toward `EQUIVALENT` is the B9
   failure mode in a different shape. Retrieval must live outside the
   verdict path.
3. **Distribution mismatch.** Neo4j is a database. The wedge is a GitHub
   Action running in 60 s on a hosted runner. A KG behind the Action
   either makes us a hosted service (kills bottom-up adoption) or
   makes every user install Neo4j (kills install UX).
4. **Cost mismatch.** Maintaining KG/RAG quality requires LLM API
   calls. The OSS check is free.
5. **Eval-set mismatch.** We cannot publish a number for "retrieval
   improves verdict quality" until Phase 5 exists (CLAUDE.md §4).

## Why not "delete today"

CLAUDE.md §6 forbids side-effect cleanup. The cleanup is a single PR
that runs after Phase 2 GA, with grep evidence of zero use per file and
a staged-commit test-suite-green policy per file removed.

## Enforcement

- Any PR that adds an import from `kg/*` to a new file outside `kg/`
  must be rejected and the author redirected to this doc.
- Any new doc that says "TapeOut uses a knowledge graph" must be
  rejected.
- Any "let's mine StackOverflow / GitHub for patterns" suggestion is
  redirected to this doc.
- The cleanup PR (Phase 2 GA + 1) retires the DELETE_LATER components
  in one commit per file or per cohesive group.

## See also

- [runs/strategy_full_repo_audit/artifacts/kg_rag_reuse_audit.md](../runs/strategy_full_repo_audit/artifacts/kg_rag_reuse_audit.md)
  — the full audit and per-file rationale.
- [runs/strategy_full_repo_audit/prompts/kg_memory_later_prompt.md](../runs/strategy_full_repo_audit/prompts/kg_memory_later_prompt.md)
  — the Phase 8 planning prompt (planning only, no implementation).
- [DEFERRED_WORK.md](DEFERRED_WORK.md) — the standing non-goals list.
