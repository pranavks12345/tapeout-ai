---
description: Re-scan the repo for stage / agent / tool coverage; refresh file_inventory.csv + subsystem_audit.md.
---

# /original-repo-scan

## What this does
Walks the repo and produces an up-to-date scan of:

- top-level dirs + their origin classification (original / pivot / legacy)
- per-file maturity (WORKING / PARTIAL / SCAFFOLD / STALE / UNKNOWN)
- subsystem coverage gaps
- newly added files since the last scan

## Read first
- `runs/original_rtl_to_gdsii_operating_system/artifacts/full_repo_tree_summary.md`
- `runs/original_rtl_to_gdsii_operating_system/artifacts/file_inventory.csv`
- `runs/original_rtl_to_gdsii_operating_system/artifacts/subsystem_audit.md`
- `PROJECT.md`

## Blast radius (allowed)
- `runs/<task>/**`
- updated copies in `runs/original_rtl_to_gdsii_operating_system/artifacts/`
- nothing else.

## Output required
- `runs/<task>/artifacts/full_repo_tree_summary.md` (delta + refreshed)
- `runs/<task>/artifacts/file_inventory.csv` (delta-amended)
- `runs/<task>/artifacts/subsystem_audit.md` (delta + refreshed)
- `runs/<task>/RESULTS.md` with claim boundaries
- `runs/<task>/prompts/next_prompt.md` pointing at the highest-leverage follow-up

## Claim boundaries you must declare
- What WORKING / PARTIAL / STALE classifications you re-validated by grep.
- What classifications you carried over from the prior scan without re-validation.
- What new files exist that the prior inventory missed.

## Forbidden
- Deleting any file.
- Refactoring code as a side effect.
- Changing CLAUDE.md priority order.
