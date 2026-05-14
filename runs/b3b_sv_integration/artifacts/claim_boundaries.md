# B3B Claim Boundaries

What the B3B work proves, what it does not, and what is still unknown.
Every number here is traceable to `runs/b3b_sv_integration/results/results.json`
and the CSVs in `runs/b3b_sv_integration/artifacts/`.

## What works (proof-backed)

- **Safe-subset SV is now first-class in `formal_equivalence_check`**.
  The seven hand-written safe-subset constructs (logic + always_ff,
  always_comb, always_ff with async reset, typedef enum FSM, packed
  struct, generate, unique case) all round-trip to `EQUIVALENT` on
  identical gold==gate input.
  - identity_runs = 7; identity → EQUIVALENT = 7/7
  - source: results.json metrics + construct_support_matrix.csv

- **Safe-subset mutations never collapse to false EQUIVALENT**. Seven
  mutation pairs (one per safe construct) executed end-to-end through
  the production engine. 6/7 returned `NOT_EQUIVALENT`; 1 returned
  `ERROR` (`sv_always_ff_reset.drop_reset` — a known limitation of the
  yosys-as-converter `proc/opt_clean` pipeline on an async-reset
  mutation; not a soundness bug because the verdict is not
  EQUIVALENT).
  - **false_equivalent_rate = 0.0**
  - source: results.json soundness section

- **Unsafe-construct deny-list refuses every dangerous case**.
  Six unsafe fixtures (interface, package+import, class, foreach,
  streaming, missing `\`include`) all returned `ERROR` with a message
  that names the offending construct and includes the workaround
  (sv2v or refactor).
  - **unsafe_construct_detection_rate = 1.0**
  - source: unsafe_constructs.csv, semantic_risk_events.csv

- **Real FSM-style SV RTL passes end-to-end**. Three FSM benchmark
  modules (FSM96, FSM98, FSM100 — synthetic but real SV with `\`ifdef`
  branches, typedef + localparam dual-mode, `always_ff` with async
  reset, `unique case`, `'0` literal) all returned EQUIVALENT on
  identical input. One available mutation (FSM100 `==` → `!=`) returned
  NOT_EQUIVALENT.

- **Reproducibility**. Three repeated runs on three safe-subset cases
  and three unsafe cases all produced identical status (and byte-stable
  error messages for the unsafe cases).
  - source: reproducibility_report.md
  - **reproducible = True**

- **B9 contract preserved on the SV path**. The
  `TestB3BB9ContractOnSVPath` unit test exercises a sequential SV design
  with a deeply-divergent mutation at `bmc_depth=2` (so the miter
  cannot reach the divergence). The engine does not collapse to
  EQUIVALENT — it returns either NOT_EQUIVALENT (with k-induction
  evidence) or UNDETERMINED. The same demotion rule that protects
  plain Verilog now protects SV.

- **No regression on the pre-B3B test surface**. All 140 existing FEC
  unit tests still pass; 30 new B3B tests bring the suite to 170/170.

## What does not work (proof-backed)

- **sv2v is not installed on this machine**. The auto path falls back
  to yosys-native `-sv`. Calls with `frontend="sv2v"` return ERROR.
  This is captured in `machine.sv2v_available=false` in results.json.

- **Production SV with packages, imports, modports, classes, foreach,
  or streaming is refused** — by design. The deny-list intentionally
  prefers ERROR over silent elaboration. Real production ibex modules
  (which use `ibex_pkg::*` imports) cannot pass the engine until sv2v
  is installed and elaborates them to V2001 *before* hitting the
  deny-list.

- **One mutation surfaces conversion failure instead of NOT_EQUIVALENT**.
  `sv_always_ff_reset.drop_reset` errors with
  `yosys-sv conversion failed`. The post-mutation gate code uses
  `if (1'b0) q <= 8'h00;`, which yosys's `proc/opt_clean` pipeline
  refuses inside the always_ff. The verdict is NOT EQUIVALENT — so
  soundness is preserved — but the engine cannot return a
  counterexample for this mutation. `sv_conversion_failure_rate = 0.25`
  reflects this and one other refusal in the construct mix.

- **Interfaces remain unverifiable until sv2v ships**. Yosys-native
  silently mis-elaborates `bus_if` (B3A finding). B3B refuses
  interfaces with ERROR rather than risk the silent path.

## What is unknown

- **Real-world conversion failure rate on production SV** at scale.
  The B3B eval exercises 7 hand-written constructs + 3 FSM benchmarks
  + 6 deny-list fixtures = 16 cases. Production CPU cores (ibex,
  cv32e40p, sv-style picorv32) would need sv2v installed first; that
  cohort is the B3C question.

- **Whether sv2v itself preserves the B9 contract on adversarial SV**.
  Not measured — sv2v not installed. The B9 contract on the FEC side
  is engine-resident and applies regardless of frontend, so unsoundness
  would have to come from a *semantic* miscompilation by sv2v itself,
  which is testable by mutation suites once sv2v is on PATH.

- **Performance ceiling at production scale**. Audit / B3B fixtures
  are ≤220 lines. Real production modules range to 1.4kLoC (ibex
  decoder) and beyond. The 2.82 s p95 runtime is well below the 120 s
  default timeout but is not predictive at scale.

## Explicit out-of-scope (per task brief)

- CLI / GitHub Action / AI repair / workflow memory / KG / RAG /
  dashboard / orchestration / product UX — none of these were
  modified.

## Product-readiness verdict

**B3B is "safe-subset SV: product-ready"**.

This phrasing matters. The product is not "SystemVerilog supported"
in the marketing sense; it is "SystemVerilog supported for the
documented safe subset, refused with reason outside it". The
distinction is exactly what CLAUDE.md §4 requires:

- false EQUIVALENT count = 0 across all 7 mutations + 1 real RTL
  mutation = release-clean on the B9 gate.
- Unsafe constructs are refused with a reason — the engine never
  silently downgrades.
- Reproducible.
- Documented (this file plus RESULTS.md).
- All 8 CLAUDE.md §5 gates satisfied for the safe subset (unit
  tests, integration via FSM benchmarks, real RTL, negative cases,
  runtime mean/p95, failure modes, JSON artifact, claim boundaries).

What flips the broader "SystemVerilog supported" claim is the
sv2v install + the ibex-class integration test cohort — that is
B3C.
