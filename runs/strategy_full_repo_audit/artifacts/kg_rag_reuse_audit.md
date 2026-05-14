# KG / RAG Reuse Audit

## Question

The repo carries five large KG-related Python files (~6.9 kLoC total) plus
`pd_kg_data.py`, `load_pd_knowledge_graph.py`, and a Neo4j client. None of
them touch the FEC engine. Should any of them survive into the wedge, and if
not, what should happen to them?

## Inventory

| File | LOC | Purpose | Substrate | Wired into FEC? |
|---|---:|---|---|---|
| [kg/auto_updater.py](../../../kg/auto_updater.py) | 795 | Write back Stage-1 healer fixes to Neo4j | Neo4j | No |
| [kg/deterministic_seeder.py](../../../kg/deterministic_seeder.py) | 2789 | Hardcoded "gold" Verilog error/fix patterns | Neo4j | No |
| [kg/knowledge_scraper.py](../../../kg/knowledge_scraper.py) | 1568 | StackOverflow + GitHub + tool-doc scraper with 3-pass Claude classifier | Neo4j | No |
| [kg/neo4j_loader.py](../../../kg/neo4j_loader.py) | 769 | Loads scraped golden dataset into Neo4j | Neo4j | No |
| [kg/opensource_miner.py](../../../kg/opensource_miner.py) | 999 | Walks Git log for bug-fix commits; classifies with iverilog/Verilator | Neo4j | No |
| [pd_kg_data.py](../../../pd_kg_data.py) | 367 | Sky130 cell library + PD rules data | constants | No |
| [load_pd_knowledge_graph.py](../../../load_pd_knowledge_graph.py) | 217 | Loads PD KG into agents/stage4_physical's KG | Neo4j | No |
| [test_neo4j.py](../../../test_neo4j.py) | ~50 | Neo4j connectivity smoke test | Neo4j | No |
| [utils/neo4j_client.py](../../../utils/neo4j_client.py) | — | Neo4j wrapper | Neo4j | No |
| [data/knowledge/scraped_knowledge_golden/](../../../data/knowledge/scraped_knowledge_golden/) | — | Scraped dataset (StackOverflow Q&A, GitHub fixes, error patterns) | JSON | No |

Total: ~7.6 kLoC of Python plus a few MB of scraped JSON data. **None of it
strengthens the proof-first wedge as it stands.** All of it requires Neo4j,
LLM API calls, or both.

## Decision (per file)

| File | Decision | Why |
|---|---|---|
| `kg/auto_updater.py` | **DEFER_OR_REWRITE_LATER** | Pattern (write back verified outcomes) is salvageable for Phase 8 workflow memory. The Neo4j substrate and the Stage-1 coupling are not. |
| `kg/deterministic_seeder.py` | **DELETE_LATER** | 2.8 kLoC of hand-written Verilog lint patterns. The wedge does not need a lint corpus; it needs a labeled mutation corpus. Wrong substrate. |
| `kg/knowledge_scraper.py` | **DELETE_LATER** | StackOverflow + Claude classification produces unverifiable training data, not proof-grade evidence. Cost (~$35–40 per run per the file header) without a soundness benefit. |
| `kg/neo4j_loader.py` | **DELETE_LATER** | Loads a dataset we are explicitly retiring. |
| `kg/opensource_miner.py` | **DEFER_OR_REWRITE_LATER** | The *shape* (clone repo → walk commits → extract before/after pairs → label with `iverilog`/`Verilator`) is the right pipeline for assembling a labeled mutation corpus for Phase 5 evals. Rewrite under a content-addressed Git store, not Neo4j. |
| `pd_kg_data.py` | **DELETE_LATER** | Sky130 cells / PD rules — Stage 4 / physical design, explicitly out of scope (CLAUDE.md §4). |
| `load_pd_knowledge_graph.py` | **DELETE_LATER** | Same. |
| `test_neo4j.py` | **DELETE_LATER** | The wedge has no Neo4j dependency. |
| `utils/neo4j_client.py` | **DELETE_LATER** | Same. |
| `data/knowledge/scraped_knowledge_golden/` | **DELETE_LATER** (move off-repo if anyone wants to retain) | Unverifiable; not part of the wedge. Pollutes git history if kept. |

## Why **not** to revive KG/RAG into the MVP

1. **Wedge mismatch.** The wedge is *proof per PR*. A KG hint cannot prove
   anything. The strongest claim a KG can make is "this looks similar to a
   prior case" — which is information, not safety.
2. **Trust mismatch.** A false `EQUIVALENT` is fatal. A RAG-retrieved hint
   that biases the engine toward `EQUIVALENT` is exactly the failure mode
   the B9 contract exists to prevent. The retrieval substrate has to sit
   *outside* the verdict path, not inside.
3. **Distribution mismatch.** Neo4j is a database. The wedge is a GitHub
   Action that runs in 60 s on a hosted runner. A KG behind the Action
   either makes us a hosted service (kills bottom-up adoption) or makes
   every user run Neo4j locally (kills install UX).
4. **Cost mismatch.** Maintaining KG/RAG quality requires LLM API calls.
   The OSS check is free; an LLM-coupled KG behind it is not.
5. **Eval-set mismatch.** Even if a KG were useful, we cannot publish a
   number for "retrieval improves verdict quality by X%" until Phase 5's
   eval harness exists. Per CLAUDE.md §4 hard rule: no unsupported claims.

## Where KG/RAG **could** earn its way back in (Phase 8 only)

**Use case:** workflow memory. After Phase 6 ships AI repair, the system has
proof-verified `(CEX, patch)` pairs across many PRs. Storing them lets the
repair loop bias toward solutions that have worked before.

**Architecture if revived (Phase 8 design only — do not build yet):**

```
Per-PR record (content-addressed; one JSON file per record):
{
  "id":             "<sha256 of canonical fields>",
  "repo":           "<owner/name>",
  "commit_sha":     "<head>",
  "module":         "<module_name>",
  "gold_sha256":    "<sha>",
  "gate_sha256":    "<sha>",
  "verdict":        "EQUIVALENT|NOT_EQUIVALENT|UNDETERMINED|ERROR",
  "primitive":      "equiv_induct|miter|combined|...",
  "runtime_s":      <float>,
  "cex":            { "cycle": <int>, "inputs": {...}, "diff_outputs": [...] } | null,
  "repair_attempt": { "patch_sha256": "<sha>", "verdict_after_patch": "..." } | null,
  "mutation_class": "<one of B3D families or 'unknown'>"
}
```

**Storage:** a Git-tracked directory inside the user's own repo (e.g.
`.tapeoutai/memory/`), or a small SQLite when the directory grows past N
records. Neo4j is not used. Reasons:

- Storage stays inside the repo — no extra infra to install
- Git history is the version-control mechanism for free
- Records are content-addressed, so dedup is trivial
- SQLite scales to ~1 M records on a laptop, which is plausibly the
  ceiling for an OSS install before the user volunteers a hosted store

**Retrieval:** vector similarity on `(mutation_class, gold sha-trees, CEX
shape)`. Returns up to k=5 prior records as *advisory* input to the AI
repair loop. **Never used as a verdict input.**

**Eval requirement before shipping (Phase 8 gate):**

- A labeled set of `(NEW_CEX, prior_records, gold_repair)` triples
- A measured `retrieval_assist_rate` (fraction of repair-loop successes
  that improve when retrieval is on vs off)
- Per-record purge policy (stale entries decay)
- No retrieval result is ever surfaced to the user as a verdict — only as
  a hint inside the repair loop

**What we are NOT rebuilding from `kg/*`:**

- The Stage-1-healer-coupled writeback (`auto_updater.py`)
- The StackOverflow / GitHub scraper (`knowledge_scraper.py`)
- The deterministic lint-pattern seeder (`deterministic_seeder.py`)
- The Neo4j client / loader (`neo4j_loader.py`, `utils/neo4j_client.py`)

## What we *can* salvage from existing KG code, when the time comes

| Source | Pattern worth keeping | Where it lands |
|---|---|---|
| `kg/opensource_miner.py` | Shallow clone + git log walk + before/after diff extraction + iverilog/Verilator classification | Phase 5 eval-set assembly (labeled mutation corpus from real repos) |
| `kg/auto_updater.py` | Idempotent writeback after verification passes, batched flush, non-blocking failure mode | Phase 8 memory store (content-addressed, SQLite-backed, not Neo4j) |
| `kg/knowledge_scraper.py` | None — the substrate is fundamentally wrong | — |
| `kg/deterministic_seeder.py` | None — lint patterns are not proof artifacts | — |
| `data/knowledge/scraped_knowledge_golden/` | None — unverifiable | — |

## Final answer

- **C (reuse now): No.** Nothing in the current KG/RAG code strengthens the
  wedge.
- **B (defer): Yes** for `opensource_miner.py` and `auto_updater.py`. Their
  *shape* will be useful in Phase 5 (eval corpus) and Phase 8 (memory).
- **A (abandon): Yes** for `knowledge_scraper.py`, `deterministic_seeder.py`,
  `neo4j_loader.py`, the Neo4j client/test/loaders, and the scraped JSON
  data. Substrate is wrong; substrate is the whole game.
- **E (transform to workflow memory): Yes, Phase 8 only**, and even then we
  *rebuild* in a content-addressed Git/SQLite store, not Neo4j.

The honest summary: today, KG/RAG is dead weight for the proof-first wedge.
Tomorrow (post-Phase 6), a different, smaller, file-system-backed memory
store may earn back the regression-intelligence pitch. That is the only
condition under which any of this code's ideas come back into the product.
