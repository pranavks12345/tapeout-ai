# memory_reboot_prompt.md

## Task

Implement `memory_tier0_jsonl` (roadmap task 6): the per-run JSONL memory layer. **Tier 0 only** — no retrieval surface yet.

Read first:
- [runs/deep_stage_technical_audit/artifacts/memory_kg_rag_deep_audit.md](../artifacts/memory_kg_rag_deep_audit.md)
- [docs/MEMORY_REBOOT_PLAN.md](../../../docs/MEMORY_REBOOT_PLAN.md)
- [docs/MEMORY_KG_RAG_DESIGN.md](../../../docs/MEMORY_KG_RAG_DESIGN.md)
- [docs/TESTING_RULES.md](../../../docs/TESTING_RULES.md)

## Allowed files

- `shared/memory/__init__.py` (NEW).
- `shared/memory/tier0.py` (NEW) — `Tier0.append(record)`, `Tier0.scan(run_id)`.
- `orchestrator/pipeline_orchestrator.py` (one-line hook per agent invocation — call `tier0.append(...)` after each agent returns).
- `tests/unit/test_memory_tier0.py` (NEW).
- `runs/memory_tier0_jsonl/`.

## Forbidden files

Everything not listed above. **No edits to `kg/`, `utils/`, `agents/*`, `shared/formal_equivalence.py`, `foundation/*`.**

## Behaviour constraints

- Tier 0 writes a JSONL file per agent type under `runs/<task>/memory/<agent>.jsonl`. Schema:
  ```json
  {"ts": "...", "run_id": "...", "stage": "stage1", "agent": "S1-Designer", "iter": 1,
   "model": "claude-opus-4-7", "temperature": 0.0, "seed": null,
   "inputs_digest": "<sha256>", "prompt_sha": "<sha256>",
   "outputs": {...}, "evidence": "compile_clean", "verdict": "ok",
   "cost_usd": 0.012, "runtime_s": 3.4}
  ```
- The hook is best-effort: a Tier 0 write failure does NOT crash the pipeline; it logs `WARN: memory_tier0 write failed`.
- No retrieval surface in this task (no `advise()` yet). The interface is built in the follow-up task.

## Required tests

1. **Unit.** `Tier0.append(record)` produces exactly one well-formed JSONL line.
2. **Unit.** `Tier0.scan(run_id)` returns records in append order.
3. **Unit.** Malformed record raises `ValueError` (does not silently write).
4. **Integration.** Smoke run on a small FSM writes ≥ 4 JSONL files (designer, verifier, reasoner, healer).

## Required artifacts

- `runs/memory_tier0_jsonl/RESULTS.md`.
- `runs/memory_tier0_jsonl/results/results.json` (8 metrics: most `n/a` because memory is not a verdict; `reproducibility=byte_identical`).
- `runs/memory_tier0_jsonl/artifacts/memory/<agent>.jsonl` (the smoke run's Tier 0).
- `runs/memory_tier0_jsonl/artifacts/changed_files.txt`, `allowed_files.txt`.
- `runs/memory_tier0_jsonl/claim_boundaries.md`.
- `runs/memory_tier0_jsonl/reproducer.sh`.

## Done criteria

- All four tests pass.
- A smoke run produces Tier 0 JSONL files.
- `make forbidden-file-check` + `make validate-task` pass.

## Final bundle

`make package-task TASK=memory_tier0_jsonl`. Print path, size, SHA256.
