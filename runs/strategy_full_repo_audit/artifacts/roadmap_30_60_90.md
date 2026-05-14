# Roadmap — 30 / 60 / 90 days

Anchored to [docs/EXECUTION_ROADMAP.md](../../../docs/EXECUTION_ROADMAP.md)
phases (0–8). Every task has explicit "why now" / "why not now" and an
expected artifact bundle. Numbers in this file are tasks, not promises.

---

## Day 0 — current state (anchor)

- B1 / B4 / B5 / B6 / B9 / B3A / B3B / B3C / B3D landed.
- 205 unit + 5 + 22 integration tests pass.
- `false_equivalent_rate = 0.0` on FSM + picorv32 + ibex_alu + B3D cohort.
- No CLI surface that wraps the FEC engine cleanly.
- No GitHub Action.
- No continuous eval harness.

---

## 30-day plan — finish Phase 0 + start Phase 1

### T1 — B9-followup-2: strict timeout enforcement

**Priority:** 1 (highest)
**Why now.** The picorv32_regs__B refactor case runs 370–430 s wall-clock
against a 120 s `timeout_seconds`. The B9 contract holds (verdict is
`UNDETERMINED`) but the budget contract is broken. Without enforcement, a
GitHub Action that promises a per-PR budget will surface budget-violating
runs and lose trust before launch.
**Why not now.** None.
**Artifact bundle.** `runs/b9_strict_timeout/` with results.json, RESULTS.md,
unit regression that fails without the fix.
**Files allowed.** `shared/formal_equivalence.py`,
`tests/unit/test_formal_equivalence.py`.
**Next prompt.** [prompts/b8_prompt.md](../prompts/b8_prompt.md) (companion
slot — this is the immediate precursor to B8 scale work).

### T2 — B3E: widen real-RTL cohort to 5× B3D

**Priority:** 2
**Why now.** B3D is a 12-mutation soundness *floor*, not a statistical
result. A 60+-mutation, 5–10 module cohort is needed to publish anything
beyond "no false EQUIVALENT in this bounded set".
**Why not now.** Blocked only by T1 if any of the new ibex modules hits the
timeout problem.
**Artifact bundle.** `runs/b3e_real_rtl_expansion/` with module set
(ibex_decoder, ibex_id_stage, ibex_multdiv_fast added), per-module 5+
mutations, eight-metric results.json, claim_boundaries.md.
**Files allowed.** `tests/fixtures/`, `tests/integration/`,
`runs/b3e_real_rtl_expansion/`, `docs/SYSTEMVERILOG_SUPPORT.md` (claim list
update).
**Next prompt.** [prompts/b3e_prompt.md](../prompts/b3e_prompt.md).

### T3 — Eval harness MVP (Phase 5 down-payment)

**Priority:** 3
**Why now.** Every claim TapeOut publishes needs a `results.json` behind it
([eval-harness skill](../../../.claude/skills/eval-harness/SKILL.md)). A
`make eval` (or `python -m tapeoutai.eval`) entry point that runs the canonical
FSM + picorv32 + B3E cohorts and emits one combined results.json is the
unblocker for both a README and a GitHub Action.
**Why not now.** None — independent of the Action work.
**Artifact bundle.** A `tapeoutai/eval.py` module (new file under
`shared/` or a fresh package directory — TBD in the next prompt). Output:
`runs/eval_baseline/results/results.json` matching the eight-metric schema.
**Files allowed.** New `tapeoutai/` package skeleton, OR `shared/eval.py`
plus a `Makefile` target. Pick one in T3's planning prompt before
implementing.

---

## 60-day plan — Phase 1 + start Phase 2

### T4 — GitHub Action MVP (Phase 2 down-payment)

**Priority:** 4
**Why now.** With T1 (strict timeout) and T3 (eval harness) in place, the
Action becomes the smallest user-visible surface that wraps the engine.
**Why not now.** Should not start until T1 lands — a Action that
surface-violates its own budget burns trust on day 1.
**Artifact bundle.** `action.yml`, `tapeoutai/action.py` (runner entry),
fixture repo with three PRs (EQUIVALENT / NOT_EQUIVALENT / UNDETERMINED).
**Files allowed.** A new `action/` directory; no changes to
`shared/formal_equivalence.py`.
**Next prompt.** [prompts/github_action_prompt.md](../prompts/github_action_prompt.md).

### T5 — Counterexample quality (Phase 4 down-payment)

**Priority:** 5
**Why now.** B9-followup observed that 4/4 NOT_EQUIVALENT cases had empty
`differing_outputs`. The Action's PR comment will be hollow without proper
CEX rendering. Fix the parser + add a `cex_extraction_success_rate`
metric.
**Why not now.** Only after T4's first end-to-end Action run exposes the
worst-case rendering; without that, we tune in the dark.
**Artifact bundle.** Parser fix in `shared/formal_equivalence.py`, new unit
tests, `runs/cex_quality/` with measured CEX re-simulation rate against
the B3E cohort.
**Files allowed.** `shared/formal_equivalence.py`,
`tests/unit/test_formal_equivalence.py`, new `runs/cex_quality/`.

### T6 — CLI (`tapeoutai check`) (Phase 3)

**Priority:** 6
**Why now.** Once the Action runner is built, the CLI is the same code with
a different entrypoint. Cheap to ship; covers users on CI systems other
than GitHub Actions.
**Why not now.** Should follow T4 so the Action stays the canonical install
path. (See [docs/github-native-distribution skill](../../../.claude/skills/github-native-distribution/SKILL.md): the Action is primary, the CLI is the fallback.)
**Artifact bundle.** A new `tapeoutai/cli.py` (replacing the legacy
`cli.py`), pip-installable via `pyproject.toml`. Byte-identical
`results.json` vs the Action on the same input.

---

## 90-day plan — Phase 2 complete + Phase 5 stable

### T7 — Eval-harness CI gate (Phase 5 complete)

**Priority:** 7
**Why now.** Once the Action exists and the eval harness runs, wire
`false_equivalent_rate > 0 → CI fail` into the repo's own CI. Self-host the
discipline.
**Why not now.** Only after T3 stabilizes the harness.
**Artifact bundle.** A GitHub Actions workflow in the TapeOut repo itself
that runs the eval harness on every PR to `shared/formal_equivalence.py`,
fails red on any false-EQUIVALENT.

### T8 — README + first public demo

**Priority:** 8
**Why now.** Phase 2 GA is the point where adoption can begin. A README
with three real PRs against picorv32 (see
[product_wedge.md §"First demo"](product_wedge.md)) is the bottom-up
adoption fuel.
**Why not now.** Premature before T1+T4 ship.
**Artifact bundle.** `README.md` (replacing the empty one), the three demo
PRs on a public fork of picorv32, links to workflow-run artifacts.

### T9 — B7 memory abstraction (Phase 1 stretch)

**Priority:** 9
**Why now.** `picorv32_regs__B` (memory rename refactor) is the standing
B9-followup case the engine cannot close. `memory_bram` / `memory_unpack`
under the equiv flow is the right primitive. Solving this widens the
"EQUIVALENT" surface honestly — without weakening the contract.
**Why not now.** Research risk, 1–3 week effort per the FEC feasibility
audit. Should not block Phase 2 GA.
**Artifact bundle.** `runs/b7_memory_abstraction/` with results.json,
RESULTS.md, regression tests.

### T10 — KG/RAG re-evaluation (defer or kill, end of 90 days)

**Priority:** 10
**Why now.** After Phase 2 GA there will be enough real PR data to know
whether a workflow-memory layer (Phase 8) has product pull. Decide then.
**Why not now.** Premature before any user runs the Action.
**Artifact bundle.** A `docs/WORKFLOW_MEMORY_PLAN.md` if the answer is
"defer to Phase 8", or a cleanup PR retiring `kg/` if the answer is "kill".

---

## What is **explicitly NOT** in the 90-day plan

| Item | Why deferred |
|---|---|
| AI repair loop (Phase 6) | Cannot start until Phase 5 eval harness is stable. Repair without measured `repair_success_rate` is exactly the failure mode. |
| Property verification beyond accepted assertion shims (Phase 7) | Deferred per EXECUTION_ROADMAP.md until Phase 5 lands. |
| Workflow memory implementation (Phase 8) | Deferred until Phase 6 produces enough verified pairs to be useful. |
| Hosted SaaS / dashboard | Per DEFERRED_WORK.md — adds account, billing, latency without adding trust. |
| Stage 4 / physical design revival | Hard rule. |
| Multi-agent platform / orchestration platform | Category mistake; see DEFERRED_WORK.md. |
| Custom on-prem deployments | Defer until a contract requires it. |
| Marketing-grade benchmarks | Per TESTING_RULES.md — only labeled, reproducible `results.json` numbers. |

---

## Sequencing dependency graph

```
T1 (strict timeout)
   ├─→ T4 (Action MVP)         ─→ T5 (CEX quality) ─→ T8 (README/demo)
   │       └─→ T6 (CLI)
   └─→ T2 (B3E real RTL)        ─→ T7 (CI gate)

T3 (eval MVP) ─→ T7 (CI gate) ─→ T8 (README/demo)

T9 (B7 memory)  parallel, longer; not on Phase 2 critical path
T10 (KG decision)  parallel; gated on T8 user data
```

T1 + T3 are the two unblockers. They can run in parallel (different
worktrees per PARALLEL_WORKFLOW.md).
