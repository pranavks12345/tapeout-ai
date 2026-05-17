# foundation_deep_audit.md

**Subsystem.** Foundation (Stage 0) — design ingestion.
**Code locus.** [foundation/](../../../foundation/) (14 files, ~6,599 LOC) + [core/project_context.py](../../../core/project_context.py), [core/project_manager.py](../../../core/project_manager.py), [shared/constraints.py](../../../shared/constraints.py), [cli.py](../../../cli.py).
**Companion docs.** [docs/RTL_TO_GDSII_PIPELINE.md](../../../docs/RTL_TO_GDSII_PIPELINE.md) §Stage 0, [docs/FOUNDATION_HARDENING_PLAN.md](../../../docs/FOUNDATION_HARDENING_PLAN.md).

---

## 1. How RTL enters the system

Three entry points share one path:

1. **CLI** ([cli.py](../../../cli.py)) — argparse: a file (`design.v` / `design.sv`) or a project directory. Flags: `--freq`, `--sdc`, `--vcd`, `--constraints` (NL), `--priority`, `--no-stage4`, `--no-report`, `--quiet`, `--output`.
2. **Library** — `from orchestrator.pipeline_orchestrator import run_pipeline` ([cli.py:159-165](../../../cli.py) shows the wrapping).
3. **Dashboard** ([dashboard.py:138](../../../dashboard.py)) — file upload writes into a temp dir, then calls the orchestrator. (Not the audit's focus.)

The orchestrator hands the input path to `foundation.foundation_orchestrator.build_foundation()` ([orchestrator/pipeline_orchestrator.py:438](../../../orchestrator/pipeline_orchestrator.py) `_run_foundation`). Foundation owns the parse; the orchestrator owns nothing about how the parse is done.

---

## 2. Verilog parsing

[foundation/design_database.py](../../../foundation/design_database.py) (1,197 LOC) is the core. It uses `pyverilog` (LALR-based) as primary; on Pyverilog failure, a regex-based fallback extracts modules / ports / signals / always-blocks.

- **Strength.** Handles broken / partially-broken RTL without crashing — Stage 1 still gets a `UnifiedDatabase` to work from.
- **Weakness.** `parser.out` (2.2 MB) + `parsetab.py` (217 KB) live in the repo root as PLY artifacts — should be `.gitignore`d.
- **Empirical reach.** picorv32 (3,049 LOC, Verilog-2001 dialect) parses in 2.03 s ([benchmarks/results/picorv32_20260416_012534.json](../../../benchmarks/results/picorv32_20260416_012534.json) `stages.foundation.duration_s=2.03`). 99/100 NYU GUIDE FSMs parse without crash ([benchmarks/results/fsm_baseline/](../../../benchmarks/results/fsm_baseline/)).

The Pyverilog `parser.out` / `parsetab.py` files are auto-generated once and then committed; this means PLY does not re-generate on every run, but it also means the committed table is stale if pyverilog version changes.

---

## 3. SystemVerilog parsing & sv2v

Two-step:

1. **Dialect detection** ([foundation/dialect_detector.py](../../../foundation/dialect_detector.py)) classifies each file as Verilog-2001 vs SystemVerilog using regex over SV-only constructs.
2. **Conversion** ([foundation/sv_converter.py](../../../foundation/sv_converter.py)) shells out to `sv2v` (binary at `/opt/homebrew/bin/sv2v`) to produce Verilog-2001.

After sv2v, [foundation/foundation_orchestrator.py:181-220](../../../foundation/foundation_orchestrator.py) `_verify_parse_completeness_paths` re-runs `sv_features_used()` and **warns** if SV-only constructs remain — but it does not raise `FoundationError`. This is a soft surface that lets fragile pre-elab "succeed" with broken downstream.

- **Strength.** B3 cohort runs ([runs/b3_sv_audit/](../../../runs/b3_sv_audit/), [b3b_sv_integration/](../../../runs/b3b_sv_integration/), [b3c_sv_production/](../../../runs/b3c_sv_production/), [b3d_real_rtl_benchmark/](../../../runs/b3d_real_rtl_benchmark/), [b3e_deeper_sv_benchmark/](../../../runs/b3e_deeper_sv_benchmark/)) demonstrate the SV path on a curated cohort.
- **Weakness.** ibex (lowRISC, deep SV) is in [.gitmodules](../../../.gitmodules) as a submodule but **never end-to-end** through Foundation per [CLAUDE.md](../../../CLAUDE.md) §2.

---

## 4. UnifiedDatabase structure

Composed at `FoundationOrchestrator._create_unified_interface()` ([foundation/foundation_orchestrator.py:428-460](../../../foundation/foundation_orchestrator.py)). Fields used by downstream stages, evidenced by grep:

| Field | Producer | Consumer |
|---|---|---|
| `top_module` | `_determine_top_module` heuristic | Stage 1 verifier, Stage 3 splice, Stage 4 P&R |
| `modules` | `DesignDatabase` | All stages |
| `signals` (`get_all_signals()` returns `Signal` objects) | `DesignDatabase` | Stage 1 verifier (AST checks), Stage 3 opportunity finders (`find_clock_gating` reads `sig.switching_activity`, `sig.width`, `getattr(sig, 'drivers', [])`) |
| `ports` | `DesignDatabase` | Stage 1, Stage 2 testbench gen |
| `clock_domains` | `DesignDatabase` + `DesignEnricher` | Stage 2 CDC agent, Timing clock-name detect |
| `fsms` | `FSMExtractor` (1-process / 2-process / anonymous) | Stage 2 testbench gen, Stage 3 FSM re-encoding |
| `dataflow`, `controlflow` | `DesignDatabase` | Stage 3 ASTAnalyzer (CSE), Stage 1 reasoner |
| `health_check()` | `_validate()` ([foundation_orchestrator.py:460](../../../foundation/foundation_orchestrator.py)) | Orchestrator + dashboard |

**Issue.** None of these are typed dataclasses; every consumer uses `getattr` or `dict.get` to tolerate missing fields. This is the central blocker.

---

## 5. Design enricher

[foundation/design_enricher.py](../../../foundation/design_enricher.py) (595 LOC) computes a multi-modal fusion across `signals × clocks × FSMs × VCD`. Adds: signal activity from VCD, clock-domain assignment, FSM enrichment (one-hot inference, state-count cross-check).

- **Strength.** When all four inputs are present (RTL + SDC + VCD + intent), this is the closest thing in the repo to a unified design model.
- **Weakness.** Some derived counts disagree with the raw `DesignDatabase` counts; [CLAUDE.md](../../../CLAUDE.md) §2 cites "some metrics inconsistent across enricher/metrics". Not pinned anywhere in tests.

---

## 6. FSM extractor

[foundation/fsm_extractor.py](../../../foundation/fsm_extractor.py) (418 LOC) detects three FSM patterns:

1. **1-process** — a single `always @(*)` (combinational) drives the state register inside another `always @(posedge clk)` block.
2. **2-process** — explicit `state` / `next_state` separation.
3. **Anonymous-state** — no enum / parameter / localparam for state values; named after the signal containing the state.

- **Strength.** 100-FSM benchmark works on most cases.
- **Weakness.** Anonymous-state naming is inconsistent across runs (per [docs/SYSTEM_STATE.md](../../../docs/SYSTEM_STATE.md)). 1 of 100 FSMs fails to parse.

---

## 7. Metrics computed

[foundation/design_metrics.py](../../../foundation/design_metrics.py) (564 LOC) — derived metrics (gate estimates, FSM counts, signal width budgets). `_calculate_metrics` is called inside `FoundationOrchestrator` ([foundation_orchestrator.py:362](../../../foundation/foundation_orchestrator.py)) and feeds the enricher.

- **Issue.** Two truths in the repo: `design_database.health_check()` vs `design_metrics.DesignMetrics(...)` vs `design_enricher.EnrichedDesign(...)`. The orchestrator emits the union; results are noisy.

---

## 8. Where metrics are inconsistent

| Stage | Field | Source A | Source B | Mismatch |
|---|---|---|---|---|
| Foundation | `num_signals` | `DesignDatabase` direct count | `DesignEnricher` post-VCD attach | post-attach may drop duplicates |
| Foundation | `num_fsms` | `FSMExtractor` | `DesignEnricher` | enricher splits on encoding |
| Stage 3 → Foundation | `num_modules` | `_split_modules()` (regex over `module / endmodule`) | `DesignDatabase.modules` (pyverilog AST) | regex catches duplicates, AST does not (or vice versa, depending on file) |
| Timing → Foundation | `clock_name` | `pipeline_orchestrator._detect_clock_name` heuristic | `UnifiedDatabase.clock_domains` | heuristic falls back to "clk" when DB is empty |

None of these are blocking, but they make the bundle hard to trust without re-deriving.

---

## 9. What breaks on ibex / picorv32

**picorv32 (Verilog-2001):**
- Foundation passes (2.03 s, 8 modules, 259 signals, 2 clocks, 2 FSMs).
- Downstream Stage 3 fails (splice off-by-one).
- FEC works (B9 picorv32 follow-up at [runs/b9_followup_picorv32/](../../../runs/b9_followup_picorv32/)).
- Stage 4 never attempted.

**ibex (SystemVerilog):**
- Foundation pre-elab fragile per [CLAUDE.md](../../../CLAUDE.md) §2 (never end-to-end).
- Pre-elab residual SV features warn but don't error.
- No per-file pass/fail manifest.
- Stage 1–4 never attempted.

---

## 10. Files that need contract tests

| File | Required test |
|---|---|
| [foundation/foundation_orchestrator.py](../../../foundation/foundation_orchestrator.py) | `build_foundation(picorv32_path)` → `UnifiedDatabase` with `modules=8, clocks=2, fsms=2, signals=259`; round-trip JSON. |
| [foundation/design_database.py](../../../foundation/design_database.py) | `Module / Signal / Port / ClockDomain` schema pinned. |
| [foundation/fsm_extractor.py](../../../foundation/fsm_extractor.py) | 1-process / 2-process / anonymous fixtures pinned. |
| [foundation/sdc_parser.py](../../../foundation/sdc_parser.py) | Standard SDC directives (`create_clock`, `set_input_delay`, `set_output_delay`, `set_max_delay`, `set_false_path`). |
| [foundation/vcd_parser.py](../../../foundation/vcd_parser.py) | Toggle-rate fixture pinned. |
| [foundation/sv_converter.py](../../../foundation/sv_converter.py) + [dialect_detector.py](../../../foundation/dialect_detector.py) | `sv_features_used` returns empty after sv2v on B3 cohort; non-empty on ibex per-file manifest. |

---

## 11. What Foundation should output to every later stage

The proposed contract (typed). Source: [docs/FOUNDATION_HARDENING_PLAN.md](../../../docs/FOUNDATION_HARDENING_PLAN.md).

### 11.a Input schema (`FoundationInput`)

```python
@dataclass
class FoundationInput:
    path: Path                                      # file OR directory
    sdc_paths: list[Path] = field(default_factory=list)
    vcd_paths: list[Path] = field(default_factory=list)
    user_intent: ProjectContext                     # core/project_context.py
    target_freq_mhz: Optional[float] = None
    target_pdk: Optional[str] = None
    priority: Priority = Priority.BALANCED          # power | area | balanced | speed
    nl_constraints: str = ""
    user_testbench: Optional[Path] = None
```

### 11.b Output schema (`UnifiedDatabase`)

```python
@dataclass
class UnifiedDatabase:
    top_module: ModuleRef                           # name + path + dialect
    modules: dict[str, Module]
    signals: dict[str, Signal]
    ports: dict[str, Port]                          # name → port
    clock_domains: dict[str, ClockDomain]
    fsms: list[FSM]
    dataflow: DataflowGraph
    controlflow: ControlflowGraph
    parse_report: ParseReport                       # per-file status
    dialect_map: dict[Path, Dialect]
    sdc: Optional[SDCData]
    vcd: Optional[VCDSummary]
    constraints: ConstraintManager
    health: HealthCheck
    # serialization
    schema_version: str = "1.0"
    foundation_commit: str = "..."
```

### 11.c Error schema

```python
class FoundationErrorReason(Enum):
    SV2V_MISSING = "sv2v_missing"
    SV2V_FAILED = "sv2v_failed"
    PYVERILOG_FAILED_FALLBACK_REGEX = "pyverilog_failed_fallback_regex"
    PYVERILOG_FAILED_NO_FALLBACK = "pyverilog_failed_no_fallback"
    MULTI_TOP_AMBIGUOUS = "multi_top_ambiguous"
    NO_MODULES_FOUND = "no_modules_found"
    UNKNOWN = "unknown"

@dataclass
class FoundationError(Exception):
    reason: FoundationErrorReason
    file: Optional[Path] = None
    detail: str = ""
```

### 11.d Artifact schema

```
runs/<task>/artifacts/foundation/
├── manifest.json                  # file list + SHA256
├── db.json                        # UnifiedDatabase (full) — primary
├── db.pkl                         # UnifiedDatabase (binary) — round-trip target
├── parse_report.md                # per-file parse status
├── dialect.json                   # per-file dialect classification
├── fsm_extracted.json             # FSMs with state list + transitions
├── sdc_parsed.json                # parsed SDC normalized form
└── vcd_summary.json               # toggle rates + per-signal activity
```

### 11.e Tests required (the contract isn't real until these pass)

1. **Unit.** Typed `UnifiedDatabase` round-trips JSON (save / load / equal modulo timestamps).
2. **Unit.** Each error reason has a fixture and a test (`tests/unit/test_foundation_errors.py`).
3. **Integration.** `build_foundation(picorv32_path)` returns `modules=8, clocks=2, fsms=2, signals=259` (pinned).
4. **Integration.** `build_foundation(fsm_cohort_path)` — 99/100 succeed; the 1 failure is in `parse_report`.
5. **Real RTL.** ibex `build_foundation(ibex_path)` produces a per-file parse manifest (success / fallback / failed); does not crash.
6. **Negative.** A file with no `module` declaration → `FoundationError(reason=NO_MODULES_FOUND)`.
7. **Negative.** Multi-top ambiguous → `FoundationError(reason=MULTI_TOP_AMBIGUOUS)` listing candidates.
8. **Reproducibility.** Same input → byte-identical `db.json` (modulo timestamps).

---

## 12. What should be fixed first

The hardening order (mirrored in [docs/FOUNDATION_HARDENING_PLAN.md](../../../docs/FOUNDATION_HARDENING_PLAN.md)):

1. **`foundation_unified_db_typed_schema`** — lock the typed `UnifiedDatabase` schema. **Roadmap task 2.** Allowed files: `foundation/types.py` (NEW), `foundation/foundation_orchestrator.py` (signature only), `tests/unit/test_unified_db_contract.py` (NEW). **No behaviour change.**
2. **`foundation_db_save_load`** — `foundation/serialize.py` round-trip on picorv32. **Roadmap task 3.**
3. **`foundation_sv_preelab_v1`** — `foundation/sv_preelab.py` with explicit `FoundationError(reason=SV2V_FAILED, file=…)` per-file. Per-file manifest in `parse_report.md`. Roadmap task 21 (`s4_ibex_foundation_first`) Foundation-side prep.
4. **`foundation_fsm_extractor_consistency`** — reconcile enricher vs metrics counts; pin in tests.
5. **`foundation_metrics_one_truth`** — collapse `DesignMetrics` + `EnrichedDesign` into a single derived view of `UnifiedDatabase`.

**Do not** touch Foundation in this audit; this list is for the next implementation sessions.

---

## 13. Failure modes (worth documenting before any rewrite)

| Failure | Where | Surface today | Surface in target |
|---|---|---|---|
| sv2v not on $PATH | `sv_converter.py` | `subprocess` error string in `parse_report` | `FoundationError(reason=SV2V_MISSING)` |
| Pyverilog LALR fail on a file | `design_database.py` | regex fallback engaged silently | `parse_report.md` line per file with `status=fallback` |
| ibex `.sv` post-sv2v still has SV constructs | `_verify_parse_completeness_paths` | warning only | `FoundationError(reason=SV2V_FAILED, file=…)` for that file; continue with the rest |
| Multiple top candidates | `_determine_top_module` | heuristic picks one | `FoundationError(reason=MULTI_TOP_AMBIGUOUS, candidates=[…])` |
| No `module` keyword anywhere | `design_database.py` | empty UnifiedDatabase | `FoundationError(reason=NO_MODULES_FOUND)` |
| Pyverilog parses but FSM extractor crashes | `fsm_extractor.py` | crashes the whole foundation | catch, surface as `parse_report.warnings` |
| VCD too large (10 MB+) | `vcd_parser.py` | parses fully (slow) | streaming + summary only |

---

## 14. Compliance with the eight required metrics

Foundation is **not** a verdict-producing stage. Per [docs/TESTING_RULES.md](../../../docs/TESTING_RULES.md) §3, the eight metrics apply to FEC/FV/simulation/AI-repair. Foundation produces:

| Metric | Foundation | Justification |
|---|---|---|
| `false_safe_rate` | n/a | no verdict |
| `false_unsafe_rate` | n/a | no verdict |
| `undetermined_rate` | n/a | no verdict |
| `timeout_rate` | tracked | per-file parse timeout |
| `cex_extraction_success_rate` | n/a | no CEX |
| `mean_runtime_s` | tracked | picorv32 = 2.03 s |
| `p95_runtime_s` | should track | FSM cohort p95 |
| `reproducibility` | should be `byte_identical` | `db.json` round-trip |

The first hardening task should pin the runtime + reproducibility numbers in `runs/<task>/results/results.json`.

---

## 15. Single next implementation prompt

See [../prompts/foundation_hardening_prompt.md](../prompts/foundation_hardening_prompt.md). One bounded task: **lock the typed `UnifiedDatabase` schema + `serialize.py` round-trip + contract test on picorv32**. No behaviour change; no edit to `design_database.py` semantics; only `foundation/types.py` (NEW) + `foundation/serialize.py` (NEW) + `tests/unit/test_unified_db_contract.py` (NEW). Allowed-files declared.
