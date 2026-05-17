---
name: drc-lvs-debug
description: Magic DRC + netgen LVS failures; Linux-real path default; macOS QEMU caveats.
---

# Skill: drc-lvs-debug

## When to use
- A task investigates a DRC violation or LVS mismatch.
- A task replaces the macOS auto-skip behavior with Linux-real runs.
- A task adds a second PDK and needs DRC/LVS validation on it.

## What to read first
- `agents/stage4_physical/drc_agent.py` (Magic runner).
- `agents/stage4_physical/lvs_agent.py` (netgen runner).
- `agents/stage4_physical/openroad_client.py` (Docker driver, magic invocation).
- `core/pdk_config.py` (PDK-specific DRC/LVS scripts).

## What to produce
- Real DRC/LVS run on Linux producing `drc.rpt` and `lvs.rpt` in `runs/<task>/artifacts/stage4/`.
- Surface raw report excerpts in `RESULTS.md`.
- On macOS QEMU: surface `drc_clean=null, reason="macos_qemu_unsupported"` — **do NOT** infer `True`.
- Regression: known-violating GDS → DRC violation count > 0 with cell + layer + rule.
- Regression: known-mismatch GDS → LVS mismatch list with net + cell.

## What not to do
- Do not skip DRC/LVS on success-only fixtures — include at least one negative.
- Do not silently `drc_clean=True` under timeout.
- Do not let LVS mismatches block Stage 4 without escalation — they are usually design bugs, not pipeline bugs.

## Evidence expected
- Two PDKs: same FSM produces DRC-clean + LVS-clean GDS under both.
- Negative case: violating GDS surfaces the violation cleanly.
- Per-PDK report shape documented (Magic rules vs netgen comparisons differ between PDKs).
