# stage1_healing_deep_audit.md

**Subsystem.** Stage 1 — Healing. Repair broken RTL until iverilog + Verilator + Yosys all agree it compiles cleanly.
**Code locus.** [agents/stage1_healing/](../../../agents/stage1_healing/) (8 files, ~6,676 LOC). Tests: [tests/unit/test_healer_window.py](../../../tests/unit/test_healer_window.py); golden cohort: [golden_tests/](../../../golden_tests/) (18 test dirs); mutation cohort: [benchmarks/fsm_mutation_seeder.py](../../../benchmarks/fsm_mutation_seeder.py) + [benchmarks/results/fsm_mutation/](../../../benchmarks/results/fsm_mutation/).

---

## 1. Agents that exist

| File | LOC | Class | Imported by `stage1_orchestrator.py`? |
|---|---|---|---|
| [stage1_orchestrator.py](../../../agents/stage1_healing/stage1_orchestrator.py) | 978 | `Stage1Orchestrator`, `Stage1Result`, `RuleBasedFixer` | — (entry) |
| [ultimate_designer_agent.py](../../../agents/stage1_healing/ultimate_designer_agent.py) | 632 | `UltimateDesignerAgent` | **YES** |
| [ultimate_verifier_agent.py](../../../agents/stage1_healing/ultimate_verifier_agent.py) | 758 | `UltimateVerifierAgent` | **YES** |
| [ultimate_reasoner_agent.py](../../../agents/stage1_healing/ultimate_reasoner_agent.py) | 648 | `UltimateReasonerAgent` | **YES** |
| [ultimate_healer_agent.py](../../../agents/stage1_healing/ultimate_healer_agent.py) | 620 | `UltimateHealerAgent`, `PREVIOUS_ATTEMPTS_WINDOW` | **YES** |
| [designer_agent.py](../../../agents/stage1_healing/designer_agent.py) | 1,005 | legacy | **NO** — duplicate, `DELETE_LATER` |
| [verifier_agent.py](../../../agents/stage1_healing/verifier_agent.py) | 537 | legacy | **NO** — duplicate, `DELETE_LATER` |
| [reasoner_agent.py](../../../agents/stage1_healing/reasoner_agent.py) | 831 | legacy | **NO** — duplicate, `DELETE_LATER` |
| [healer_agent.py](../../../agents/stage1_healing/healer_agent.py) | 667 | legacy | **NO** — duplicate, `DELETE_LATER` |

Confirmed via grep on `_init_all_agents` at [stage1_orchestrator.py:254](../../../agents/stage1_healing/stage1_orchestrator.py): only `Ultimate*` classes are constructed.

---

## 2. 5 healing strategies (kept)

Per `UltimateHealerAgent`:

| Strategy | When | Risk |
|---|---|---|
| `DIRECT` | Reasoner proposed an exact patch | low |
| `KG_PATTERN` | KG returned a high-confidence template from `utils.neo4j_client.get_comprehensive_fix_context` | medium (depends on KG quality) |
| `TARGETED` | Rewrite the failing line / block only | low |
| `REWRITE` | Refactor the affected scope (e.g. an always block) | medium |
| `LAST_RESORT` | Full module rewrite preserving ports | high |

`PREVIOUS_ATTEMPTS_WINDOW` (last 3 failures) is included in the prompt to avoid repeating the same fix.

---

## 3. What actually works

- **Healer-window bound.** [tests/unit/test_healer_window.py](../../../tests/unit/test_healer_window.py) passes (per CLAUDE.md inventory).
- **Rule-based fallback.** `RuleBasedFixer` handles missing-semicolons, undeclared-signals, missing begin/end ([stage1_orchestrator.py:99-208](../../../agents/stage1_healing/stage1_orchestrator.py)).
- **Golden cohort.** 6/9 pass per [CLAUDE.md](../../../CLAUDE.md) §2.
- **FSM mutation cohort.** Latest [benchmarks/results/fsm_mutation/mutation_run_1777181694.json](../../../benchmarks/results/fsm_mutation/) shows 7/15 `verified_equivalent` — meaning Stage 1 healed and an external FEC confirmed.

---

## 4. Why "compile-clean only" is the soundness gap

`shared.validation.validate_modified_verilog` is the evidence gate used in `_apply_fixes` ([stage1_orchestrator.py:843](../../../agents/stage1_healing/stage1_orchestrator.py)). It checks:
- compile (iverilog)
- module name + port list preserved
- has `endmodule`
- (no FEC against the user's original RTL)

So a healer can rewrite the body of a clean-compiling module **and ship behaviour-changing code as `errors_remaining=0`**. The mutation seeder run confirms it: 4/15 attempts produced compile-clean code that an out-of-band FEC then rejected. Without the Stage 1 FEC gate those four would have been Stage-2-ready.

This is the **largest soundness hole** in the entire pipeline.

---

## 5. Why Verilator lint counts as errors

[ultimate_verifier_agent.py:205-217](../../../agents/stage1_healing/ultimate_verifier_agent.py):

```python
lint_errors = self._analyze_tool_errors(
    tool_results.get('verilator', {}), 'verilator', unified_db)
...
all_errors = compilation_errors + lint_errors + ast_errors + cdc_errors
```

`lint_errors` from Verilator are appended to the `all_errors` list without severity differentiation in `total_errors`. On a clean RTL, Verilator emits style warnings (e.g. `UNUSED`, `UNDRIVEN`, `WIDTH`) that get classified as `ErrorCategory.LINT` → included in `remaining_errors`. The verifier sets `lint_clean=(len(lint_errors) == 0)` ([line 253](../../../agents/stage1_healing/ultimate_verifier_agent.py)) but downstream consumers read `total_errors`/`remaining_errors`, not `lint_clean`.

**Symptom.** picorv32 (a clean, real CPU) shows `errors_fixed=0, errors_remaining=N>0` after Stage 1 even though it compiles fine; per [CLAUDE.md](../../../CLAUDE.md) §2 the lint warnings register as "errors remaining". The full-pipeline JSON [summary_1778545889.json](../../../benchmarks/results/fsm_full_pipeline/summary_1778545889.json) shows `errors_fixed=0, errors_remaining=0` on a clean FSM — i.e. Stage 1 short-circuited when no errors at all → no entry into the loop. But on a design with Verilator lint warnings, the loop fires and the healer is asked to "fix" warnings that are not bugs.

---

## 6. Why mutation seeder showed weak / no verified results historically

The older runs ([mutation_run_1777181030.json](../../../benchmarks/results/fsm_mutation/mutation_run_1777181030.json) — 1 attempt, 1 verified) were single-FSM smokes. The seeder had a known bug that returned `not_applicable` on most mutations because the mutator couldn't locate the right offset in the source after Foundation re-emitted RTL. The latest run (1694) shows the seeder partially fixed: 4/15 still `not_applicable`. The seeder is the bottleneck, **not** the healer, in those rows.

The bug is in `benchmarks/fsm_mutation_seeder.py:387` where `res.error_reason = "mutation_not_applicable"` is set whenever the mutator cannot find an applicable site. The mutator's site-detection regexes are over-specific.

---

## 7. Stage 1 contract (proposed)

### Input
```python
@dataclass
class Stage1Input:
    user_rtl: dict[str, str]                           # original (immutable)
    work_dir: Path
    unified_db: UnifiedDatabase
    intent: IntentDoc                                  # from Designer
    user_testbench: Optional[Path] = None
    memory: MemoryLayer
    budget: Budget                                     # wall-clock + tokens
    intent_allows_behavior_change: bool = False        # default: no
```

### Output
```python
@dataclass
class Stage1Output:
    healed_rtl: dict[str, str]                         # may equal user_rtl if no iteration was needed
    iterations: list[HealingIteration]
    errors_fixed: list[ErrorRecord]
    errors_remaining: list[ErrorRecord]
    fec_against_original: Optional[FECStatus]          # NEW — required when intent_allows_behavior_change=False
    fec_runtime_total_s: float
    cost: CostReport
    artifacts: ArtifactRefs
    verdict: Verdict                                   # OK | UNDETERMINED | ERROR
```

### Error
```python
class Stage1ErrorClass(Enum):
    UNFIXABLE = "unfixable"                            # the design is broken in a way auto-heal can't recover
    FEC_REJECTED = "fec_rejected"                      # healer produced compile-clean but behaviour-changing code; reverted
    BUDGET_EXHAUSTED = "budget_exhausted"
    TOOLCHAIN_ERROR = "toolchain_error"
    ANTHROPIC_API_ERROR = "anthropic_api_error"
```

### Artifact bundle (`runs/<task>/artifacts/stage1/`)

```
manifest.json
iterations/<i>.json           # one per iteration (verifier report + reasoner report + healer attempt)
healed_rtl/*.v                # final healed bundle
fec_verdicts.jsonl            # per-iteration FEC gate result (NEW)
cex/<iter>_<technique>.{json,raw.txt,replay.v}   # NEW
cost.json                     # token + USD per iteration
```

---

## 8. Agent cleanup plan

### Phase 1 — Stop confusion
- Document in [PROJECT.md](../../../PROJECT.md) and `agents/stage1_healing/__init__.py` (a one-line `__all__`) that only `ultimate_*` are loaded.
- Add a smoke test that imports `Stage1Orchestrator` and asserts `from agents.stage1_healing import designer_agent` is **not** imported.

### Phase 2 — Delete (dedicated cleanup task)
Per [docs/ORIGINAL_PIPELINE_EXECUTION_ROADMAP.md](../../../docs/ORIGINAL_PIPELINE_EXECUTION_ROADMAP.md) task 4 (`s1_legacy_duplicate_cleanup`):
- Delete `designer_agent.py`, `verifier_agent.py`, `reasoner_agent.py`, `healer_agent.py`.
- Allowed files: those four + grep proof of zero imports.
- Done criterion: `make forbidden-file-check TASK=s1_legacy_duplicate_cleanup` passes; tests still green.

Not in this audit.

---

## 9. FEC-gating plan

Per [docs/FEC_INTEGRATION_PLAN.md](../../../docs/FEC_INTEGRATION_PLAN.md):

1. **Build `shared/fec_gate.py` first** (new file, no existing-code change).
2. **Wire into `UltimateHealerAgent.heal()`**:
   - When `original_rtl` exists and intent allows behavior change is `False` → require `EQUIVALENT`.
   - On `NOT_EQUIVALENT` / `UNDETERMINED` → revert the iteration's RTL; record the CEX in `runs/<task>/artifacts/stage1/cex/`.
   - On `EQUIVALENT` → accept and record verdict.
3. **Extend `Stage1Result`** with `fec_against_original: Optional[FECStatus]` and `fec_runtime_total_s: float`.
4. **Eval harness**: run on FSM mutation cohort. Required metric: `false_safe_rate = 0.0` (no Stage 1 output shipped that an external FEC then rejected).

---

## 10. Eval plan (per TESTING_RULES §3)

| Cohort | Cases | Pass criterion |
|---|---|---|
| Golden tests 1–18 | 18 | target ≥ 14/18 healed + FEC `EQUIVALENT` against `fixed.v` |
| FSM mutation cohort (after seeder fix) | 100 FSMs × 9 mutators (subject to applicability) | every healer-shipped output FEC-equivalent to original (false-safe rate = 0.0) |
| Real RTL — picorv32 | 1 (clean) | Stage 1 does not introduce changes; `fec_against_original=EQUIVALENT` (trivially, since the heal loop should not enter) |
| Negative | a deliberately unrecoverable design | Stage 1 surfaces `verdict=UNDETERMINED`, does not loop forever |
| Reproducibility | rerun any case | `results.json` byte-identical (modulo timestamps) |

Eight required metrics: `false_safe_rate, false_unsafe_rate, undetermined_rate, timeout_rate, cex_extraction_success_rate, mean_runtime_s, p95_runtime_s, reproducibility`.

---

## 11. Next implementation prompt

[../prompts/stage1_fec_gating_prompt.md](../prompts/stage1_fec_gating_prompt.md):

- Task: `s1_fec_gate_against_original` (roadmap task 8).
- Allowed files: `shared/fec_gate.py` (NEW), `agents/stage1_healing/ultimate_healer_agent.py` (small edit), `agents/stage1_healing/stage1_orchestrator.py` (small edit to Stage1Result + plumbing), `tests/integration/test_s1_fec_gate.py` (NEW), `runs/s1_fec_gate_against_original/`.
- Forbidden files: everything else.
- Tests: FSM mutation cohort + golden + picorv32 (no-op) + negative case.
- Metrics: 8 required.
- Done criterion: `false_safe_rate = 0.0`; healed RTL FEC-equivalent on every shipped case in the cohort.
