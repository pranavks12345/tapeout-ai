# old_code_reuse_prompt.md — `s1_legacy_duplicate_cleanup`

Runs in week 1 (parallel-safe with contract-lock).

## Prompt to paste into the next Claude Code session

> You are continuing the RTL-AUTOPILOT reset. Read [.claude/skills/old-code-reuse/SKILL.md](../../../.claude/skills/old-code-reuse/SKILL.md), [runs/original_rtl_to_gdsii_operating_system/artifacts/file_inventory.csv](../artifacts/file_inventory.csv) first.
>
> Task: **`s1_legacy_duplicate_cleanup`**. Goal: delete the 4 unused legacy duplicate files under `agents/stage1_healing/` (`designer_agent.py`, `verifier_agent.py`, `reasoner_agent.py`, `healer_agent.py`). These are pre-`ultimate_*` versions, not imported by `stage1_orchestrator.py`.
>
> Allowed files:
> - `agents/stage1_healing/designer_agent.py` (DELETE)
> - `agents/stage1_healing/verifier_agent.py` (DELETE)
> - `agents/stage1_healing/reasoner_agent.py` (DELETE)
> - `agents/stage1_healing/healer_agent.py` (DELETE)
> - `agents/stage1_healing/__init__.py` (if any re-export)
> - `runs/s1_legacy_duplicate_cleanup/**`
>
> Forbidden:
> - Touching the `ultimate_*` files.
> - Deleting any other file outside the four listed.
> - Skipping the grep evidence.
>
> Method:
> 1. `grep -rn "from agents.stage1_healing.designer_agent" .` etc. — confirm zero imports.
> 2. `grep -rn "designer_agent\|healer_agent\|verifier_agent\|reasoner_agent" --include="*.py" .` — anywhere they're referenced as strings.
> 3. If grep returns empty → safe to delete.
> 4. Delete + run `pytest tests/unit -q`.
> 5. Bundle.
>
> Evidence:
> - Grep evidence in `runs/<task>/artifacts/grep_evidence.txt`.
> - Unit tests pass post-delete.
> - `make forbidden-file-check` PASS (deletes must be within `allowed_files.txt`).
>
> Done: `runs/s1_legacy_duplicate_cleanup/RESULTS.md` verdict = product-ready (cleanup task).

## Why this task in week 1

- Demonstrates the cleanup pattern (small, explicit, evidence-backed).
- Removes a future-Claude-confusion source.
- ~30 minutes of work.
