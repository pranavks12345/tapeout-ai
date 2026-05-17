# timing_deep_audit.md

**Subsystem.** Timing analysis (Gate T) — Yosys synth at PDK + OpenSTA via Docker.
**Code locus.** [agents/timing/timing_agent.py](../../../agents/timing/timing_agent.py) (639 LOC). Clock-name detection: [orchestrator/pipeline_orchestrator.py:777](../../../orchestrator/pipeline_orchestrator.py) `_detect_clock_name()`.

---

## 1. How timing analysis runs today

`TimingAgent.run()` ([line 211](../../../agents/timing/timing_agent.py)):

1. Yosys synthesis at the target PDK (default sky130hd) → netlist + cell count.
2. Generate SDC (`create_clock -period <T> [get_ports <clk>]` plus `set_input_delay`, `set_output_delay`).
3. `docker run` OpenSTA image with the netlist + SDC + liberty file.
4. Parse log for WNS / TNS / slack via regex (`r'wns\s+([-\d.]+)'` at [line 473](../../../agents/timing/timing_agent.py)).
5. Compute `achieved_freq_mhz` from `WNS - target_period`.

**Output (`TimingResult`)**: `wns_ns`, `tns_ns`, `achieved_freq_mhz`, `num_cells`, `clock_name`, `netlist_path`, `sdc_path`, `timing_passed`, `sta_ran`, `target_freq_mhz`.

---

## 2. Netlist / SDC / lib inputs

- **Netlist.** Synthesized at PDK by Yosys. Reused by Stage 4 (no re-synth).
- **SDC.** Auto-generated unless `user_sdc` is provided. Clock name auto-detected.
- **Lib.** PDK liberty file (path from `core/pdk_config.PDKConfig`).

---

## 3. Why WNS=0 / freq=100 / pass=True on sub-cell designs

When Yosys synthesizes an FSM like FSM88 into 0 cells (the design optimized away — possibly because the FSM has no observable output), the netlist has no logic. OpenSTA on an empty netlist reports `wns 0.0` (because the path set is empty). The agent treats `wns >= 0.0` as `timing_passed=True` ([timing_agent.py:113](../../../agents/timing/timing_agent.py)) and `achieved_freq_mhz = 100.0` (the target).

Evidence: [benchmarks/results/fsm_full_pipeline/FSM88/metrics.json](../../../benchmarks/results/fsm_full_pipeline/FSM88/metrics.json) `s4_num_cells: 111` (Stage 4 inserted PDK cells around the 0-cell synth) but `synth_cells: 0` from the Timing stage. [summary_1778545889.json](../../../benchmarks/results/fsm_full_pipeline/summary_1778545889.json) shows the same design summarised as `"Timing: ✅ PASS | WNS=0.00ns | 100/100MHz | 80 cells"` — but `wns_ns: null, tns_ns: null` in the structured record. The summary string is rendered from null with `%.2f` ⇒ `0.00`.

---

## 4. Why it disagrees with Stage 4

Stage 4 synthesizes with the PDK (real cells). Timing-stage synthesis is "Yosys + PDK liberty" but does not run the full P&R back-end. On designs where the back-end is needed to estimate the critical path (e.g. via routing-aware delay), the Stage T number is optimistic.

---

## 5. Timing contract (proposed)

### Input
```python
@dataclass
class TimingInput:
    optimized_rtl: dict[str, str]
    target_freq_mhz: float
    pdk: PDKConfig
    clock_name: Optional[str]                       # auto-detect if None
    user_sdc: Optional[str] = None
    budget: Budget
```

### Output
```python
@dataclass
class TimingOutput:
    wns_ns: Optional[float]                         # None when not measurable
    tns_ns: Optional[float]
    achieved_freq_mhz: Optional[float]
    num_cells: int                                  # 0 is a real value, not a pass
    clock_name: str
    netlist_path: Path
    sdc_path: Path
    timing_passed: Optional[bool]                   # None when not measurable
    reason: Optional[str]                           # "sub_cell_design" | "synth_failed" | "clock_name_unknown" | "ok"
    sta_ran: bool
    artifacts: ArtifactRefs
```

The key change: `wns_ns: Optional[float]` and `timing_passed: Optional[bool]` — both `None` when sub-cell or synth failed. The summary string must render `None` as `unmeasurable`, never `0.00ns PASS`.

---

## 6. OpenSTA artifact schema

```
runs/<task>/artifacts/timing/
├── manifest.json
├── synth.v                       # post-Yosys gate-level netlist
├── constraints.sdc               # generated or user-supplied
├── sta.log                       # raw OpenSTA output (gzipped if large)
└── timing.json                   # structured TimingOutput
```

---

## 7. Timing failure classification

| Class | Surface | Recovery |
|---|---|---|
| `synth_failed` | Yosys returns no cells / error | flag stage as `ERROR`, no STA run |
| `sub_cell_design` | `num_cells = 0` or `< threshold` | `wns_ns=None, timing_passed=None, reason="sub_cell_design"`, do NOT pass downstream |
| `clock_name_unknown` | `_detect_clock_name` returns None and no user SDC | `wns_ns=None, reason="clock_name_unknown"`, ask user for SDC |
| `sdc_parse_error` | user SDC malformed | `verdict=ERROR, reason="sdc_parse_error"` |
| `wns_negative` | `wns < 0` | `timing_passed=False`; Stage 4 healer may reduce target freq |
| `docker_unavailable` | OpenSTA Docker fails | `sta_ran=False, verdict=SKIPPED` |

---

## 8. Minimum real timing eval

| Cohort | Cases | Pass criterion |
|---|---|---|
| FSM cohort (synth ≥ 10 cells) | N | non-null `wns_ns`, `freq_mhz`; cross-check vs hand-derived bound |
| FSM cohort (synth < 10 cells) | N | `wns_ns=None, reason="sub_cell_design"` (not 0.0 PASS) |
| picorv32 | 1 | `num_cells = 29235` (matches Stage 3 baseline); meaningful WNS |
| Negative — unreachable target | 1 | `timing_passed=False, wns_ns < 0`, clear reason |
| Negative — wrong clock name | 1 | `reason="clock_name_unknown"` (not 0.0 PASS) |

---

## 9. First fix

**`timing_sanity_tiny_designs`** (roadmap task 22).
- Allowed: `agents/timing/timing_agent.py` (small edit), `agents/timing/cleanup.py` (NEW for sub-cell detection), `tests/integration/test_timing_sanity.py` (NEW), `runs/timing_sanity_tiny_designs/`.
- Done: FSM88 surfaces `wns_ns=null, timing_passed=null, reason="sub_cell_design"`; FSM29 still returns sensible numbers.

Plus a cross-cutting alignment: every consumer of `TimingResult` (Stage 4, orchestrator, results.json) must read `Optional[float]` rather than coalescing `None → 0.0`.

See [../prompts/stage4_robustness_prompt.md](../prompts/stage4_robustness_prompt.md) — the Stage 4 robustness prompt includes the timing sanity fix because the two interact.
