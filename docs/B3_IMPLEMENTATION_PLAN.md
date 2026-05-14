# B3B SystemVerilog Implementation Plan

Owner: B3B. Predecessor: B3A audit at `docs/B3_SYSTEMVERILOG_AUDIT.md`.
Scope: minimal engine-level wiring + tests + eval. Stays inside the FEC
blast radius per CLAUDE.md §4 hard rules. No CLI / GitHub Action / AI
repair / dashboard / KG / workflow-memory work in this plan.

Constraints inherited:
- The B9 contract is non-negotiable. Bounded BMC success ≠ forever
  equivalence. Any SV path that cannot soundly close equivalence must
  return **UNDETERMINED**, never EQUIVALENT.
- False EQUIVALENT is fatal. UNDETERMINED is acceptable.
- Conservative output is the default. A degraded SV frontend MUST
  surface its degradation as UNDETERMINED (or ERROR for unsupported
  constructs).

## 1. Architecture

The product surface stays `formal_equivalence_check(gold_code,
gate_code, ...)`. SV is handled as a **pre-elaboration step inside
the FEC engine**, not a separate path:

```
formal_equivalence_check(gold_code, gate_code, ..., include_dirs=None, ...)
    │
    ├── classify_dialect(gold_code), classify_dialect(gate_code)
    │       (reuse foundation/dialect_detector.py:detect_dialect)
    │
    ├── if either is SystemVerilog:
    │     resolve_frontend()  ->  one of:
    │         "sv2v"           (preferred, when sv2v binary present)
    │         "yosys_native"   (fallback, only for a hard-coded safe subset)
    │         "error"          (no viable frontend → return ERROR)
    │
    ├── if frontend == "sv2v":
    │     gold_code, gate_code = sv2v_convert_strings(gold_code,
    │                                                  gate_code,
    │                                                  include_dirs,
    │                                                  defines)
    │
    ├── if frontend == "yosys_native":
    │     yosys_native_subset_check(gold_code, gate_code)
    │         → ERROR or UNDETERMINED if interface/package/foreach
    │           or any construct in the deny-list is detected.
    │     yosys is invoked with `-sv` (and `-formal` if assertions
    │     are present).
    │
    └── proceed with existing equiv flow / miter flow.
```

The dialect detector and converter shim already exist in `foundation/`.
B3B **moves** the relevant logic into a new
`shared/sv_frontend.py` (FEC blast-radius rule: SV handling must live
beside the engine, not behind the legacy orchestrator). The
`foundation/` copies are left intact (CLAUDE.md §6: do not refactor
pre-pivot scaffolding) but become unused.

## 2. API additions to `formal_equivalence_check`

Smallest additive surface:

```python
def formal_equivalence_check(
    gold_code: str,
    gate_code: str,
    gold_module: Optional[str] = None,
    gate_module: Optional[str] = None,
    timeout_seconds: int = 120,
    method: str = "auto",
    extra_gold_files: Optional[Dict[str, str]] = None,
    extra_gate_files: Optional[Dict[str, str]] = None,
    define_macros: Optional[Dict[str, str]] = None,
    bmc_depth: int = 50,
    equiv_induct_depth: int = 10,
    equiv_simple_seq: int = 5,
    # NEW in B3B:
    include_dirs: Optional[List[str]] = None,
    sv_defines: Optional[Dict[str, str]] = None,
    sv_frontend: str = "auto",   # "auto" | "sv2v" | "yosys_native" | "v2001"
) -> FECResult:
```

`include_dirs` is the path list passed both to sv2v (`--incdir=`) and
to Yosys (`+incdir+`). `sv_defines` is forwarded to sv2v
(`--define=NAME=BODY`) and to Yosys (`-D NAME=BODY`). `sv_frontend`
lets the caller force a frontend; default "auto" runs the dialect
detector and resolver.

`FECResult` already has `message` and `discovered_modules`. We add:

```python
@dataclass
class FECResult:
    ...
    # NEW in B3B:
    frontend_used: Optional[str] = None
    sv_features_detected: List[str] = field(default_factory=list)
    sv_conversion_log: Optional[str] = None  # last 2KB of converter stderr
```

These fields surface what happened in the SV pre-step into the audit
trail. They are descriptive only; they do not affect the verdict.

## 3. Frontend selection

```
classify_dialect(code) -> {V2001, SV, UNKNOWN}

resolve_frontend(gold_dialect, gate_dialect, sv_frontend) ->
    if sv_frontend == "v2001":         return "v2001"
    if both V2001:                     return "v2001"
    if sv_frontend == "sv2v":          require sv2v on PATH; else ERROR
    if sv_frontend == "yosys_native":  return "yosys_native"
    # auto
    if sv2v_available():               return "sv2v"
    if yosys_native_subset_safe(code): return "yosys_native"
    else:                               return "error"
```

`yosys_native_subset_safe` rejects (returns False) on:
- any `interface` / `modport` token (R02)
- any `package` / `import pkg::*` token (R03)
- any `class` / `foreach` token (R13)
- any `'include` whose target cannot be resolved against `include_dirs`
  (R10)

For these rejected cases, the FEC verdict is **ERROR** with a
machine-readable reason. The audit trail records the offending
construct.

## 4. Conversion artifacts

When `sv2v` is used:
- gold/gate SV strings are written to a private temp dir
- sv2v is invoked as `sv2v --define=...  --incdir=... gold.sv gate.sv`
  per file (the existing `foundation/sv_converter.py` does this for
  one file at a time; B3B should match the ibex flow which can pass
  all package paths in one go)
- the converted V2001 outputs are read back into strings
- on conversion failure, FECResult.status = ERROR, sv_conversion_log
  populated

Conversion artifacts (the temp `.v` files) are NOT deleted on
verdict mismatch — they are written under `/tmp/fec_<hash>/` so the
audit trail is reproducible from FECResult. The existing engine's
`_run_yosys_script` already keeps the temp dir on `keep_temp=True`.

## 5. Include-dir + define handling

- `include_dirs` is normalized to absolute paths and stat-validated.
  Missing dir → return ERROR up front (never silently proceed).
- `sv_defines` is a flat `{NAME: BODY}` dict. Both `--define=NAME=BODY`
  (sv2v) and `-D NAME=BODY` (yosys) forms are constructed from it.
- The existing `define_macros` argument continues to handle plain
  Verilog \`define injection (B4 macro shim). On SV path,
  `sv_defines` is the SV-side equivalent.

## 6. Failure handling

| Condition | Verdict | Message |
| --------- | ------- | ------- |
| dialect = UNKNOWN on either side | ERROR | "Cannot classify dialect — no `module` keyword" |
| SV detected and frontend resolver returns "error" | ERROR | "SV construct {X} requires sv2v or yosys-slang; neither available" |
| sv2v conversion exits non-zero | ERROR | "sv2v conversion failed: <stderr tail>" |
| sv2v conversion succeeds but yosys read_verilog fails on the output | ERROR | "Converted SV-to-V output failed yosys read_verilog: ..." |
| yosys-native chosen and parse succeeds but design contains an interface | (caught by deny-list before this point) | — |
| any of the existing equiv/miter outcomes | unchanged | unchanged |

The B9 contract on the final verdict is unchanged. Specifically: a
miter+SAT pass after SV conversion remains UNDETERMINED, never
EQUIVALENT, in `auto` mode.

## 7. Timeout behavior

- sv2v subprocess: 30s per file (matches existing
  `foundation/sv_converter.py`), configurable.
- yosys read_verilog -sv: bounded by the existing `timeout_seconds`
  argument (no separate timeout).
- a sv2v timeout returns FECResult.status = ERROR with reason
  "sv2v_timeout".

## 8. Logging and artifacts

Every FEC run on SV input produces in its temp dir:

- `gold.sv`, `gate.sv` (the original SV strings)
- `gold.v`, `gate.v` (converted outputs — sv2v or yosys-native)
- `sv2v.log` (stderr from sv2v) or `yosys_convert.log`
- the existing `gold_script.ys`, `gate_script.ys`, `equiv.log`,
  `miter.log` for the FEC step

`FECResult.sv_conversion_log` exposes the conversion log tail to
callers.

## 9. Reproducibility

- Sha256 of (gold_code + gate_code + include_dirs + sv_defines +
  frontend) is hashed and recorded in FECResult.
- sv2v / yosys versions are recorded in FECResult.
- The Yosys script(s) are unchanged from the V2001 path, so existing
  reproducibility holds.

## 10. Tests required

(matches CLAUDE.md §5 eight-item rule)

**Unit tests** (`tests/unit/test_formal_equivalence.py`):
- `test_sv_dialect_detection_routes_to_sv2v` — SV input + sv2v on PATH → frontend_used == "sv2v"
- `test_sv_no_frontend_returns_error` — SV input + sv2v removed from PATH + interface in source → ERROR
- `test_sv_yosys_native_for_safe_subset` — typedef enum + logic + always_ff → EQUIVALENT on identical gold==gate
- `test_sv_interface_returns_error` — SV with `interface` keyword and no sv2v → ERROR with reason
- `test_sv_package_import_returns_error` — SV with `import pkg::*` and no sv2v → ERROR
- `test_sv_include_dir_resolution_failure_returns_error` — `'include "prim_assert.sv"` with missing incdir → ERROR
- `test_sv_define_propagation` — `'ifdef FOO` controlled by sv_defines={"FOO":""} affects elaboration
- `test_sv_mutation_returns_not_equivalent_or_undetermined` — gold vs mutated gate on each of the 12 audit constructs; assert no EQUIVALENT
- `test_sv_assertion_handled_with_formal` — `assert (...)` is accepted under `-formal`, FEC still produces a verdict
- `test_sv_b9_contract_holds_on_sv_path` — miter+SAT after sv2v on a deeply-divergent sequential design must NOT return EQUIVALENT

**Integration tests** (a new
`tests/integration/test_sv_real_rtl.py`):
- FSM98–FSM100 end-to-end through FEC engine on SV input → EQUIVALENT
  on identical gold==gate
- One ibex-class module (e.g. `ibex_alu.sv` with its package paths
  and `prim_assert.sv` include dir) end-to-end → EQUIVALENT on
  identical input. Requires sv2v installed in CI.

**Real RTL tests**:
- FSM98–FSM100 mutations → NOT_EQUIVALENT
- ibex_alu mutation (e.g. flip one ALU op encoding) → NOT_EQUIVALENT

**Negative tests**:
- SV file with `class …` → ERROR
- SV file with `'include "missing.sv"` and no incdir → ERROR
- SV file with `interface` and no sv2v → ERROR

**Mutation soundness tests** (the audit's `run_yosys_converter_mutation.py`
becomes the seed for these):
- For each of the 12 audit constructs, gold + 1 semantic mutation →
  FEC must return NOT_EQUIVALENT or UNDETERMINED, never EQUIVALENT.

**Reproducibility**:
- Re-running the same `(gold, gate, include_dirs, sv_defines)` produces
  byte-identical `FECResult.message` and identical status.

## 11. Runtime budget

Audit data (B3A) for synthetic constructs: ≤2 s per FEC run on
this host. B3B target:

- median FEC runtime on SV synth construct: ≤3 s
- p95 on FSM98–FSM100 mutation: ≤10 s
- p95 on ibex-class module mutation: ≤90 s (well below 120 s default)

These are targets, not claims. Real numbers go in
`runs/b3b_sv_impl/results/results.json`.

## 12. Evaluation plan (the B3B eval design)

`runs/b3b_sv_impl/results/results.json` must record:

```json
{
  "total_runs": N,
  "false_equivalent_rate": 0.0,       // release-blocker if > 0
  "false_not_equivalent_rate": 0.0,
  "undetermined_rate": 0.0,
  "timeout_rate": 0.0,
  "sv2v_conversion_failure_rate": 0.0,
  "yosys_parse_failure_rate": 0.0,
  "reproducibility": "byte_identical",
  "runtime_seconds": {"mean": X, "p95": Y},
  "semantic_risk_coverage": [
    {"risk_id": "R01", "covered_by": ["test_..."], "outcome": "..."},
    ...
  ]
}
```

Per CLAUDE.md §5 the `false_equivalent_rate` must be zero; non-zero is
a release-blocker. `undetermined_rate` is informational — it being
nonzero is *acceptable* if the cases are honest UNDETERMINEDs (B9
contract holds).

## 13. CI metrics

- The test suite from §10 runs on every PR (existing pytest config).
- An additional smoke job:
  - install sv2v
  - run the 12 audit mutation pairs in CI
  - fail the PR if false_equivalent_rate > 0
  - fail the PR if any test that previously returned EQUIVALENT now
    returns NOT_EQUIVALENT / UNDETERMINED (regression)

## 14. Sequencing

1. Land `shared/sv_frontend.py` skeleton — dialect detection +
   resolver, no real conversion call yet.
2. Wire `formal_equivalence_check` to call the resolver. Existing
   V2001 path is unchanged.
3. Add the 10 negative-path unit tests (interfaces, packages, classes,
   missing incdir, sv2v absent). All must pass before any positive
   path.
4. Add the yosys-native subset path under the deny-list. Run the
   12-construct identical-gold==gate test set. Expect 10–11/12
   EQUIVALENT.
5. Install sv2v in CI and add it as the preferred frontend. Re-run
   the construct set; expect 12/12 EQUIVALENT.
6. Add the ibex_alu integration test as the first real-RTL gate.
7. Add the mutation soundness suite. Assert
   `false_equivalent_rate == 0`.
8. Publish `runs/b3b_sv_impl/results/results.json` and
   `runs/b3b_sv_impl/RESULTS.md`.

Stop work and reassess if at any step the soundness gate (`zero false
EQUIVALENT`) is violated.

## 15. Out of scope

Explicitly **not** in B3B:
- CLI `tapeoutai check` (priority 6)
- GitHub Action / OSS check flow (priority 5)
- AI repair (priority 9)
- Property verification beyond accepting `-formal`-style assertions
  (priority 10)
- Workflow memory (priority 11)
- Any changes to `foundation/` legacy code
- Any dashboard / KG / MCP work

## 16. Definition of done

All 8 items from CLAUDE.md §5 satisfied for B3B:
1. unit tests (§10)
2. integration tests (§10)
3. real RTL case (ibex_alu)
4. negative cases (§10)
5. runtime mean+p95 (§12)
6. failure-mode docs (§6 + this file)
7. JSON benchmark artifact (§12)
8. explicit claim boundaries (a `claim_boundaries.md` in
   `runs/b3b_sv_impl/`)

When all eight hold and `false_equivalent_rate == 0` across the
mutation soundness suite, B3B can claim "SystemVerilog supported".
Until then the only honest claim is "SystemVerilog audit complete;
implementation in progress".


## 17. B3C — sv2v frontend bring-up + production-SV cohort (complete)

B3C extends B3B by wiring the external `sv2v` transpiler into the FEC
engine. With sv2v on PATH, the auto frontend selects sv2v and the
deny-list is split into two tiers:

- **Hard-unsafe (refused on every frontend, including sv2v):**
  `class_decl`, `foreach_loop`, `streaming_op`, unresolved `\include`.
  These are non-synthesizable or carry semantic drift across frontends.
- **sv2v-required (refused on yosys_sv; allowed via sv2v):**
  `package_decl`, `package_import`, `interface_decl`, `modport_decl`.
  sv2v lowers them deterministically; yosys-native `-sv` silently
  flattens or fails to parse.

Engine surface added in B3C (in `foundation/dialect_detector.py`):

- `hard_unsafe_sv_features(text) -> set[str]`
- `sv2v_required_features(text) -> set[str]`

Refactored `_preelaborate_sv` order of checks:

1. STRONG-SV gate (unchanged from B3B).
2. Hard-unsafe → ERROR (regardless of frontend).
3. Unresolved `\include` → ERROR.
4. Resolve chosen frontend (`auto` → sv2v if installed).
5. sv2v-required AND chosen != sv2v → ERROR with "install sv2v" hint.
6. Convert; conversion failure → ERROR.

### B3C cohort

- Production-SV identity + mutation: `package_import`, `interface +
  modport`, `package+typedef+localparam`. All three mutations return
  NOT_EQUIVALENT.
- Real-RTL: ibex_alu.sv (1.4 kLoC). Identity → EQUIVALENT (0.72 s).
  ALU-encoding mutation (ALU_SUB → ALU_ADD swap in the
  `adder_op_b_negate` case) → NOT_EQUIVALENT (2.64 s). p95 well
  inside the 90 s budget.
- `\include` resolution via `include_dirs` is exercised end-to-end
  on prim_assert.sv from the lowRISC prim vendor tree.

### B3C metrics (verbatim from `runs/b3c_sv_production/results/results.json`)

- `false_equivalent_count = 0` — B9 release gate clean
- `false_not_equivalent_count = 0`
- `unsafe_construct_detection_rate = 1.0` (12/12 hard-unsafe refusals
  produce a deny-list reason in the message)
- `runtime_p95_seconds = 2.252`; `ibex_alu_runtime_p95_seconds = 2.636`
- `reproducible = True` (statuses identical across 2 runs; sv2v
  byte-deterministic on ibex_pkg+ibex_alu)
- `chosen_frontend_on_auto = "sv2v"`

### Files added in B3C

- `runs/b3c_sv_production/RESULTS.md`
- `runs/b3c_sv_production/run_eval.py`
- `runs/b3c_sv_production/results/results.json`
- `runs/b3c_sv_production/artifacts/{construct_support_matrix,conversion_paths,runtime_summary,semantic_risk_events}.csv`
- `runs/b3c_sv_production/artifacts/{reproducibility_report,claim_boundaries}.md`
- `tests/integration/test_sv_real_rtl.py`

### Files modified in B3C

- `shared/formal_equivalence.py` — `_preelaborate_sv` refactor.
- `foundation/dialect_detector.py` — split unsafe set; new
  `hard_unsafe_sv_features` and `sv2v_required_features` helpers.
  `unsafe_sv_features` preserved as the union for backward compat.
- `tests/unit/test_formal_equivalence.py` — pinned legacy B3B
  interface/package refusal tests to `frontend="yosys_sv"`; appended
  `TestB3CSv2vFrontend` (9 new tests).
- `docs/B9_FEC_SOUNDNESS_AUDIT.md` — B3C section appended.

### B3D (deferred)

- Broader ibex cohort: `ibex_id_stage.sv`, `ibex_multdiv_fast.sv`,
  `ibex_decoder.sv` — each with identity + one realistic mutation.
- End-to-end `\include` chains through a real ibex_core compile.
- Tracked "production-SV soundness rate" metric.

## B3D — Real RTL Benchmark Expansion + Soundness Gate (2026-05-12)

B3D bundles the FEC engine's first reproducible real-RTL benchmark
harness. It is engine-source-neutral: no changes to
`shared/formal_equivalence.py`, `foundation/sv_converter.py`,
`foundation/dialect_detector.py`, `tests/unit/test_formal_equivalence.py`,
or `tests/integration/test_sv_real_rtl.py`. All new code lives under
`tests/fixtures/sv_real_rtl_benchmark/`,
`tests/integration/test_sv_real_rtl_benchmark.py`, and
`runs/b3d_real_rtl_benchmark/`.

### B3D cohort

8 modules, 12 mutations, 10 distinct families. Reproducible by:

```bash
python runs/b3d_real_rtl_benchmark/run_eval.py
```

| module                       | type          | identity   | line_count |
| ---                          | ---           | ---        | ---        |
| ibex_alu.sv                  | real          | EQUIVALENT | 2130       |
| ibex_counter.sv              | real          | EQUIVALENT | 112        |
| ibex_register_file_ff.sv     | real          | EQUIVALENT | 109        |
| prim_arbiter_fixed_subset.sv | real_subset   | EQUIVALENT | 178        |
| simple_fsm.sv                | synthetic     | EQUIVALENT | 43         |
| simple_fifo.sv               | synthetic     | EQUIVALENT | 44         |
| register_file.sv             | synthetic     | EQUIVALENT | 27         |
| uart_tx.sv                   | real_inspired | EQUIVALENT | 75         |

`prim_arbiter_fixed_subset.sv` is the lowRISC OpenTitan
`prim_arbiter_fixed.sv` with two redactions: the
`\`include "prim_assert.sv"` directive and the `\`ASSERT*` macro
invocations are removed. The synthesizable RTL (priority tree, mux
network, degenerate-N=1 bypass) is byte-identical to upstream. The
header of the fixture file calls this out.

### B3D mutation families (10)

`operator_flip`, `constant_flip`, `branch_condition_flip`,
`case_arm_swap`, `reset_polarity_flip`, `assignment_target_flip`,
`state_transition_flip`, `bit_slice_flip`, `comparison_flip`,
`enable_signal_flip`.

Every mutation is a static string-replacement on the primary source of
its module. No random mutation. Each mutation needle is asserted to be
present in the source at apply time — the eval and the integration
test fail loudly if the cohort drifts away from the fixtures.

### B3D metrics (verbatim from `runs/b3d_real_rtl_benchmark/results/results.json`)

- `false_equivalent_count = 0` (both passes)
- `false_equivalent_rate = 0.0`
- `identity_soundness_violated_count = 0`
- `runtime_p50_seconds = 0.84`, `runtime_p95_seconds = 37.58`,
  `runtime_max_seconds = 39.40` — all inside the 90 s budget
- `reproducible = True` (`result_hash_run_1 = result_hash_run_2 =
  3de14b25fcd835ee`)
- `product_ready = True`

### B3D files (added)

```
tests/fixtures/sv_real_rtl_benchmark/{simple_fsm,simple_fifo,
                                      register_file,uart_tx,
                                      prim_arbiter_fixed_subset}.sv
tests/integration/test_sv_real_rtl_benchmark.py
runs/b3d_real_rtl_benchmark/cohort.py
runs/b3d_real_rtl_benchmark/run_eval.py
runs/b3d_real_rtl_benchmark/RESULTS.md
runs/b3d_real_rtl_benchmark/results/results.json
runs/b3d_real_rtl_benchmark/artifacts/{module_matrix,mutation_results,
                                       runtime_summary,frontend_paths,
                                       construct_support_matrix,
                                       semantic_risk_events}.csv
runs/b3d_real_rtl_benchmark/artifacts/{reproducibility_report,
                                       claim_boundaries}.md
runs/b3d_real_rtl_benchmark/logs/{eval_run,pytest_b3d,pytest_full}.log
docs/SYSTEMVERILOG_SUPPORT.md
```

### B3D claim boundary

Allowed:

> TapeOut AI has a reproducible real-RTL benchmark harness for the
> formal equivalence engine across a bounded set of RTL/SystemVerilog
> modules. Across the tested identity and mutation cohort, the system
> preserved a 0.0 false-equivalent rate and fails closed to
> UNDETERMINED or ERROR when confidence is insufficient.

Disallowed:

> TapeOut AI fully supports production SystemVerilog.

B3D explicitly does not claim full SV support, multi-module
hierarchical equivalence, or soundness on real RTL beyond the listed
cohort.

### B3E (deferred)

- Deeper ibex modules (ibex_decoder, ibex_id_stage, ibex_multdiv_fast)
  with explicit package and `\`include` resolution.
- Multi-mutation per module (5+ each) so each module contributes more
  than a single false-EQUIVALENT trap.
- A "false-EQUIVALENT trap" probe: a known semantic-loss SV pattern
  the engine should refuse or fall through to UNDETERMINED.
- Soak (10–20 passes) at the slow end to confirm runtime stability.
