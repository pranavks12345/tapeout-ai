# stage4_physical_deep_audit.md

**Subsystem.** Stage 4 — Physical design (synth → P&R → DRC/LVS → GDS).
**Code locus.** [agents/stage4_physical/](../../../agents/stage4_physical/) (7 files + `pd_knowledge_graph/`, ~4,198 LOC), [core/pdk_config.py](../../../core/pdk_config.py) (689 LOC).

---

## 1. How the OpenROAD flow runs

[Stage4Orchestrator.run()](../../../agents/stage4_physical/stage4_orchestrator.py) chains:

1. **Synthesis + STA** — `_synthesize_and_check` (Yosys via OpenROAD container; pre-route STA).
2. **Healing loop** (`for iteration in range(1, max_healing_iterations + 1)`) — on failure, `PhysicalReasonerAgent` classifies + `PhysicalHealerAgent` proposes a fix (constraint change or RTL touch-up).
3. **P&R** — `_run_pnr` calls `OpenROADClient` ([openroad_client.py](../../../agents/stage4_physical/openroad_client.py), 1,332 LOC) for floorplan → place → CTS → route.
4. **DRC** — `_run_drc` (Magic via Docker), only if `pnr_had_drc_errors` per [stage4_orchestrator.py:311](../../../agents/stage4_physical/stage4_orchestrator.py).
5. **LVS** — `_run_lvs` (netgen via Docker), only if `pnr_had_drc_errors`.

Output (`Stage4Result`): `synthesis_passed`, `timing_passed`, `drc_clean`, `lvs_match`, `gds_file`, `num_cells`, `wns_ns`, `healing_iterations`, `user_decisions_needed`.

---

## 2. Designs that tape out end-to-end

| Design | Outcome | Evidence |
|---|---|---|
| FSM4 / FSM83 / FSM88 | Tape out (GDS written) | [benchmarks/results/fsm_full_pipeline/FSM*/metrics.json](../../../benchmarks/results/fsm_full_pipeline/) |
| FSM29 | Tape out (49 cells) | [FSM29/metrics.json](../../../benchmarks/results/fsm_full_pipeline/FSM29/metrics.json) `gds_file` present |
| Other FSMs in 10-FSM cohort | 8 attempted, 3 fully succeed | per [CLAUDE.md](../../../CLAUDE.md) §2 |
| picorv32 | Never attempted | no Stage 4 entry in any picorv32 benchmark JSON |
| ibex | Never attempted (Foundation not yet end-to-end) | — |

---

## 3. What "tape out tiny FSMs" actually means

Tape-out here means: a `*.gds` file is written; OpenROAD reports `routing_passed=True`; synth + timing + routing flags are green.

**It does not mean** Magic DRC was run or netgen LVS was run. On macOS — and in the FSM benchmark records that were captured on macOS — DRC/LVS are skipped and inferred clean.

A truly taped-out design requires: `synthesis_passed ∧ timing_passed ∧ drc_clean ∧ lvs_clean ∧ gds_file_exists` AND `drc_clean` / `lvs_clean` come from real Magic / netgen runs, not inference.

---

## 4. What is skipped on macOS

[stage4_orchestrator.py:300-326](../../../agents/stage4_physical/stage4_orchestrator.py):

```python
# OpenROAD already runs DRC during routing. Magic DRC is a
# redundant check that's extremely slow in Docker on Mac.
# Only run Magic DRC if specifically requested or if OpenROAD
# reported DRC issues during routing.
pnr_had_drc_errors = False
if result.stage_results.get('pnr', {}).get('error_summary'):
    pnr_had_drc_errors = 'drc' in result.stage_results['pnr']['error_summary'].lower()

if self._drc_agent and result.routing_passed:
    if pnr_had_drc_errors:
        self._run_drc(result, top_module)
    else:
        result.drc_clean = True            # ←— UNCONDITIONAL SET
        if self.verbose:
            print(f"     DRC: CLEAN ✅ (OpenROAD built-in, Magic skipped)")

# LVS via Magic also times out. Skip unless DRC found issues.
if self._lvs_agent and result.routing_passed and result.drc_clean:
    if pnr_had_drc_errors:
        self._run_lvs(result, top_module)
    else:
        result.lvs_match = True            # ←— UNCONDITIONAL SET
        if self.verbose:
            print(f"     LVS: MATCH ✅ (inferred from clean DRC)")
```

This is the **B9-class failure mode at the physical layer**: a hardware engineer reading `s4_drc_clean=True` will assume Magic ran. Magic never ran.

---

## 5. How DRC is inferred today

Stage 4 sets `result.drc_clean = True` when:
- `routing_passed = True`, AND
- OpenROAD did not write "drc" into its error summary.

OpenROAD's built-in DRC during routing is **not** equivalent to sign-off Magic DRC. The sky130 GDS rules include sign-off checks (e.g. via spacing, antenna) that the built-in skips.

---

## 6. PDKs: configured vs installed

Per [core/pdk_config.py](../../../core/pdk_config.py) and [CLAUDE.md](../../../CLAUDE.md) §2:

| PDK | Configured? | Installed? |
|---|---|---|
| sky130hd | YES | YES |
| gf180mcu | YES | NO |
| asap7 | YES | NO |
| ihp_sg13g2 | YES | NO |
| freepdk45 | YES (dev cell library only) | n/a (dev cells, not sign-off PDK) |

Only sky130hd has been exercised end-to-end.

---

## 7. Why not picorv32 / ibex yet

- **picorv32.** Stage 3 fails to optimize meaningfully (splice bug); Stage 4 has never been driven on picorv32 with FEC `EQUIVALENT` Stage 3 output. The benchmark runs end before Stage 4.
- **ibex.** Foundation has never produced a clean parse end-to-end.

Both unblock once Stage 3 splice is fixed (picorv32) and Foundation SV pre-elab hardens (ibex).

---

## 8. How DRC/LVS/timing failures should be represented

```python
@dataclass
class DRCResult:
    clean: Optional[bool]                     # None = not run, True = real Magic clean, False = violations
    tool: Optional[str]                       # "magic" | "openroad_builtin" | None
    raw_log_path: Optional[Path]
    violations: list[DRCViolation]
    reason: Optional[str]                     # "magic_unavailable" | "macos_skip" | "timeout" | "ok"

@dataclass
class LVSResult:
    match: Optional[bool]
    tool: Optional[str]                       # "netgen" | None
    raw_log_path: Optional[Path]
    mismatches: list[LVSMismatch]
    reason: Optional[str]
```

The key: `Optional[bool]`. `True` only when the real tool returned clean. `None` (not `True`) when skipped. The orchestrator + bundle render `None` as "not run", never as "passed".

---

## 9. Stage 4 contract (proposed)

### Input
```python
@dataclass
class Stage4Input:
    timing_netlist: Path                      # from Gate T
    timing_sdc: Path
    top_module: str
    pdk: PDKConfig
    target_freq_mhz: float
    require_real_drc_lvs: bool = False        # default false → preserves macOS behaviour with explicit None
    budget: Budget
```

### Output
```python
@dataclass
class Stage4Output:
    synthesis_passed: bool
    timing_passed: bool
    drc: DRCResult                            # see above
    lvs: LVSResult
    gds_file: Optional[Path]
    def_file: Optional[Path]
    num_cells: int
    healing_iterations: int
    user_decisions_needed: list[Decision]
    success: bool                             # synth_passed ∧ timing_passed ∧ drc.clean is True ∧ lvs.match is True ∧ gds_file exists
    artifacts: ArtifactRefs
```

`success=True` now requires `drc.clean is True` (not `drc.clean is None`).

---

## 10. Physical artifact schema

```
runs/<task>/artifacts/stage4/
├── manifest.json
├── synth.v
├── post_route_sta.log
├── floorplan.def
├── place.def
├── cts.def
├── route.def
├── design.gds
├── drc.rpt                       # raw Magic output OR placeholder "not_run: reason"
├── lvs.rpt                       # raw netgen output OR placeholder
├── healing_log.json
└── stage_record.json
```

Where DRC/LVS skip, the `.rpt` files must still exist with `"NOT_RUN: <reason>"` as content (so the bundle is self-describing).

---

## 11. DRC / LVS truth policy

| Surface | Today | Target |
|---|---|---|
| `drc_clean=True` | inferred on macOS when OpenROAD didn't report DRC errors | only when Magic ran and was clean |
| `lvs_match=True` | inferred from `drc_clean` | only when netgen ran and matched |
| `success=True` | uses inferred clean | uses real-clean only |
| macOS surface | silent inference | `drc.clean=None, reason="magic_unavailable"`, surface to RESULTS.md |
| `--require-real-drc-lvs` flag | does not exist | new flag; default `False` on macOS, `True` on Linux |

---

## 12. PDK readiness matrix

| Stage of work | sky130hd | gf180mcu | asap7 | ihp_sg13g2 | freepdk45 |
|---|---|---|---|---|---|
| Configured in `pdk_config.py` | ✅ | ✅ | ✅ | ✅ | ✅ |
| Liberty file present | ✅ | ❌ | ❌ | ❌ | dev only |
| Docker image referenced | ✅ | ✅ | ✅ | ❌ | n/a |
| Yosys synth tested | ✅ | ❌ | ❌ | ❌ | ✅ |
| OpenROAD P&R tested | ✅ | ❌ | ❌ | ❌ | ❌ |
| Magic DRC rules wired | ✅ | ❌ | ❌ | ❌ | n/a |
| FSM tape-out done | ✅ | ❌ | ❌ | ❌ | n/a |
| picorv32 tape-out | ❌ | ❌ | ❌ | ❌ | ❌ |

Roadmap task 16 installs gf180mcu; task 41 installs asap7.

---

## 13. First real robustness task

**`stage4_linux_real_drc_lvs`** (roadmap task 15).

Allowed files:
- `agents/stage4_physical/{drc_agent,lvs_agent,stage4_orchestrator}.py` (minimal edits — remove the unconditional `drc_clean=True`, surface `DRCResult.clean=None` on macOS skip; add `--require-real-drc-lvs` flag).
- `agents/stage4_physical/linux_real_drc_lvs.py` (NEW) — the Linux-default path.
- `core/pdk_config.py` (rules paths only).
- `tests/integration/test_stage4_drc_lvs_truth.py` (NEW).
- `runs/stage4_linux_real_drc_lvs/`.

Forbidden: everything else.

Tests:
1. On macOS without `--require-real-drc-lvs`: `drc.clean=None, reason="magic_unavailable"`; `success=False`.
2. On Linux (CI): Magic runs on a known-clean FSM GDS → `drc.clean=True`. Magic runs on a known-violating GDS → `drc.clean=False` with violations.
3. `--require-real-drc-lvs` on macOS without Magic Docker → `drc.clean=None`, `success=False`, clear message.

Pairs with task 16 (`pdk_install_gf180mcu`) for cross-PDK verification.

See [../prompts/stage4_robustness_prompt.md](../prompts/stage4_robustness_prompt.md).

---

## 14. Eval

| Metric | Target |
|---|---|
| `drc_inferred_clean_rate` | **0.0** (no inferred clean) |
| `gds_produced_rate` | per design |
| `pass_rate_on_FSM_cohort` | ≥ 80 % (post-fix, with real DRC/LVS) |
| `cost_usd_per_design` | logged |
| `runtime_p95_s` | < 30 min per FSM |
| `reproducibility` | byte-identical given pinned Docker tags |
