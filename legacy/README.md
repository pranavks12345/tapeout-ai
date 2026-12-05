# legacy/

Code and output from before the 2026-05 "repo OS reset" (see
[CLAUDE.md](../CLAUDE.md)). Nothing in the live pipeline (`cli.py`,
`orchestrator/`, `agents/`, `foundation/`, `shared/`) imports from here.
It was moved out of the repo root by
[runs/repo_organization/](../runs/repo_organization/) rather than deleted,
per the repo's no-silent-deletes rule. Removal, if any, is a separate task.

| Path | What it is | Status |
|---|---|---|
| `verify_pipeline.py` | Import / tool / wiring self-check across all stages | Runs: `python legacy/verify_pipeline.py` |
| `run_tests.py` + `test_suite/` | Batch runner over 16 hand-written buggy Verilog designs | Runs: `python legacy/run_tests.py --help` |
| `test_output/` | Last output of `run_tests.py` | Generated; kept for reference |
| `output/`, `outputs/` | Demo outputs from early CLI runs (netlists, SDC, small GDS) | Provenance not recorded in a `runs/` log; do not cite as results |
| `main.py` | Original entry point | **Broken**: imports `PerfectOrchestrator`, which no longer exists. Use `cli.py` |
| `pd_kg_data.py`, `load_pd_knowledge_graph.py` | Seed data + loader for the physical-design knowledge graph (Neo4j) | Optional; needs `PD_NEO4J_*` env vars |
| `test_neo4j.py` | Neo4j connectivity probe | Needs `NEO4J_*` env vars |
| `Extra/` | Early ad-hoc test scripts | Superseded by `tests/` |
| `backups/` | Pre-edit copy of `pipeline_orchestrator.py` | Reference only |
