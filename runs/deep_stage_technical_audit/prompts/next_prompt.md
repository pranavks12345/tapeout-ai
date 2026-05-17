# next_prompt.md — start the next implementation session

The single highest-leverage implementation task surfaced by the deep audit is:

**`pipeline_contract_lock`** — see [pipeline_contracts_implementation_prompt.md](pipeline_contracts_implementation_prompt.md).

Type-only; no behaviour change; every other P0 fix reads or writes the types this locks.

If the priority shifts toward closing the largest soundness hole *first*, run [stage1_fec_gating_prompt.md](stage1_fec_gating_prompt.md) instead — both paths converge in 2 sessions, and **task 1 first** is the audit's recommendation.

Other implementation prompts in this run:

- [pipeline_contracts_implementation_prompt.md](pipeline_contracts_implementation_prompt.md) — task 1 (recommended next).
- [stage1_fec_gating_prompt.md](stage1_fec_gating_prompt.md) — task 2 (largest soundness gain).
- [foundation_hardening_prompt.md](foundation_hardening_prompt.md) — task 4 (typed UnifiedDatabase).
- [stage3_splice_cex_prompt.md](stage3_splice_cex_prompt.md) — tasks 3 + 9 (picorv32 unblocker + CEX replay).
- [stage2_coverage_prompt.md](stage2_coverage_prompt.md) — task 7 (real coverage numbers).
- [stage4_robustness_prompt.md](stage4_robustness_prompt.md) — task 8 (Linux real DRC/LVS + timing sanity).
- [memory_reboot_prompt.md](memory_reboot_prompt.md) — task 6 (Tier 0 JSONL).
- [eval_harness_prompt.md](eval_harness_prompt.md) — task 12 (end-to-end metrics).
- [dashboard_output_prompt.md](dashboard_output_prompt.md) — task 11 (canonical bundle).

Each prompt is self-contained: declares scope, allowed files, forbidden files, required tests, required `RESULTS.md`/`results.json`, required claim boundaries, final bundle.
