---
name: rtl-intake
description: Loading RTL/SDC/VCD into Foundation; deciding Verilog vs SV path; project bundling.
---

# Skill: rtl-intake

## When to use
- A task accepts a new RTL input (file or project dir).
- A task changes how SDC/VCD/NL constraints flow through to Foundation.
- A task changes dialect detection or sv2v pre-elaboration.
- A task introduces a project manifest format.

## What to read first
- `cli.py` (intake flags).
- `foundation/foundation_orchestrator.py` (entry: `build_foundation`).
- `foundation/dialect_detector.py` + `foundation/sv_converter.py`.
- `foundation/{sdc,vcd}_parser.py`.
- `core/project_context.py` + `core/project_manager.py`.
- `shared/constraints.py` (ConstraintManager).
- `docs/RTL_TO_GDSII_PIPELINE.md` §"Stage 0".

## What to produce
- `runs/<task>/artifacts/foundation/{db.json, parse_report.md, dialect.json, fsm_extracted.json, sdc_parsed.json, vcd_summary.json}`.
- Updated `UnifiedDatabase` contract if you changed the schema.
- A negative-case test (malformed RTL → graceful regex fallback or `FoundationError`, never a crash).

## What not to do
- Do not bypass `dialect_detector` and pass SV directly to Pyverilog.
- Do not silently change the `UnifiedDatabase` shape — that's a separate task.
- Do not delete `foundation/` files; classify them via [old-code-reuse](../old-code-reuse/SKILL.md) first.

## Evidence expected
- 99/100 NYU FSMs parse (current baseline).
- picorv32 parses to 8 modules / 259 signals / 2 clocks / 2 FSMs in ≤ 5 s.
- ibex SV cohort: report per-file parse status; don't claim end-to-end without measurement.
- `parse_report.md` lists every input file with status (success / regex-fallback / failed).
