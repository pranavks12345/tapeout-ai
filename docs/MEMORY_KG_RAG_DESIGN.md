# MEMORY_KG_RAG_DESIGN.md

The memory layer for RTL-AUTOPILOT. Replaces the implicit "Neo4j or bust" posture in `kg/` with a **tiered, evidence-gated, advisory** memory system. Mirror at [runs/original_rtl_to_gdsii_operating_system/artifacts/memory_kg_rag_design.md](../runs/original_rtl_to_gdsii_operating_system/artifacts/memory_kg_rag_design.md).

This supersedes the pivot-era [docs/KG_RAG_REUSE_DECISION.md](KG_RAG_REUSE_DECISION.md) within the original-pipeline direction. The "no KG/RAG/MCP unless explicitly requested" rule is **lifted**; KG is allowed as an advisory tier.

---

## Does the KG matter for this pipeline?

**Yes, but only as advisory.** Stage 1 healer demonstrably benefits from prior RTL fix patterns (the KG mining pipelines collected 1,898 fixes from 19 repos for a reason). Stage 4 physical healer can benefit from prior P&R failure-class patterns. But:

- **Never on the verdict path.** A KG hint can never override an evidence verdict (compile / FEC / sim / DRC / LVS).
- **Not the substrate.** Neo4j is one of many possible substrates and has the worst install UX. The Stage 1 healer's *interface* (similarity query, top-K results) is what matters; the substrate must be replaceable.

## Does RAG matter for this pipeline?

**Marginal until Tier 1 is populated.** The current "RAG" is KG retrieval (`utils.neo4j_client.get_comprehensive_fix_context`) wrapped in prompt formatting. An embedding/vector RAG layer over the same fix corpus might lift recall, but only **after** the per-repo SQLite memory is populated and shows that retrieval is helping. Phase-deferred.

---

## Tiered memory model

Three tiers, in order of cost/complexity. Each tier is independently useful; later tiers are advisory inputs to the same agent prompts.

### Tier 0 — Per-run JSON (always on)

- **Substrate.** Flat JSONL files under `runs/<task>/memory/{designer,verifier,reasoner,healer,coverage,opt,timing,phys,curator}.jsonl`.
- **What's stored.** Every agent invocation: inputs digest, prompt, model + temperature + seed, outputs, evidence verdict, cost, runtime.
- **Why it matters.** Reproducibility + per-run debugging + raw material for Tier 1.
- **Lifecycle.** Written by the orchestrator on every agent return. Never deleted.
- **Access.** Read by Bundle-Auditor at end-of-run; read by humans in the dashboard.
- **Not retrieved into agent prompts** (too noisy).

### Tier 1 — Per-repo SQLite (default on)

- **Substrate.** Single file `.rtl-autopilot/memory.sqlite` at the **user's repo root**, schema below. Small (KB–MB range).
- **What's stored.** **Evidence-verified** fixes / transforms / failure patterns from prior runs *of this repo*. Each row carries (a) the input fingerprint, (b) the output, (c) the deterministic evidence verdict that authorized the write, (d) the model + temperature + commit + run id, (e) classification metadata.
- **Why it matters.** Recurring bugs / optimizations / DRC issues across PRs on the same project benefit from a small private corpus that knows their idioms.
- **Lifecycle.** `Mem-Curator` agent decides which Tier 0 records to promote, after `Bundle-Auditor` confirms the run is product-ready. Deduplication by fingerprint.
- **Access.** Read by Stage 1 healer (`MemoryLayer.advise("stage1/heal/<error_class>", design_summary)`), Stage 3 optimizer (`advise("stage3/<technique>", module_summary)`), Stage 4 physical healer (`advise("stage4/<failure_class>", design_summary)`).
- **Schema.**

```sql
CREATE TABLE memory_entry (
  id            INTEGER PRIMARY KEY AUTOINCREMENT,
  fingerprint   TEXT NOT NULL,       -- SHA256 over normalized input
  topic         TEXT NOT NULL,       -- e.g. "stage1/heal/missing_semicolon"
  scope         TEXT NOT NULL,       -- "stage1" | "stage3/power" | "stage4/drc" | ...
  input_kind    TEXT NOT NULL,       -- "rtl_snippet" | "error_pattern" | "drc_violation" | ...
  input         TEXT NOT NULL,       -- compact serialized input
  output        TEXT NOT NULL,       -- compact serialized output (patch / TB / floorplan tweak / ...)
  evidence      TEXT NOT NULL,       -- "compile_clean" | "fec_equivalent" | "drc_clean" | ...
  evidence_meta TEXT,                -- JSON: { fec_runtime_s, cex_replay_passed, ... }
  model         TEXT NOT NULL,       -- e.g. "claude-opus-4-7"
  temperature   REAL NOT NULL,
  seed          INTEGER,
  run_id        TEXT NOT NULL,
  commit_sha    TEXT NOT NULL,
  created_at    TEXT NOT NULL,
  -- classification
  design_class  TEXT,                -- "fsm" | "cpu" | "fifo" | "uart" | "arbiter" | ...
  tools_used    TEXT,                -- "iverilog,verilator,yosys" | "openroad,magic,netgen" | ...
  pdk           TEXT,
  cost_usd      REAL,
  UNIQUE(fingerprint, topic)
);
CREATE INDEX idx_topic_design ON memory_entry(topic, design_class);
CREATE INDEX idx_scope_evidence ON memory_entry(scope, evidence);
```

- **Retrieval contract.**

```python
class MemoryLayer:
    def advise(self, topic: str, query: dict, k: int = 5) -> list[MemoryHit]: ...
    # returns up to k hits scored by:
    #   - topic + scope exact match
    #   - design_class match (fuzzy)
    #   - input similarity (BM25 over normalized input; later: embedding cosine)
    # NEVER returns a hit whose evidence is below the run's required threshold.

    def write_pending(self, entry: MemoryEntry) -> None: ...
    # queued for Mem-Curator triage; not promoted until Bundle-Auditor passes.

    def promote_pending(self, run_id: str) -> int: ...
    # called by Mem-Curator after a successful run; returns count promoted.
```

### Tier 2 — Optional Neo4j KG (opt-in, advisory)

- **Substrate.** Existing Neo4j Aura DB. Enabled when `RTL_AUTOPILOT_KG=1` and `.env` has valid credentials.
- **What's stored.** The existing 7,309-node static prior (deterministic seeder + open-source miner). Adds: cross-repo promoted Tier 1 entries (subject to privacy policy — see below).
- **Why it matters.** Cross-repo patterns. A FIFO depth bug in repo A may show up in repo B.
- **Lifecycle.** Mining pipelines unchanged. Promotion from Tier 1 to Tier 2 is **opt-in per repo** (privacy default: stays Tier 1).
- **Access.** Same `MemoryLayer.advise()` contract; the implementation queries Neo4j when Tier 1 returns fewer than `k` hits.
- **Privacy.** Default: Tier 1 stays local. To share to Tier 2, the user explicitly sets `rtl-autopilot.yaml: memory: { share_to_kg: true }`. Even then, only fingerprints + scope + evidence are shared by default (no raw RTL). A separate opt-in flag (`share_raw_rtl: true`) is required for raw content.

### Tier 3 (deferred) — Embedding RAG

- **Substrate.** TBD. Faiss / Chroma / pgvector.
- **What's stored.** Embeddings of memory entries' inputs, for sub-token similarity retrieval.
- **Why it's deferred.** Embedding adds:
  - infra cost (embedding model + index),
  - non-determinism (embedding model versioning),
  - latency.
  Tier 1 BM25 + topic+design_class filtering is probably enough until measured otherwise.
- **When to revisit.** After Tier 1 has > 1,000 entries on a real project and we have a baseline retrieval-recall number. If recall < 0.6 then Tier 3 is justified.

---

## Old KG/RAG code — keep / rewrite / ignore

Mapped from the pivot-era classification (`docs/KG_RAG_REUSE_DECISION.md`) to the reset:

| File | Pivot decision | Reset decision | Reason |
|---|---|---|---|
| `kg/auto_updater.py` | DEFER_OR_REWRITE_LATER | **REWRITE** as `MemoryLayer.write_pending()` + `Mem-Curator.promote_pending()` | Auto-updater idea is right; substrate is wrong. Tier 0 + Tier 1 first. |
| `kg/opensource_miner.py` | DEFER_OR_REWRITE_LATER | **KEEP (mining shape) + REWRITE (output substrate)** | Mining 1,898 fixes from 19 repos is genuine value. Output to Tier 1 SQLite seed + optional Tier 2 Neo4j. |
| `kg/deterministic_seeder.py` | DELETE_LATER | **KEEP (40 patterns) + REWRITE (output substrate)** | 40 hand-coded gold patterns are useful; substrate-agnostic them. |
| `kg/knowledge_scraper.py` | DELETE_LATER | **REFERENCE_ONLY** | Scrapes StackOverflow with LLM classification — corpus is unverifiable. Don't extend; don't rely on. |
| `kg/neo4j_loader.py` | DELETE_LATER | **REWRITE** as Tier 2 bulk loader | Once Tier 2 is opt-in. |
| `utils/neo4j_client.py` | DELETE_LATER | **REWRITE** as Tier 2 query backend (behind `MemoryLayer`) + externalize credentials | The healer should never call Neo4j directly. |
| `pd_kg_data.py` | DELETE_LATER | **REFERENCE_ONLY** | Sky130-specific physical-design patterns. Move into `agents/stage4_physical/pd_knowledge_graph/` shape under the same tiered model. |
| `load_pd_knowledge_graph.py` | DELETE_LATER | **REFERENCE_ONLY** | Same. |
| `test_neo4j.py` | DELETE_LATER | **REFERENCE_ONLY** | Replace with `tests/integration/test_memory_layer.py` (Tier 0 + Tier 1). |
| `data/knowledge/scraped_knowledge_golden/` | DELETE_LATER (or move off-repo) | **KEEP_LATER (move off-repo)** | Don't ship in-repo; reproducible from the scraper if needed. |

No file is deleted in this reset.

---

## What goes into memory (and what does not)

**Goes in (after evidence gate passes):**

- **Stage 1.** Triples of `(input_rtl_snippet, output_rtl_snippet, evidence=compile_clean ∧ fec_equivalent_when_applicable)`. Topic: `stage1/heal/<error_class>`.
- **Stage 2.** TB-coverage patterns: `(fsm_or_module_summary, testbench_fragment, evidence=coverage_target_reached)`. Topic: `stage2/tb/<design_class>`.
- **Stage 3.** Per-technique transforms: `(module_input, module_output, evidence=fec_equivalent ∧ measured_reduction)`. Topic: `stage3/<technique>`.
- **Stage 4.** Healing patterns: `(failure_signature, constraint_or_rtl_change, evidence=stage4_pass_after_change)`. Topic: `stage4/<failure_class>`.

**Does not go in:**

- **Negative cases without an evidence path.** "This prompt didn't work" is Tier 0 only.
- **Bare LLM outputs** without evidence.
- **Cost / token data** — that's in the run report, not memory.
- **User secrets / SDC content** unless `share_raw_rtl=true`.
- **Cross-repo customer data** without explicit `share_to_kg=true`.

---

## What gets retrieved (and how)

Retrieval is **per agent, per topic, scoped, evidence-thresholded**.

Example queries:

```python
# Stage 1 healer, on a missing-semicolon error:
hits = memory.advise(
    topic="stage1/heal/missing_semicolon",
    query={
        "design_class": db.classify_top_module(),     # "fsm" | "cpu" | ...
        "error_signal": err.signal_name,
        "tools_failed": ["iverilog"],
    },
    k=3,
)
prompt = build_healer_prompt(intent, root_cause, hits)

# Stage 3 power optimizer, on FSM re-encoding:
hits = memory.advise(
    topic="stage3/power/fsm_reencode",
    query={
        "design_class": "fsm",
        "fsm_state_count": fsm.num_states,
        "fsm_encoding": fsm.encoding,
    },
    k=5,
)

# Stage 4 physical healer, on routing congestion:
hits = memory.advise(
    topic="stage4/routing_congestion",
    query={
        "pdk": "sky130hd",
        "num_cells_pre_route": s4.num_cells,
        "achieved_freq_mhz": s4.achieved_freq_mhz,
    },
    k=3,
)
```

Retrieval **never overrides** an evidence verdict. A FEC `NOT_EQUIVALENT` after applying a memory hint is still `NOT_EQUIVALENT`.

---

## MVP memory layer (what to ship first)

Phase order:

1. **Tier 0 always on.** Write per-agent JSONL. Surface in Bundle-Auditor. No retrieval. (Smallest task.)
2. **`MemoryLayer.advise()` interface + in-memory dummy.** Stage 1 healer + Stage 3 optimizer + Stage 4 healer plumbed to call it (no-op until Tier 1 lands). Decouples agent code from substrate.
3. **Tier 1 SQLite read/write.** Schema above. `Mem-Curator.promote_pending()` runs at end-of-good-run. Initial seed: re-run `kg/deterministic_seeder.py` → SQLite (no Neo4j).
4. **Eval retrieval.** Measure `retrieval_assist_rate` = fraction of agent runs where a retrieved hit was used in the accepted output. Baseline before claiming retrieval is helping.
5. **Re-seed Tier 1 from `kg/opensource_miner.py`.** ~1,898 fixes from 19 repos → SQLite.
6. **Tier 2 opt-in.** Wire `RTL_AUTOPILOT_KG=1` to fall through to Neo4j when Tier 1 has < k hits. Reuse `utils/neo4j_client.py` behind the same `MemoryLayer` interface.
7. **(Deferred)** Tier 3 embedding RAG, only if `retrieval_assist_rate < 0.6` after a labeled cohort.

---

## When advanced KG / RAG returns

Conditions to bring Tier 3 (embeddings) back:

- Tier 1 has ≥ 1,000 evidence-verified entries on a real project.
- Measured `retrieval_assist_rate` on Tier 1 alone < 0.6.
- A labeled cohort exists to measure embedding retrieval against.
- The Tier 3 substrate cost (embedding model + index) fits inside Stage 1 + Stage 3 budgets.

Conditions to extend Tier 2 (Neo4j):

- Tier 1 + Tier 2 retrieval beats Tier 1 alone on the labeled cohort by ≥ 10 % `retrieval_assist_rate`.
- The user has opted in to KG sharing (privacy).
- An ops story for Neo4j install exists (it does not today — credentials are hardcoded).

---

## Privacy / security

- **`utils/neo4j_client.py` hardcoded credentials** — must be rotated and externalized to `.env`. Dedicated task `runs/memory_credential_rotation/`.
- **Tier 1 stays in the user's repo** by default. Easy to inspect, easy to `.gitignore`.
- **Tier 2 sharing is opt-in** at the `rtl-autopilot.yaml` level.
- **Raw RTL is never shared** to Tier 2 unless `share_raw_rtl=true`.

---

## Evaluation contract

Every memory promotion is auditable. The MVP eval:

- **Promotion recall.** For each `topic`, fraction of Tier 0 successful runs that produced a Tier 1 entry.
- **Promotion precision.** For each Tier 1 entry, fraction whose evidence verdict held under re-validation (`Bundle-Auditor` runs FEC again on the recorded input/output).
- **Retrieval assist rate.** Fraction of agent runs where a returned hit was used in the accepted output.
- **Retrieval recall@k.** Fraction of agent runs where a known-good fix exists in memory and was returned in the top-k.
- **Retrieval drift.** Fraction of agent runs where retrieval changed the accepted output but evidence reverted it.

Promotion to "memory layer is helping" requires:

- Retrieval assist rate ≥ 0.3 on a labeled cohort.
- Promotion precision = 1.0 (no false promotions).
- Retrieval drift < 0.05.
