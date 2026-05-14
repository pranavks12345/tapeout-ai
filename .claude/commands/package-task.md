---
description: Zip a runs/<task>/ directory (plus optional doc_index.txt / changed_files.txt extras) into <task>_bundle.zip and print path + size + SHA256.
---

# /package-task

Bundle a `runs/<task>/` directory into the canonical
`<task>_bundle.zip` at the repo root.

Wraps [scripts/package_task_artifacts.py](../../scripts/package_task_artifacts.py).

**Inputs you need from the user:**

- the run directory (e.g. `runs/<task_name>`)

---

## Steps

1. Confirm the run dir exists.
2. (Recommended) run `/validate-task` first — packaging an invalid
   bundle helps nobody.
3. (Recommended) ensure `artifacts/changed_files.txt` is current via
   `/forbidden-file-check` or `python scripts/extract_changed_files.py`.
4. (Optional) write `runs/<task>/artifacts/doc_index.txt` listing any
   docs outside the run dir that should be included in the bundle
   (one path per line, relative to repo root, `#` for comments).
5. Run:

   ```bash
   python scripts/package_task_artifacts.py runs/<task_name>
   ```

6. Quote the four printed lines verbatim in the task's final summary:
   - absolute bundle path
   - file count
   - size (bytes + human-readable)
   - SHA256

---

## What this command does NOT do

- It does not validate. Run `/validate-task` first.
- It does not delete prior bundle versions. If `<task>_bundle.zip`
  exists, it is overwritten.
- It does not push the bundle anywhere — handoff is the user's job
  (typically a PR attach or upload).

---

## Hard constraints

- The bundle is the canonical handoff artifact. Without it, the task
  is incomplete per
  [docs/TASK_LIFECYCLE.md](../../docs/TASK_LIFECYCLE.md).
- The SHA256 is the integrity check. Quote it in PR bodies and commit
  messages where applicable.
