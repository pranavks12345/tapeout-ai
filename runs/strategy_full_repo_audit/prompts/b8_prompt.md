# Prompt — B8 full-CPU scale (gated on B9-followup-2 + B7)

B8 is the "engine works on a full CPU top" milestone. It is **not** the next
implementation step — it is gated on B9-followup-2 (T1) landing and ideally
B7 memory abstraction (T9). This prompt is the planning seed when those
gates clear.

---

```
We are at the B8 gate: B9-followup-2 strict timeout enforcement landed and
either (a) B7 memory abstraction landed, or (b) the team has decided to
ship the wedge with picorv32_regs__B as a known UNDETERMINED. The question
B8 answers is: does the engine return a SOUND verdict (EQUIVALENT,
NOT_EQUIVALENT, or UNDETERMINED — never ERROR after a parse-time failure)
on the FULL picorv32 top module?

Inputs:
  - benchmarks/designs/picorv32/picorv32.v (~2106 LoC, multiple top-level
    modules, uses `assert(...)` macro)
  - shared/formal_equivalence.py with B4 (define_macros) and B6 (strict
    resolver) already plumbed in
  - the eight-metric eval-harness JSON schema

Scope:
  - Implement B8 only.
  - Files allowed to add:
      runs/b8_full_picorv32/ (new run dir)
      tests/integration/test_b8_picorv32_top.py (new integration test)
  - Engine source: ideally untouched. If a fix is required, it must come
    out of a /b9-diagnose audit, not a B8 shortcut.

Tasks:
  1. Set up the FEC call site:
       formal_equivalence_check(
         gold_code=open("benchmarks/designs/picorv32/picorv32.v").read(),
         gate_code=<same, identical>,
         gold_module="picorv32",
         gate_module="picorv32",
         define_macros={"assert": ""},   # B4 shim
         timeout_seconds=600,           # B9-followup-2 strict
         bmc_depth=75,                  # B9-depth-tuning recommended
       )
     Confirm parse succeeds end-to-end. If it fails on a NEW
     preprocessor directive, document and refuse — do not invent a
     work-around.

  2. Identity (Case A): gold == gate.
     Acceptable verdicts: EQUIVALENT (best), UNDETERMINED (sound at
     this scale). NOT_EQUIVALENT or ERROR is a release blocker.

  3. Refactor (Case B): rename an internal register-bank or hoist a
     small expression. Acceptable verdicts: EQUIVALENT or
     UNDETERMINED. NOT_EQUIVALENT is a release blocker (unless the
     refactor is genuinely behaviour-changing — verify with iverilog
     ground truth first, B9-style).

  4. Mutation (Case C): a deliberate behaviour-changing edit at the
     CPU top level. Acceptable verdicts: NOT_EQUIVALENT (with CEX) or
     UNDETERMINED. EQUIVALENT is a release blocker.

  5. Record the eight metrics in
     runs/b8_full_picorv32/results/results.json.
     Required:
       - false_equivalent_rate = 0
       - reproducibility: byte-identical verdict across two reps
       - mean / p95 runtime measured (no a-priori budget; we are
         measuring whether the engine reaches a verdict at this scale)
       - timeout_rate documented

  6. Write runs/b8_full_picorv32/RESULTS.md with the standard template
     (TESTING_RULES.md). The product-readiness verdict line is the
     primary deliverable. Expected outcome: "not product-ready at
     full-CPU scale" with a clear claim boundary, unless every case
     closes cleanly. Either outcome is acceptable evidence — we are
     measuring the scale ceiling, not forcing a green table.

Do NOT:
  - Lower bmc_depth or equiv_induct_depth to make a case close. Tune
    the contract; benchmarks follow.
  - Skip Case B or Case C because Case A took a long time.
  - Touch agents/, orchestrator/, kg/, dashboard.py.
  - Quote a published runtime number that isn't in the freshly written
    results.json.

If Case C returns EQUIVALENT on a behaviour-changing mutation, stop
immediately and run /b9-diagnose to investigate. This is a B9-class
release-blocker.
```
