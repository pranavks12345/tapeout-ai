---
description: Diff a runs/<task>/artifacts/changed_files.txt against an allowed_files.txt allow-list. Fail if any change is outside the declared blast radius.
---

# /forbidden-file-check

Verify that everything a task changed lives inside its declared
allow-list.

Wraps [scripts/check_forbidden_files.py](../../scripts/check_forbidden_files.py).

**Inputs you need from the user:**

- the run directory (e.g. `runs/<task_name>`)
- (optional) explicit paths to `allowed_files.txt` / `changed_files.txt`
  if they are not in the conventional locations

---

## Steps

1. Confirm the run dir exists.
2. If `runs/<task>/artifacts/changed_files.txt` is missing, generate
   it:

   ```bash
   python scripts/extract_changed_files.py --base main \
       --output runs/<task_name>/artifacts/changed_files.txt
   ```

3. Confirm `runs/<task>/artifacts/allowed_files.txt` exists. If it
   does not, surface that the task did not declare its allow-list and
   stop. Do not invent one.
4. Run:

   ```bash
   python scripts/check_forbidden_files.py \
       --allowed runs/<task_name>/artifacts/allowed_files.txt \
       --changed runs/<task_name>/artifacts/changed_files.txt
   ```

5. Report PASS / FAIL verbatim, and quote each violating file.

---

## Allow-list format (short version)

- one path per line; blank lines and `#`-comments ignored
- exact paths match verbatim
- `dir/*` — any file *directly* under `dir/`
- `dir/**` — any file recursively under `dir/`
- `dir/*.py` — fnmatch-style glob

---

## Hard constraints

- A failing check is a real failure. Do not silently widen the
  allow-list to make the check pass — that defeats the purpose of
  having declared one.
- For FEC tasks, the allow-list is governed by
  [.claude/skills/fec-soundness/SKILL.md](../skills/fec-soundness/SKILL.md).
  Widening it requires explicit user approval and a documented reason.
- If a legitimate file is outside the allow-list, the correct fix is
  usually to *not* change that file in this task, and open a separate
  task for it.
