# RESULTS.md — repo_organization

**Task.** Make the repository easy to navigate for an outside reviewer: write the README, index docs/ and runs/, clear clutter from the repo root, and remove hardcoded credentials. No pipeline behaviour changes.
**Author.** Claude Opus 5.5 (Claude Code), with Pranav
**Date.** 2026-12-04
**Commit at start.** `54542d6` (`origin/main`; local branch fast-forwarded to it first). Branch: `repo-organization`.
**Verdict.** **Done (docs / housekeeping task).** Not a product-readiness claim; no pipeline behaviour changed.

## Objective

The repo is about to be reviewed by an outside engineering team. Before this task, `README.md` was empty and the root held 52 tracked files and 23 directories: 25 bundle zips, PLY parser caches, zero-byte tool sentinels, Finder duplicates, and a dozen dead scripts. Three secrets were also hardcoded in tracked source.

## Context files

- CLAUDE.md (§4 hard rules: no silent deletes, no unsupported claims, blast radius)
- docs/TASK_LIFECYCLE.md, docs/TESTING_RULES.md, docs/CLAIM_BOUNDARY_STANDARD.md
- runs/*/RESULTS.md (source of every number in README.md and runs/README.md)

## Allowed files

See [artifacts/allowed_files.txt](artifacts/allowed_files.txt). Implementation code was touched only to replace hardcoded credentials with environment reads (`utils/neo4j_client.py`, `kg/neo4j_loader.py`, `kg/knowledge_scraper.py`) and to re-anchor paths in moved legacy scripts.

## Forbidden files

```
shared/formal_equivalence.py   shared/types.py
agents/**  orchestrator/**  foundation/**  core/**
kg/** (except the two credential lines above)
cli.py  dashboard.py
```

## Commits

| Commit | Change |
|---|---|
| `security: load credentials from the environment…` | Neo4j password, Anthropic key and StackOverflow key → env vars; redacted from an audit artifact and its bundle; `.env.example` |
| `chore: ignore generated artifacts…` | Untracked `parser.out`, `parsetab.py`, `temp.vvp`, `_NNN_:` sentinels, 5 byte-identical `* 2.*` Finder copies, empty `tests/fixtures 2/`; expanded `.gitignore` |
| `chore: move task bundles…` | 25 bundles → `bundles/`; packaging script writes there; `task_status` falls back to root |
| `chore: move pre-reset scripts…` | 12 dead root entries → `legacy/` with README; path anchoring fixed |
| `test: add pytest.ini…` | Bare `pytest` no longer aborts on 3 import-broken legacy scripts |
| `docs: add navigable indexes…` | `docs/README.md`, `runs/README.md` |
| `docs: write the project README` | `README.md` |
| `docs(CLAUDE.md): refresh test-suite facts…` | Corrected stale FEC (84 → 182) and integration test facts |

## Commands run

```bash
git fetch origin && git merge --ff-only origin/main        # 2928491 -> 54542d6
git switch -c repo-organization
make new-task TASK=repo_organization

# Baseline tests (before any change)
python -m pytest tests/unit -q --ignore=tests/unit/test_cdc.py \
  --ignore=tests/unit/test_simulation.py --ignore=tests/unit/test_testbench.py
python -m pytest tests/integration -q

# Secret scan of tracked files and bundle zips. SECRET_RE holds prefixes of the
# three leaked values; it is deliberately not written down here.
git grep -nIE "$SECRET_RE" -- . ':!*.zip'
for z in bundles/*.zip; do unzip -p "$z" | grep -aqE "$SECRET_RE" && echo "$z"; done
git grep -nIE "sk-ant-[A-Za-z0-9_-]{10}|(password|api_key|secret|token)['\"]?\s*[:=]\s*['\"][A-Za-z0-9_-]{12,}"  # generic

# Moved legacy scripts still run
(cd legacy && python verify_pipeline.py)
python legacy/run_tests.py --help
python scripts/task_status.py runs/smoke_test_task        # finds bundle in bundles/

# After all changes
python -m pytest tests/unit -q                            # pytest.ini applies ignores
python -m pytest tests/integration -q
make changed-files TASK=repo_organization BASE=origin/main
make forbidden-file-check TASK=repo_organization
python scripts/validate_task_artifacts.py runs/repo_organization
python scripts/validate_test_realism.py runs/repo_organization
make package-task TASK=repo_organization                  # verified, zip not committed (see Packaging)
```

## Tests run

| Case | Type | Expected | Actual | Pass? |
|---|---|---|---|---|
| Unit suite, baseline at `54542d6` | regression | all pass | 328 passed, 1 skipped | ✓ |
| Integration suite, baseline | regression | all pass | 120 passed, 1 skipped (184 s) | ✓ |
| Unit suite after changes, bare `pytest tests/unit` | regression | same as baseline | 328 passed, 1 skipped | ✓ |
| Integration suite after changes | regression | same as baseline | 120 passed, 1 skipped (222 s) | ✓ |
| `legacy/verify_pipeline.py` after move | artifact inspection | runs | 97 passed, 0 failed, 1 skipped | ✓ |
| Secret scan after fix (tree + all zips) | negative | 0 hits | 0 hits | ✓ |
| Links in README.md and the 4 new index READMEs | artifact inspection | all resolve | 0 broken | ✓ |
| Forbidden-file check | artifact inspection | PASS | PASS | ✓ |

## Metrics

| Metric | Value |
|---|---|
| tracked root-level files, before → after (`git ls-tree`) | 52 → 15 |
| root-level directories, before → after | 23 → 19 |
| hardcoded secrets in tracked tree, before → after | 3 → 0 (still in git history) |
| bundles moved to `bundles/` | 25 |
| entries moved to `legacy/` | 12 |
| files untracked (kept on disk) | 13 |
| false_equivalent_rate | n/a (no FEC surface touched) |

## Claim boundaries

See [artifacts/claim_boundaries.md](artifacts/claim_boundaries.md).

- **What works.** Clean root; README, docs and runs indexes with every number linked to a run log; credentials read from env; unit and integration suites unchanged; moved legacy scripts still run.
- **What does not work.** The three secrets remain in git history on every branch that contains them. Only rotating them closes that.
- **What is unknown.** Whether anything outside this repo (personal scripts, CI elsewhere) invoked the moved root scripts by their old paths.

## Packaging

`make package-task` works and writes to `bundles/` (verified: 107 files, 2.23 MiB). The zip was **not committed**. Its changed-file list is mostly the 25 moved bundle zips, plus the untracked `parser.out` still on disk, so it would add 2 MB of duplicates. This folder is the canonical record.

## Blockers

None. Pushing to GitHub is left for the user to approve.

## Remaining risks

- Historical `runs/*/RESULTS.md` files still mention root paths like `main.py` and `<task>_bundle.zip`. They are records of past state, so they were left unchanged.
- `docs/SYSTEM_STATE.md` is an April 2026 snapshot. The README points to CLAUDE.md §2 for current status.

## Next recommended task

See [prompts/next_prompt.md](prompts/next_prompt.md). Resume the roadmap at `linux_sign_off_validation`.

## Product-readiness verdict

**not product-ready.** This is a docs/housekeeping task (`task_kind = docs`). It makes no claim about the pipeline's product readiness, which remains `broad_product_ready = False` per [end_to_end_real_corpus_validation](../end_to_end_real_corpus_validation/RESULTS.md) until Linux sign-off runs.
