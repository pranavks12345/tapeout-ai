# Prompt — B3E real-RTL cohort expansion

T2 in the 30/60/90 roadmap. Widens B3D's 12-mutation soundness floor into a
60+-mutation cohort across 5–10 ibex production modules. Operates inside
the FEC blast radius plus integration tests and run artifacts.

---

```
We are continuing from the strategy_full_repo_audit and from B3D
(docs/B3_SYSTEMVERILOG_AUDIT.md, runs/b3d_real_rtl_benchmark/RESULTS.md).
B3D shipped a 12-mutation / 8-module SoundnessFloor, reproducible with
digest 3de14b25fcd835ee. B3E expands that 5x and adds an explicit
"false-EQUIVALENT trap" probe.

Scope:
  - Implement B3E only.
  - Files allowed to add:
      tests/fixtures/sv_real_rtl_benchmark/ (new fixtures, do not touch
        the existing five)
      tests/integration/test_sv_real_rtl_benchmark.py (extend the
        existing 22-test cohort; do not rename or break the prior digest
        check)
      runs/b3e_real_rtl_expansion/ (new run dir, full audit artifacts)
      docs/SYSTEMVERILOG_SUPPORT.md (claim boundary updates only)
  - Engine source files: ideally untouched (B3C engine is sufficient
    per B3D evidence). If a deny-list addition is required, justify it
    against R02/R03/R10/R13 in docs/B3_SYSTEMVERILOG_AUDIT.md.

Cohort target:
  - 5+ ibex production modules added on top of the 3 already in B3D
    (ibex_alu, ibex_counter, ibex_register_file_ff): add at least
    ibex_decoder.sv, ibex_id_stage.sv, ibex_multdiv_fast.sv, plus 2
    more (e.g. ibex_csr.sv, ibex_ex_block.sv, ibex_load_store_unit.sv).
    The exact selection is driven by which modules sv2v can lower
    cleanly without timing out; document the ones that fail with the
    failure mode.
  - 5+ mutations per module from the B3D 10-family taxonomy
    (assignment_target_flip, bit_slice_flip, branch_condition_flip,
    case_arm_swap, comparison_flip, constant_flip, enable_signal_flip,
    operator_flip, reset_polarity_flip, state_transition_flip).
    Total >= 60 mutations.

False-EQUIVALENT trap probe:
  - Add 2-3 fixtures that exercise the R02 / R10 / R13 semantic-loss
    shapes: e.g. an interface with a deliberately incompatible modport
    rename, an unresolved-include design with a behavior-changing
    pseudo-macro, a class-using design that the deny-list refuses.
  - Each trap must return ERROR or UNDETERMINED, never EQUIVALENT.

Eval requirements (TESTING_RULES.md + eval-harness skill):
  - Eight metrics in runs/b3e_real_rtl_expansion/results/results.json
  - Reproducibility: 2 back-to-back runs producing identical digest
  - false_equivalent_rate = 0 (release-blocker if non-zero)
  - p95 runtime documented; if any case exceeds 90 s, document as a
    blocker rather than tuning per-case knobs

Tests:
  - Unit: any new helper logic in tests/integration goes through pytest
  - Integration: pytest tests/integration/test_sv_real_rtl_benchmark.py
    must keep its 22 prior tests green AND add the new B3E cohort tests
  - Real RTL: ibex modules as above
  - Negative: the 2-3 trap fixtures

Do NOT:
  - Touch shared/formal_equivalence.py unless a documented unsoundness
    forces it; in that case stop and run /b9-diagnose instead.
  - Modify the B3D fixtures or the B3D digest. Both must remain stable.
  - Quote a soundness percentage in any doc; this expansion is still
    a floor, not a statistic, until we have a labeled corpus from real
    PRs (Phase 5).
  - Touch agents/, orchestrator/, kg/, dashboard, cli.py.
```
