# memory_kg_rag_deep_audit.md

**Subsystem.** KG / memory / RAG.
**Code locus.** [kg/](../../../kg/) (5 files, ~6,920 LOC), [utils/neo4j_client.py](../../../utils/neo4j_client.py), [pd_kg_data.py](../../../pd_kg_data.py), [load_pd_knowledge_graph.py](../../../load_pd_knowledge_graph.py), [test_neo4j.py](../../../test_neo4j.py), [data/knowledge/scraped_knowledge_golden/](../../../data/knowledge/scraped_knowledge_golden/), [agents/stage4_physical/pd_knowledge_graph/](../../../agents/stage4_physical/pd_knowledge_graph/).
**Companion docs.** [docs/MEMORY_KG_RAG_DESIGN.md](../../../docs/MEMORY_KG_RAG_DESIGN.md), [docs/MEMORY_REBOOT_PLAN.md](../../../docs/MEMORY_REBOOT_PLAN.md).

---

## 1. KG code that exists

| File | LOC | Role |
|---|---|---|
| [kg/deterministic_seeder.py](../../../kg/deterministic_seeder.py) | 2,789 | 40 hand-coded before/after Verilog fix patterns (IEEE / textbook) |
| [kg/opensource_miner.py](../../../kg/opensource_miner.py) | 999 | Mines git history of 19 OSS RTL repos; runs iverilog/Verilator on fix commits |
| [kg/knowledge_scraper.py](../../../kg/knowledge_scraper.py) | 1,568 | StackOverflow / GitHub Issues scraper (LLM-classified) |
| [kg/auto_updater.py](../../../kg/auto_updater.py) | 795 | Writes pipeline-verified fixes back to Neo4j |
| [kg/neo4j_loader.py](../../../kg/neo4j_loader.py) | 769 | Bulk loader |
| [utils/neo4j_client.py](../../../utils/neo4j_client.py) | — | Query API used by Stage 1 healer + Stage 3 power optimizer |
| [pd_kg_data.py](../../../pd_kg_data.py) | 43,146 bytes | Sky130-specific physical-design pattern data (orphan; pre-pipeline) |
| [load_pd_knowledge_graph.py](../../../load_pd_knowledge_graph.py) | — | Orphan loader (pre-pipeline) |

---

## 2. Graph currently built

7,309 nodes / 33,712 relationships in Neo4j Aura (per [CLAUDE.md](../../../CLAUDE.md) §2 and [docs/SYSTEM_STATE.md](../../../docs/SYSTEM_STATE.md)). Composed of:

- **Static prior:** 3,965 `ErrorPattern` + 2,163 GitHub fix nodes — from deterministic seeder + open-source miner.
- **Scraper output:** several thousand `KnowledgeFact` nodes — unverified.
- **Pipeline auto-learned:** ~1 fix. The closed learning loop is essentially empty.

---

## 3. What is actually useful

| Slice | Use today | Quality |
|---|---|---|
| 40 deterministic seed patterns | static prior in healer prompts | high (curated) |
| 1,898 OSS-mined fixes | static prior | medium (real fixes; per-fix evidence varies) |
| Scraper output | static prior | **low — unverified** |
| Pipeline auto-learned | closed loop intent | **near-empty** |

In practice the **deterministic seeder + OSS miner** are the useful slices. The scraper output should be classified `REFERENCE_ONLY`.

---

## 4. What is hardcoded / dangerous

[utils/neo4j_client.py:21-25](../../../utils/neo4j_client.py):

```python
self.uri = "neo4j+s://e2321ce5.databases.neo4j.io"
self.user = "neo4j"
self.password = "cXPYVRNiyj74elf2hZ2hBMX1uyVUzwbDFZSg-VLGayM"
self.driver = GraphDatabase.driver(self.uri, auth=(self.user, self.password))
```

This is a **checked-in secret**. Anyone with repo access can read/write the Neo4j Aura DB. The `.env` is the right place. A dedicated `memory_credential_rotation` task is the fix (this audit cannot touch `utils/`).

---

## 5. Why pipeline auto-learning is unproductive

Per the auto-updater design: it writes only after FEC `EQUIVALENT`. Today:

1. Stage 1 doesn't FEC-gate → very few Stage 1 fixes pass the auto-updater's threshold (`fec_verified=True`).
2. Stage 3 FEC-gates but the splice bug means ~0 % of picorv32 transforms are accepted, so ~0 % of optimizations get written back.
3. Without a Tier 0 (per-run JSONL) layer, the auto-updater has no "queue" of candidates to triage; it writes directly to Neo4j, which means every promotion is permanent.

The "closed loop" intent is right; the **substrate** is wrong (Neo4j-only) and the **gate** upstream (Stage 1 FEC) is missing. Once both are fixed, the loop becomes productive.

---

## 6. Should MVP memory be JSON, SQLite, Neo4j, or something else?

Per [docs/MEMORY_KG_RAG_DESIGN.md](../../../docs/MEMORY_KG_RAG_DESIGN.md), **tiered**:

- **Tier 0 — per-run JSONL** (always on). `runs/<task>/memory/{designer,verifier,reasoner,healer,coverage,opt,timing,phys,curator}.jsonl`. Smallest task; no retrieval; substrate is the filesystem.
- **Tier 1 — per-repo SQLite** (default on). `.rtl-autopilot/memory.sqlite`. Schema in [docs/MEMORY_KG_RAG_DESIGN.md](../../../docs/MEMORY_KG_RAG_DESIGN.md) §Tier 1. Small. BM25 over normalized input + topic/scope/design_class filter.
- **Tier 2 — optional Neo4j** (opt-in). Cross-repo patterns. Existing Aura DB after credential rotation.
- **Tier 3 — embedding RAG** (deferred). Only after Tier 1 has ≥ 1,000 entries on a real project and `retrieval_assist_rate < 0.6`.

**MVP = Tier 0 + Tier 1**. Tier 2 stays opt-in for cross-repo sharing.

---

## 7. What should be stored per run

Tier 0 captures every agent invocation:

```jsonl
{"agent": "S1-Designer", "iter": 1, "model": "claude-opus-4-7", "temperature": 0.0, "seed": null, "prompt_sha": "...", "inputs_digest": "...", "outputs": {...}, "verdict": "ok", "evidence": "compile_clean+fec_equivalent", "cost_usd": 0.012, "runtime_s": 3.4, "started_at": "...", "ended_at": "..."}
```

One file per agent type. Reproducibility — never deleted.

---

## 8. What agents should retrieve

Per topic + scope + design_class:

```python
# Stage 1 missing-semicolon error on an FSM
hits = memory.advise(
    topic="stage1/heal/missing_semicolon",
    query={"design_class": "fsm", "error_signal": "state_next", "tools_failed": ["iverilog"]},
    k=3,
)

# Stage 3 FSM re-encoding on a 6-state FSM
hits = memory.advise(
    topic="stage3/power/fsm_reencode",
    query={"design_class": "fsm", "fsm_state_count": 6, "fsm_encoding": "one-hot"},
    k=5,
)

# Stage 4 routing congestion on sky130hd
hits = memory.advise(
    topic="stage4/routing_congestion",
    query={"pdk": "sky130hd", "num_cells_pre_route": 29235, "achieved_freq_mhz": 50},
    k=3,
)
```

Retrieval is **evidence-thresholded** — a hit's evidence must be ≥ the run's required threshold (`fec_equivalent` for S1/S3; `drc_clean` for S4).

---

## 9. What should never decide truth

A memory hit is **advisory** — it enters the agent's prompt as context, never as a decision. The evidence verdict (compile / FEC / sim / DRC / LVS) is authoritative. If a hit "suggests" a fix that FEC rejects, the FEC rejection stands.

This is the **B9 contract at the memory layer**: memory cannot override evidence.

---

## 10. First memory reboot task

**`memory_tier0_jsonl`** (roadmap task 7).

Allowed files:
- `shared/memory/__init__.py` (NEW)
- `shared/memory/tier0.py` (NEW)
- `orchestrator/pipeline_orchestrator.py` (one-line hook per agent invocation)
- `tests/unit/test_memory_tier0.py` (NEW)
- `runs/memory_tier0_jsonl/`

Forbidden: everything else.

Done: every agent invocation appends a Tier-0 JSONL line; structural test parses 1 line per agent; no retrieval surface.

See [../prompts/memory_reboot_prompt.md](../prompts/memory_reboot_prompt.md).

---

## 11. Tiered model architecture

```
┌──────────────────────────────────────────────────────────────┐
│ Tier 0  per-run JSONL  runs/<task>/memory/<agent>.jsonl       │
│   always on; no retrieval; reproducibility + audit            │
└──────────────────────────────────────────────────────────────┘
                       │ Mem-Curator (cross-cutting agent)
                       │ promotes after Bundle-Auditor passes
                       ▼
┌──────────────────────────────────────────────────────────────┐
│ Tier 1  per-repo SQLite  .rtl-autopilot/memory.sqlite         │
│   default on; advisory; BM25 over normalized input            │
│   filter by topic + scope + design_class + evidence threshold │
└──────────────────────────────────────────────────────────────┘
                       │ user-opt-in (rtl-autopilot.yaml)
                       │ default privacy: stay local
                       ▼
┌──────────────────────────────────────────────────────────────┐
│ Tier 2  optional Neo4j (advisory)                             │
│   cross-repo patterns; advisory only; rotated credentials     │
└──────────────────────────────────────────────────────────────┘

┌──────────────────────────────────────────────────────────────┐
│ Tier 3  embedding RAG  (DEFERRED)                             │
│   only after Tier 1 ≥ 1000 entries on real project AND        │
│   retrieval_assist_rate < 0.6 on a labelled cohort            │
└──────────────────────────────────────────────────────────────┘
```

---

## 12. Tier 1 SQLite schema (proposal)

(Repeated for completeness; canonical version in [docs/MEMORY_KG_RAG_DESIGN.md](../../../docs/MEMORY_KG_RAG_DESIGN.md) §Tier 1.)

```sql
CREATE TABLE memory_entry (
  id            INTEGER PRIMARY KEY AUTOINCREMENT,
  fingerprint   TEXT NOT NULL,
  topic         TEXT NOT NULL,
  scope         TEXT NOT NULL,
  input_kind    TEXT NOT NULL,
  input         TEXT NOT NULL,
  output        TEXT NOT NULL,
  evidence      TEXT NOT NULL,
  evidence_meta TEXT,
  model         TEXT NOT NULL,
  temperature   REAL NOT NULL,
  seed          INTEGER,
  run_id        TEXT NOT NULL,
  commit_sha    TEXT NOT NULL,
  created_at    TEXT NOT NULL,
  design_class  TEXT,
  tools_used    TEXT,
  pdk           TEXT,
  cost_usd      REAL,
  UNIQUE(fingerprint, topic)
);
CREATE INDEX idx_topic_design ON memory_entry(topic, design_class);
CREATE INDEX idx_scope_evidence ON memory_entry(scope, evidence);
```

Promotion is by `Mem-Curator` (cross-cutting agent) after `Bundle-Auditor` confirms the run is product-ready.

---

## 13. Optional Neo4j (Tier 2) role

Existing Aura DB stays as Tier 2 **after** credential rotation:
- Cross-repo patterns.
- Opt-in per repo (`rtl-autopilot.yaml: memory.share_to_kg: true`).
- Default: Tier 1 stays local. Raw RTL never shared unless `share_raw_rtl=true`.

---

## 14. Old KG salvage plan

| File | Reset decision |
|---|---|
| `kg/deterministic_seeder.py` | **KEEP shape + REWRITE substrate** — output to Tier 1 SQLite seed (no Neo4j dependency) |
| `kg/opensource_miner.py` | **KEEP shape + REWRITE substrate** — output to Tier 1 SQLite seed |
| `kg/knowledge_scraper.py` | **REFERENCE_ONLY** — corpus unverifiable |
| `kg/auto_updater.py` | **REWRITE** as `MemoryLayer.write_pending` + `Mem-Curator.promote_pending` |
| `kg/neo4j_loader.py` | **REWRITE** as Tier 2 bulk loader (after credential rotation) |
| `utils/neo4j_client.py` | **REWRITE** as Tier 2 query backend behind `MemoryLayer`; externalise credentials |
| `pd_kg_data.py` | **REFERENCE_ONLY** — move into `agents/stage4_physical/pd_knowledge_graph/` shape later |
| `load_pd_knowledge_graph.py` | **REFERENCE_ONLY** |
| `test_neo4j.py` | **REPLACE** with `tests/integration/test_memory_layer.py` |
| `data/knowledge/scraped_knowledge_golden/` | **KEEP_LATER (move off-repo)** |

No file is deleted in this audit.

---

## 15. Next implementation prompt

[../prompts/memory_reboot_prompt.md](../prompts/memory_reboot_prompt.md):

- Task: `memory_tier0_jsonl` (roadmap task 7).
- Allowed files: `shared/memory/__init__.py` (NEW), `shared/memory/tier0.py` (NEW), `orchestrator/pipeline_orchestrator.py` (one-line hook), `tests/unit/test_memory_tier0.py` (NEW), `runs/memory_tier0_jsonl/`.
- Forbidden: all of `kg/`, `utils/`, `agents/`.
- Done: every agent invocation appends a JSONL line; structural test passes; no retrieval surface yet.
