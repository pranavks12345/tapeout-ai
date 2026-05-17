---
name: timing-debug
description: WNS / TNS investigations, SDC sanity, clock-name detection, multi-corner readiness.
---

# Skill: timing-debug

## When to use
- A task changes timing analysis behavior.
- A task investigates a suspicious `WNS=0, freq=100MHz, pass=True` on a tiny design.
- A task adds multi-corner support or skew / jitter modelling.
- A task changes clock-name detection.

## What to read first
- `agents/timing/timing_agent.py` (Yosys + OpenSTA inside Docker).
- `orchestrator/pipeline_orchestrator.py:_detect_clock_name` (heuristic).
- `foundation/sdc_parser.py` (SDC ingest).
- `shared/constraints.py:ConstraintManager.get_sdc_content` (SDC pipeline).
- `core/pdk_config.py` (liberty file path per PDK).

## What to produce
- A "sanity check" pass that rejects `WNS=0, freq=target` on sub-N-cell designs and surfaces `timing_unmeasurable_for_micro_design` instead.
- A regression test: known-fail timing design → `timing_passed=False` with `reason`.
- A regression test: clock name correctly detected on picorv32 (multiple posedge candidates).
- Optional: multi-corner driver (slow/fast) per PDK.

## What not to do
- Do not silently floor `WNS` to 0.
- Do not pick the first clock in the design without justifying it.
- Do not require Docker for the unit tests — mock the OpenSTA output in unit tests; use Docker only in integration.

## Evidence expected
- FSM cohort: per-design `WNS`, `TNS`, `freq` measured, not inferred.
- picorv32 + ibex: timing report exists with a non-zero, signed `WNS`.
- Unit tests pass without Docker.
