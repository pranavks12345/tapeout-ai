# FEC_INTEGRATION_PLAN.md

How the FEC engine becomes a uniform gate across every RTL transformation in the pipeline. Companion to [runs/deep_stage_technical_audit/artifacts/fec_deep_audit.md](../runs/deep_stage_technical_audit/artifacts/fec_deep_audit.md), [.claude/skills/fec-soundness/SKILL.md](../.claude/skills/fec-soundness/SKILL.md), [docs/B9_FEC_SOUNDNESS_AUDIT.md](B9_FEC_SOUNDNESS_AUDIT.md).

**Premise.** [shared/formal_equivalence.py](../shared/formal_equivalence.py) is the strongest single asset in the repo (84 unit tests, B9-sound). The gap is **integration shape**, not engine correctness.

**Hard rule.** No edits to `shared/formal_equivalence.py` semantics. The integration is a thin policy wrapper.

---

## 1. The gate contract

```python
# shared/fec_gate.py — NEW
from enum import Enum
from dataclasses import dataclass
from pathlib import Path
from typing import Optional

from shared.formal_equivalence import (
    formal_equivalence_check,
    FECStatus, FECMethod, FECResult, CounterExample,
)

class FECGatePolicy(Enum):
    REQUIRE_EQUIVALENT = "require_equivalent"
    ADVISORY = "advisory"
    SKIP = "skip"

@dataclass
class FECGateResult:
    verdict: FECStatus
    method: FECMethod
    accepted: bool                     # True iff verdict satisfies policy
    runtime_s: float = 0.0
    cex: Optional[CounterExample] = None
    unresolved_points: int = 0
    total_points: int = 0
    message: str = ""
    yosys_version: Optional[str] = None

def gate(
    gold_rtl: str,
    gate_rtl: str,
    *,
    policy: FECGatePolicy,
    stage: str,
    technique: Optional[str] = None,
    budget_wall_s: int = 300,
    depth: int = 16,
) -> FECGateResult: ...
```

**Behaviour.**
- `REQUIRE_EQUIVALENT` → `accepted = (verdict == EQUIVALENT)`. **Never** treats `UNDETERMINED` as accept.
- `ADVISORY` → `accepted = True` regardless of verdict. The verdict is still recorded.
- `SKIP` → no FEC run; verdict = `SKIPPED`; `accepted = True`. Only when user explicitly disables (e.g. `--no-fec`).

**Storage.** Each call writes a JSONL line to `runs/<task>/artifacts/<stage>/fec_verdicts.jsonl` and, on `NOT_EQUIVALENT`, the structured CEX + raw CEX + replay harness under `runs/<task>/artifacts/<stage>/cex/<technique>_<attempt>.{json,raw.txt,replay.v}`.

---

## 2. Integration order

| Order | Stage | Task | Risk | Notes |
|---|---|---|---|---|
| 1 | shared | `fec_gate_v1` | low | new file + tests only |
| 2 | Stage 1 (healer) | `s1_fec_gate_against_original` | medium | the largest soundness fix |
| 3 | Stage 3 (power/area) | `s3_fec_gate_migration` | low | already FEC-gating with its own helper; migrate to `fec_gate.gate()` |
| 4 | Gate F | `pipeline_cumulative_fec` | low | new `shared/pipeline_fec.py`; called by orchestrator after Stage 3 |
| 5 | Stage 2 (CDC fix) | `s2_cdc_fec_gate` | low | only when CDC auto-fix mutates RTL |
| 6 | Stage 4 (healer) | `s4_healer_fec_gate` | medium | when physical healer mutates RTL |

Task 2 is the highest-leverage; task 1 enables it.

---

## 3. Stage-by-stage policy

| Stage | Default policy | When |
|---|---|---|
| Stage 1 Healer | `REQUIRE_EQUIVALENT` when an original RTL exists AND intent does not allow behaviour change | every iteration that produced a change |
| Stage 2 CDC auto-fix | `REQUIRE_EQUIVALENT` (with metastability-domain ignore — future option) | when auto-sync flops are inserted |
| Stage 3 power per-technique | `REQUIRE_EQUIVALENT` | after every technique |
| Stage 3 area per-technique | `REQUIRE_EQUIVALENT` | same |
| Stage 3 final | `REQUIRE_EQUIVALENT` | once at end of Stage 3 |
| Stage 4 healer (RTL change) | `REQUIRE_EQUIVALENT` against pre-S4 RTL | when healer mutated RTL (not constraints-only) |
| Gate F pipeline cumulative | `REQUIRE_EQUIVALENT` (under intent-allows-behavior-change=False) | once per run |

---

## 4. Stage 1 wiring (the largest fix)

```python
# agents/stage1_healing/ultimate_healer_agent.py — change shape (NOT touching this file in audit)
class UltimateHealerAgent:
    def heal(self, code: str, ctx: HealContext) -> HealResult:
        new_code = self._propose_fix(code, ctx)
        if not new_code or not compile_check(new_code):
            return HealResult(status="compile_fail", code=code)
        # NEW: FEC gate
        gate_result = fec_gate.gate(
            gold_rtl=ctx.original_rtl,
            gate_rtl=new_code,
            policy=FECGatePolicy.REQUIRE_EQUIVALENT,
            stage="stage1", technique=ctx.strategy,
        )
        if not gate_result.accepted:
            self._record_cex(gate_result)            # write to runs/<task>/artifacts/stage1/cex/
            return HealResult(status="fec_fail",
                              code=code,             # revert
                              fec=gate_result)
        return HealResult(status="ok", code=new_code, fec=gate_result)
```

`Stage1Result` gains `fec_against_original: Optional[FECStatus]` and `fec_runtime_total_s: float`.

---

## 5. Stage 3 migration (smaller fix)

`agents/stage3_optimization/stage3_orchestrator.py:388-406` `_run_fec()` is replaced by a call to `shared.fec_gate.gate(...)`. The behaviour is identical; only the call site changes.

---

## 6. Gate F (pipeline-cumulative FEC)

`shared/pipeline_fec.py` (NEW) called once at end of Stage 3 by the orchestrator:

```python
def run_pipeline_fec(
    original_rtl: dict[str, str],          # user input
    final_rtl: dict[str, str],             # post-Stage-3 (and post-CDC if applicable)
    intent_allows_behavior_change: bool = False,
) -> FECGateResult: ...
```

Top-module mapping is `UnifiedDatabase.top_module.name`. Multi-module bundles concat in canonical order.

The result lands in `runs/<task>/results/results.json::pipeline_fec.verdict`. The bundle is "not product-ready" if `verdict ∈ {NOT_EQUIVALENT, UNDETERMINED}`.

---

## 7. CEX storage

Per stage that gated a transform:

```
runs/<task>/artifacts/<stage>/cex/
├── <stage>_<technique>_<iter>.json        # structured (cycle, inputs, gold_outputs, gate_outputs, differing_outputs)
├── <stage>_<technique>_<iter>.raw.txt     # raw Yosys SAT block
└── <stage>_<technique>_<iter>.replay.v    # auto-generated iverilog harness for re-simulation
```

The `.replay.v` is generated by `shared.fec_gate.synth_replay_harness(cex, gold_module, gate_module) -> str`. The eight required metrics include **counterexample quality** — without `.replay.v` we cannot measure it.

---

## 8. Tests required

| Layer | Test | Asserts |
|---|---|---|
| Unit | `test_fec_gate.py` | every policy enum case produces the expected `accepted` for each verdict |
| Unit | `test_fec_gate_cex_replay.py` | `synth_replay_harness` produces a compileable Verilog testbench from a known CEX |
| Integration | `test_s1_fec_gate.py` | FSM mutation cohort: every mutation that changed behaviour must have `s1.fec_against_original ∈ {NOT_EQUIVALENT, UNDETERMINED}` |
| Integration | `test_s3_fec_gate_migration.py` | picorv32 power_optimizer + FEC gate → same verdict as today (regression) |
| Integration | `test_pipeline_fec.py` | picorv32 + FSM cohort: `pipeline_fec.verdict ∈ {EQUIVALENT, UNDETERMINED}` (never `NOT_EQUIVALENT` when no mutation) |
| Soundness | `test_fec_gate_false_equivalent_zero.py` | aggregate over the cohort: `false_equivalent_rate = 0.0` |

---

## 9. The eight required metrics for every task above

Per [docs/TESTING_RULES.md](TESTING_RULES.md) §3, every FEC-touching task must emit:

```json
{
  "false_equivalent_rate": 0.0,
  "false_not_equivalent_rate": ...,
  "undetermined_rate": ...,
  "timeout_rate": ...,
  "cex_extraction_success_rate": ...,
  "mean_runtime_s": ...,
  "p95_runtime_s": ...,
  "reproducibility": "byte_identical"
}
```

`false_equivalent_rate > 0.0` is a release-blocker.

---

## 10. Failure modes the gate must surface cleanly

| Failure | Surface |
|---|---|
| Yosys unavailable | `verdict=SKIPPED, accepted=False` under `REQUIRE_EQUIVALENT`; RESULTS.md says "FEC disabled because Yosys not on $PATH" |
| Yosys timeout | `verdict=UNDETERMINED, accepted=False`; do not retry the same depth |
| Yosys parse failure on gate RTL | `verdict=ERROR, accepted=False`; CEX = none |
| Two methods disagree | `verdict=UNDETERMINED, accepted=False`; both logs preserved |
| Module name mismatch | `verdict=ERROR, accepted=False`; message names both candidates |
| Memory shape change | `verdict=NOT_EQUIVALENT` or `UNDETERMINED`; do not collapse |

---

## 11. Bounds the engine must keep

- Never promote bounded BMC success to `EQUIVALENT`. (B9.)
- Never silently swallow `ERROR`. The gate's `accepted` must be `False` on `ERROR`.
- `UNDETERMINED` is acceptable but always logged with reason.
- No tuning per-case (BMC depth, timeout) until a specific benchmark passes — tune the contract; benchmarks follow.

---

## 12. Order vs Foundation hardening

These two plans are **independent**. The FEC integration can ship before any Foundation hardening task — it does not depend on the typed `UnifiedDatabase`. Both being P0 is OK; they touch disjoint code.

The recommended sequence:

1. `pipeline_contract_lock` (typed cross-stage contracts; allows `FECGateResult` to live cleanly inside `StageRecord`) — Roadmap task 1.
2. `foundation_unified_db_typed_schema` — Roadmap task 2.
3. `fec_gate_v1` (this plan, step 1) — new.
4. `s1_fec_gate_against_original` (this plan, step 2) — Roadmap task 8 — **the highest-leverage single fix.**

After step 4, Stage 1 is sound. The remaining FEC integration steps (3/4/5/6 in this plan) are lower-leverage but still required to fully unify the gate.

---

## 13. Anti-patterns the integration must refuse

- Calling `gate(...)` with `policy=ADVISORY` for a verdict-producing transform. The default must always be `REQUIRE_EQUIVALENT` for any RTL-mutating stage.
- Treating `UNDETERMINED` as accept on a `REQUIRE_EQUIVALENT` path. (B9.)
- Tuning the depth budget per design until a benchmark passes. (B9 / TESTING_RULES.md §5.)
- Skipping the FEC gate silently when Yosys is unavailable. The gate must return `SKIPPED, accepted=False` and the orchestrator must surface "not product-ready".
- Writing `gate_result.accepted = True` when the engine returned `ERROR`.
- Suppressing the CEX file (the bundle's `cex/` dir must be authoritative).
