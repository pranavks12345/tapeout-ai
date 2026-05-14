# Claim Boundaries — TapeOut AI strategy audit

Audit date: **2026-05-12**.
Source: this audit (`runs/strategy_full_repo_audit/`) plus every B-audit
under [docs/](../../../docs/) and every results.json under
[runs/](../../../runs/).

## What this audit *claims*

- The repo's wedge-relevant product surface is **a single Python module**
  (`shared/formal_equivalence.py`, 1904 LoC) plus its unit + integration
  test suite and its sv2v frontend (`foundation/sv_converter.py`,
  `foundation/dialect_detector.py` — both inside the FEC blast radius via
  `_preelaborate_sv`).
- The remaining ~30 kLoC of `agents/`, `orchestrator/`, `kg/`, `core/`,
  `dashboard.py`, `foundation/{everything except sv_converter and
  dialect_detector}` is pre-pivot scaffolding. It does not strengthen the
  wedge today.
- The B9 contract is currently honored: `false_equivalent_rate = 0` across
  every checked-in `results.json` under `runs/` (B3D 12 mutations × 2
  reps; B3C 6 mutations + 5 identity; B9-followup 24 invocations; B4 4
  cases; B6 8 cases; B9-depth 96 invocations).
- The wedge is shippable as a GitHub Action after the 30-day plan
  ([roadmap_30_60_90.md](roadmap_30_60_90.md) T1+T3) completes; the 60-day
  plan adds the Action MVP itself.
- KG/RAG in its current form does not earn its way into the MVP and
  should be retired in a cleanup PR after Phase 2 GA. A subset (the
  *shape* of `kg/opensource_miner.py` and `kg/auto_updater.py`) may be
  revived in Phase 8 under a new content-addressed substrate.
- Agents in their current form do not earn their way into the MVP.
  Stage 4 / physical / timing are dead weight and can be retired. One
  healer prompt + one verifier prompt from `agents/stage1_healing/` plus
  iverilog plumbing from `agents/stage2_verification/{simulation,testbench}_agent.py`
  may be salvageable for Phase 6 AI repair (≤ 200 LoC after rewrite).

## What this audit explicitly **does not** claim

- A specific percentage soundness on production SystemVerilog. The B3D
  cohort is a *soundness floor* (12 mutations); not enough to publish a
  rate.
- That `picorv32_regs__B` will close to EQUIVALENT after any near-term
  change. B7 memory abstraction is research-risk; the audit recommends
  shipping the wedge with `UNDETERMINED` as the honest verdict on that
  case until B7 lands.
- That the current `cli.py` is the CLI we will ship. The 60-day plan T6
  rewrites it.
- That counterexample rendering currently meets the bar. B9-followup
  documented 4/4 NOT_EQUIVALENT cases with empty `differing_outputs`;
  fixing this is T5 in the roadmap.
- That `kg/auto_updater.py` and `kg/opensource_miner.py` *as written*
  can be reused. The audit recommends salvaging the **shape**, not the
  code, under a new substrate.
- Any number from any prior `results.json` is automatically replicated by
  any *new* engine version. Per the eval-harness skill, every change
  re-runs the eval.

## Allowed external claims as of 2026-05-12

- "TapeOut AI runs formal equivalence checking on RTL pull requests."
- "For every changed module, it returns `EQUIVALENT`, `NOT_EQUIVALENT`
  with a re-simulatable counterexample, or `UNDETERMINED` /
  `ERROR` when confidence is insufficient."
- "Supports a documented subset of SystemVerilog via sv2v; hard-unsafe
  constructs (classes, foreach, streaming concatenation, unresolved
  includes) are refused with `ERROR` rather than silently elaborated."
- The reproducible benchmark statement in B3D RESULTS.md §"Allowed
  claim".

## Disallowed external claims as of 2026-05-12

- "TapeOut AI fully supports production SystemVerilog."
- "Soundness rate of X% on production RTL." (We have a *floor*, not a
  rate.)
- "Faster than commercial FEC."
- "AI auto-fixes your RTL." (Phase 6 not started.)
- Any specific percentage that is not in a checked-in `results.json`.

## What would change these boundaries

| Boundary change | Required evidence |
|---|---|
| Publish "supports production SystemVerilog" | B3E ≥ 60 mutations, ≥ 6 ibex modules, results.json with `false_equivalent_rate = 0` |
| Publish a soundness rate (not a floor) | A labeled corpus of ≥ 100 mutations across ≥ 10 real designs with results.json |
| Publish "verified at scale" | At least one named adoption case study with workflow-run artifacts |
| Publish a comparison with commercial FEC | A head-to-head benchmark on the same RTL with both tools' results.json |
| Publish "AI repair" | Phase 6 with measured `repair_success_rate` on a labeled set |

## Standing rules (CLAUDE.md §4)

These are the same hard rules that bind the strategy audit and every
future Claude Code session in this repo:

- No unsupported claims (every number traceable to a checked-in run log).
- No speculative benchmark claims (not measured = "not measured").
- Evals before features.
- No new agents without an evaluation plan.
- No Stage 4 / physical design.
- No dashboard / KG / MCP unless the user explicitly requests it.
- Stay inside the FEC blast radius for FEC tasks.
- Bounded BMC success NEVER implies forever-equivalence (B9).
