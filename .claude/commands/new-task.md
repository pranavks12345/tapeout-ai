---
description: Create a standard task skeleton under runs/<task>/ with templated RESULTS.md, results.json, claim_boundaries.md, next_prompt.md.
---

# /new-task

Creates a fresh task skeleton at `runs/<task_name>/` with the templated
files the lifecycle requires. Wraps
[scripts/create_task_skeleton.py](../../scripts/create_task_skeleton.py).

**Inputs you need from the user before starting:**

- the task name (kebab- or snake_case; will become the run dir name)
- whether to overwrite an existing skeleton (`--force`)

If the name is missing, ask once and stop.

---

## Steps

1. Confirm the task name and that no existing `runs/<task_name>/`
   conflicts (unless `--force`).
2. Run:

   ```bash
   python scripts/create_task_skeleton.py <task_name>
   ```

3. Open the generated `runs/<task_name>/RESULTS.md` and fill in the
   header fields (Task, Author, Date, Commit).
4. Open `runs/<task_name>/prompts/next_prompt.md` and stub the next
   prompt (it can be a TODO at this point — finalize at end of task).
5. Read [docs/TASK_LIFECYCLE.md](../../docs/TASK_LIFECYCLE.md) and the
   matching pattern in
   [docs/PROMPT_PATTERNS.md](../../docs/PROMPT_PATTERNS.md).

Do not start the actual task in this command — that's a separate
session.

---

## Hard constraints

- Do not overwrite an existing `runs/<task_name>/` without `--force`.
- Do not edit any file outside the new `runs/<task_name>/` tree.
- Do not pre-populate metrics with fabricated numbers — leave them
  `null` until measured.
