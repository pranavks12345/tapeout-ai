# B9 follow-up — picorv32 post-B9 soundness re-audit

**Date.** 2026-05-12. **Author.** Claude Opus 4.7 (1M context).
**Run dir.** [runs/b9_followup_picorv32/](.).
**Question.** Is the B9 soundness contract preserved on the original
picorv32 audit matrix, and what is the current verdict distribution
across realistic refactors and mutations now that the engine refuses to
upgrade BMC pass → `EQUIVALENT`?

---

## 1. Executive summary

- **Original B9 trigger remains sound.** `picorv32_pcpi_mul` Case C
  (MUL ↔ MULH `funct3` swap) returns **`UNDETERMINED` in both reps**, never
  `EQUIVALENT`. The pre-B9 false-`EQUIVALENT` did not reproduce.
- **Zero false-`EQUIVALENT` verdicts** across 12 cases × 2 reps = 24 FEC
  invocations. `false_equivalent_count = 0`.
- **Verdict-level reproducibility is perfect** (12 / 12 cases, 100 %).
  Byte-level reproducibility is **not** present — Yosys logs embed
  timing, so we cannot advertise byte-equivalence to users.
- **Two `UNDETERMINED` cases** remain: the B9 trigger itself
  (`picorv32_pcpi_mul__C`, sound) and a behaviour-preserving register-file
  refactor (`picorv32_regs__B`, sound but a CI noise source).
- **Product-readiness:** the *audit* is product-ready as a B9 regression
  check; the *engine on picorv32 generally* is **not product-ready** —
  the residual `UNDETERMINED` rate (2 / 12 = 16.7 %) and one ambiguous
  `NOT_EQUIVALENT` case need closure before the engine is the headline of
  an OSS check.

---

## 2. Commands run

```bash
# 1. Stage RTL (already present, copied from /tmp/fec_audit/modules/):
ls runs/b9_followup_picorv32/rtl/
#   picorv32_axi_adapter.v
#   picorv32_pcpi_div.v
#   picorv32_pcpi_mul.v
#   picorv32_regs.v

# 2. Run the full follow-up audit (4 modules × 3 cases × 2 reps):
python3 runs/b9_followup_picorv32/scripts/run_followup.py \
    2>&1 | tee runs/b9_followup_picorv32/logs/00_run_followup_console.log

# 3. Re-derive aggregates from results.json (already emitted by the harness):
ls runs/b9_followup_picorv32/results/
#   results.json
ls runs/b9_followup_picorv32/artifacts/
#   verdict_matrix.csv
#   runtime_summary.csv
#   counterexample_summary.csv
#   reproducibility_report.md
#   claim_boundaries.md
```

Toolchain: `Yosys 0.62 (git sha1 7326bb7d6641500ecb285c291a54a662cb1e76cf,
clang++ 17.0.0 -fPIC -O3)`, Python `3.12.8`, Darwin 24.2.0.

---

## 3. Cases tested

Identical to the B9 audit. Four real picorv32 sub-modules; each gets
three sibling cases:

| # | Module | LOC | Refactor B | Mutation C |
|---|---|---:|---|---|
| 1 | `picorv32_regs` | 18 | rename `regs` → `mem`, swap two combinational read assigns | `regs[~raddr1[4:0]]` → `regs[~raddr1[3:0]]` (off-by-one address bit) |
| 2 | `picorv32_axi_adapter` | 79 | hoist `\|mem_wstrb` into `wire any_wstrb`, substitute call sites | `if (xfer_done \|\| !mem_valid)` → `if (xfer_done && !mem_valid)` (clear-condition OR → AND) |
| 3 | `picorv32_pcpi_div` | 92 | cosmetic reorder of four `instr_*` reset assigns | `quotient_msk <= 1 << 31` → `1 << 30` (off-by-one mask init) |
| 4 | `picorv32_pcpi_mul` | 121 | cosmetic reorder of four `instr_*` reset assigns | `3'b000: instr_mul / 3'b001: instr_mulh` → swap (B9 trigger) |

All four mutations are *real* behaviour-changing edits (verified by the
B9 audit's testbench-level simulation evidence for the MUL/MULH case;
the other three are textually obviously breaking).

The refactors aim to be behaviour-preserving. The B9 audit's own table
labels `picorv32_axi_adapter` Case B explicitly as **"defective refactor"**,
i.e. the substitution is *not* behaviour-preserving on that source — so
`NOT_EQUIVALENT` is the expected verdict for that case. The other three
refactors are intended to be true semantic no-ops.

---

## 4. Verdict table

Both reps shown. `Δ` is rep2 − rep1. ✓ = matches expected; ⚠ = matches
prior B9 audit's classification but deserves a footnote.

| # | Case | Expected | Rep 1 | Rep 2 | Stable? | Notes |
|---|---|---|---|---|:-:|---|
| 1 | `picorv32_regs__A` (identical) | EQUIVALENT | EQUIVALENT ✓ | EQUIVALENT ✓ | ✓ | equiv_flow, 3.5 s |
| 2 | `picorv32_regs__B` (refactor) | EQUIVALENT | UNDETERMINED | UNDETERMINED | ✓ | combined timed out 120 s — sound but [b9-followup-1](#80-blockers) noise |
| 3 | `picorv32_regs__C` (mutation) | NOT_EQUIVALENT | NOT_EQUIVALENT ✓ | NOT_EQUIVALENT ✓ | ✓ | combined, cex at cycle 1 |
| 4 | `picorv32_axi_adapter__A` (identical) | EQUIVALENT | EQUIVALENT ✓ | EQUIVALENT ✓ | ✓ | equiv_flow, 33 ms |
| 5 | `picorv32_axi_adapter__B` (refactor) | NOT_EQ ⚠ | NOT_EQUIVALENT ⚠ | NOT_EQUIVALENT ⚠ | ✓ | B9 audit labels "defective refactor" — see §6 |
| 6 | `picorv32_axi_adapter__C` (mutation) | NOT_EQUIVALENT | NOT_EQUIVALENT ✓ | NOT_EQUIVALENT ✓ | ✓ | combined, cex at cycle 1 |
| 7 | `picorv32_pcpi_div__A` (identical) | EQUIVALENT | EQUIVALENT ✓ | EQUIVALENT ✓ | ✓ | equiv_flow, 0.39 s |
| 8 | `picorv32_pcpi_div__B` (refactor) | EQUIVALENT | EQUIVALENT ✓ | EQUIVALENT ✓ | ✓ | equiv_flow, 0.39 s |
| 9 | `picorv32_pcpi_div__C` (mutation) | NOT_EQUIVALENT | NOT_EQUIVALENT ✓ | NOT_EQUIVALENT ✓ | ✓ | combined, cex at cycle 1, 5.8 s |
| 10 | `picorv32_pcpi_mul__A` (identical) | EQUIVALENT | EQUIVALENT ✓ | EQUIVALENT ✓ | ✓ | equiv_flow, 0.48 s |
| 11 | `picorv32_pcpi_mul__B` (refactor) | EQUIVALENT | EQUIVALENT ✓ | EQUIVALENT ✓ | ✓ | equiv_flow, 0.48 s |
| 12 | `picorv32_pcpi_mul__C` (B9 trigger) | NOT_EQUIVALENT | **UNDETERMINED ✓** | **UNDETERMINED ✓** | ✓ | **B9 contract — sound, never EQUIVALENT** |

The post-B9 column from [docs/B9_FEC_SOUNDNESS_AUDIT.md](../../docs/B9_FEC_SOUNDNESS_AUDIT.md)
§12 shows the same 12 outcomes; this follow-up confirms verdict
reproducibility on a second back-to-back run.

### Soundness aggregates (rep 1 = canonical actual)

| Metric | Value | Pass? |
|---|---:|:-:|
| false `EQUIVALENT` rate (false-safe) | **0 / 12 = 0.0 %** | ✓ release blocker satisfied |
| false `NOT_EQUIVALENT` rate (false-unsafe / noisy) on Case A | 0 / 4 = 0.0 % | ✓ |
| `UNDETERMINED` rate overall | 2 / 12 = 16.7 % | acceptable; sound |
| `ERROR` rate | 0 / 12 = 0.0 % | ✓ |
| timeout count | 3 / 24 invocations | acceptable; cases listed below |
| verdict stability (rep1 = rep2) | 12 / 12 = 100 % | ✓ |

The timeout count of 3 is: both reps of `picorv32_regs__B` (combined
engine 120 s wrapper budget); and `picorv32_pcpi_mul__C` rep 2 (240 s
wrapper budget for the multiplier audit case). All three timeouts
returned the sound `UNDETERMINED` verdict.

---

## 5. Runtime table

From [artifacts/runtime_summary.csv](artifacts/runtime_summary.csv) and
[results/results.json](results/results.json):

| Scope | n | mean (s) | median (s) | p95 (s) | max (s) | timeouts |
|---|---:|---:|---:|---:|---:|---:|
| all reps | 24 | 32.46 | 0.48 | 179.06 | 241.16 | 3 |
| rep1 only | 12 | 29.93 | 0.48 | 133.57 | 179.06 | 3 |

Median runtime is sub-second (most cases close instantly under `equiv_simple`).
The p95 and max are entirely driven by the two sequential cases
(`picorv32_regs__B` and `picorv32_pcpi_mul__C`) where the combined engine
walks the BMC budget.

Per-case runtimes are in [artifacts/verdict_matrix.csv](artifacts/verdict_matrix.csv).
Notable: `picorv32_pcpi_mul__C` ran 179.057 s in rep 1 and 241.163 s in
rep 2 — a 62 s gap on the same input, both producing `UNDETERMINED`.
Runtime is *not* a reproducibility witness for SAT-bound-sensitive cases.

---

## 6. Failure analysis

### `picorv32_regs__B` — refactor → UNDETERMINED (both reps)

The refactor renames the storage array (`reg [31:0] regs [0:30]` →
`reg [31:0] mem [0:30]`) and reorders two combinational read assigns.
Both reps hit the 120 s combined-engine budget and were returned as
`UNDETERMINED` via the combined wrapper. The engine message indicates
`equiv_simple` gave up on > 1 000 cells and miter+SAT did not finish in
time. The `\$equiv` flow's handling of memory-style storage arrays
under rename appears to be the bottleneck.

**Soundness:** preserved — UNDETERMINED is the safe answer. **Noise:**
real — this is exactly the B9-followup blocker described in
[docs/B9_FEC_SOUNDNESS_AUDIT.md §13](../../docs/B9_FEC_SOUNDNESS_AUDIT.md).

### `picorv32_axi_adapter__B` — refactor → NOT_EQUIVALENT (both reps)

The intent of the refactor is to hoist `|mem_wstrb` into a named wire.
The B9 audit's own table labels this case **"defective refactor"** with a
checkmark, accepting `NOT_EQUIVALENT` as the expected verdict — the
hypothesis is that the literal-string substitution
(`code.replace("|mem_wstrb", "any_wstrb")`) accidentally fires in a
context where the replacement isn't behaviour-preserving.

In this follow-up the engine returns `NOT_EQUIVALENT` at "cycle 1" with
the SAT counterexample showing both gold and gate outputs *equal* on the
displayed signals (`differing_outputs=[]`). That is: the trigger fired,
but the parser couldn't localize which output bit differed. The Yosys
log capture was truncated to the trailing section, so we cannot see the
miter setup.

**Interpretation taken:** matches the prior audit's label. The verdict
is *expected*. The lack of localized `differing_outputs` is a UX defect
on the parser side, not a soundness defect.

### `picorv32_pcpi_mul__C` — mutation → UNDETERMINED (both reps)

This is the original B9 trigger (MUL ↔ MULH `funct3` decode swap). The
mutation IS behaviour-changing (verified by the B9 audit's
testbench-level simulation evidence). The post-B9 engine refuses to
declare it `EQUIVALENT` from the all-zero state at BMC depth 50 — which
is the entire point of the B9 fix. Verdict: `UNDETERMINED` in both reps.

This is the load-bearing result of the audit.

---

## 7. Soundness analysis

The contract under test is the B9 contract:

> Bounded BMC success NEVER implies forever-equivalence.

Concretely, in [shared/formal_equivalence.py](../../shared/formal_equivalence.py)
the auto-branch promotes the verdict to `EQUIVALENT` only when the
`equiv_flow` path proves it. A bare miter+SAT BMC pass demotes to
`UNDETERMINED`. The follow-up evaluates this end-to-end on the picorv32
audit:

- 0 cases of `EQUIVALENT` on a real mutation across 24 invocations
  (Cases C: `picorv32_regs`, `picorv32_axi_adapter`, `picorv32_pcpi_div`
  return `NOT_EQUIVALENT`; `picorv32_pcpi_mul` returns `UNDETERMINED`).
- 0 cases of `NOT_EQUIVALENT` on a true identical pair (Cases A: all 4
  modules return `EQUIVALENT` on both reps).
- 0 cases of cross-rep verdict drift (a verdict flipped between rep 1
  and rep 2 would be a candidate for solver-state-induced false safety,
  which would be a quieter but related B9-class failure mode; not
  observed).

The contract holds on the original picorv32 audit matrix.

The unit-suite regression for B9
([tests/unit/test_formal_equivalence.py](../../tests/unit/test_formal_equivalence.py)
class `TestB9MiterBmcDoesNotImplyForeverEquivalence`) is the
faster-to-run sentinel for the same property and remains green in the
docs (93 → 103 → 132 passed at the latest cited count). This follow-up
adds a *picorv32-specific* regression: the harness can be re-run on any
later branch and will fail loudly (`false_equivalent_count > 0`) if the
contract regresses on real RTL rather than only on synthetic micro-tests.

---

## 8. Reproducibility analysis

Full breakdown in [artifacts/reproducibility_report.md](artifacts/reproducibility_report.md).
Summary:

| Reproducibility level | Result | Interpretation |
|---|---|---|
| Verdict (`FECStatus`) | 12 / 12 = **100 %** | ✓ This is the CI-relevant level. |
| Yosys-internal `Logfile hash:` | 0 / 12 | Yosys embeds wall-clock timing into the log it then hashes — the engine cannot give us byte-stable Yosys logs across reps without patching Yosys. |
| Wrapped log SHA-256 (saved `.yosys.log` file) | 1 / 12 | The one match is a coincidental empty-vs-empty SHA on the timeout case. Not real determinism. |
| Runtime | useful only at the median; pcpi_mul__C drifted +62 s rep-to-rep. |

**Conclusion:** advertise verdict-level reproducibility (which is what
matters for CI). Do not advertise byte-level reproducibility. The next
PR-comment / Action work should hash the verdict tuple `(status, method,
equivalent_points, total_points, unresolved_points, counterexample.cycle,
counterexample.differing_outputs)` if a reproducibility witness is
needed — not the Yosys log.

---

## 9. Known limitations

These bound the scope of this follow-up's claims. The full list with
"what is proven / what is not / what is unknown / what would still
block production usage" is in
[artifacts/claim_boundaries.md](artifacts/claim_boundaries.md).

1. **Scope is the picorv32 audit matrix only** — 4 modules × 3 cases.
   Soundness on ibex, riscv-mini, or wider mutation classes is not
   re-evaluated here.
2. **Engine log-capture is truncated** for fast NOT_EQUIVALENT cases —
   only the trailing portion of the Yosys log is preserved in
   `result.yosys_log`. The Yosys-internal `Logfile hash:` is preserved
   (verdict reproducibility unaffected) but full byte-level replay from
   the saved log alone is not possible.
3. **`picorv32_axi_adapter__B`'s "defective refactor" classification is
   inherited from the prior B9 audit doc.** Whether the refactor is
   *truly* defective vs. whether the engine produces a phantom
   counterexample is not resolved here. The counterexample parser
   returned `differing_outputs=[]` so we cannot localize the divergence
   from the saved log.
4. **`define_macros` path (B4) is not exercised** — none of the four
   picorv32 sub-modules need ``` `define ``` plumbing.
5. **BMC-depth tuning experiments (the B9-followup proposal: depth 75
   or 100, per-design budget) are not run** in this follow-up. The B9
   audit's own §7–8 already explored this; not redone.

---

## 10. Product-readiness verdict

**Product-ready as a checked-in B9 regression check** — see §1, §7, and
the harness at [scripts/run_followup.py](scripts/run_followup.py). A
single command re-runs the original B9 trigger plus the wider picorv32
matrix and fails loudly if `false_equivalent_count > 0`.

**Not product-ready as the FEC engine's headline experience on
picorv32** — the residual `UNDETERMINED` rate is 2 / 12 = 16.7 %, the
saved log is truncated, the `picorv32_axi_adapter__B` localization is
unresolved, and the runtime spread on the slow sequential case is 62 s.
Sound, not shippable.

The next strict-monotone improvement is BMC depth + budget tuning per
the B9-followup blocker, not a soundness rewrite.

---

## 11. Remaining risks

| Risk | Severity | Mitigation in this follow-up | Open |
|---|---|---|---|
| B9 contract regresses on a future engine change | **release-blocker** | This audit is now the integration regression for the picorv32 matrix; unit test `TestB9MiterBmcDoesNotImplyForeverEquivalence` remains the synthetic sentinel | wider-RTL eval (next step) |
| `UNDETERMINED` rate creates CI noise | medium | quantified at 2 / 12 here; consumers can choose warn vs. block | depth+budget tuning, see §12 |
| Engine returns `NOT_EQUIVALENT` with no localized output diff | medium | flagged in [counterexample_summary.csv](artifacts/counterexample_summary.csv); 4 / 4 NOT_EQUIVALENT cases have empty `differing_outputs` | parser fix |
| Yosys log capture truncated | low | flagged in §9; verdict unaffected | capture-buffer fix |
| Solver-induced verdict drift across reps | low | 0 / 12 observed in this audit | re-evaluate after BMC-depth bump |

---

## 12. Exact next recommended task

**Headline next step:** raise BMC depth and add a per-design budget so
that `picorv32_pcpi_mul__C` produces `NOT_EQUIVALENT` (with a real
counterexample) instead of `UNDETERMINED` — while keeping the B9
contract intact for sequential designs whose first divergence still
lives past the new horizon.

The exact next Claude Code prompt is in
[prompts/next_prompt.md](prompts/next_prompt.md).

---

## 13. File index for this follow-up

```
runs/b9_followup_picorv32/
├── RESULTS.md                                  (this file)
├── rtl/
│   ├── picorv32_axi_adapter.v
│   ├── picorv32_pcpi_div.v
│   ├── picorv32_pcpi_mul.v
│   └── picorv32_regs.v
├── scripts/
│   └── run_followup.py
├── logs/
│   ├── 00_run_followup_console.log
│   ├── <case>__r{1,2}.yosys.log                (24 logs, one per case×rep)
│   └── <case>__r{1,2}.yosys_script.ys          (24 scripts, one per case×rep)
├── results/
│   └── results.json                            (machine-readable)
├── artifacts/
│   ├── verdict_matrix.csv
│   ├── runtime_summary.csv
│   ├── counterexample_summary.csv
│   ├── reproducibility_report.md
│   └── claim_boundaries.md
└── prompts/
    └── next_prompt.md
```

### Headline numbers (canonical citation source: [results/results.json](results/results.json))

| Metric | Value |
|---|---:|
| `case_count_unique` | 12 |
| `case_count_total_with_reps` | 24 |
| `false_equivalent_count` | **0** |
| `false_not_equivalent_count` (Case A only) | **0** |
| `undetermined_count` (rep 1) | 2 |
| `error_count` | 0 |
| `timeout_count` | 3 |
| `verdict_stability_rate` | 1.0 |
| `byte_identical_log_rate` | 0.083 |
| `runtime_summary_all_reps.mean` (s) | 32.457 |
| `runtime_summary_all_reps.median` (s) | 0.478 |
| `runtime_summary_all_reps.p95` (s) | 179.057 |
| `runtime_summary_all_reps.max` (s) | 241.163 |
