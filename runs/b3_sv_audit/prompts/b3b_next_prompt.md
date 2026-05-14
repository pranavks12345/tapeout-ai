# B3B — SystemVerilog implementation next-session prompt

Paste this into the next Claude Code session to continue from B3A.

---

We are continuing the TapeOut AI formal-first OSS strategy. B3A
(SystemVerilog audit) is complete; see:
- `docs/B3_SYSTEMVERILOG_AUDIT.md`
- `docs/B3_IMPLEMENTATION_PLAN.md`
- `runs/b3_sv_audit/RESULTS.md`
- `runs/b3_sv_audit/results/results.json`

Current priority: **B3B — SystemVerilog implementation** per
`docs/B3_IMPLEMENTATION_PLAN.md`.

This is an **implementation task**, not audit. Scope:
- Wire SV elaboration into `shared/formal_equivalence.py`.
- Add an `include_dirs` and `sv_defines` argument and a `frontend`
  resolver (sv2v preferred, yosys-native fallback for a safe subset).
- Refuse FEC (return ERROR) for any SV construct on the
  deny-list (interface, package, class, unresolved include) until
  sv2v is in path.
- Preserve the B9 contract: false EQUIVALENT remains fatal.
- Land the unit, integration, and real-RTL tests listed in §10 of the
  implementation plan.

Hard constraints (CLAUDE.md):
- Stay inside FEC blast radius. Allowed-file list per
  `.claude/skills/fec-soundness/SKILL.md` plus
  `shared/sv_frontend.py` (new), `tests/unit/test_formal_equivalence.py`,
  `tests/integration/test_sv_real_rtl.py` (new).
- Do not refactor `foundation/` legacy code.
- Do not extend the CLI, GitHub Action, dashboard, KG, or AI repair.
- false_equivalent_rate must remain 0.
- Output `runs/b3b_sv_impl/RESULTS.md` and
  `runs/b3b_sv_impl/results/results.json` per
  `docs/TESTING_RULES.md`.

Toolchain note (verified during B3A on this machine):
- yosys 0.62 installed at /opt/homebrew/bin/yosys
- sv2v NOT installed — install via `brew install sv2v` before B3B starts
- yosys-slang plugin NOT installed; do not block on it

Sequencing (matches §14 of the implementation plan):

1. Land `shared/sv_frontend.py` skeleton (dialect + resolver, no real
   conversion call yet). Wire it into `formal_equivalence_check`.
2. Add the 10 negative-path unit tests. They must pass before
   anything positive.
3. Add the yosys-native fallback under the deny-list. Run the 12
   audit construct identical-gold==gate set.
4. Install sv2v locally; add it as preferred frontend. Re-run the
   12-construct set; expect 12/12 EQUIVALENT.
5. Add ibex_alu integration test (needs include_dirs +
   sv_defines for `ibex_pkg`, `prim_pkg`).
6. Add mutation soundness suite from the 12 audit constructs +
   ibex_alu. Assert false_equivalent_rate == 0.
7. Produce `runs/b3b_sv_impl/RESULTS.md` and
   `runs/b3b_sv_impl/results/results.json`. Update
   `docs/EXECUTION_ROADMAP.md` if priority shifts.

STOP and ask the user if at any step the soundness gate is violated
or if the audit's stated bounds (e.g. yosys-native interface
mis-elaboration) turn out to be wrong.
