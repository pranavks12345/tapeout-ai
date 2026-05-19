# Test Realism Summary — timing_typed_contract_migration

Anchored in [docs/TEST_REALISM_STANDARD.md](../../../docs/TEST_REALISM_STANDARD.md).
The companion [test_realism_summary.json](test_realism_summary.json) is
the machine-readable form consumed by
`scripts/validate_test_realism.py`.

## Surface & task kind

- **Surface.** Timing — between Stage 3 (optimization) and Stage 4
  (physical design). Surfaces a *numeric margin* claim (WNS / TNS /
  setup-violation count) on a synthesized netlist; it is NOT a
  formal-proof surface.
- **Task kind.** `implementation` — adds an additive typed contract
  field to `TimingResult` and binds it through the orchestrator.

## Test counts by category

| Category | Count | Where |
|---|---:|---|
| `toy_unit` | 15 | Unit tests on `_build_stage_result` branches + orchestrator binding helpers (with Stage 1/2/3 stubbed) |
| `negative` | 9 | Docker missing, PDK missing, synth failure, STA crash, agent exception, WNS<0 in unit (6) + cohort (3) |
| `regression` | 3 | WNS=0 with setup_violations>0 (the CLAUDE.md §2 reality-check pin) — unit + cohort; legacy `timing_passed` decoupled from typed status |
| `artifact_inspection` | 1 | OpenSTA log + synth netlist + SDC artifact metadata cross-checked against legacy fields |
| `real_inspired` | 4 | tiny_counter / andgate fixtures driven through the real publisher in unit + integration + cohort |
| `real_subset` | 1 | `picorv32_regs` (real upstream module) driven through real `TimingAgent.analyze` with `_check_docker` stubbed False |
| `synthetic` | 0 | (Not used — every case carries a concrete legacy TimingResult.) |
| `mutation` | 0 | **N/A by design.** Timing typed surface NEVER claims Verdict.EQUIVALENT (asserted by dedicated unit test + cohort metric `false_equivalent_rate=0.0`). FEC-style behaviour-changing mutation is out of scope for a numeric-margin surface. |
| `reproducibility` | 2 | Cohort runs the entire case set twice and verifies byte-identical typed status sequences. |

## Rule-by-rule check

| Rule | Status | Note |
|---|---|---|
| R1 — real fixtures required for product-ready | ✓ | `real_or_real_subset_count=5` (tiny_counter, andgate, picorv32_regs, plus cohort cases) |
| R2 — behaviour-changing surface needs negatives | ✓ | 9 negative cases (well above the ≥1 requirement) |
| R3 — proof / FEC / repair surface needs mutations | N/A | Timing is a numeric-margin surface, not a proof surface. Verdict.EQUIVALENT is structurally impossible from this publisher. |
| R4 — synthetic must not dominate real | ✓ | `synthetic_count=0 ≤ real_or_real_subset_count=5` |
| R5 — reproducibility ≥ 1 run for product-ready | ✓ | Cohort runs twice (`--repro`) and verifies byte-identical results |
| R8 — artifact-producing surface needs artifact_inspection | N/A* | `validate_test_realism.py` does not list "timing" in its artifact-producing set; we voluntarily include one artifact_inspection test anyway (OpenSTA log + synth netlist + SDC metadata round-trip) |

## False-EQUIVALENT defense

Timing is the first stage where typed PASS does NOT come with
Verdict.EQUIVALENT — that's a deliberate contract choice that
mirrors the operational reality that timing analysis is a margin
check, not a behavioural-equivalence proof. The migration encodes
this with:

1. A dedicated unit test that iterates across multiple positive WNS
   values and asserts the verdict is never EQUIVALENT.
2. A symmetric assertion that FAIL never claims EQUIVALENT *or*
   NOT_EQUIVALENT (those are reserved for FEC verdicts).
3. A cohort soundness check that fails the run if any case surfaces
   Verdict.EQUIVALENT (`false_equivalent_rate > 0` → cohort exits
   non-zero).

## Reproducibility

`python runs/timing_typed_contract_migration/scripts/run_cohort.py --repro`
runs the 9-case cohort twice and diffs the typed status sequence.
On the migration run, both passes produced byte-identical results;
the metric `reproducibility = byte_identical` is recorded in
`results/cohort.json`.

## What is NOT measured

- Behaviour under real OpenSTA across multiple PVT corners — this
  task pins the typed surface; PVT coverage is a separate timing
  task.
- Performance of the publisher on very large netlists (ibex full,
  picorv32 full) — publisher runtimes are sub-millisecond on the
  fixtures used here; large-design performance is unverified.
- Interaction with Stage 4's typed surface (still pending). The
  rollup over four stages assumes Stage 4 has not yet published.
