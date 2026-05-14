# Workflow checklist — every task

A printable, terse version of the 18-step lifecycle. Keep this open in
a second pane while running a task.

Long form: [docs/TASK_LIFECYCLE.md](../../../docs/TASK_LIFECYCLE.md).

---

## Step 1–4 — Setup

- [ ] `./scripts/bootstrap_worktree.sh <branch> <dir>` (or skip if
      working in the main checkout for a planning-only task)
- [ ] start a fresh Claude CLI session in the worktree
- [ ] read CLAUDE.md, docs/TESTING_RULES.md, docs/TASK_LIFECYCLE.md,
      docs/PROMPT_PATTERNS.md (the matching pattern)
- [ ] `python scripts/create_task_skeleton.py <task_name>`

## Step 5–6 — Scope and baseline

- [ ] write `runs/<task>/artifacts/allowed_files.txt` listing every
      file pattern this task may touch
- [ ] note forbidden files explicitly in the prompt
- [ ] run baseline tests:
      `python3 -m pytest tests/unit -q`

## Step 7–10 — Do the work

- [ ] implement / audit / benchmark
- [ ] run unit tests after change
- [ ] run integration tests (or note out-of-scope subsets)
- [ ] run task-specific eval if applicable

## Step 11–13 — Capture evidence

- [ ] write `runs/<task>/RESULTS.md`:
  - Task, Author, Date, Commit
  - Commands run
  - Test cases (unit / integration / real RTL / negative)
  - Failures
  - Metrics table (the eight numbers from eval-harness skill if FEC/FV/sim/repair)
  - Claim boundaries section
  - Blockers
  - Remaining risks
  - Next recommended task
  - Product-readiness verdict (default: not product-ready)
- [ ] write `runs/<task>/results/results.json` with engine config,
      cases, and all eight required metrics
- [ ] write `runs/<task>/artifacts/claim_boundaries.md` per
      [docs/CLAIM_BOUNDARY_STANDARD.md](../../../docs/CLAIM_BOUNDARY_STANDARD.md)

## Step 14–15 — Self-validate

- [ ] `python scripts/extract_changed_files.py --base main --output runs/<task>/artifacts/changed_files.txt`
- [ ] `python scripts/check_forbidden_files.py --allowed runs/<task>/artifacts/allowed_files.txt --changed runs/<task>/artifacts/changed_files.txt`  → PASS
- [ ] `python scripts/validate_task_artifacts.py runs/<task>`  → PASS

## Step 16–17 — Package and hand off

- [ ] `python scripts/package_task_artifacts.py runs/<task>`
- [ ] quote bundle path + size + SHA256 in the final summary
- [ ] confirm `runs/<task>/prompts/next_prompt.md` is concrete (not a
      TODO placeholder) — run `/next-prompt` to audit

## Step 18 — Done

- [ ] standard final-summary block printed (see
      docs/PROMPT_PATTERNS.md "standard final-summary block")
- [ ] PR / handoff includes bundle path and SHA256

---

## A task is **not done** if any of the above is unchecked, unless
the omission is explicitly documented in `RESULTS.md` under
"Blockers" or "Failures".
