---
name: openroad-openlane-flow
description: Stage 4 / OpenROAD specifics — flow scripts, PDK config, GDS handoff. When/whether to evaluate OpenLane2.
---

# Skill: openroad-openlane-flow

## When to use
- A task changes Stage 4 behavior.
- A task adds a PDK.
- A task changes the OpenROAD docker invocation or flow scripts.
- A task evaluates OpenLane2 / OpenLane vs raw OpenROAD.

## What to read first
- `agents/stage4_physical/openroad_client.py` (Docker driver, 1,332 LOC).
- `agents/stage4_physical/stage4_orchestrator.py` (flow + healing loop).
- `core/pdk_config.py` (5 PDKs, only sky130hd installed).
- `docs/RTL_TO_GDSII_PIPELINE.md` §"Stage 4".
- `docs/TOOLCHAIN_PLAN.md` §"OpenROAD" + §"OpenLane vs OpenLane2 vs raw OpenROAD".

## What to produce
- New PDK config: full liberty + LEF + flow params + Yosys synth commands + Docker image.
- Updated `openroad_client.py` if invocation contract changes; preserve PDK-agnostic shape.
- `runs/<task>/artifacts/stage4/{floorplan.def, place.def, cts.def, route.def, design.gds, drc.rpt, lvs.rpt, healing_log.json}`.
- A multi-PDK regression: same FSM under both sky130hd and gf180mcu (or asap7).

## What not to do
- Do not hardcode PDK paths outside `core/pdk_config.py`.
- Do not silently `drc_clean=True` on macOS — surface `drc_clean=null` with reason; Linux real runs are the default.
- Do not introduce OpenLane2 as a parallel codepath without `FlowDriver` abstraction + an explicit decision in `TOOLCHAIN_PLAN.md`.

## Evidence expected
- FSM cohort tape-out pass rate (today 3/8; goal: increase + record per-design).
- Multi-PDK same-design tape-out: both verdicts recorded.
- DRC + LVS real on Linux (not inferred).
- picorv32 / ibex Stage 4 attempts: explicit failure boundary captured; not claimed to succeed without GDS + clean DRC + clean LVS.
