---
name: old-code-reuse
description: Decision matrix on KEEP_NOW / REWRITE / REFERENCE_ONLY / DELETE_LATER for legacy code. Anti-rush, anti-delete.
---

# Skill: old-code-reuse

## When to use
- You encounter a file you don't recognize.
- A task wants to delete or refactor `agents/`, `orchestrator/`, `kg/`, `core/`, `foundation/`, `src/`, `legacy/` (incl. `legacy/Extra/`, `legacy/backups/`, `legacy/test_suite/`).
- A planning task needs to reclassify a subsystem.

## What to read first
- `runs/original_rtl_to_gdsii_operating_system/artifacts/file_inventory.csv` (file-level decisions).
- `runs/original_rtl_to_gdsii_operating_system/artifacts/subsystem_audit.md` (subsystem-level decisions).
- `PROJECT.md` (file-by-file repo map).

## What to produce
- A clear classification per file you encounter: `KEEP_NOW` / `REWRITE` / `REFERENCE_ONLY` / `KEEP_LATER` / `DELETE_LATER` / `UNKNOWN`.
- If reclassifying: amend `file_inventory.csv` + `subsystem_audit.md` in a `runs/<task>/` task.
- If deleting: a dedicated cleanup task with `runs/cleanup_<scope>/` and explicit listing.

## What not to do
- Do not silently delete a file you don't recognize.
- Do not silently refactor `STALE` files into the active pipeline (they have unknown bugs; only `KEEP_NOW` is trusted).
- Do not "clean up while you're there" — every removal is its own task.
- Do not classify a `KEEP_NOW` file as `STALE` without evidence (grep for imports / references first).

## Evidence expected
- Grep evidence for any `DELETE_LATER` claim: zero imports or references from `KEEP_NOW` files.
- Tests still green after the classification (no behavioral change in a planning task).
