# current_contract_inventory.md

Read-only inventory of the **implicit** contracts in the legacy RTL-to-GDSII
pipeline as of commit `f7f1b73`. Scope: read what the code returns today,
identify what is stringly-typed, ambiguous, or missing. Nothing in this
document modifies behaviour.

This inventory is the input to `shared/types.py`. The typed contracts are
new types added *alongside* existing types — they do not replace them and
they are not yet wired through the stages. Migrations are tracked in
[migration_plan.md](migration_plan.md).

---

## 1. Stage 1 — Healing

**Returned type:** [`Stage1Result`](../../../agents/stage1_healing/stage1_orchestrator.py)

| Field | Type | Carries truth? |
|---|---|---|
| `success: bool` | bool | **Ambiguous.** "Success" means compile-clean OR no-op on clean input. Does **not** mean FEC-equivalent to original. |
| `original_code: str` | str | OK. |
| `final_code: str` | str | OK. |
| `total_errors_fixed: int` | int | OK — but error semantics vary (lint warnings counted as errors in some paths per audit). |
| `remaining_errors: int` | int | OK — same caveat. |
| `verification_result: object` | **untyped** | Holds the latest `VerificationResult` (iverilog + Verilator + Yosys lint), shape not enforced. |
| `final_error_list: List[Dict]` | list of dicts | Each dict has implicit keys `message`, `line`, `severity`. No schema. |
| `agent_status: Dict[str, str]` | dict | Free-form per-sub-agent status strings. |
| `iterations: List[HealingIteration]` | OK | Per-iteration record. |
| `fix_proposals: List[FixProposal]` | OK | User-gate metadata. |
| `total_duration_s: float` | OK | |

**Missing fields (vs the company wedge):**

- `fec_against_original` — verdict from `shared.formal_equivalence` comparing
  `final_code` against `original_code` per-module. Today this is not run.
- `false_equivalent_risk` — whether a "success" was achieved without FEC
  proof.
- `counterexample` — when FEC fails.
- `timed_out: bool`, `timeout_seconds`.

**Failure-mode ambiguity:** there is no `UNDETERMINED` state. A Stage 1 run
that compiled-clean but introduced semantic drift currently returns
`success=True`.

---

## 2. Stage 2 — Verification

**Returned type:** `Stage2Result` (under `agents/stage2_verification/`).

| Field (selected) | Implicit semantics |
|---|---|
| `success: bool` | True if iverilog compiled and Verilator ran. Coverage **value not enforced**. |
| `coverage_pct: float` | Universally `0.0` in checked-in benchmark JSONs (per audit) — measurement not wired. |
| `cdc_result: Optional[CDCResult]` | CDC detected and *suggested* but not auto-applied + re-verified. |
| `testbench_path: Optional[str]` | OK. |
| `simulation_log: str` | OK. |

**Missing fields:**

- `coverage_proven: bool` — distinct from "we ran Verilator".
- `coverage_gaps: List[str]` — concrete unsimulated states / branches.
- `assertions_passed_count`, `assertions_failed_count`.
- `cdc_auto_fix_applied: bool`, `cdc_post_fix_verdict: Verdict`.

**Ambiguity:** the existing `RiskLevel` enum in
[agents/stage2_verification/cdc_agent.py](../../../agents/stage2_verification/cdc_agent.py)
is **stage-local** and incompatible with any cross-stage risk semantics.

---

## 3. Stage 3 — Optimization

**Returned type:** `Stage3Result` (under `agents/stage3_optimization/`).

| Field (selected) | Implicit semantics |
|---|---|
| `success: bool` | Survives the FEC hard gate when wired; otherwise compile-only. |
| `compile_ok: bool` | OK — explicit. |
| `power.original_power.total_mw` / `power.optimized_power.total_mw` | OK. |
| `area.original_area.total_gates` / ... | OK. |
| `synth_before` / `synth_after` | Yosys synth metrics. |
| `optimized_code: str` | OK. |
| `fec_result: Optional[FECResult]` | **Present but optional.** Module splice bug (see audit) means FEC is currently invoked on whole-design rather than per-module → ~0% gain on picorv32. |

**Missing fields:**

- `cex_repair_attempts: int` — counterexample-driven re-prompt loop.
- `repair_success: bool`.
- `fec_per_module: Dict[module, Verdict]` — required for the splice fix.

---

## 4. Timing analysis

**Returned type:** [`TimingResult`](../../../agents/timing/timing_agent.py).

Fields are well-typed (`wns_ns`, `tns_ns`, `whs_ns`, `ths_ns`,
`num_setup_violations`, `clock_name`, `critical_paths`, ...). The
**ambiguity** is in interpretation:

- `success: bool` and `timing_passed: bool` both exist. They are not
  the same. `success` means "tool ran"; `timing_passed` means `wns >= 0`.
- Per the audit, FSM benchmarks report `WNS=0, freq=100MHz, pass=True`
  in `metrics.json` because clock-name detection collapses to a default
  when no SDC is found — this is not "proved timing-clean", it is "no
  data".

**Missing fields:**

- `timing_proven: bool` — distinct from `tool_ran AND wns >= 0`.
- `sdc_present: bool`, `clock_detected_from_sdc: bool` — already partly
  carried but not in a typed "truth" form.
- `corners_run: List[str]` — multi-corner readiness is unmodelled.

---

## 5. Stage 4 — Physical Design

**Returned type:** [`Stage4Result`](../../../agents/stage4_physical/stage4_orchestrator.py).

| Field | Implicit semantics |
|---|---|
| `success: bool` | OK. |
| `synthesis_passed: bool`, `placement_passed`, `routing_passed` | OK. |
| `drc_clean: bool` | **Inferred** on macOS (Magic not installed) rather than verified. The audit calls this out as a truth hole. |
| `lvs_match: bool` | Same: inferred when netgen is unavailable. |
| `gds_file: Optional[str]` | OK. |
| `wns_ns / tns_ns / achieved_freq_mhz` | OK. |

**Missing fields:**

- `drc_verified: bool` — distinct from `drc_clean`. `drc_verified=False`
  with `drc_clean=True` MUST be surfaced as `UNDETERMINED`, not PASS.
- `lvs_verified: bool` — same.
- `pdk_used: str`, `pdk_corner: str`.
- `tool_versions: Dict[str, str]` — required for reproducibility.

`Stage4Result.stage_results: Dict[str, Any]` is a catch-all bag whose
shape varies per Stage4 sub-flow — not enforceable.

---

## 6. Orchestrator — `PipelineResult`

**Returned type:** [`PipelineResult`](../../../orchestrator/pipeline_orchestrator.py).

| Field | Implicit semantics |
|---|---|
| `success: bool` | Aggregate across stages. Today defined as "every stage's `success=True`". Does NOT imply FEC, DRC, LVS verified. |
| `stage1..stage4` | Optional per-stage results. |
| `optimized_code: str` | Final RTL. |
| `errors: List[str]` / `warnings: List[str]` | Free-form strings. |
| `total_time_seconds: float` | OK. |
| `stage_times: Dict[str, float]` | OK. |
| `timing: Optional[Any]` | **Untyped (`Any`).** Holds `TimingResult` at runtime. |
| `stage4: Optional[Any]` | **Untyped.** Holds `Stage4Result`. |

**Stringly typed:**

- `errors`/`warnings` are bare strings — no severity, no stage attribution,
  no code, no path to log/artifact.
- The `summary` property emits emoji-strings (`✅`, `❌`, `⚠️`) — fine for
  CLI, but not parseable by downstream consumers.

**Missing fields:**

- `run_id: str`.
- `product_ready: bool` and `claim_boundaries: ClaimBoundary` — there is
  no contract field stating whether the run is allowed to claim PASS to
  a user.
- `final_verdict: Verdict`.
- `budget_used` / `budget_exhausted` — orchestrator has no budget
  enforcement today.
- `resume_state` — orchestrator cannot resume.

---

## 7. FEC primitive — `FECResult`

**Returned type:** [`FECResult`](../../../shared/formal_equivalence.py).

This is the **strongest** existing contract in the repo. `FECStatus` is
`EQUIVALENT / NOT_EQUIVALENT / UNDETERMINED / ERROR / SKIPPED`, the B9
soundness contract is encoded, counterexamples are first-class.

`shared/types.py` MUST mirror — never weaken — this engine's contract:

- A `false EQUIVALENT` is fatal.
- Bounded BMC success never collapses into `EQUIVALENT`.
- `UNDETERMINED` is acceptable and preferred over an over-confident PASS.

The new shared `Verdict` enum is **isomorphic** to `FECStatus` minus
`SKIPPED` (which becomes `StageStatus.SKIPPED`). The new
`FECGateResult` is a thin envelope around `FECResult` that adds the
gate-level fields a stage needs (`false_equivalent_risk`,
`equivalent_allowed`, `b9_contract_preserved`).

We do not edit `shared/formal_equivalence.py` in this task.

---

## 8. Cross-cutting gaps

| Concern | Today | Captured by new contract |
|---|---|---|
| Reproducibility | each stage writes ad-hoc logs; no `run_id` thread | `StageInput.run_id`, `PipelineRunResult.run_id` |
| Evidence | each stage writes free-form files; no manifest | `EvidenceArtifact` with `kind`, `path`, `sha256` |
| Counterexample re-simulation | `FECResult.counterexample` is rich but per-stage handling differs | `CounterexampleRef` |
| Claim boundaries | `RESULTS.md` per task carries them; pipeline output does not | `ClaimBoundary` |
| Budget | none | `Budget` |
| Resume | none | `ResumeState` |
| Timeout policy | partially in `shared/formal_equivalence.py` (T1) | `TimeoutPolicy` enum |
| Risk grading | stage-local in `cdc_agent.py` only | `RiskLevel` (new, shared) |
| Verdict ↔ status separation | `success: bool` collapses both | `StageStatus` ≠ `Verdict` |

---

## 9. What this inventory deliberately does NOT do

- It does **not** modify any stage's return type.
- It does **not** add an FEC gate to Stage 1 (deferred to
  `s1_fec_gate_against_original`).
- It does **not** fix the Stage 3 splice bug (deferred to
  `s3_module_splice_fix`).
- It does **not** rewrite Stage 2 coverage (deferred to
  `s2_coverage_truth`).
- It does **not** fix Stage 4 truth policy (deferred to
  `s4_truth_policy`).
- It does **not** introduce a new orchestrator budget/resume behaviour
  (deferred to `orchestrator_budget_resume`).

Each of these is a separate task with its own `runs/<task>/RESULTS.md`.
The contracts created here are the **type-level scaffolding** those
later tasks will fill in.
