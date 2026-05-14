# Prompt — Workflow memory / KG-later (Phase 8 design only)

T10 in the 30/60/90 roadmap. **Planning-only.** No implementation until
Phase 6 (AI repair) has shipped and produced enough verified
`(CEX, patch)` pairs to be useful. Default outcome: this remains a doc.

---

```
We are NOT building workflow memory today. This prompt is the design-doc
seed for the Phase 8 question: once AI repair (Phase 6) ships and
produces proof-verified (CEX, patch) pairs across many PRs, what
substrate stores them?

Predecessors:
  - runs/strategy_full_repo_audit/artifacts/kg_rag_reuse_audit.md
    (decision: today's kg/ is DELETE_LATER for the wedge; the *shape* of
    kg/auto_updater.py and kg/opensource_miner.py may be salvaged here)
  - docs/DEFERRED_WORK.md §"Knowledge graph / KG-first architecture"
  - .claude/skills/eval-harness/SKILL.md (the metric set the workflow
    memory must serve)

Scope of THIS prompt:
  - Produce docs/WORKFLOW_MEMORY_PLAN.md only.
  - Do NOT modify shared/formal_equivalence.py, agents/, orchestrator/,
    kg/, cli.py, dashboard.py, or any other source file.
  - Do NOT add any code. The output is one design doc.

Decisions the doc must make:

  1. Substrate.
     Default answer: a content-addressed Git-tracked directory
     (.tapeoutai/memory/<sha>.json) inside the user's own repo. NOT
     Neo4j. The kg_rag_reuse_audit.md doc justifies this choice;
     restate the justification in WORKFLOW_MEMORY_PLAN.md.

  2. Record schema.
     One JSON file per record. Required fields:
       id (sha256 of canonical fields)
       repo
       commit_sha
       module
       gold_sha256
       gate_sha256
       verdict (EQUIVALENT / NOT_EQUIVALENT / UNDETERMINED / ERROR)
       primitive
       runtime_s
       cex (cycle + inputs + diff_outputs, nullable)
       repair_attempt (patch_sha256 + post-patch verdict, nullable)
       mutation_class (one of the B3D 10 families, or 'unknown')
     The doc must justify each field against either: (a) a retrieval
     query the repair loop will run, or (b) a metric the eval harness
     reports.

  3. Retrieval model.
     Default: vector similarity over
     (mutation_class, gold-AST-sha, CEX-shape). k=5. Strictly
     advisory: retrieval feeds the AI repair loop's *prompt context*,
     never the engine's verdict. State this as a hard contract in the
     doc.

  4. Eval requirement before shipping.
     Required (cannot ship without): a labeled set of
     (NEW_CEX, prior_records, gold_repair) triples plus a measured
     `retrieval_assist_rate` (Phase 6 vs Phase 6 + memory). Define
     the metric precisely so the eval harness can compute it.

  5. Privacy and data ownership.
     The memory directory lives inside the user's own repo. TapeOut
     does not hold customer data. The doc must explicitly state that
     we never upload records to any TapeOut-controlled store.

  6. Decay / purge policy.
     Per-record TTL (e.g. 365 days) + commit-SHA-staleness purge.
     Avoid unbounded growth.

  7. Reuse from existing kg/ code.
     - kg/opensource_miner.py: salvage the shape (shallow clone + git
       log walk + before/after diff extraction + iverilog/Verilator
       classification). DO NOT salvage the Neo4j writes.
     - kg/auto_updater.py: salvage the shape (idempotent writeback
       after verification, batched flush, non-blocking failure).
       DO NOT salvage the Neo4j substrate.
     - Everything else (knowledge_scraper.py,
       deterministic_seeder.py, neo4j_loader.py): no salvage.

  8. Anti-patterns explicitly refused in the doc.
     - Using retrieval to bias the verdict.
     - Centralising customer data on TapeOut infra.
     - Hosting Neo4j or any external DB.
     - Coupling the wedge (Phase 0-2) to the memory layer.

Output:
  - docs/WORKFLOW_MEMORY_PLAN.md (new file)
  - Standard five-section task report (files changed / commands /
    tests / blockers / next prompt). The "next prompt" should be:
    nothing — this design is deferred until Phase 6 ships.

Do NOT:
  - Touch any source code.
  - Quote any number that isn't in a checked-in results.json.
  - Imply this work will happen this quarter.
```
