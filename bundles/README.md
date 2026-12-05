# bundles/

Portable snapshots of finished tasks. Each `<task>_bundle.zip` packs
`runs/<task>/` (RESULTS.md, results.json, claim boundaries, logs, next
prompt) plus any source files listed in its `changed_files.txt`, so a
reviewer can audit one task without cloning the repo.

- Produced by `make package-task TASK=<task>`
  ([scripts/package_task_artifacts.py](../scripts/package_task_artifacts.py)).
- The matching live directory is always [`runs/<task>/`](../runs/); prefer it
  when browsing on GitHub.
- Bundles made before 2026-12 were written to the repo root and moved
  here unchanged, except `deep_stage_technical_audit_bundle.zip`, which had
  a leaked credential redacted.
