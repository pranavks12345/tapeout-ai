# stage3_splice_cex_prompt.md

## Task

Two paired sub-tasks (recommend doing them in one session, but they may be split):

1. **`s3_module_splice_fix`** (roadmap task 3) — replace the inline splice in `power_optimizer.py:474` and `area_optimizer.py` with a tested splicer that:
   - Matches `endmodule` with a regex (handles `endmodule : label` and `endmodule // comment`).
   - **Rejects** any AI-returned `optimized_module` containing more than one `module … endmodule` block.
   - Re-parses after splice and asserts the same module count as before.
   - This is the picorv32 ~0 %-gain unblocker.

2. **`s3_cex_replay_loop`** (roadmap task 9) — when `FEC` returns `NOT_EQUIVALENT`, format the CEX into the next-attempt prompt instead of just reverting; bound by `max_attempts_per_technique = 3` and stage budget.

Read first:
- [runs/deep_stage_technical_audit/artifacts/stage3_optimization_deep_audit.md](../artifacts/stage3_optimization_deep_audit.md)
- [runs/deep_stage_technical_audit/artifacts/fec_deep_audit.md](../artifacts/fec_deep_audit.md)
- [docs/FEC_INTEGRATION_PLAN.md](../../../docs/FEC_INTEGRATION_PLAN.md)
- [docs/TESTING_RULES.md](../../../docs/TESTING_RULES.md)

## Allowed files

For sub-task 1 (`s3_module_splice_fix`):
- `agents/stage3_optimization/module_splice.py` (NEW) — `split_modules(code) -> list[ModuleSlice]`, `splice_module(code, slice, new_module_code) -> str`.
- `agents/stage3_optimization/power_optimizer.py` (small edit — call new splicer).
- `agents/stage3_optimization/area_optimizer.py` (small edit — call new splicer).
- `tests/unit/test_module_splice.py` (NEW).
- `runs/s3_module_splice_fix/`.

For sub-task 2 (`s3_cex_replay_loop`):
- `agents/stage3_optimization/cex_replay.py` (NEW) — `replay_cex_as_hint(cex) -> str`, `repair_with_cex(opp, prev_response, cex) -> str`.
- `agents/stage3_optimization/stage3_orchestrator.py` (small edit — invoke replay before move-on).
- `tests/integration/test_s3_cex_replay.py` (NEW).
- `runs/s3_cex_replay_loop/`.

## Forbidden files

Everything not listed above. No edits to `shared/formal_equivalence.py`.

## Behaviour constraints

### Splice fix
- Splice MUST be byte-exact (`code[:start] + new_module + code[end:]`).
- AI response containing `>1` `module X` definition → rejected; record reason in the technique attempt log.
- AI response renaming the module → rejected (already enforced; keep the check).
- Post-splice re-parse MUST produce the same module count as pre-splice.

### CEX replay
- On FEC `NOT_EQUIVALENT`, format the CEX (input assignment + differing outputs) into a natural-language hint:
  ```
  The previous transformation produced behavior-changing code. At cycle <k>, with inputs <…>, the original outputs <…> but the optimized outputs <…>. Specifically the divergence is on output <signal>. Re-attempt the optimization preserving the behavior on this case.
  ```
- Re-prompt the LLM with the hint + original opportunity description.
- Re-FEC.
- Bound `attempts < 3` per technique AND stage budget.
- On `UNDETERMINED` or `ERROR`: revert and move on (do NOT retry — those aren't fixable by re-prompting).

## Required tests

### Sub-task 1
1. **Unit.** `split_modules` round-trips a 1-module file: `splice_module(code, slice, mod_code) == code`.
2. **Unit.** `split_modules` on a 3-module file finds 3 slices; re-splicing each preserves byte equality.
3. **Unit.** `splice_module` rejects AI return with 2 `module ... endmodule` blocks.
4. **Unit.** `split_modules` handles `endmodule : top` and `endmodule  // top`.
5. **Integration.** picorv32 Stage 3 attempt: splice does not produce duplicate `module picorv32` blocks; FEC verdict is no longer `designs differ on []`.

### Sub-task 2
1. **Unit.** `replay_cex_as_hint(cex)` produces a hint string of bounded length.
2. **Integration.** On a fixture where the first attempt FEC-rejects and CEX points at a specific signal, the second attempt with the hint produces `EQUIVALENT`.
3. **Integration.** A genuinely behaviour-changing transform (drop a register) FEC-rejects on every attempt; the loop terminates at `attempts=3`; no false `EQUIVALENT` shipped.

## Required eight metrics

For both sub-tasks, in `RESULTS.md`:
- `false_safe_rate = 0.0`.
- Per-technique `verdict_flip_rate` (fraction where CEX-replay changed verdict to `EQUIVALENT`).
- `cex_extraction_success_rate` ≥ baseline.
- `mean_runtime_s`, `p95_runtime_s`, `reproducibility=byte_identical`.

## Required artifacts (per sub-task)

- `RESULTS.md`.
- `results/results.json`.
- `artifacts/{technique_attempts.jsonl, fec_verdicts.jsonl, cex/, changed_files.txt, allowed_files.txt}`.
- `claim_boundaries.md`.
- `reproducer.sh`.

## Done criteria

- All tests pass.
- picorv32 measurable before/after (any sign-correct delta acceptable; the splice fix is about correctness, not gain).
- `make forbidden-file-check` + `make validate-task` pass.

## Final bundle

`make package-task TASK=<sub-task>`. Print path, size, SHA256 per sub-task.
