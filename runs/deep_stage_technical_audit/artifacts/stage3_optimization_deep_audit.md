# stage3_optimization_deep_audit.md

**Subsystem.** Stage 3 — Power + area optimization.
**Code locus.** [agents/stage3_optimization/](../../../agents/stage3_optimization/) (6 files, ~2,331 LOC).
**FEC integration.** Hard gate at [stage3_orchestrator.py:162-177, 218-233, 295-315](../../../agents/stage3_optimization/stage3_orchestrator.py). Helper at [388-406](../../../agents/stage3_optimization/stage3_orchestrator.py).

---

## 1. Optimization techniques in code

### Power (`power_optimizer.py`)
1. **Clock-gating** — `find_clock_gating` ([line 173](../../../agents/stage3_optimization/power_optimizer.py)). Identifies low-activity registers and an enable signal candidate.
2. **Operand-isolation** — `find_operand_isolation` ([line 195](../../../agents/stage3_optimization/power_optimizer.py)). High-switching wide signals.
3. **FSM re-encoding** — referenced (`technique="fsm_reencoding"` at [line 221](../../../agents/stage3_optimization/power_optimizer.py)).
4. **Glitch reduction** — `find_glitch_reduction` (line 239).
5. **Multi-Vt** — `find_multi_vt` (line 255).

### Area (`area_optimizer.py`)
1. Resource sharing
2. CSE
3. FSM-min
4. Redundancy removal
5. Expression simplification
6. Retiming

All techniques are **deterministic opportunity finders** that hand the LLM a `(technique, target, description)` triple; the LLM produces the actual code; FEC gates.

---

## 2. Which actually transform RTL

| Technique | Transforms RTL in benchmark runs? | Evidence |
|---|---|---|
| Clock-gating | YES on small FSMs (some) | FSM cohort full-pipeline summaries show applied opt entries |
| Operand-isolation | rarely on FSM cohort | n/a |
| FSM re-encoding | rarely | n/a |
| Glitch | rarely | n/a |
| Multi-Vt | rarely | n/a |
| Resource share / CSE / FSM-min / Redundancy / Simplify / Retime | rarely on small FSMs | n/a |

On picorv32 nothing meaningful transforms: [benchmarks/results/picorv32_20260416_012534.json](../../../benchmarks/results/picorv32_20260416_012534.json) `optimization_power_reduction_pct: -2.9e-06, optimization_area_reduction_pct: 0`. **FEC rejected** the power transform (`Power FEC: FEC FAIL: designs differ on [] (equiv_flow, 27.7s)`).

---

## 3. Yosys metric measurement

[agents/stage3_optimization/synthesis.py](../../../agents/stage3_optimization/synthesis.py) (136 LOC) shells `yosys -p "read_verilog ...; synth -top ...; abc; stat"` and parses cell counts + DFF counts from the `stat` output. Per-module synthesis is supported.

This is **real measurement** (not estimated). The numbers in `picorv32_*.json` (`area_original_gates: 29235, area_optimized_gates: 29235`) come from this path.

---

## 4. How FEC gates transformations

[stage3_orchestrator.py:162-177](../../../agents/stage3_optimization/stage3_orchestrator.py):

```python
fec = self._run_fec(original_code, optimized_code, "power")
if fec and fec.status == FECStatus.EQUIVALENT:
    # accept
elif fec and fec.status != FECStatus.EQUIVALENT:
    # revert
    result.errors.append(f"Power FEC: {fec.summary}")
```

The gate is invoked **after every** technique (power + area + final). On `NOT_EQUIVALENT` / `UNDETERMINED` / `ERROR` / `SKIPPED` the transformation is reverted. **The gate is working correctly** — picorv32 evidence (above) confirms.

---

## 5. The splice bug (picorv32 ~0 % gain)

The bug is **NOT** in `_split_modules` itself, but in how its output is composed with AI-returned text. Trace:

1. `_split_modules` ([power_optimizer.py:136](../../../agents/stage3_optimization/power_optimizer.py)) walks the source, matches `module <name>` and `stripped == 'endmodule'` exact-equality. Returns `(mod_code, name, start_idx, end_idx)` triples that are byte-exact slices.
2. `_extract_module_containing_signal` ([line 375](../../../agents/stage3_optimization/power_optimizer.py)) finds the module containing the target signal.
3. `_ai_optimize_targeted` ([line 403](../../../agents/stage3_optimization/power_optimizer.py)) sends *just that module* to Claude, asks for an optimized version, and splices the result back via:
   ```python
   result = code[:start] + optimized_module + code[end:]    # line 474
   ```

**Why this fails on picorv32.**

a. `stripped == 'endmodule'` does not match `endmodule : top` (labelled-endmodule) or `endmodule  // comment` lines — module boundaries can be missed.

b. The AI is asked to "Output ONLY the complete optimized module (from 'module' to 'endmodule'). No explanations." Module-name preservation is enforced ([line 463-467](../../../agents/stage3_optimization/power_optimizer.py)) but the AI can return **multiple modules** in its response. The first `module X` pattern match passes the name check; but the spliced text now has more than one `module ... endmodule` block. Each subsequent technique runs `_split_modules` again, finds a duplicate `module picorv32`, and the FEC engine downstream rejects.

c. `sanitize_to_verilog2001` ([line 460](../../../agents/stage3_optimization/power_optimizer.py)) strips SV constructs but does not normalize multi-module output.

The FEC error string `designs differ on []` (with the empty `[]` for output-port list) is a known shape when the gate-side has duplicated bodies — the equiv flow can't resolve the top module.

**Verdict.** The "off-by-one" framing in [CLAUDE.md](../../../CLAUDE.md) §2 is a useful shorthand but understates the issue: it's a splice/composition bug, not an index off-by-one.

---

## 6. Missing CEX-to-reprompt loop

When FEC returns `NOT_EQUIVALENT` with a counterexample today, the code at [stage3_orchestrator.py:171-177](../../../agents/stage3_optimization/stage3_orchestrator.py) reverts and moves on. The CEX is not piped into the next iteration's prompt. The healer never sees "input X cycle Y differed on output Z".

The fix is `agents/stage3_optimization/cex_replay.py` (NEW) per roadmap task 10:
- Format the CEX into a structured "next-attempt hint" (English description of the divergence).
- Re-prompt the LLM with the hint + original opportunity description.
- Re-FEC.
- Bound by `max_attempts_per_technique` (default 3) and stage budget.

---

## 7. Stage 3 contract (proposed)

### Input
```python
@dataclass
class Stage3Input:
    verified_rtl: dict[str, str]
    unified_db: UnifiedDatabase
    intent: IntentDoc
    target_freq_mhz: float
    optimize_power: bool
    optimize_area: bool
    priority: Priority
    memory: MemoryLayer
    budget: Budget
```

### Output
```python
@dataclass
class Stage3Output:
    optimized_rtl: dict[str, str]
    synth_before: SynthResult
    synth_after: SynthResult
    power: PowerResult
    area: AreaResult
    fec_verdicts: list[FECGateResult]               # one per technique + final
    techniques_attempted: list[TechniqueAttempt]
    techniques_accepted: list[TechniqueAttempt]
    techniques_reverted: list[TechniqueAttempt]
    cost: CostReport
    artifacts: ArtifactRefs
    verdict: Verdict
```

---

## 8. How failed transformations should be recorded

```
runs/<task>/artifacts/stage3/
├── manifest.json
├── baseline_synth.json
├── technique_<technique>_attempt_<m>.json     # one per attempt (per technique)
│   ├── opportunity                            # what the finder proposed
│   ├── prompt                                 # the LLM prompt
│   ├── response                               # raw LLM response
│   ├── compile_ok                             # boolean
│   ├── fec                                    # FECGateResult
│   ├── synth_after                            # if compile_ok
│   └── action                                 # accepted | reverted | retry-with-cex
├── optimized_rtl/*.v
├── fec_verdicts.jsonl                         # one line per gated transform
├── cex/<technique>_<attempt>.{json,raw.txt,replay.v}
└── cost.json
```

---

## 9. Splice bug diagnosis (concrete plan)

**`s3_module_splice_fix`** (roadmap task 9):
- New file: `agents/stage3_optimization/module_splice.py`.
- Public API: `split_modules(code) -> list[ModuleSlice]`, `splice_module(code, slice, new_module_code) -> str` with explicit rejection rules.
- Rules:
  1. `endmodule` matched via regex `r'^\s*endmodule\b'` (handles `endmodule : foo` and `endmodule  // comment`).
  2. `splice_module` rejects any `new_module_code` that contains `>1` `module ... endmodule` block.
  3. `splice_module` rejects when the AI changes the module name.
  4. After splice, re-parse with `_split_modules` and assert the same module count as before splice.
  5. Unit test on a multi-module fixture.

This fixes the picorv32 unblocker. Whether it produces meaningful gains on picorv32 power/area is a separate measurement task — the splice fix only removes the "duplicate modules in the file" failure mode.

---

## 10. CEX repair-loop plan

**`s3_cex_replay_loop`** (roadmap task 10):
- New file: `agents/stage3_optimization/cex_replay.py`.
- Public API: `replay_cex_as_hint(cex: CounterExample) -> str` and `repair_with_cex(opp, prev_response, cex) -> str` (LLM call).
- Wire into `Stage3Orchestrator.run()` between FEC verdict and revert:
  ```python
  if not gate_result.accepted and attempts < 3:
      hint = replay_cex_as_hint(gate_result.cex)
      new_rtl = repair_with_cex(opp, prev_response, gate_result.cex)
      # re-FEC...
  ```
- Bound `attempts < 3` per technique and stage budget.

---

## 11. Optimization eval plan

| Cohort | Cases | Pass criterion |
|---|---|---|
| Per-technique fixture | 11 (5 power + 6 area) | each technique reduces target metric > 0 on a fixture designed for it; FEC `EQUIVALENT` |
| FSM cohort | N | per-FSM measured before/after deltas; `false_safe_rate = 0.0` |
| picorv32 | 1 | post splice-fix: any non-negative reduction with FEC `EQUIVALENT`; the explicit failure boundary is acceptable too |
| Negative | 1 transform that drops a register | FEC must catch (`NOT_EQUIVALENT`) |
| Reproducibility | rerun picorv32 | `results.json` byte-identical (modulo timestamps) |

Eight required metrics: per [docs/TESTING_RULES.md](../../../docs/TESTING_RULES.md) §3.

---

## 12. First fix

**`s3_module_splice_fix`** (the picorv32 unblocker). Allowed:
- `agents/stage3_optimization/module_splice.py` (NEW)
- `agents/stage3_optimization/power_optimizer.py` (small edit — call `module_splice.splice_module()` instead of inline `code[:start] + … + code[end:]`)
- `agents/stage3_optimization/area_optimizer.py` (same small edit)
- `tests/unit/test_module_splice.py` (NEW)
- `runs/s3_module_splice_fix/`

Forbidden: anything outside the above. Tests pinned on 2-module fixture + picorv32 attempt.

Subsequent fix: `s3_cex_replay_loop` per roadmap task 10.

See [../prompts/stage3_splice_cex_prompt.md](../prompts/stage3_splice_cex_prompt.md).
