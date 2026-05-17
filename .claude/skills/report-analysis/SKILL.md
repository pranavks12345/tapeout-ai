---
name: report-analysis
description: Parsing Yosys / iverilog / Verilator / OpenSTA / Magic DRC / netgen LVS reports into structured data.
---

# Skill: report-analysis

## When to use
- A task changes how tool reports are parsed.
- A task adds a new tool (e.g. ABC for cec).
- A failure-classification task wants to extract a specific signal/cell from a log.

## What to read first
- `src/yosys_parser.py` (only referenced legacy parser).
- `foundation/tool_integration.py` (subprocess wrappers).
- `agents/stage1_healing/ultimate_verifier_agent.py` (iverilog + Verilator + Yosys lint error extraction).
- `agents/timing/timing_agent.py` (OpenSTA log → `TimingResult`).
- `agents/stage4_physical/{drc_agent,lvs_agent}.py` (Magic + netgen parsers).

## What to produce
- Structured Python dataclass for the report shape: `IverilogError`, `VerilatorWarning`, `YosysLintError`, `STATimingPoint`, `DRCViolation`, `LVSMismatch`.
- Parser unit tests with **real captured logs** as fixtures (under `tests/fixtures/reports/`).
- One negative case per tool (a log that should be parsed cleanly even when the tool failed).

## What not to do
- Do not parse with `eval` or shell tricks.
- Do not collapse all errors to "error string"; preserve line, column, signal, severity.
- Do not silently drop unparseable lines — record them under `unparsed: [str]`.

## Evidence expected
- All known fixture logs parse without lossy collapse.
- Round-trip: structured → reformatted text → equivalent structured object.
- Verilator-lint-as-error miscount fix has a regression test using a real picorv32 lint log.
