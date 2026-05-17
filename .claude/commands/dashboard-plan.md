---
description: Decide what the next dashboard / artifact view exposes. Read-only over per-run bundles.
---

# /dashboard-plan <view>

## What this does
Specs one dashboard view (e.g. "run-detail", "A-vs-B compare", "CEX inspector"). The view reads from `runs/<task>/` + per-repo SQLite — never from in-process state.

## Read first
- `.claude/skills/dashboard-output/SKILL.md`
- `docs/DASHBOARD_AND_OUTPUT_PLAN.md`
- The existing `dashboard.py` + `dashboard_preview.html` for layout inspiration only.

## Output required
- `runs/<task>/artifacts/dashboard_<view>.md`:
  - Data sources (which `runs/<task>/` files; which SQLite tables).
  - Layout sketch (ASCII OK).
  - Read-only assertion (no writes to bundles).
  - Auth / privacy posture.
- `runs/<task>/RESULTS.md` with claim boundaries.

## Forbidden
- Implementing.
- Putting state in the dashboard process.
- Reading anywhere outside `runs/` + SQLite.
