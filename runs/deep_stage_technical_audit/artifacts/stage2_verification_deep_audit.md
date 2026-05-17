# stage2_verification_deep_audit.md

**Subsystem.** Stage 2 — Verification (CDC + AI testbench + sim + coverage).
**Code locus.** [agents/stage2_verification/](../../../agents/stage2_verification/) (7 files, ~2,270 LOC).
**Tests.** [tests/unit/test_cdc.py](../../../tests/unit/test_cdc.py), [tests/unit/test_simulation.py](../../../tests/unit/test_simulation.py), [tests/unit/test_testbench.py](../../../tests/unit/test_testbench.py).

---

## 1. Agents that exist

| File | LOC | Class | Purpose |
|---|---|---|---|
| [stage2_orchestrator.py](../../../agents/stage2_verification/stage2_orchestrator.py) | 378 | `Stage2Orchestrator`, `Stage2Result` | runs CDC → testbench → sim → coverage |
| [cdc_agent.py](../../../agents/stage2_verification/cdc_agent.py) | 279 | `CDCAgent` | multi-clock detection + 2-FF sync insertion |
| [testbench_agent.py](../../../agents/stage2_verification/testbench_agent.py) | 630 | `TestbenchAgent` | AI-generated testbench |
| [simulation_agent.py](../../../agents/stage2_verification/simulation_agent.py) | 370 | `SimulationAgent` | iverilog runner + assertion check |
| [coverage_agent.py](../../../agents/stage2_verification/coverage_agent.py) | 297 | `CoverageAgent` | Verilator coverage analysis + gap-targeted regen |
| [verilator_coverage.py](../../../agents/stage2_verification/verilator_coverage.py) | 296 | `run_verilator_coverage` | `verilator --coverage` wrapper |
| [utils.py](../../../agents/stage2_verification/utils.py) | 15 | shared helpers | — |

---

## 2. CDC

Detects unsynchronized clock-domain crossings using `UnifiedDatabase.clock_domains` + dataflow. Auto-inserts a 2-FF synchronizer for the trivial case (single-bit signal crossing domains). Complex cases (handshake, async-FIFO) flagged for review.

- **Works.** Detection scaffolding present; CDC report shape exists.
- **Partial.** Auto-fix not demonstrated end-to-end on a multi-clock real design. The unit test in [test_cdc.py](../../../tests/unit/test_cdc.py) is small.
- **Missing.** FEC verification of the auto-fix (the 2-FF sync should not change behaviour modulo metastability) — not wired.

---

## 3. Testbench generation

[testbench_agent.py](../../../agents/stage2_verification/testbench_agent.py) calls the Anthropic API with the `IntentDoc` + `UnifiedDatabase` summary; returns Verilog testbench string + scenario list.

- **Works.** Generates testbenches that compile on the FSM cohort.
- **Partial.** No explicit "testbench-must-drive" assertion — a testbench can compile and exit immediately without driving any cycle.
- **Missing.** Coverage-aware regeneration loop (the orchestrator's outer loop is wired but gates ahead of regen are unmeasured).

---

## 4. iverilog simulation

[simulation_agent.py](../../../agents/stage2_verification/simulation_agent.py) shells `iverilog -o tb.vvp` + `vvp tb.vvp`, parses log for assertion fails, writes VCD path.

- **Works.** Path exists, runs on FSM cohort.
- **Partial.** No explicit "failed assertion vs no-assertion-at-all" distinction surfaced; both look like `passed=True`.
- **Missing.** A negative fixture where the testbench triggers a known assertion → verify failure is recorded.

---

## 5. Verilator coverage

[verilator_coverage.py](../../../agents/stage2_verification/verilator_coverage.py) wraps `verilator --coverage --binary` + parses the `coverage.dat`. [coverage_agent.py](../../../agents/stage2_verification/coverage_agent.py) aggregates + identifies gaps.

- **Broken.** Every FSM in [benchmarks/results/fsm_full_pipeline/](../../../benchmarks/results/fsm_full_pipeline/) has `coverage: 0.0`. [summary_1778545889.json](../../../benchmarks/results/fsm_full_pipeline/summary_1778545889.json) shows `status: fail, coverage: 0.0` for the FSM. Likely root causes (any of):
  - Verilator flags mismatched between compile and run (`--coverage-line` vs `--coverage-toggle` vs default).
  - `coverage.dat` written to a relative path that the agent looks for at an absolute path.
  - The generated testbench never enters the FSM (so coverage is genuinely 0, but reported as gap rather than measurement failure).
- **Missing.** A `tests/unit/test_verilator_coverage.py` that pins non-zero on a known counter or simple FSM.

---

## 6. Real coverage definition

Per [docs/RTL_TO_GDSII_PIPELINE.md](../../../docs/RTL_TO_GDSII_PIPELINE.md) §Stage 2, "real coverage" means:
- For FSM designs: per-`case` state transition coverage (target ≥ 85 %).
- For non-FSM designs: statement coverage (target ≥ 85 %).
- Each uncovered transition fed back to `TestbenchAgent` as a regen hint.

---

## 7. Stage 2 contract (proposed)

### Input
```python
@dataclass
class Stage2Input:
    verified_rtl: dict[str, str]                    # from Stage 1
    unified_db: UnifiedDatabase
    intent: IntentDoc
    target_coverage: float = 0.85
    user_testbench: Optional[Path] = None
    memory: MemoryLayer
    budget: Budget
```

### Output
```python
@dataclass
class Stage2Output:
    cdc_report: CDCReport                           # violations + auto_fixed + requires_review
    cdc_fec: Optional[FECStatus]                    # NEW — when CDC inserted sync flops
    testbench_v: str                                # generated TB
    testbench_compile_ok: bool
    sim: SimResult                                  # passed | failed_assertions | log_path
    coverage: CoverageReport                        # overall | per_module | uncovered_transitions
    cost: CostReport
    artifacts: ArtifactRefs
    verdict: Verdict                                # OK | UNDETERMINED | ERROR
```

---

## 8. Coverage measurement plan

### Phase 1 — Diagnose
Create `agents/stage2_verification/coverage_fix.py` (NEW) that:
1. Runs `verilator --coverage --binary` directly on a known fixture (FSM4).
2. Inspects emitted artifacts byte-by-byte.
3. Compares expected (Verilator docs) vs actual.

Then in `runs/s2_coverage_diagnosis/`:
- Document the exact Verilator flag mismatch.
- Pin the expected vs actual artifact paths.
- Decide: flag fix vs path fix.

### Phase 2 — Pin
- Add `tests/unit/test_verilator_coverage.py` asserting non-zero coverage on FSM4.
- Add `tests/integration/test_stage2_coverage_real.py` asserting `coverage >= 0.5` on FSM4 / FSM83 / FSM88.

### Phase 3 — Wire gap-targeted regen
- `CoverageAgent` returns `uncovered_transitions: list[str]` (e.g. `["state_a→state_c", "state_b→state_d"]`).
- `TestbenchAgent` is re-invoked with that list as a regen hint.
- Loop bounded by Stage 2 budget.

---

## 9. CDC eval plan

| Cohort | Cases | Pass criterion |
|---|---|---|
| Synthetic multi-clock fixture | 1 | CDC violation detected; 2-FF sync inserted; FEC-equivalent ignoring metastability |
| Negative (single-clock) | 1 | no CDC violations reported (no false positive) |
| Real dual-clock design (e.g. async-FIFO) | 1 | CDC detected; handshake flagged for review (not auto-fixed); no behaviour-changing auto-fix shipped |

---

## 10. Simulation artifact schema

```
runs/<task>/artifacts/stage2/
├── manifest.json
├── cdc.json
├── testbench.v
├── scenarios.json
├── sim.log
├── waveform.vcd
├── coverage.json
└── coverage_dat/
    └── coverage.dat               # raw Verilator output
```

---

## 11. How Stage 2 feeds Stage 3 and Stage 4

- **To Stage 3.** The verified RTL (same as Stage 1 output unless CDC mutated it). Optimization assumes the design is sim-tested under realistic stimulus.
- **To Stage 4.** Stage 2's testbench is referenced in `runs/<task>/artifacts/stage2/testbench.v` for post-silicon equivalence reasoning (not yet implemented).

---

## 12. Minimum useful Stage 2 eval

| Metric | Target |
|---|---|
| `coverage_target_hit_rate` | ≥ 0.7 on FSM4/83/88 (post-fix) |
| `cdc_false_positive_rate` | 0 on a single-clock fixture |
| `cdc_auto_fix_fec_pass_rate` | 1.0 on the synthetic dual-clock fixture |
| `testbench_compile_ok_rate` | 1.0 on FSM cohort |
| `runtime_p95_s` | < 60 s per FSM |

---

## 13. First fix

**`s2_coverage_real_numbers`** (roadmap task 13).
- Allowed: `agents/stage2_verification/{coverage_agent,verilator_coverage,coverage_fix}.py`, `tests/unit/test_verilator_coverage.py`, `tests/integration/test_stage2_coverage_real.py`, `runs/s2_coverage_real_numbers/`.
- Test: non-zero coverage on FSM4/83/88 with gap-targeted regen.
- Metric: `coverage_target_hit_rate ≥ 0.5` to start (then raise).

See [../prompts/stage2_coverage_prompt.md](../prompts/stage2_coverage_prompt.md).
