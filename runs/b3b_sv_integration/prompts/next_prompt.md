# B3C — sv2v bring-up and production-SV cohort

Paste into the next Claude Code session to continue from B3B.

---

We are continuing the formal-first OSS GitHub-native TapeOut strategy.
B3B (safe-subset SystemVerilog integration into the FEC engine) is
complete. See:

- `runs/b3b_sv_integration/RESULTS.md`
- `runs/b3b_sv_integration/results/results.json`
- `runs/b3b_sv_integration/artifacts/claim_boundaries.md`
- `docs/B3_SYSTEMVERILOG_AUDIT.md`
- `docs/B3_IMPLEMENTATION_PLAN.md`
- `docs/B9_FEC_SOUNDNESS_AUDIT.md` (B3B section appended)

Current priority: **B3C — sv2v frontend bring-up + production-SV
cohort**.

This is the natural follow-on to B3B. B3B integrated the safe subset
and refused unsafe constructs (interfaces, packages, modports,
classes, foreach, streaming, unresolved include). B3C expands the
"safe" perimeter by elaborating those constructs through `sv2v`
BEFORE they reach the deny-list — so the engine can verify ibex-class
real RTL while keeping the B9 contract dominant.

This is an **implementation + evaluation** task. Scope:

1. Install sv2v on the build/CI machine. Validate the
   `convert_sv_string_sv2v` helper round-trips against the existing
   safe-subset suite (must remain green).
2. Refactor `_preelaborate_sv` in `shared/formal_equivalence.py`:
   - When sv2v is present, **packages / package-imports / interfaces /
     modports** become allowed at the deny-list — they pass through
     sv2v which lowers them to V2001.
   - Classes, foreach, streaming, and unresolved-include remain
     refused. Those have no synthesizable lowering.
   - On sv2v conversion failure, fall back to `ERROR` (never silent).
3. Add an ibex-class integration test cohort (initial:
   `ibex_alu.sv` + `ibex_pkg.sv` + `prim_assert.sv` resolved via
   `include_dirs`). Mutate one ALU op encoding. Assert
   NOT_EQUIVALENT.
4. Add the same mutation-soundness eval at runs/b3c_sv_production
   reporting **false_equivalent_rate**. Must remain 0 across the
   cohort. Non-zero is a release-blocker.
5. Capture a runtime budget at scale: ibex_alu is ≈1.4kLoC. Target
   p95 ≤ 90 s; surface UNDETERMINED rather than EQUIVALENT on
   timeout.

Hard constraints (CLAUDE.md):

- Stay inside the FEC blast radius. Allowed file list (delta to B3B):
  `shared/formal_equivalence.py`, `foundation/sv_converter.py`,
  `foundation/dialect_detector.py`,
  `tests/unit/test_formal_equivalence.py`, plus
  `tests/integration/test_sv_real_rtl.py` (new),
  `runs/b3c_sv_production/*`, `docs/B9_FEC_SOUNDNESS_AUDIT.md`
  (append B3C section if needed).
- Do NOT modify pre-pivot `foundation/` code beyond the converter
  and detector helpers added in B3B.
- Do NOT extend CLI / GitHub Action / AI repair / dashboard / KG.
- `false_equivalent_rate` must remain 0 across the new cohort.
- `runs/b3c_sv_production/RESULTS.md` and
  `runs/b3c_sv_production/results/results.json` per
  `docs/TESTING_RULES.md`.

Toolchain note (verified during B3B on this machine):

- yosys 0.62 installed.
- **sv2v not installed yet** — install via `brew install sv2v` or
  build from `https://github.com/zachjs/sv2v`. The string-mode helper
  is already implemented; you only need the binary on PATH.

Sequencing:

1. Install sv2v locally. Confirm `sv2v_available()` returns True.
   Re-run the B3B eval (`python runs/b3b_sv_integration/run_eval.py`)
   to confirm everything still passes — chosen_frontend_on_auto
   should flip to "sv2v".
2. Add two unit tests:
   - `test_sv2v_frontend_handles_package_import` — passes through.
   - `test_sv2v_frontend_handles_interface_round_trip` — confirms
     the interface case that B3B refused now succeeds (or honestly
     returns UNDETERMINED).
3. Refactor `_preelaborate_sv` deny-list: when `chosen=="sv2v"`,
   drop the `interface_decl`, `modport_decl`, `package_decl`,
   `package_import` entries. Keep `class_decl`, `foreach_loop`,
   `streaming_op`, and unresolved-`\`include` entries.
4. Add `tests/integration/test_sv_real_rtl.py` with:
   - ibex_alu.sv identity → EQUIVALENT or UNDETERMINED
   - ibex_alu.sv with one ALU op mutated → NOT_EQUIVALENT
5. Build the `runs/b3c_sv_production/` artifact set parallel to
   B3B (same RESULTS.md / results.json schema).
6. Update `docs/B3_IMPLEMENTATION_PLAN.md` with what shifted from
   plan to reality.

STOP if at any point `false_equivalent_count` is non-zero, or if
sv2v produces a non-deterministic output across two runs of the
same input.
