---
description: Lightweight terminal dashboard for a runs/<task>/ bundle — readiness verdict, metrics summary, validation status, bundle, changed-files, next prompt.
---

# /task-status

Print a one-screen summary of a single `runs/<task>/`.

Wraps [scripts/task_status.py](../../scripts/task_status.py).

**Inputs you need from the user:**

- the run directory (e.g. `runs/<task_name>`)

---

## Steps

1. Confirm the run dir exists.
2. Run:

   ```bash
   python scripts/task_status.py runs/<task_name>
   ```

3. Quote the printed lines verbatim in the response.
4. If validation FAILed, propose `/validate-task` next.
5. If no bundle exists, propose `/package-task` next.
6. If `changed_files.txt` is missing, propose:

   ```bash
   python scripts/extract_changed_files.py --base main \
       --output runs/<task_name>/artifacts/changed_files.txt
   ```

---

## Hard constraints

- This command is informational. It does not modify any file.
- If the validator import fails, surface that as a real error — it
  indicates a broken scripts/ tree.
