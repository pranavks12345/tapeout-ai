# fec_deep_audit.md

**Subsystem.** Formal Equivalence Checking (FEC) — cross-cutting gate.
**Code locus.** [shared/formal_equivalence.py](../../../shared/formal_equivalence.py) (1,936 LOC).
**Tests.** [tests/unit/test_formal_equivalence.py](../../../tests/unit/test_formal_equivalence.py), [tests/integration/test_sv_real_rtl.py](../../../tests/integration/test_sv_real_rtl.py), [tests/integration/test_sv_real_rtl_benchmark.py](../../../tests/integration/test_sv_real_rtl_benchmark.py), [tests/integration/test_sv_b3e_deeper_benchmark.py](../../../tests/integration/test_sv_b3e_deeper_benchmark.py).
**Companion runs.** [runs/b3_sv_audit/](../../../runs/b3_sv_audit/), [b3b_sv_integration/](../../../runs/b3b_sv_integration/), [b3c_sv_production/](../../../runs/b3c_sv_production/), [b3d_real_rtl_benchmark/](../../../runs/b3d_real_rtl_benchmark/), [b3e_deeper_sv_benchmark/](../../../runs/b3e_deeper_sv_benchmark/), [b4_macro_support/](../../../runs/b4_macro_support/), [b6_module_selection/](../../../runs/b6_module_selection/), [b9_fec_soundness_audit/](../../../runs/b9_fec_soundness_audit/), [b9_depth_budget_tuning/](../../../runs/b9_depth_budget_tuning/), [b9_followup_picorv32/](../../../runs/b9_followup_picorv32/), [b9_followup_2_strict_timeout/](../../../runs/b9_followup_2_strict_timeout/).
**Companion docs.** [docs/B9_FEC_SOUNDNESS_AUDIT.md](../../../docs/B9_FEC_SOUNDNESS_AUDIT.md), [docs/FEC_FEASIBILITY_AUDIT.md](../../../docs/FEC_FEASIBILITY_AUDIT.md), [docs/FEC_INTEGRATION_PLAN.md](../../../docs/FEC_INTEGRATION_PLAN.md), [.claude/skills/fec-soundness/SKILL.md](../../../.claude/skills/fec-soundness/SKILL.md).

---

## 1. What FEC actually supports today

Two-method cascade with `clk2fflogic` lowering for sequential designs ([shared/formal_equivalence.py](../../../shared/formal_equivalence.py)):

1. **Equiv flow.** `read_verilog → hierarchy → proc → opt → memory → opt → fsm → opt → equiv_make → equiv_struct → equiv_simple → equiv_induct`. Strong on structurally similar designs (e.g. an optimization that preserves nets and inserts gates).
2. **Miter + SAT.** Build a miter (`xor` of corresponding outputs) over the two designs, run Yosys' `sat` engine. Robust for structurally different designs.

The cascade is policy: both methods must agree on `EQUIVALENT` (`FECMethod.COMBINED`) before the verdict is `EQUIVALENT`. If they disagree → `UNDETERMINED`.

Public surface (excerpt from grep over [shared/formal_equivalence.py](../../../shared/formal_equivalence.py)):

| Symbol | Purpose |
|---|---|
| `formal_equivalence_check(gold, gate, **opts)` | Entry point. |
| `FECStatus.{EQUIVALENT, NOT_EQUIVALENT, UNDETERMINED, ERROR, SKIPPED}` | Verdict enum. |
| `FECMethod.{EQUIV_FLOW, MITER_SAT, COMBINED, NONE}` | Method that returned the verdict. |
| `CounterExample(cycle, inputs, gold_outputs, gate_outputs, differing_outputs, raw_text)` | Single-cycle (or BMC k-cycle) input assignment that distinguishes. |
| `FECResult(status, method, message, runtime_s, counterexample, unresolved_points, total_points, equivalent_points, ...)` | Full result. |
| `assert_equivalent(...)` | Test helper that raises on non-`EQUIVALENT`. |
| `yosys_available() / get_yosys_version()` | Pre-flight. |
| `_discover_modules(code)` / `_resolve_module(code, name)` | Module resolution (B6 strict). |
| `_build_equiv_script(...)` / `_build_miter_script(...)` | Yosys script generation. |
| `_parse_equiv_status(log)` / `_parse_miter_sat(log)` | Log parsing. |

---

## 2. Strongest guarantees

- **Honest `UNDETERMINED`.** Bounded BMC success NEVER converts to `EQUIVALENT`. Comments throughout the file annotate this ("B9 follow-up", "demote miter-only no-model-found to UNDETERMINED rather than EQUIVALENT").
- **B9 contract.** Documented in [docs/B9_FEC_SOUNDNESS_AUDIT.md](../../../docs/B9_FEC_SOUNDNESS_AUDIT.md): bounded BMC is unsound for sequential designs in general; the engine treats it as bounded only.
- **Two-method agreement.** A single method's `EQUIVALENT` does not ship as a global `EQUIVALENT` if the other method dissents.
- **84-test regression suite.** All passing per [CLAUDE.md](../../../CLAUDE.md) §2.
- **SV path.** B3 series proved the engine handles sv2v-converted SV including ibex_alu + ibex_pkg ([tests/integration/test_sv_real_rtl.py](../../../tests/integration/test_sv_real_rtl.py)).
- **Counterexamples preserved.** Raw text block preserved so it can be re-simulated externally even if structured parsing drifts.

---

## 3. Known limits

- **Sequential depth.** `equiv_induct` doesn't always converge. The engine then falls through to miter+SAT with a depth budget; if that also exhausts → `UNDETERMINED`. The B9 follow-up `runs/b9_depth_budget_tuning/` documents the tuning.
- **Multi-clock.** Today's FEC primitive assumes single-clock or handles per-domain via `clk2fflogic`. Not exercised on multi-clock real designs.
- **Memory blocks.** Yosys `memory` pass before equiv works, but very large memories slow miter+SAT.
- **Macro / parametrized modules.** B4 cohort (`runs/b4_macro_support/`) explored macros; works on the B4 set, not stress-tested on arbitrary `\`define`.
- **Module name mismatch.** [shared/formal_equivalence.py:407-465](../../../shared/formal_equivalence.py) `_resolve_module` is strict (B6 contract); raises rather than silently picking a candidate.
- **Black-box / hierarchical.** Helper modules need to be present in both gold and gate; resolution is by name.

---

## 4. B9 soundness contract (one-paragraph version)

A bounded model check that finds no counterexample within depth `k` proves the designs agree only **up to depth k**, not forever. The engine never promotes a depth-`k` "no model found" to `EQUIVALENT`. Either both equiv-flow and miter+SAT prove unbounded equivalence (then `EQUIVALENT`), or the engine surfaces `UNDETERMINED` with the reason (`unresolved_points > 0`, `timeout`, `depth budget exhausted`). False `EQUIVALENT` is a release-blocker; the entire codebase biases toward `UNDETERMINED` over `EQUIVALENT` to honor this. [docs/TESTING_RULES.md](../../../docs/TESTING_RULES.md) §1 reinforces this.

---

## 5. How Stage 3 currently uses FEC

[agents/stage3_optimization/stage3_orchestrator.py](../../../agents/stage3_optimization/stage3_orchestrator.py) wires FEC as a **hard gate after every transform**:

| Line | Behaviour |
|---|---|
| 162-177 | After **power** optimization: `fec = _run_fec(original_code, optimized_code, "power")` — accept if `EQUIVALENT`; revert on anything else. |
| 198-201 | If Yosys not available → revert (no unverified optimization ships). |
| 218-233 | After **area** optimization: same gate. |
| 256-259 | Same Yosys-unavailable revert. |
| 295-315 | **Final FEC** on combined output (post-power+area). Same gate. |
| 388-406 | `_run_fec()` helper wrapping `formal_equivalence_check` and converting exceptions to `FECResult(status=ERROR)`. |

**Evidence the gate works.** [benchmarks/results/picorv32_20260416_012534.json](../../../benchmarks/results/picorv32_20260416_012534.json):
```json
"optimization": {
  "passed": true,
  "duration_s": 448.75,
  "metrics": { "optimization_fec_passed": false, ... },
  "errors": ["Power FEC: FEC FAIL: designs differ on [] (equiv_flow, 27.7s)"]
}
```

The gate **correctly refused** to certify the broken splice's output. This is the gate doing its job. It is NOT evidence Stage 3 works — it is evidence the FEC gate works.

---

## 6. How FEC is missing from Stage 1

[agents/stage1_healing/stage1_orchestrator.py](../../../agents/stage1_healing/stage1_orchestrator.py) `_run_verification` ([line 694](../../../agents/stage1_healing/stage1_orchestrator.py)) and `_apply_fixes` ([line 843](../../../agents/stage1_healing/stage1_orchestrator.py)):

- The verifier runs iverilog + Verilator + Yosys lint.
- The healer proposes a fix.
- `shared/validation.validate_modified_verilog` is called as the evidence gate, but **only checks compile** + structural sanity (`extract_module_info` matches names + ports + has endmodule). Behaviour preservation is **not checked.**
- No call to `shared.formal_equivalence.formal_equivalence_check`.
- No `Stage1Result.fec_against_original` field.

**Consequence.** A Stage 1 healer can ship code that compiles but doesn't preserve behaviour. The mutation seeder run `mutation_run_1777181694.json` proves it: 4 of 15 attempts shipped compile-clean healed code that an external FEC then rejected. In production those four would have shipped — Stage 1 itself never asked FEC.

This is the **single highest-leverage soundness fix in the pipeline.**

---

## 7. How FEC should gate every RTL transformation

A unified `shared/fec_gate.py` wraps `formal_equivalence_check` with policy:

```python
class FECGatePolicy(Enum):
    REQUIRE_EQUIVALENT = "require_equivalent"   # default for S1 (when original existed) + S3
    ADVISORY            = "advisory"            # used when intent allows behaviour change
    SKIP                = "skip"                # only when explicitly user-disabled

@dataclass
class FECGateResult:
    verdict: FECStatus
    method: FECMethod
    accepted: bool                              # gate's decision
    cex_path: Optional[Path] = None
    runtime_s: float = 0.0
    yosys_version: Optional[str] = None

def gate(gold: str, gate: str, policy: FECGatePolicy, **opts) -> FECGateResult: ...
```

Every stage that mutates RTL calls `gate(...)`:
- **Stage 1.** `gate(original_user_rtl, healed_rtl, REQUIRE_EQUIVALENT)` → if rejected, the healer iteration is reverted; if `UNDETERMINED`, the iteration is marked but **not** shipped as `EQUIVALENT`.
- **Stage 2 CDC.** `gate(pre_cdc, post_cdc, REQUIRE_EQUIVALENT_IGNORING_METASTABILITY)` (future).
- **Stage 3 power.** `gate(pre_opt, post_opt, REQUIRE_EQUIVALENT)` — already done via `_run_fec`. Migrate to the shared gate.
- **Stage 3 area.** Same.
- **Stage 3 final.** Same.
- **Stage 4 healer (if RTL mutated).** `gate(pre_s4_rtl, post_s4_rtl, REQUIRE_EQUIVALENT)`.

The contract is uniform: every RTL transform records a `FECGateResult` in `runs/<task>/artifacts/<stage>/fec_verdicts.json`.

---

## 8. Verdict propagation through the pipeline

Today there is no end-to-end "pipeline FEC verdict" — only per-transform records. The reset adds **Gate F (pipeline-cumulative FEC)** between Stage 4 and the bundle ([docs/RTL_TO_GDSII_PIPELINE.md](../../../docs/RTL_TO_GDSII_PIPELINE.md) §"Gate F"). It compares `RTL_in` (user's input) vs `RTL_out_after_S3` (post-optimization) and writes one verdict to the bundle.

| Stage record carries | Today | Target |
|---|---|---|
| Stage 1 | `errors_fixed`, `errors_remaining` | + `fec_against_original: FECStatus` |
| Stage 2 | `cdc_violations`, `coverage` | + `fec_after_cdc_fix: FECStatus` (when CDC mutated RTL) |
| Stage 3 | `power_reduction_pct`, `area_reduction_pct`, `fec_passed` | + per-technique `fec_verdicts: list[FECGateResult]` |
| Timing | `wns_ns`, `tns_ns`, `achieved_freq_mhz` | unchanged |
| Stage 4 | `synthesis_passed`, `drc_clean`, `lvs_clean`, `gds_file` | + `fec_after_healing: FECStatus` (when healer mutated RTL) |
| Gate F | — | `pipeline_fec.verdict: FECStatus` (single end-to-end check) |

`results.json.pipeline_verdict ∈ {product_ready, not_product_ready, failed}` derived from the rule in [docs/DASHBOARD_AND_OUTPUT_PLAN.md](../../../docs/DASHBOARD_AND_OUTPUT_PLAN.md) §"results.json schema".

---

## 9. How counterexamples should be stored

Today: `CounterExample` is returned in `FECResult` but `raw_text` is preserved unconditionally.

Target storage shape (per stage that gated the transform):
```
runs/<task>/artifacts/<stage>/cex/
├── <technique>_<attempt>.json        # structured CEX (cycle, inputs, gold_outputs, gate_outputs, differing_outputs)
├── <technique>_<attempt>.raw.txt     # raw Yosys SAT block (lossless)
└── <technique>_<attempt>.replay.v    # auto-generated iverilog harness that re-simulates the CEX
```

Why a `.replay.v`: the eight required metrics (per [docs/TESTING_RULES.md](../../../docs/TESTING_RULES.md) §3 and [.claude/skills/eval-harness/SKILL.md](../../../.claude/skills/eval-harness/SKILL.md)) include **counterexample quality** — the fraction of `NOT_EQUIVALENT` cases whose CEX re-simulates and actually shows divergence end-to-end. Without `.replay.v` we cannot measure this.

---

## 10. How CEX should feed repair loops

Stage 1 healer + Stage 3 power/area optimizer should both consume CEX:

```python
# pseudo
attempts = 0
while attempts < max_retries:
    new_rtl = healer.heal(rtl, prompt, cex_hint=last_cex)
    if not new_rtl: break
    gate_result = fec_gate.gate(original, new_rtl, REQUIRE_EQUIVALENT)
    if gate_result.accepted:
        rtl = new_rtl
        break
    last_cex = gate_result.cex_path        # piped to next prompt
    attempts += 1
```

The new files: `agents/stage1_healing/cex_feedback.py` and `agents/stage3_optimization/cex_replay.py` (roadmap tasks 8 and 10).

**Bounding rule.** A CEX-retry counts as one heal iteration (against `max_heal_iterations`) and one stage-budget tick. CEX retries cannot loop infinitely.

---

## 11. Contracts every stage should use

```python
class FECGateProtocol(Protocol):
    def gate(self, gold: str, gate: str,
             policy: FECGatePolicy,
             *,
             stage: Stage, technique: Optional[str] = None,
             budget_wall_s: int = 300, depth: int = 16) -> FECGateResult: ...

    def record(self, run_id: str, stage: Stage,
               result: FECGateResult, artifacts_dir: Path) -> None: ...
```

Every stage calls `gate.record(...)` so the run bundle has a uniform `fec_verdicts.json` per stage.

---

## 12. Tests that prove no false EQUIVALENT

The 84 unit tests in [tests/unit/test_formal_equivalence.py](../../../tests/unit/test_formal_equivalence.py) cover:
- Identity (`gold == gate`) → `EQUIVALENT`.
- Mutation × cohort (B3D/B3E) → `NOT_EQUIVALENT` or `UNDETERMINED`, never `EQUIVALENT`.
- Trap cases (`b3e_deeper_sv_benchmark`) → `ERROR`/`UNDETERMINED`, never `EQUIVALENT`.

Required new tests post-integration:
1. **Stage 1 mutation cohort** (FSM × 9 mutators) — every behaviour-changing mutation that Stage 1 heals must FEC-reject; verify `s1.fec_against_original ∈ {NOT_EQUIVALENT, UNDETERMINED}` for those.
2. **CEX replay regression** — for each `NOT_EQUIVALENT`, the `.replay.v` harness simulates and shows the divergence on the cycle the CEX claims.
3. **Pipeline-cumulative FEC** — picorv32 + every FSM in the cohort, with no mutations, must produce `pipeline_fec.verdict ∈ {EQUIVALENT, UNDETERMINED}` and never `NOT_EQUIVALENT` (because no mutation was applied).

---

## 13. First FEC integration fix

**`shared/fec_gate.py`** as a thin policy wrapper around `formal_equivalence_check`. Imports only `shared.formal_equivalence`. Used by Stage 1 first (the gap), then migrated into Stage 3 (already gating but with its own `_run_fec` helper).

Bounded blast radius: `shared/fec_gate.py` (NEW), `tests/unit/test_fec_gate.py` (NEW), `runs/fec_gate_v1/`. **No edit to `shared/formal_equivalence.py`** — wrap, do not rewrite.

---

## 14. FEC contract (input / output / policy)

### Input
```python
@dataclass
class FECGateRequest:
    gold_rtl: str
    gate_rtl: str
    policy: FECGatePolicy
    stage: Stage
    technique: Optional[str] = None
    # tool config
    yosys_path: Optional[Path] = None
    depth: int = 16
    budget_wall_s: int = 300
    # logging
    run_id: str = ""
    iteration: int = 0
```

### Output
```python
@dataclass
class FECGateResult:
    verdict: FECStatus
    method: FECMethod
    accepted: bool
    cex: Optional[CounterExample] = None
    runtime_s: float = 0.0
    unresolved_points: int = 0
    total_points: int = 0
    message: str = ""
    yosys_version: Optional[str] = None
```

### Policy
- `REQUIRE_EQUIVALENT` — `accepted = (verdict == EQUIVALENT)`.
- `ADVISORY` — `accepted = True` regardless of verdict; still records.
- `SKIP` — `accepted = True`; verdict = `SKIPPED`; only when user explicitly disables.

---

## 15. Integration points (where the gate is called)

| Stage | Call site (planned) | What gold/gate are |
|---|---|---|
| Stage 1 (Healer) | `UltimateHealerAgent.heal()` post-iteration | gold = user's original RTL (when present); gate = healed RTL |
| Stage 2 (CDC fix) | `CDCAgent.auto_fix()` post-sync-insertion | gold = pre-CDC RTL; gate = post-CDC RTL |
| Stage 3 (Power) | `Stage3Orchestrator._run_power()` post-technique | gold = pre-technique; gate = post-technique |
| Stage 3 (Area) | same | same |
| Stage 3 (Final) | `Stage3Orchestrator.run()` end | gold = Stage 3 input; gate = Stage 3 output |
| Stage 4 (Healer if mutates RTL) | `PhysicalHealerAgent.heal()` | gold = pre-S4 RTL; gate = post-healer RTL |
| Gate F (pipeline) | `shared/pipeline_fec.py` (NEW) | gold = user's original; gate = post-Stage-3 RTL |

---

## 16. Failure modes (what to record cleanly)

| Failure | Where | Surface |
|---|---|---|
| Yosys unavailable | every call | `FECStatus.SKIPPED, accepted=False` for `REQUIRE_EQUIVALENT`; surface to RESULTS.md |
| Yosys timeout | engine | `FECStatus.UNDETERMINED`, do not retry the same depth |
| Module mismatch (gold has `top`, gate has `top_renamed`) | `_resolve_module` | `FECStatus.ERROR, message="module name mismatch"` |
| Helper module declared but not instantiated | `_discover_modules` | warning in `parse_report`, continue |
| Counterexample structured-parse fails | `_parse_miter_sat` | `raw_text` is always preserved; structured parse may be empty |
| Two methods disagree | cascade | `FECStatus.UNDETERMINED` with both raw logs preserved |

---

## 17. Eight required metrics for any FEC-touching task

Per [.claude/skills/eval-harness/SKILL.md](../../../.claude/skills/eval-harness/SKILL.md):

| Metric | Definition | Target |
|---|---|---|
| `false_equivalent_rate` | Fraction of mutated cases the engine called `EQUIVALENT` | **0.0** (release-blocker if non-zero) |
| `false_not_equivalent_rate` | Fraction of identity cases the engine called `NOT_EQUIVALENT` | low (also unsound) |
| `undetermined_rate` | Fraction the engine could not decide | acceptable |
| `timeout_rate` | Fraction that timed out | acceptable; monitored |
| `cex_extraction_success_rate` | Fraction of `NOT_EQUIVALENT` whose CEX re-simulates and reproduces divergence | high |
| `reproducibility` | `results.json` byte-identical across two runs | `byte_identical` |
| `mean_runtime_s` | Mean wall-clock | bounded |
| `p95_runtime_s` | p95 wall-clock | bounded |

Every FEC-touching task ([docs/TESTING_RULES.md](../../../docs/TESTING_RULES.md) §3) must report all eight in its `RESULTS.md`.

---

## 18. Next implementation prompt

See [../prompts/stage1_fec_gating_prompt.md](../prompts/stage1_fec_gating_prompt.md). Bounded task:

- Create `shared/fec_gate.py` (NEW) — policy wrapper.
- Wire into `agents/stage1_healing/ultimate_healer_agent.py` (a small change; add `fec_against_original` to `Stage1Result`).
- Add `tests/integration/test_s1_fec_gate.py` using the FSM mutation cohort.
- Allowed-files declared.
- 8 metrics in `RESULTS.md`.

This single task closes the largest soundness hole in the pipeline.
