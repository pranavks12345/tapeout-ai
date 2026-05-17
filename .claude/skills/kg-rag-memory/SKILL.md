---
name: kg-rag-memory
description: When (and when NOT) to use KG / RAG / memory for an agent. Tiered model (Tier 0/1/optional 2/deferred 3).
---

# Skill: kg-rag-memory

## When to use
- A task wires memory advisory into an agent.
- A task changes the memory substrate.
- A task evaluates retrieval quality.
- A task decides whether to promote Tier 0 → Tier 1.

## What to read first
- `docs/MEMORY_KG_RAG_DESIGN.md` (tiered model + schema + retrieval contract).
- `kg/auto_updater.py` + `kg/opensource_miner.py` + `kg/deterministic_seeder.py`.
- `utils/neo4j_client.py` (legacy Tier 2 backend; hardcoded credentials).

## What to produce
- For Tier 0: ensure orchestrator writes per-agent JSONL.
- For Tier 1: SQLite schema (in MEMORY_KG_RAG_DESIGN.md), `MemoryLayer.advise/write_pending/promote_pending` interface, `Mem-Curator` invocations.
- For Tier 2: opt-in flag in `rtl-autopilot.yaml`; `MemoryLayer` falls through to Neo4j only when Tier 1 < k.
- Eval: `retrieval_assist_rate`, `retrieval_recall@k`, `retrieval_drift`, `promotion_precision`, `promotion_recall`.

## What not to do
- Do not let a memory hit override an evidence verdict.
- Do not retrieve cross-repo data without `share_to_kg=true`.
- Do not write raw RTL to Tier 2 without `share_raw_rtl=true`.
- Do not ship Tier 3 (embeddings) until Tier 1 retrieval is measured below 0.6 assist rate on a labeled cohort.
- Do not let an agent depend on Tier 2 being available — every agent must function with Tier 0 + Tier 1 alone.

## Evidence expected
- Tier 0 JSONL exists for every agent invocation in the bundle.
- Tier 1 SQLite write: one row per promoted fix, fingerprint unique, evidence column populated.
- Retrieval calls return zero hits when memory is empty (smoke).
- After a populated Tier 1, retrieval calls return ranked hits filtered by topic + scope + design_class.
