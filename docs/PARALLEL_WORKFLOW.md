# PARALLEL_WORKFLOW.md

How to run multiple Claude Code sessions safely against this repo
without races, lost work, or merge conflicts.

The core rule:

> **One code-editing FEC session at a time. Planning sessions can run
> in parallel.**

Anything that edits `shared/formal_equivalence.py` or
`tests/unit/test_formal_equivalence.py` is serialized. Everything else
can be parallelized if the file scopes are disjoint.

---

## Git worktrees

We use `git worktree` to give each session its own working copy on its
own branch, so file edits in one session don't appear in another until
they're merged.

```bash
# From the main repo root
git worktree add ../rtl-autopilot-fec-fix     fec/<short-name>
git worktree add ../rtl-autopilot-action-plan plan/check-flow
git worktree add ../rtl-autopilot-eval-plan   plan/eval-harness
```

Each worktree is a real directory you can `cd` into and run Claude Code
from. When done:

```bash
git worktree remove ../rtl-autopilot-<name>   # if no useful changes
# or merge the branch via PR, then remove
```

Never edit the main checkout while a worktree-session is mid-flight on
overlapping files — that's the same race as having two editors fight.

---

## Serialization rules

### Serial (one at a time)

These touch the FEC engine or its tests. Only **one** worktree may have
uncommitted changes to these files at any moment:

- `shared/formal_equivalence.py`
- `tests/unit/test_formal_equivalence.py`
- any soundness-audit subdir under `runs/` that is currently being
  written (`runs/<audit_name>/`)

### Parallel-safe (file-scope-disjoint)

These are independent enough to run in parallel as long as each session
stays in its own scope:

- `docs/` writeup tasks (different files only)
- planning docs (`docs/CHECK_FLOW_PLAN.md`, `docs/EVAL_HARNESS_PLAN.md`,
  etc.)
- benchmark **runners** (different scripts under `benchmarks/`)
- different non-FEC modules (avoid until Phase 1+)

If two parallel sessions need to read the same file but only one writes
it, that's fine. If both might write, it isn't.

---

## Safe parallel tracks (planning-only)

These are the tracks designed to run cleanly side-by-side. All of them
output to a single, disjoint set of files. None of them edit
`shared/formal_equivalence.py`.

| Track | Output files | Triggers |
|---|---|---|
| Formal verification plan | `docs/FORMAL_VERIFICATION_PLAN.md` | how to extend beyond FEC to property checking (Phase 7) |
| Simulation plan | `docs/SIMULATION_PLAN.md` | how simulation fits as a fallback / ground truth (eval-harness skill) |
| GitHub Action plan | `docs/CHECK_FLOW_PLAN.md` | `/build-check-flow` command output |
| Eval harness plan | `docs/EVAL_HARNESS_PLAN.md` | how to wire continuous eval into CI (Phase 5) |
| Workflow-memory plan | `docs/WORKFLOW_MEMORY_PLAN.md` | Phase 8 design — what to remember across PRs |

All five can be developed concurrently in separate worktrees with no
file-scope overlap.

---

## Recommended worktree layout

For a typical week of work, a healthy layout looks like:

```
~/startup_yc/
  rtl-autopilot/                       # main checkout — read-only orientation
  rtl-autopilot-fec-current/           # the one active FEC code-edit branch
  rtl-autopilot-plan-action/           # planning: GitHub Action
  rtl-autopilot-plan-eval/             # planning: eval harness
  rtl-autopilot-plan-formal/           # planning: formal property verification
```

Each parallel session opens Claude Code from its own worktree dir, with
its own branch.

---

## What NOT to parallelize

- Two FEC code-editing sessions. Even if they "look disjoint" they
  share the parser, the contract, and the test file.
- Two sessions writing to the same `runs/<audit_name>/` dir. Pick one
  owner per audit.
- Two sessions both modifying `CLAUDE.md`, `EXECUTION_ROADMAP.md`,
  `DEFERRED_WORK.md`, or `MEMORY.md`. These are coordination files and
  must be edited serially.
- A code-edit session running while a benchmark eval is in flight on
  the same engine. Wait for the eval to complete and the
  `results.json` to land, then start the edit.

---

## Coordination tax

Before opening a new worktree:

1. Check `git branch -a` for an existing branch on the same area.
2. Check open PRs to see if another session already touched these files.
3. Pick a branch name that telegraphs scope: `fec/<short>`,
   `plan/<short>`, `eval/<short>`. No generic `wip` or `claude-1`.

The cost of one minute of coordination here saves a multi-hour merge
conflict later.
