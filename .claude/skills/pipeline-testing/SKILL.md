---
name: pipeline-testing
description: The eight required metrics, JSON schema, real-RTL + negative case rules. End-to-end pipeline eval.
---

# Skill: pipeline-testing

## When to use
- Any task changes `foundation/`, `agents/`, `orchestrator/`, `shared/formal_equivalence.py`, `shared/validation.py`.
- A task adds a new stage or new agent.
- A task is asked "is this ready to ship?".
- A task writes a number into a doc, README, commit, or RESULTS.md.

## What to read first
- `docs/TESTING_RULES.md` (the binding doc).
- `docs/CLAIM_BOUNDARY_STANDARD.md`.
- `.claude/skills/eval-harness/SKILL.md` (legacy; same schema, FEC framing — still valid).
- `docs/DASHBOARD_AND_OUTPUT_PLAN.md` §"results.json schema".

## The eight metrics

For any task touching FEC / FV / sim / AI repair / optimization / verification, report:

| Metric | Definition |
|---|---|
| `false_safe_rate` | Fraction of runs labeled `EQUIVALENT` / `OK` / `clean` that were actually wrong. **Release-blocker if non-zero.** |
| `false_unsafe_rate` | Fraction of runs labeled `NOT_EQUIVALENT` / `ERROR` that were actually correct. |
| `undetermined_rate` | Fraction of runs that honestly returned `UNDETERMINED`. **Acceptable.** |
| `timeout_rate` | Fraction of runs that hit the wall-clock budget. |
| `cex_extraction_success_rate` | Fraction of `NOT_EQUIVALENT` runs whose counterexample re-simulates and reproduces divergence. |
| `mean_runtime_s` | Mean wall-clock on the test set. |
| `p95_runtime_s` | p95 wall-clock on the test set. |
| `reproducibility` | `byte_identical` vs `drifted` vs `not_measured`, running the harness twice. |

## What to produce
- `runs/<task>/results/results.json` matching the canonical schema.
- A labeled set of fixtures (real RTL **and** at least one negative case).
- A runner under `runs/<task>/scripts/` that reproduces the JSON byte-identically.
- A `RESULTS.md` with metrics table + claim boundaries + product-readiness verdict.

## What not to do
- Do not collapse `UNDETERMINED` into `EQUIVALENT` to clean up a table.
- Do not re-run with looser settings until the verdict flips.
- Do not quote a metric without a checked-in `results.json`.
- Do not skip the negative case because "we handle those gracefully" — prove it.
- Do not skip the real RTL case because "synthetic covers it" — it doesn't.

## Reproducibility contract

A run is reproducible iff:
- `model + temperature + seed` are pinned per agent call.
- Tool versions (Yosys, iverilog, Verilator, sv2v, OpenROAD, Magic, netgen) are pinned in `tools.yaml`.
- PDK liberty hash is recorded.
- All inputs (RTL, SDC, VCD, NL) are byte-stable.
- `reproducer.sh` regenerates `results.json` byte-identically (modulo timestamps).

## Eval cohorts

| Cohort | Where | Stage 1 | Stage 2 | Stage 3 | Timing | Stage 4 |
|---|---|---|---|---|---|---|
| Golden tests (18) | `golden_tests/` | yes | n/a | n/a | n/a | n/a |
| NYU FSM (100) | `benchmarks/designs/fsms/` | smoke | smoke | smoke | smoke | smoke (subset) |
| Mutation cohort | `benchmarks/fsm_mutation_seeder.py` | yes (post-seeder-fix) | n/a | n/a | n/a | n/a |
| picorv32 (real CPU, Verilog) | `benchmarks/designs/picorv32/` | yes | yes | yes (post-splice-fix) | yes | attempt with failure boundary |
| ibex (real CPU, SV) | `benchmarks/designs/ibex/` | needs SV pre-elab | yes | yes | yes | attempt with failure boundary |
| SV cohort (5 fixtures) | `tests/fixtures/sv_real_rtl_benchmark/` | yes | yes | yes | n/a | n/a |
