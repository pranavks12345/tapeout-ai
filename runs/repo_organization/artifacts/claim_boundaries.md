# Claim boundaries — repo_organization

## What works

- `README.md` explains the project, pipeline, status, quickstart, layout and workflow. Every number in it links to a checked-in run log or benchmark file.
- `docs/README.md` and `runs/README.md` index all 49 docs and 29 task records. Superseded pivot-era docs are labelled as historical.
- The repo root holds only entry points (`cli.py`, `dashboard.py`, `report_generator.py`), top-level docs, and config.
- `utils/neo4j_client.py`, `kg/neo4j_loader.py` and `kg/knowledge_scraper.py` read credentials from the environment. A scan of the tracked tree and every bundle zip finds no remaining copies.
- Unit and integration suites give the same results before and after. A bare `pytest` now collects cleanly.
- `legacy/verify_pipeline.py` and `legacy/run_tests.py` still run from their new location.

## What does not work / is not done

- **The secrets are still in git history**, in every commit before `bbbca0f` and on other branches. The working tree is clean, but anyone with read access to the history can recover them. Only rotating the credentials fixes that.
- `legacy/main.py` is still broken (it was before; it was moved, not fixed).
- `tests/unit/test_cdc.py`, `test_simulation.py` and `test_testbench.py` are excluded, not repaired.
- Historical `runs/*/RESULTS.md` files still cite the old root paths.

## What is unknown

- Whether any tooling outside this repo invoked the moved root scripts or root-level bundle paths.
- Whether the credentials were ever used by a third party. The repo returned HTTP 404 to an unauthenticated API request on 2026-12-04, so it appears to be private.
