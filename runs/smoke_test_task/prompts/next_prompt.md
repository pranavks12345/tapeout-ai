# Next prompt — after smoke_test_task

Use this exact text as the next Claude CLI session's starting prompt.

---

<task_name_for_next_task>

IMPORTANT:
- Read CLAUDE.md, docs/TESTING_RULES.md, docs/TASK_LIFECYCLE.md first.
- Follow docs/PROMPT_PATTERNS.md for the closest matching pattern.

Context files:
- runs/smoke_test_task/RESULTS.md
- runs/smoke_test_task/results/results.json
- runs/smoke_test_task/artifacts/claim_boundaries.md

Allowed files:
- <list>

Forbidden files:
- <list>

Required commands (baseline):
- python scripts/create_task_skeleton.py <new_task_name>
- <pytest / benchmark commands>

Required artifacts:
- runs/<new_task_name>/RESULTS.md (with product-readiness verdict)
- runs/<new_task_name>/results/results.json (with required metrics)
- runs/<new_task_name>/artifacts/claim_boundaries.md
- runs/<new_task_name>/prompts/next_prompt.md
- runs/<new_task_name>/artifacts/changed_files.txt
- python scripts/validate_task_artifacts.py runs/<new_task_name> (PASS)
- python scripts/package_task_artifacts.py runs/<new_task_name>

Final summary must answer:
1. files changed
2. commands run
3. tests run
4. blockers
5. exact next prompt
