# MEMORY_REBOOT_PLAN.md

Bounded plan to replace the implicit "Neo4j or bust" memory posture with a tiered, evidence-gated, advisory layer. Companion to [docs/MEMORY_KG_RAG_DESIGN.md](MEMORY_KG_RAG_DESIGN.md), [runs/deep_stage_technical_audit/artifacts/memory_kg_rag_deep_audit.md](../runs/deep_stage_technical_audit/artifacts/memory_kg_rag_deep_audit.md).

---

## 1. The tiered model (recap)

- **Tier 0** — per-run JSONL (`runs/<task>/memory/<agent>.jsonl`). Always on. No retrieval.
- **Tier 1** — per-repo SQLite (`.rtl-autopilot/memory.sqlite`). Default on. BM25 retrieval; evidence-thresholded.
- **Tier 2** — optional Neo4j. Opt-in. Cross-repo. Only after credential rotation.
- **Tier 3** — embedding RAG. **Deferred** until Tier 1 measured.

---

## 2. Implementation order

| Order | Task | Substrate | Tests |
|---|---|---|---|
| 1 | `memory_tier0_jsonl` | per-run JSONL | unit: every agent invocation appends 1 line |
| 2 | `memory_layer_interface_dummy` | in-memory dummy | unit: `MemoryLayer.advise()` contract round-trip |
| 3 | `memory_tier1_sqlite` | SQLite schema | unit: schema migrates; integration: 1 fix dedup on fingerprint |
| 4 | `memory_eval_retrieval_baseline` | benchmark harness | measure `retrieval_assist_rate` on labelled cohort |
| 5 | `memory_tier1_seed_from_miner` | `kg/opensource_miner.py` → SQLite | integration: 1,898 fixes loaded |
| 6 | `memory_tier2_opt_in` | Neo4j fallback when Tier 1 < k hits | integration: opt-in works; default off |
| 7 (deferred) | `memory_tier3_embedding_rag` | TBD | only if retrieval-assist-rate < 0.6 |

Tasks 1–3 are the MVP. Tasks 4–6 are the eval + Tier 2 wiring.

---

## 3. Task 1 — `memory_tier0_jsonl`

**Allowed files.**
- `shared/memory/__init__.py` (NEW)
- `shared/memory/tier0.py` (NEW)
- `orchestrator/pipeline_orchestrator.py` (one-line hook per agent invocation)
- `tests/unit/test_memory_tier0.py` (NEW)
- `runs/memory_tier0_jsonl/`

**Forbidden.** `kg/`, `utils/`, `agents/`, all other shared, foundation, core.

**Behavior.** Every call into a Stage 1/2/3/4/timing agent emits a JSONL line to `runs/<task>/memory/<agent>.jsonl` with:
```jsonl
{"ts": "...", "run_id": "...", "stage": "stage1", "agent": "S1-Designer", "iter": 1,
 "model": "claude-opus-4-7", "temperature": 0.0, "seed": null,
 "inputs_digest": "<sha256>", "prompt_sha": "<sha256>",
 "outputs": {...}, "evidence": "compile_clean", "verdict": "ok",
 "cost_usd": 0.012, "runtime_s": 3.4}
```

**Tests.**
1. Unit: `Tier0.append(record)` produces exactly one well-formed JSONL line.
2. Unit: `Tier0.scan(run_id)` returns ordered records.
3. Integration: a smoke run (small FSM) writes ≥ 4 JSONL files (designer, verifier, reasoner, healer).

**Done criterion.** Every agent invocation in a smoke run produces a Tier-0 record.

---

## 4. Task 2 — `memory_layer_interface_dummy`

**Allowed files.**
- `shared/memory/layer.py` (NEW) — `MemoryLayer` protocol + in-memory dummy.
- `agents/stage1_healing/ultimate_healer_agent.py` (one-line — wire `memory.advise(...)` returning empty list).
- `agents/stage3_optimization/power_optimizer.py` + `area_optimizer.py` (same one-liner each).
- `tests/unit/test_memory_layer_contract.py` (NEW).
- `runs/memory_layer_interface_dummy/`.

**Behavior.** The agent prompts can now consume `MemoryLayer.advise(topic, query, k)` — returns empty hits today, but the interface is decoupled from substrate.

**Tests.** Unit: `dummy.advise(topic, query, k=3)` returns `[]` for any input. Integration: agents call the dummy without crashing.

---

## 5. Task 3 — `memory_tier1_sqlite`

**Allowed files.**
- `shared/memory/tier1.py` (NEW)
- `shared/memory/schema.sql` (NEW)
- `agents/cross_cutting/mem_curator.py` (NEW) — promotion agent.
- `tests/integration/test_memory_tier1.py` (NEW)
- `runs/memory_tier1_sqlite/`

**Schema.** See [docs/MEMORY_KG_RAG_DESIGN.md](MEMORY_KG_RAG_DESIGN.md) §Tier 1.

**Behavior.**
- `Tier1.write_pending(entry)` appends a pending row.
- `Mem-Curator.promote_pending(run_id)` (called by orchestrator after `Bundle-Auditor` confirms success) promotes pending rows to `evidence ∈ {compile_clean+fec_equivalent, drc_clean, coverage_target_reached}`.
- `Tier1.advise(topic, query, k)` returns up to k hits scored by topic + scope + design_class + BM25 over `input`.

**Tests.**
1. Unit: schema migrates.
2. Unit: dedup by `(fingerprint, topic)`.
3. Integration: 1 fix promoted on a smoke run; retrieved by the next session.
4. Negative: an entry with `evidence=below_threshold` is **not** promoted.

---

## 6. Task 4 — `memory_eval_retrieval_baseline`

**Allowed files.**
- `benchmarks/run_memory_retrieval_eval.py` (NEW)
- `runs/memory_eval_retrieval_baseline/`

**Behavior.** Run on a labelled cohort (FSM mutation + golden tests). Measure:
- `retrieval_assist_rate` — fraction of agent runs where a returned hit was used in the accepted output.
- `retrieval_recall_at_k` — fraction where a known-good fix exists in memory and is in top-k.
- `retrieval_drift` — fraction where retrieval changed the accepted output but evidence reverted it.

**Done criterion.** A baseline number for each metric is recorded. Promotion to "Tier 1 is helping" requires `retrieval_assist_rate ≥ 0.3`, `retrieval_drift < 0.05`.

---

## 7. Task 5 — `memory_tier1_seed_from_miner`

**Allowed files.**
- `kg/opensource_miner.py` (small edit — add `output_to_sqlite()` path alongside existing Neo4j write).
- `shared/memory/seed_loader.py` (NEW) — bulk loader for Tier 1.
- `runs/memory_tier1_seed_from_miner/`

**Done.** ≥ 500 evidence-verified entries in Tier 1 on a real-repo demo (picorv32).

---

## 8. Task 6 — `memory_tier2_opt_in`

**Pre-requisite.** A separate dedicated task `memory_credential_rotation` that:
- Moves Neo4j creds from `utils/neo4j_client.py:21-25` into `.env`.
- Replaces the hardcoded URI/user/password with `os.getenv(...)`.
- Updates `.env.example` (NEW) with documentation.

That task touches `utils/`, so it must be its own bundle.

After credentials rotated:
- `shared/memory/tier2.py` (NEW) — Neo4j-backed query that fires when Tier 1 returns < k hits AND `RTL_AUTOPILOT_KG=1` is set.
- `tests/integration/test_memory_tier2_opt_in.py` (NEW).

**Done.** Tier 2 reads work when opted in. Default off.

---

## 9. Privacy / security baseline

- **Default: Tier 1 stays local.** `.rtl-autopilot/memory.sqlite` lives in the user's repo root. Easy to `.gitignore`.
- **Tier 2 sharing is opt-in.** `rtl-autopilot.yaml: memory.share_to_kg: true`. Even then, only fingerprints + scope + evidence shared by default. Raw RTL only if `share_raw_rtl: true`.
- **Hardcoded creds.** Removed in `memory_credential_rotation` (separate task).

---

## 10. Compliance with TESTING_RULES.md

Memory is not verdict-producing per se; it influences agent prompts. The 8 metrics on a memory-touching task:

| Metric | Source |
|---|---|
| `false_safe_rate` | n/a unless the memory hint causes a false-EQUIVALENT downstream (FEC gate catches; should be 0.0) |
| `false_unsafe_rate` | n/a |
| `undetermined_rate` | n/a |
| `timeout_rate` | retrieval timeout |
| `cex_extraction_success_rate` | n/a |
| `mean_runtime_s` | retrieval p50 |
| `p95_runtime_s` | retrieval p95 |
| `reproducibility` | byte-identical `results.json` |

Memory-specific metrics (the four from §6 above) must also be in `RESULTS.md`.

---

## 11. What this plan is NOT

- Not a "build a vector RAG" plan.
- Not a "rewrite all of `kg/`" plan.
- Not a "Neo4j-first" plan (Tier 2 is opt-in).
- Not a step that changes any verdict. Memory remains **advisory**.

---

## 12. First implementation prompt

[runs/deep_stage_technical_audit/prompts/memory_reboot_prompt.md](../runs/deep_stage_technical_audit/prompts/memory_reboot_prompt.md). Bounded to task 1 (`memory_tier0_jsonl`).
