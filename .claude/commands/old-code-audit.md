---
description: Classify a directory tree against the reuse matrix (KEEP_NOW / REWRITE / REFERENCE_ONLY / KEEP_LATER / DELETE_LATER / UNKNOWN).
---

# /old-code-audit <path>

## What this does
Audits a directory (e.g. `kg/`, `agents/stage1_healing/`, top-level orphans) and produces a per-file classification with grep evidence.

## Read first
- `.claude/skills/old-code-reuse/SKILL.md`
- `runs/original_rtl_to_gdsii_operating_system/artifacts/file_inventory.csv`
- `runs/original_rtl_to_gdsii_operating_system/artifacts/subsystem_audit.md`
- `PROJECT.md`

## Method
1. List every file under `<path>` (skip `__pycache__`).
2. For each file: grep for imports / references from `KEEP_NOW` files (use `subsystem_matrix.csv` to seed the KEEP_NOW set).
3. Classify: WORKING + referenced → KEEP_NOW; WORKING + unreferenced → REFERENCE_ONLY or KEEP_LATER; broken + referenced → REWRITE; broken + unreferenced → DELETE_LATER; unknown → UNKNOWN with a reason.

## Blast radius (allowed)
- `runs/<task>/**`
- amended copies in `runs/original_rtl_to_gdsii_operating_system/artifacts/file_inventory.csv` (delta only)

## Output required
- `runs/<task>/artifacts/audit_<path-with-slashes>.md` with per-file table + grep evidence.
- `runs/<task>/RESULTS.md` with claim boundaries.
- `runs/<task>/prompts/next_prompt.md` (often: "schedule a `cleanup_<path>` task").

## Forbidden
- Deleting any file.
- "Cleaning up while you're there".
- Changing `KEEP_NOW` to `DELETE_LATER` without grep evidence.
