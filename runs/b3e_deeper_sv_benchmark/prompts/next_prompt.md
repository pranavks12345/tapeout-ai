# Next prompt — B8 whole-design scaling (recommended after B3E)

We are continuing the formal-first OSS GitHub-native TapeOut strategy.

B3E is now product-ready as a benchmark gate:
* 12 modules (3 real / 4 real_subset / 1 real_inspired / 4 synthetic)
* 24 behavior-changing mutations across 10 families
* 10 semantic-loss traps (all ERROR / in-expected on every pass)
* 5-pass reproducibility soak, single digest, false_equivalent_count == 0
* p95 21.3 s, max 35.2 s — comfortably under the 90 s / 120 s ceilings

The B3E artifacts live under runs/b3e_deeper_sv_benchmark/ and the
integration tests are tests/integration/test_sv_b3e_deeper_benchmark.py.
The B3E cohort is a permanent regression target — do NOT delete it.

# B8 — Whole-design / hierarchical FEC scaling

B3E proves the soundness floor on a small-module cohort. The next gate
is whether the FEC engine survives whole-design / multi-module RTL with
blackboxed memories, interconnect, and hierarchical clock/reset. B8 must
preserve every B3E gate.

Goal:
Scale the cohort and the FEC primitive to whole designs with bounded,
honest claim language.

We are NOT implementing (out of scope per CLAUDE.md §3):
* CLI / GitHub Action / proof-backed PR review
* AI repair
* dashboard / KG / RAG / workflow memory
* Stage-4 physical design

In-scope tasks:

1. Preserve every existing regression
   Before changes, run:
   * python runs/b3c_sv_production/run_eval.py
   * python runs/b3d_real_rtl_benchmark/run_eval.py
   * python runs/b3e_deeper_sv_benchmark/run_eval.py
   * pytest tests/unit/test_formal_equivalence.py tests/integration/ -q

   All four must finish with `product_ready=True` and zero
   `false_equivalent_count`.

2. Pick three whole-design scaling targets
   Recommended candidates (all already submoduled under benchmarks/designs/):
   * ibex_core (top of the ibex CPU) — packages, multiple FSMs, FIFOs
   * picorv32 (single-file CPU) — already verified at module level
   * an OpenTitan top (e.g. opentitan/hw/ip/aes if available, or
     opentitan/hw/ip/prim_arbiter_tree with surrounding glue)

   For each, decide:
   - hierarchical (real submodules) vs. flattened (sv2v -E + flatten)
   - which submodules are blackboxed (memories, prim_clock_gating,
     prim_lfsr, sram models)
   - which mutations the design supports without rebuilding the blackbox
     contract

   Minimum B8 cohort:
   * 3 whole-design targets
   * ≥1 mutation per design that survives the blackbox contract
   * runtime budget: p95 ≤ 15 min per design (the B3E 90 s budget does
     NOT apply to whole-design FEC)
   * runtime hard timeout: 30 min — anything beyond returns UNDETERMINED,
     not EQUIVALENT (B9 contract still applies)

3. Define the blackbox contract
   For every blackboxed submodule:
   * deterministic stub source (synthesizable, no `\`x or `\`z)
   * documented input → output behavior (typically: pass-through or
     constant)
   * the same stub source used for gold and gate
   * stubs live under tests/fixtures/sv_whole_design_b8/stubs/

   A divergent stub between gold and gate is the new false-EQUIVALENT
   vector at this layer. Add a trap for it.

4. Expand the trap suite
   B3E covered SV-frontend traps. B8 must add:
   * blackbox stub divergence trap (different stub on each side)
   * missing submodule trap (one side has it, the other does not)
   * clock-domain disagreement trap (different clock parameter)
   * reset-polarity mismatch at the top-level port
   * runtime-timeout trap (a design known to exceed the 30-min budget —
     must return UNDETERMINED, not EQUIVALENT)

5. Reproducibility
   3-pass soak (whole-design FEC is too expensive for 5). Per-design
   verdict must be byte-stable. Any flip is a release blocker.

6. Required outputs

   runs/b8_whole_design_scaling/
   ├── RESULTS.md
   ├── results/results.json
   ├── run_eval.py
   ├── cohort.py
   ├── artifacts/
   │   ├── design_matrix.csv
   │   ├── submodule_blackbox_matrix.csv
   │   ├── mutation_results.csv
   │   ├── trap_results.csv
   │   ├── runtime_summary.csv
   │   ├── reproducibility_soak.csv
   │   ├── claim_boundaries.md
   │   └── reproducibility_report.md
   ├── logs/
   └── prompts/next_prompt.md

7. Final summary must answer:
   * Is B8 product-ready as a whole-design benchmark gate?
   * How many whole-design targets were tested?
   * Did false_equivalent_rate remain 0?
   * Per-design runtime (mean / p95 / max / wall)?
   * Which submodules are blackboxed and with what stubs?
   * Did any trap return EQUIVALENT?
   * Was the 3-pass soak reproducible?
   * Which claims are now allowed?
   * Which claims are still forbidden?
   * Is B6 (module selection) the recommended next step, or proof-backed
     PR review (skill: formal-review)?

Critical:
* Do NOT overclaim whole-design SV support.
* Do NOT regress any B3C / B3D / B3E gate.
* Do NOT change shared/formal_equivalence.py unless a soundness bug is
  diagnosed via /b9-diagnose first.
* False EQUIVALENT is fatal.
* UNDETERMINED is acceptable.
