# stage4_robustness_prompt.md

## Task

Implement two paired sub-tasks:

1. **`stage4_linux_real_drc_lvs`** (roadmap task 8) — replace the unconditional `result.drc_clean = True` / `result.lvs_match = True` with explicit `Optional[bool]`. macOS without `--require-real-drc-lvs`: `drc.clean=None, reason="magic_unavailable"`. Linux default: real Magic DRC + netgen LVS.
2. **`timing_sanity_tiny_designs`** (roadmap task 13) — surface `wns_ns=null, timing_passed=null, reason="sub_cell_design"` on sub-cell designs instead of `0.0 PASS`.

Read first:
- [runs/deep_stage_technical_audit/artifacts/stage4_physical_deep_audit.md](../artifacts/stage4_physical_deep_audit.md)
- [runs/deep_stage_technical_audit/artifacts/timing_deep_audit.md](../artifacts/timing_deep_audit.md)
- [docs/RTL_TO_GDSII_PIPELINE.md](../../../docs/RTL_TO_GDSII_PIPELINE.md) §"Stage 4 — Physical design"
- [agents/stage4_physical/stage4_orchestrator.py:300-326](../../../agents/stage4_physical/stage4_orchestrator.py) (the unconditional set)
- [agents/timing/timing_agent.py](../../../agents/timing/timing_agent.py)
- [docs/TESTING_RULES.md](../../../docs/TESTING_RULES.md)

## Allowed files

For sub-task 1:
- `agents/stage4_physical/stage4_orchestrator.py` (small edit — surface `Optional[bool]`; respect `--require-real-drc-lvs`).
- `agents/stage4_physical/drc_agent.py` (small edit — `DRCResult.clean: Optional[bool]`).
- `agents/stage4_physical/lvs_agent.py` (small edit — `LVSResult.match: Optional[bool]`).
- `agents/stage4_physical/linux_real_drc_lvs.py` (NEW — Linux-default real path).
- `core/pdk_config.py` (rules paths only).
- `cli.py` (add `--require-real-drc-lvs` flag).
- `tests/integration/test_stage4_drc_lvs_truth.py` (NEW).
- `runs/stage4_linux_real_drc_lvs/`.

For sub-task 2:
- `agents/timing/timing_agent.py` (small edit — return `Optional[float]` for `wns_ns`, `tns_ns`, `achieved_freq_mhz` when sub-cell; render `unmeasurable`, not `0.0 PASS`).
- `agents/timing/cleanup.py` (NEW — sub-cell detection).
- `tests/integration/test_timing_sanity.py` (NEW).
- `runs/timing_sanity_tiny_designs/`.

## Forbidden files

Everything not listed above. No `shared/formal_equivalence.py` edit.

## Behaviour constraints

### DRC/LVS
- `Stage4Result.success` must require `drc.clean is True` (never `None`) AND `lvs.match is True` (never `None`).
- macOS, no flag → `drc.clean=None, reason="magic_unavailable"`, `success=False` with clear message in `RESULTS.md`.
- macOS, `--require-real-drc-lvs` → still surface `None` if Magic Docker times out; do NOT silently succeed.
- Linux default → run Magic + netgen, return `True`/`False` based on the tool's verdict + raw `.rpt`.

### Timing
- On `num_cells = 0` or `num_cells < threshold` (default 5) → `wns_ns=None, timing_passed=None, reason="sub_cell_design"`.
- The summary string MUST render `None` as `unmeasurable`, never `0.00ns PASS`.

## Required tests

### Sub-task 1
1. **macOS without flag.** FSM4 → `Stage4Result.drc.clean=None, reason="magic_unavailable", success=False`.
2. **macOS with `--require-real-drc-lvs` but no Magic Docker.** → `drc.clean=None`, clear message, `success=False`.
3. **Linux real Magic + clean fixture.** → `drc.clean=True`, `success=True` (if all other gates green).
4. **Linux real Magic + violating fixture.** → `drc.clean=False`, raw `.rpt` recorded, `success=False`.
5. **Linux real netgen + LVS mismatch fixture.** → `lvs.match=False`, escalated.

(Linux tests require CI / a Linux test box; document the skip-reason cleanly on macOS.)

### Sub-task 2
1. **FSM29.** `num_cells=49`, `wns_ns` non-null, `timing_passed` non-null. Same as today.
2. **FSM88 sub-cell.** `num_cells=0`, `wns_ns=None`, `timing_passed=None`, `reason="sub_cell_design"`. The summary string renders `unmeasurable`.
3. **Negative — bad SDC.** `reason="sdc_parse_error", timing_passed=None`.
4. **Negative — wrong clock name.** `reason="clock_name_unknown", timing_passed=None` (not `0.0 PASS`).

## Required artifacts (per sub-task)

- `RESULTS.md`.
- `results/results.json` (8 metrics; FEC-flavored are `n/a` because these are physical / timing tasks, not FEC verdicts).
- `artifacts/<stage>/manifest.json`.
- `artifacts/<stage>/drc.rpt` or `lvs.rpt` OR a `NOT_RUN: <reason>` placeholder file.
- `artifacts/changed_files.txt`, `allowed_files.txt`.
- `claim_boundaries.md`.
- `reproducer.sh`.

## Done criteria

- All tests pass on the platform they target.
- `Stage4Result.success` is `True` only when all four real-tool verdicts (synth, timing, DRC, LVS) returned clean.
- `make forbidden-file-check` + `make validate-task` pass.

## Final bundle

`make package-task TASK=<sub-task>`. Print path, size, SHA256 per sub-task.
