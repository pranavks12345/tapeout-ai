# WORKTREE_PLAYBOOK.md — running multiple Claude sessions safely

This is the operational playbook for `git worktree`-based parallelism in
this repo. It is the *how-to* companion to [PARALLEL_WORKFLOW.md](PARALLEL_WORKFLOW.md)
(the *rules*).

The standing rule is unchanged: **one code-editing FEC session at a time;
planning sessions can run in parallel as long as file scopes are disjoint.**
This doc describes how to actually do that without breaking things.

---

## Setup

```bash
# Bootstrap a worktree using the helper. From the main repo root:
./scripts/bootstrap_worktree.sh fec/<short-name>     ../rtl-autopilot-fec-current
./scripts/bootstrap_worktree.sh plan/<short-name>    ../rtl-autopilot-plan-<short>
./scripts/bootstrap_worktree.sh eval/<short-name>    ../rtl-autopilot-eval-<short>
```

Each worktree is its own working copy on its own branch. Open a fresh
Claude CLI session inside the worktree. **Never reuse a session across
worktrees.**

---

## A healthy weekly layout

```
~/startup_yc/
  rtl-autopilot/                       # main checkout — read-only orientation
  rtl-autopilot-fec-current/           # the one active FEC code-edit branch
  rtl-autopilot-plan-action/           # planning: GitHub Action
  rtl-autopilot-plan-eval/             # planning: eval harness
  rtl-autopilot-plan-formal/           # planning: formal property verification
```

At most **one** worktree at a time may edit `shared/formal_equivalence.py`
or `tests/unit/test_formal_equivalence.py`. Multiple worktrees may edit
disjoint planning docs concurrently.

---

## Safe parallel tracks (today)

These tracks have known-disjoint file scopes. Pick any two and they will
not race.

| Track | Allowed files | Forbidden files |
|---|---|---|
| FEC fix (one at a time) | `shared/formal_equivalence.py`, `tests/unit/test_formal_equivalence.py`, `runs/<audit_name>/**` | every other source path |
| SV frontend | `foundation/sv_converter.py`, `foundation/dialect_detector.py`, `tests/unit/test_formal_equivalence.py` (frontend tests), `runs/<task>/**` | the rest of `shared/`, every other source path |
| Action plan | `docs/CHECK_FLOW_PLAN.md`, `runs/<task>/**` | every source path |
| Eval-harness plan | `docs/EVAL_HARNESS_PLAN.md`, `runs/<task>/**` | every source path |
| Formal-verification plan | `docs/FORMAL_VERIFICATION_PLAN.md`, `runs/<task>/**` | every source path |
| Workflow-memory plan | `docs/WORKFLOW_MEMORY_PLAN.md`, `runs/<task>/**` | every source path |
| Strategy audit | `runs/<task>/**`, optional new `docs/*.md` (no edits to existing source docs) | every source path |
| Operating-system v2 (this kind of task) | `scripts/**`, `docs/<NEW>.md`, `.claude/commands/**`, `.claude/skills/**`, `Makefile`, `runs/<task>/**` | every source path under `shared/`, `foundation/`, `agents/`, etc. |

If you cannot fit your task into one of these rows, write a new row
into this table first.

---

## File-scope checklist before opening a new worktree

Before `git worktree add`:

1. **List the files you intend to write.** If `shared/formal_equivalence.py`
   is on the list, check `git worktree list` for an existing FEC-edit
   worktree. If one exists, stop and either finish or merge that one first.
2. **Check open PRs.** `gh pr list --state open` — does another PR
   already touch these files?
3. **Pick a branch name that telegraphs scope.** `fec/<short>`,
   `plan/<short>`, `eval/<short>`, `sv/<short>`, `ops/<short>`. No
   generic `wip`, `claude-1`, `tmp`.
4. **Declare the allow-list.** Write `runs/<task>/artifacts/allowed_files.txt`
   before writing code. It is the input to
   `scripts/check_forbidden_files.py` after the fact, and a forcing
   function for clarity.

---

## When two worktrees actually share state

Some files are coordination files and must be edited serially even
across planning sessions:

- `CLAUDE.md`
- `docs/EXECUTION_ROADMAP.md`
- `docs/DEFERRED_WORK.md`
- `docs/PARALLEL_WORKFLOW.md`
- `docs/TASK_LIFECYCLE.md`
- `docs/STARTUP_STRATEGY.md`
- `docs/ARCHITECTURE_ROADMAP.md`
- this file

If a task needs to edit any of these, that task takes the coordination
lock. Other sessions wait or rebase.

---

## How parallel sessions hand off

When a planning session finishes:

1. Commit the worktree branch.
2. Run `python scripts/validate_task_artifacts.py runs/<task>` → PASS.
3. Run `python scripts/package_task_artifacts.py runs/<task>`.
4. Print the bundle path + SHA256 in the final summary.
5. Push the branch and open a PR (or hand off the bundle).
6. After merge: `git worktree remove ../rtl-autopilot-<name>`.

When an FEC code-edit session finishes:

1. As above, plus:
2. Verify `false_equivalent_rate = 0` on the labeled benchmark set
   (FSM + picorv32 + B3D + B3E + any others touched).
3. Verify the regression test in `tests/unit/test_formal_equivalence.py`
   would have failed without the fix.
4. The bundle is mandatory; soundness-relevant tasks do not skip it.

---

## Common worktree mistakes (and the fix)

| Mistake | Fix |
|---|---|
| Two worktrees with uncommitted edits to `shared/formal_equivalence.py` | Stash the second, finish the first, then rebase. |
| Editing `CLAUDE.md` in a planning worktree | Move the edit to the main checkout (or to a dedicated coordination worktree); planning tasks should not need to touch CLAUDE.md. |
| Generating `runs/<task>/` in the main checkout | Re-create the worktree first; the lifecycle assumes one task per branch. |
| Forgetting to write `allowed_files.txt` | Do it before committing. `check_forbidden_files.py` catches the violation; better to catch it earlier. |
| Two worktrees write to the same `runs/<task>/` dir | Don't. One task = one task name = one run dir = one bundle. Pick distinct task names. |

---

## Cleanup

```bash
# When a worktree is fully merged or definitively abandoned:
git worktree remove ../rtl-autopilot-<name>

# Periodically:
git worktree prune
git branch -d <merged-branch>            # locally
git push origin --delete <merged-branch> # remote, only when the PR is closed
```

A stale worktree directory holds a lock on `.git/worktrees/` and can
cause confusing errors. Run `git worktree list` weekly.

---

## See also

- [docs/PARALLEL_WORKFLOW.md](PARALLEL_WORKFLOW.md) — the rules.
- [docs/TASK_LIFECYCLE.md](TASK_LIFECYCLE.md) — the per-task lifecycle.
- [docs/PROMPT_PATTERNS.md](PROMPT_PATTERNS.md) — what each parallel
  track's prompt should say.
- [scripts/bootstrap_worktree.sh](../scripts/bootstrap_worktree.sh) — the
  helper that creates a worktree and prints the onboarding reminders.
