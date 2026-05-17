# stage1_build_prompt.md — `s1_fec_gate_against_original`

Runs after `pipeline_contract_lock` and `s1_legacy_duplicate_cleanup` + `s1_verifier_lint_miscount_fix`.

## Prompt to paste into the next Claude Code session

> You are continuing the RTL-AUTOPILOT reset. Read [CLAUDE.md](../../../CLAUDE.md), [.claude/skills/agent-design/SKILL.md](../../../.claude/skills/agent-design/SKILL.md), [.claude/skills/pipeline-testing/SKILL.md](../../../.claude/skills/pipeline-testing/SKILL.md), [docs/AGENT_SYSTEM_DESIGN.md §"S1-Healer"](../../../docs/AGENT_SYSTEM_DESIGN.md), [docs/RTL_TO_GDSII_PIPELINE.md §"Stage 1"](../../../docs/RTL_TO_GDSII_PIPELINE.md), [shared/formal_equivalence.py](../../../shared/formal_equivalence.py) first.
>
> Task: **`s1_fec_gate_against_original`**. Goal: ensure healed RTL is FEC `EQUIVALENT` against the original input (when an original exists and intent does not allow behavior change). Today Stage 1 only checks compile-clean; this task adds the FEC gate.
>
> Allowed files:
> - `shared/fec_gate.py` (NEW) — wraps `formal_equivalence` with the policy
> - `agents/stage1_healing/ultimate_healer_agent.py` — call `fec_gate` after every heal attempt; revert on `NOT_EQUIVALENT`
> - `agents/stage1_healing/stage1_orchestrator.py` — surface `Stage1Result.fec_against_original`
> - `tests/integration/test_s1_fec_gate.py` (NEW)
> - `tests/fixtures/golden_tests/` (read-only)
> - `runs/s1_fec_gate_against_original/**`
>
> Forbidden:
> - Modifying `shared/formal_equivalence.py` (preserve B9 contract verbatim).
> - Weakening the gate (`UNDETERMINED` does NOT mean accept).
> - Stage 2/3/4 changes.
>
> Evidence required (8 metrics):
> - `false_safe_rate` on golden_tests + mutation cohort.
> - `false_unsafe_rate`.
> - `undetermined_rate`.
> - `timeout_rate`.
> - `cex_extraction_success_rate` on `NOT_EQUIVALENT` cases.
> - `mean_runtime_s` + `p95_runtime_s` for healing + gate together.
> - `reproducibility` byte-identical across two runs.
>
> Done criterion: `runs/s1_fec_gate_against_original/RESULTS.md` has `Verdict: product-ready` only if `false_safe_rate=0`; otherwise `not product-ready`. `make validate-task` PASS; `make forbidden-file-check` PASS.

## Why this task second (after contracts)

- Stage 1's missing FEC gate is the single highest-trust gap in the pipeline.
- It directly enables `s3_cex_replay_loop` (Stage 3 CEX feedback uses the same gate plumbing).
- It uses the strongest asset (`shared/formal_equivalence.py`) without modifying it.

## Reference

- `docs/AGENT_SYSTEM_DESIGN.md` §"S1-Healer".
- `runs/b9_followup_2_strict_timeout/` — most recent FEC strict-timeout work.
