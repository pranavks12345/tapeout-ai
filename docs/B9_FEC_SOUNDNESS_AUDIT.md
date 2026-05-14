# B9 — FEC Soundness Audit (false-safe `EQUIVALENT` on `picorv32_pcpi_mul`)

**Question:** Phase 0 exposed that the FEC engine returned `EQUIVALENT` for
`picorv32_pcpi_mul` Case C — a mutation that swaps the RISC-V `MUL` and
`MULH` decode opcodes. Is the proof primitive unsound, and if so, what is
the minimal change needed to make it never falsely declare behaviour-
changing RTL as safe?

**Author.** Claude Opus 4.7. **Date.** 2026-05-11.

**Scope.** Diagnose only. Source edits limited to
[`shared/formal_equivalence.py`](../shared/formal_equivalence.py) and
[`tests/unit/test_formal_equivalence.py`](../tests/unit/test_formal_equivalence.py).
All raw evidence kept under
[`runs/b9_fec_soundness_audit/`](../runs/b9_fec_soundness_audit/).

---

## 1. Exact commands run

```bash
# Extract gold/gate copies of picorv32_pcpi_mul + an iverilog-friendly variant.
python3 runs/b9_fec_soundness_audit/scripts/build_modules.py

# Repro: run the post-Phase-0 FEC on Case C with all three methods.
python3 runs/b9_fec_soundness_audit/scripts/01_reproduce_b9.py

# Behavioural ground truth: side-by-side simulation of gold and gate.
iverilog -o runs/b9_fec_soundness_audit/logs/02_tb_mul_compare.vvp \
    runs/b9_fec_soundness_audit/rtl/tb_mul_compare.v \
    runs/b9_fec_soundness_audit/rtl/pcpi_mul_gold_sim.v \
    runs/b9_fec_soundness_audit/rtl/pcpi_mul_gate_sim.v
vvp runs/b9_fec_soundness_audit/logs/02_tb_mul_compare.vvp

# Sweep miter+SAT settings (depth / init / reset / induction).
python3 runs/b9_fec_soundness_audit/scripts/03_miter_experiments.py

# Oracle: discover what Yosys prints for `-tempinduct` SUCCESS on a trivial
# pair (used to evaluate `-tempinduct` as a candidate fix).
yosys -s runs/b9_fec_soundness_audit/scripts/04_tempinduct_oracle.ys

# Full FEC unit tests + new B9 regression.
python3 -m pytest tests/unit/test_formal_equivalence.py -q

# Re-run the picorv32 audit harness post-fix.
python3 /tmp/fec_audit/run_audit.py
```

---

## 2. Files inspected

| File | Role |
|---|---|
| [shared/formal_equivalence.py](../shared/formal_equivalence.py) | FEC engine — modified to apply the sound contract |
| [tests/unit/test_formal_equivalence.py](../tests/unit/test_formal_equivalence.py) | Test suite — new `TestB9MiterBmcDoesNotImplyForeverEquivalence` added |
| [/tmp/fec_audit/run_audit.py](file:///tmp/fec_audit/run_audit.py) | Original picorv32 audit harness — re-run unchanged |
| [benchmarks/designs/picorv32/picorv32.v](../benchmarks/designs/picorv32/picorv32.v) (lines 2197–2316) | Source of `picorv32_pcpi_mul` |
| [runs/b9_fec_soundness_audit/rtl/pcpi_mul_gold.v](../runs/b9_fec_soundness_audit/rtl/pcpi_mul_gold.v) | Carved-out gold copy |
| [runs/b9_fec_soundness_audit/rtl/pcpi_mul_gate.v](../runs/b9_fec_soundness_audit/rtl/pcpi_mul_gate.v) | Mutated copy (MUL/MULH decode swap) |
| [runs/b9_fec_soundness_audit/logs/01_repro_miter.yosys.log](../runs/b9_fec_soundness_audit/logs/01_repro_miter.yosys.log) | Yosys log from the false-EQUIVALENT miter run |
| [runs/b9_fec_soundness_audit/logs/01_repro_miter.yosys_script.ys](../runs/b9_fec_soundness_audit/logs/01_repro_miter.yosys_script.ys) | The exact Yosys script the FEC emitted |
| [runs/b9_fec_soundness_audit/logs/02_tb_mul_compare.log](../runs/b9_fec_soundness_audit/logs/02_tb_mul_compare.log) | Side-by-side simulation output |
| [runs/b9_fec_soundness_audit/logs/03_*.yosys.log](../runs/b9_fec_soundness_audit/logs/) | All 9 Yosys experiment logs |
| [runs/b9_fec_soundness_audit/logs/04_tempinduct_oracle.log](../runs/b9_fec_soundness_audit/logs/04_tempinduct_oracle.log) | Yosys output on a trivially equivalent DFF under `-tempinduct` |

---

## 3. Exact mutation tested

Single-hunk unified diff produced by
[build_modules.py](../runs/b9_fec_soundness_audit/scripts/build_modules.py),
saved to
[logs/00_build_modules.log](../runs/b9_fec_soundness_audit/logs/00_build_modules.log):

```diff
--- gold (picorv32_pcpi_mul, picorv32.v:2197–2316)
+++ gate (mutated)
@@ -31,6 +31,6 @@
   if (resetn && pcpi_valid && pcpi_insn[6:0] == 7'b0110011 && pcpi_insn[31:25] == 7'b0000001) begin
     case (pcpi_insn[14:12])
-      3'b000: instr_mul  <= 1;
-      3'b001: instr_mulh <= 1;
+      3'b000: instr_mulh <= 1;
+      3'b001: instr_mul  <= 1;
       3'b010: instr_mulhsu <= 1;
       3'b011: instr_mulhu  <= 1;
```

This swaps the funct3 decoding of RISC-V `MUL` (3'b000, low 32 bits of
product) and `MULH` (3'b001, high 32 bits). Result for the SAME machine
instruction:

| funct3 | RISC-V mnemonic | Gold sets | Gate sets | `pcpi_rd` output |
|---|---|---|---|---|
| 3'b000 | MUL  | `instr_mul=1`  | `instr_mulh=1` | gold: low 32 bits of (rs1*rs2); gate: high 32 bits |
| 3'b001 | MULH | `instr_mulh=1` | `instr_mul=1`  | gold: high; gate: low |

---

## 4. Simulation evidence — mutation IS behaviour-changing

Testbench [`runs/b9_fec_soundness_audit/rtl/tb_mul_compare.v`](../runs/b9_fec_soundness_audit/rtl/tb_mul_compare.v)
drives both modules in parallel through a proper reset and three
deterministic transactions. Console output from
[`logs/02_tb_mul_compare.log`](../runs/b9_fec_soundness_audit/logs/02_tb_mul_compare.log):

```
[MUL  1x1]      cycle=42  gold_ready=1 gate_ready=0  gold_pcpi_rd=00000001  gate_pcpi_rd=xxxxxxxx
[MUL  64K^2]    cycle=74  gold_ready=0 gate_ready=1  gold_pcpi_rd=00000001  gate_pcpi_rd=00000000
[MULH 64K^2]    cycle=83  gold_ready=1 gate_ready=0  gold_pcpi_rd=00000001  gate_pcpi_rd=00000000

TOTAL OBSERVED DIFFERENCES BETWEEN GOLD AND GATE: 3
VERDICT: mutation IS behavior-changing — false-safe is real
```

**The mutation is real. The false-`EQUIVALENT` verdict was unsound.**

---

## 5. Yosys equiv_flow log summary

From [logs/01_repro_equiv.yosys.log](../runs/b9_fec_soundness_audit/logs/01_repro_equiv.yosys.log):

- `equiv_struct` matched most cells but left 453 unproven points
  (concentrated in the multiplier datapath, where opcodes feed
  `instr_any_mulh` which selects the output shift).
- `equiv_simple -seq 5 -undef` proved a subset.
- `equiv_induct -seq 10` could not close the remaining points — the
  divergence shows up at multiplication-completion (cycle ≥ 32), past the
  10-cycle k-induction horizon.
- `equiv_status -assert` exited non-zero. After the Phase 0 B1 fix this
  is classified as `UNDETERMINED` (not the pre-Phase-0 false
  `NOT_EQUIVALENT`).

Final equiv_flow verdict: **UNDETERMINED, 453 unresolved points, 1.2 s**.

---

## 6. Yosys miter_flow log summary

From [logs/01_repro_miter.yosys.log](../runs/b9_fec_soundness_audit/logs/01_repro_miter.yosys.log)
and the auto-extracted script
[logs/01_repro_miter.yosys_script.ys](../runs/b9_fec_soundness_audit/logs/01_repro_miter.yosys_script.ys):

The shipped miter script ends with:

```yosys
sat -prove trigger 0 -seq 50 -set-init-zero -show-all -show-inputs -show-outputs __miter
```

Yosys then reported:

```
Solving problem with 1086738 variables and 2894959 clauses..
SAT proof finished - no model found: SUCCESS!
```

The FEC parser maps `no model found: SUCCESS!` → `FECStatus.EQUIVALENT`.
This is the bug: **that line means "no counterexample exists within 50
cycles from the all-zero FF state" — it does NOT mean
forever-equivalence**. It is bounded model checking (BMC), and on a
sequential design the BMC bound is unsound as a proof.

Final pre-fix miter_flow verdict: false **EQUIVALENT, 176.7 s**.

---

## 7. SAT-depth experiment table

Driver:
[scripts/03_miter_experiments.py](../runs/b9_fec_soundness_audit/scripts/03_miter_experiments.py).
Full data:
[results/03_miter_experiments.json](../runs/b9_fec_soundness_audit/results/03_miter_experiments.json).

| # | Variant | SAT depth | init policy | Reset assumption | Result | Runtime |
|---|---|---:|---|---|---|---:|
| E1 | `bmc_init0_seq50` (shipped FEC) | 50 | `-set-init-zero` | none | **`no_cex_bmc` (false safe)** | 171.5 s |
| E2 | `bmc_init0_seq75` | 75 | `-set-init-zero` | none | **`cex_found` ✓** | 27.4 s |
| E3 | `bmc_init0_seq100` | 100 | `-set-init-zero` | none | `cex_found` ✓ | 54.9 s |
| E4 | `bmc_init0_seq150` | 150 | `-set-init-zero` | none | `cex_found` ✓ | 61.2 s |

**Inference.** The first observable divergence between gold and gate from
the all-zero state appears between cycle 50 and cycle 75. BMC at depth
50 — the shipped default — misses it. **Depth alone is the immediate
trigger; soundness is the underlying issue.**

---

## 8. Reset / init experiment table

| # | Variant | Settings | Result | Runtime |
|---|---|---|---|---:|
| E5 | `bmc_noinit_seq50` | depth=50, **no** `-set-init-zero` | **`cex_found` ✓** | **4.2 s** |
| E6 | `bmc_reset_lo2_seq50` | depth=50, `-set-init-zero`, force `resetn=0` for cycles 1–2 | `no_cex_bmc` (false safe) | 148.9 s |
| E7 | `bmc_reset_lo2_seq100` | depth=100, `-set-init-zero`, force `resetn=0` for cycles 1–2 | `cex_found` ✓ | 20.5 s |

**Inference.** Dropping `-set-init-zero` (E5) lets SAT pick *any* initial
FF state. The cex was found in 4.2 s — many orders of magnitude faster.
This confirms that the `-set-init-zero` initial state is itself
*pathological* for `picorv32_pcpi_mul`: with FFs at zero, `mul_waiting`
starts at 0 even though the design only enters its normal operating mode
after a reset that sets `mul_waiting=1`. The first multi-cycle
multiplication is delayed past cycle 50 of "real" work — exactly past
the BMC horizon.

Note that E5's "any initial state" approach is *fast* but **less sound**:
the cex it finds may originate from a state that is not actually
reachable from reset. For B9 purposes we need a *more* sound primitive,
not a less sound one — so E5 is interesting diagnostically but not a
fix.

---

## 9. Induction experiment table

| # | Variant | Settings | Result | Runtime |
|---|---|---|---|---:|
| E8 | `tempinduct_seq10` | `sat -prove trigger 0 -tempinduct -seq 10` | **`FAIL` (base-case cex)** | **1.0 s** |
| E9 | `equiv_induct_seq40` | replace miter with `equiv_make + equiv_induct -seq 40` | Yosys script error | 5.7 s |

**Subtle finding — `-tempinduct` is *not* a sound positive primitive
here.** The oracle experiment in
[logs/04_tempinduct_oracle.log](../runs/b9_fec_soundness_audit/logs/04_tempinduct_oracle.log)
runs `-tempinduct` against TWO TRIVIALLY EQUIVALENT DFFs (`triv_eq_gold.v`
vs `triv_eq_gate.v` — `q <= rst ? 0 : a` vs the same restructured) and
Yosys still reports:

```
SAT temporal induction proof finished - model found for base case: FAIL!
```

That is **a false negative on a truly equivalent design**. The cause is
that `-tempinduct`'s base case lets SAT pick arbitrary FF states for
gold and gate independently, so unreachable "off-axis" cexes trivially
defeat the induction. Using `-tempinduct` to *prove* equivalence would
inject a different soundness bug (false NOT_EQUIVALENT). It is
not the right fix.

---

## 10. Root-cause diagnosis

Two bugs in the same code path produced the false-safe verdict.

1. **BMC is not a forever-equivalence proof.** The miter script's terminal
   command is
   `sat -prove trigger 0 -seq 50 -set-init-zero -show-... __miter`.
   Yosys's `sat` runs bounded model checking — it unrolls the miter for
   50 cycles, asks SAT "can the assertion fire in those 50 cycles?", and
   prints `no model found: SUCCESS` when the answer is no. The FEC
   parser ([`_parse_miter_sat`](../shared/formal_equivalence.py#L513))
   then conflates that BMC success with forever-equivalence. For
   *combinational* designs that conflation is harmless (no state, no
   time). For *sequential* designs it is unsound — a divergence first
   reachable at cycle ≥ N from the initial state is missed.
2. **The auto-mode policy trusted miter alone.** The Phase 0 B5 fix made
   auto mode call miter+SAT whenever the equiv flow was inconclusive,
   and trusted miter's verdict as authoritative. That magnified the BMC
   conflation into a top-level `FECStatus.EQUIVALENT` return whenever
   the equiv flow gave up and miter happened to pass BMC — exactly the
   `picorv32_pcpi_mul` Case C situation.

The trigger that made depth-50 specifically insufficient was the
`-set-init-zero` policy choosing an initial FF state in which
`mul_waiting=0`, which then absorbs the first ~3 cycles of "real" work
before the multiplier starts a 32-cycle multiplication — pushing the
first divergence point past cycle 50.

---

## 11. Code changes

Files modified:

- [`shared/formal_equivalence.py`](../shared/formal_equivalence.py)
- [`tests/unit/test_formal_equivalence.py`](../tests/unit/test_formal_equivalence.py)

### `shared/formal_equivalence.py`

| Location | Change | Reason |
|---|---|---|
| [`_build_equiv_script`](../shared/formal_equivalence.py#L336) | Added `async2sync` after `memory` on both gold and gate before `equiv_make`. | Without it, `equiv_simple`'s per-cone SAT errors with "No SAT model available for async FF cell …" on any async-reset design, forcing the auto-mode fall back to miter — which post-B9 fix is no longer sufficient to prove EQUIVALENT on sequential designs. With it, the *sound* equiv flow handles async-reset designs end-to-end (verified: `test_identical_counter`, `test_dff_style_difference`, `test_counter_next_state_wire` continue to pass via the equiv flow rather than via miter BMC). |
| [`formal_equivalence_check`](../shared/formal_equivalence.py#L862) auto branch (the B5/B9 decision matrix) | New policy: **EQUIVALENT may only be claimed when `equiv_flow` proves it.** When `equiv_flow` is `UNDETERMINED` and miter returns "no model found" (BMC pass), the auto branch returns `UNDETERMINED` with an explicit B9 diagnostic message rather than promoting to EQUIVALENT. Same demotion applied to the `equiv = ERROR, miter = EQUIVALENT` corner. | Sound contract — the proof primitive must not declare safety on the basis of a BMC bound alone. |
| Updated message in the existing `equiv = NOT_EQ, miter = EQUIVALENT → UNDETERMINED` branch | Now explicitly mentions B9 and references BMC's bounded nature. | Consistency with the new B9 contract. |

### `tests/unit/test_formal_equivalence.py`

| Addition | What |
|---|---|
| `TestB9MiterBmcDoesNotImplyForeverEquivalence` | Single Yosys-backed test, `test_late_divergence_must_not_be_called_equivalent`. Two small counter designs whose outputs only diverge at cycle ≥ 70. Asserts the auto-mode verdict is **never** `EQUIVALENT` — either `NOT_EQUIVALENT` (if SAT happens to find the cex through its various heuristics) or `UNDETERMINED` (sound). Specifically tags B9 in the assertion failure message. |

The miter script itself ([`_build_miter_script`](../shared/formal_equivalence.py#L401))
was **not modified**. The standalone `method="miter"` path also remains
unchanged — it still returns EQUIVALENT on BMC pass, which is sound for
purely combinational inputs and clearly-documented-unsound for sequential
inputs. The B9 contract is enforced by the auto-mode policy, which is the
production code path.

---

## 12. Tests added and before/after results

Test suite: 92 tests pre-B9; **93 tests post-B9** (one new B9
regression).

```
$ python3 -m pytest tests/unit/test_formal_equivalence.py -q
.................................................................... [ 78%]
.....................                                                  [100%]
93 passed in 1.41s

$ python3 -m pytest tests/unit/test_formal_equivalence.py::TestB9MiterBmcDoesNotImplyForeverEquivalence -v
test_late_divergence_must_not_be_called_equivalent PASSED [100%]
1 passed in 0.13s
```

Picorv32 audit, before vs after the B9 fix:

| Case | Pre-B9 verdict (post-Phase-0) | Post-B9 verdict |
|---|---|---|
| `picorv32_regs` Case A | EQUIVALENT ✓ | EQUIVALENT ✓ |
| `picorv32_regs` Case B (rename `regs`→`mem`) | UNDETERMINED (sound) | UNDETERMINED (sound) |
| `picorv32_regs` Case C | NOT_EQUIVALENT ✓ with cex | NOT_EQUIVALENT ✓ with cex |
| `picorv32_axi_adapter` Case A | EQUIVALENT ✓ | EQUIVALENT ✓ |
| `picorv32_axi_adapter` Case B (defective refactor) | NOT_EQUIVALENT ✓ | NOT_EQUIVALENT ✓ |
| `picorv32_axi_adapter` Case C | NOT_EQUIVALENT ✓ | NOT_EQUIVALENT ✓ |
| `picorv32_pcpi_div` Case A | EQUIVALENT ✓ | EQUIVALENT ✓ |
| `picorv32_pcpi_div` Case B (reset reorder) | EQUIVALENT ✓ | EQUIVALENT ✓ |
| `picorv32_pcpi_div` Case C (off-by-one) | NOT_EQUIVALENT ✓ with cex | NOT_EQUIVALENT ✓ with cex |
| `picorv32_pcpi_mul` Case A | EQUIVALENT ✓ | EQUIVALENT ✓ |
| `picorv32_pcpi_mul` Case B (reset reorder) | EQUIVALENT ✓ | EQUIVALENT ✓ |
| **`picorv32_pcpi_mul` Case C (MUL↔MULH swap)** | **EQUIVALENT (false-safe ✗)** | **UNDETERMINED (sound ✓)** with B9 message |

All other tests in the suite remain green. The B9 fix is a strict
improvement: it never *introduced* a false NOT_EQUIVALENT or a false
EQUIVALENT on any case in the picorv32 audit.

---

## 13. Remaining blockers

| Code | Blocker | Status |
|---|---|---|
| ~~B1~~ | Unproven equiv cells → false NOT_EQUIVALENT | **Phase 0 fixed** |
| ~~B5~~ | NOT_EQUIVALENT with no counterexample | **Phase 0 fixed** |
| ~~B9~~ | Miter BMC pass → false EQUIVALENT | **Phase B9 fixed** (this audit) |
| **B9-followup** | Many real mutations now show as UNDETERMINED in auto mode rather than NOT_EQUIVALENT. The proof is still safe (UNDETERMINED is a soft fail) but the CI experience is muddier. Likely fixes: (a) raise BMC depth to 75–100 with a per-design budget; (b) constrain inputs to "reachable after reset" via a small reset harness; (c) ship a separate "transaction-aware" mode for protocol modules (PCPI, AXI handshake). | Open — not blocking soundness |
| B4 | `` `define `` / macro plumbing (full picorv32 top fails on `` `assert ``) | Open |
| B6 | Multi-module file: caller-driven module-pair selection | Open |
| B3 | SystemVerilog / sv2v support | Open |
| B7 | Memory abstraction / hierarchical FEC | Open (research) |
| B8 | Full-CPU scale | Open (gated on B4) |

---

## 14. Recommendation

**A. B9 fixed; continue to B4 / B6 / B3.**

The proof primitive is now safe: no input in the picorv32 audit or the
synthetic late-divergence regression returns a false `EQUIVALENT`. The
trade-off is that some real behavioural mutations now show as
`UNDETERMINED` rather than `NOT_EQUIVALENT` (because their cex lives past
the BMC horizon). That is the right direction: a soft fail that demands
review, never a false safe. The trust-bounded workflow above this layer
(CI gate, AI repair loop, audit trail) can correctly treat
`UNDETERMINED` as "needs review" — exactly what the bigger product needs.

Recommendations B and C are not warranted: the fix is in place,
no formal-methodology rewrite is necessary at this stage, and the
v1 scope does not need to be restricted on soundness grounds.
Recommendation D is the failure mode to actively guard against by
keeping this audit's regression test in CI.

Concrete next step: proceed to B4 (preprocessor / `` `define ``
plumbing) so the FEC can read picorv32's full CPU top — that's the next
strict-monotone improvement and unblocks a real end-to-end demo.

---

## 15. Exact next Claude Code prompt to run after this

```
We are continuing from the B9 soundness audit (docs/B9_FEC_SOUNDNESS_AUDIT.md).
The proof primitive is now safe — no false EQUIVALENT on the picorv32 audit
or the synthetic late-divergence regression. 93/93 unit tests pass.

Next blocker is B4: macro / `define plumbing. The full picorv32 top
(benchmarks/designs/picorv32/picorv32.v, line 488 and elsewhere) uses
`assert(...) without a matching `define, so Yosys read_verilog reports
"Unimplemented compiler directive or undefined macro `assert" and the FEC
cannot read the file at all.

Scope:
  - Fix B4 only.
  - Files allowed to edit: shared/formal_equivalence.py only;
    add regression tests to tests/unit/test_formal_equivalence.py.

Tasks:
  1. Add a `define_macros: Optional[Dict[str, str]] = None` parameter to
     formal_equivalence_check(), plumbed through _run_equiv_flow and
     _run_miter_flow. Each (name, body) pair is passed to Yosys as a
     command-line argument prefix `-defer +define+NAME=BODY` or equivalent —
     verify the exact Yosys 0.62 spelling and document.
  2. Provide a tiny built-in shim file feature: when the caller provides
     `define_macros={"assert": ""}`, the FEC inserts a `define-only
     auxiliary file before reading the gold/gate files so all  references
     resolve to no-op. Document this is for synthesis-only use; the macro
     does NOT enforce any property.
  3. Add a regression test that loads benchmarks/designs/picorv32/picorv32.v
     with `define_macros={"assert": ""}` and runs Case A (identical) against
     itself for the picorv32 top module. Acceptable verdicts: EQUIVALENT
     (best) or UNDETERMINED (if BMC times out at the larger scale, which is
     fine — B9 makes that a safe answer). NOT_EQUIVALENT or ERROR must fail
     the test.
  4. Verify all 93 existing tests still pass.
  5. Write a short follow-up section appended to docs/B9_FEC_SOUNDNESS_AUDIT.md
     summarising the B4 fix, files changed, tests added, and runtime numbers.

Do NOT:
  - Build a CLI yet.
  - Add sv2v / SystemVerilog support yet (that's B3, separate prompt).
  - Touch Stage 1/2/3/4 agents, dashboard, KG.
  - Lower the proof-primitive soundness bar — UNDETERMINED is still the safe
    answer for sequential designs whose divergence exceeds BMC depth.
```

---

## 16. Closing — does FEC continue as the core proof primitive?

**Yes.** With B1, B5, and B9 fixed, the engine never falsely declares a
behaviour-changing RTL diff as `EQUIVALENT` in the picorv32 audit. The
remaining work (B4, B6, B3, eventually B7) is about coverage and ergonomics,
not soundness. The proof primitive is now truthful enough to support the
trust-bounded AI hardware workflow that depends on it: AI-edit gating,
counterexample-fed repair, formal CI, PR comments, and audit-trail records
can each treat `EQUIVALENT` as a real guarantee, `NOT_EQUIVALENT` as
actionable evidence, and `UNDETERMINED` as the explicit "needs review" path.

---

## 17. B4 follow-up — `` `define `` / macro plumbing

**Date.** 2026-05-11. **Author.** Claude Opus 4.7 (1M context).
**Run dir.** [runs/b4_macro_support/](../runs/b4_macro_support/).

### What changed

| File | Change |
|---|---|
| [shared/formal_equivalence.py](../shared/formal_equivalence.py) | Added `define_macros: Optional[Dict[str, str]]` to `formal_equivalence_check`, plumbed through `_run_equiv_flow` / `_run_miter_flow` / `_build_equiv_script` / `_build_miter_script`. New `_build_defines_header` renders a Verilog header file that is read first by Yosys; defines persist for the whole session. Special-case for the SVA family ({`assert`, `assume`, `cover`, `expect`, `restrict`}) auto-expands a bare-name key to function-like form so `define_macros={"assert": ""}` resolves both ``` `assert(expr) ``` and bare ``` `assert ``` call sites. Also widened the error-line extractor so Yosys' ``<file>:<line>: ERROR:`` form (the read_verilog parse-failure shape) surfaces in `FECResult.message` instead of the generic "Yosys exit code 1". |
| [tests/unit/test_formal_equivalence.py](../tests/unit/test_formal_equivalence.py) | New `TestB4DefinesHeaderRendering` (5 pure-Python tests on the header renderer), `TestB4SmallDesignMacroPlumbing` (4 end-to-end tests on a tiny ``` `assert ```-using design), `TestB4PicorvFullFileRead` (1 real-RTL test on `picorv32_pcpi_mul` from the full picorv32.v file). |
| [runs/b4_macro_support/](../runs/b4_macro_support/) | New benchmark harness, `results.json`, and `RESULTS.md`. |

### Soundness contract preserved

The B9 rule — bounded BMC success NEVER implies forever-equivalence — is
**not** weakened by the macro path. Two evidence points:

1. `C3_assert_design_with_shim_mutation` is a real behavioural mutation
   (XOR-by-1) on an `\`assert`-using design. With the shim active, the
   FEC returns `not_equivalent` with a counterexample. The shim is purely
   a parsing aid; it does not bias the verdict.
2. `C1_assert_design_no_shim` confirms that if a caller forgets to pass
   `define_macros`, the FEC returns `ERROR` (not `EQUIVALENT`) on
   un-parseable RTL. The ERROR message now contains the offending macro
   name so the caller knows what to supply.

### Numbers

From [runs/b4_macro_support/results/results.json](../runs/b4_macro_support/results/results.json):

| Case | Type | Verdict | Method | Runtime | Reproducible? |
|---|---|---|---|---:|---|
| C1 — assert design, no shim | negative | `error` ✓ | equiv_flow | 0.020 s | yes |
| C2 — assert design, shim, identical | real RTL pattern | `equivalent` ✓ | equiv_flow | 0.025 s | yes |
| C3 — assert design, shim, **mutation** | negative | `not_equivalent` ✓ | combined | 0.073 s | yes |
| C4 — picorv32_pcpi_mul identical, shim | real RTL | `equivalent` ✓ | equiv_flow | 0.750 s | yes |

| Metric | Value |
|---|---|
| `false_equivalent_rate` | **0.00** (0 / 4) |
| `false_not_equivalent_rate` | 0.00 (0 / 4) |
| `undetermined_rate` | 0.00 (0 / 4) |
| `timeout_rate` | 0.00 (0 / 4) |
| `mean_runtime_s` | 0.215 |
| `p95_runtime_s` | 0.765 |
| `reproducibility` | byte-identical-verdict |

Full unit suite: **103 passed in 2.07 s** (93 pre-B4 + 10 new B4 tests).

### Boundary

`define_macros` is a **parsing shim**. The empty-body assertion macro lets
Yosys read assertion-heavy RTL without ``read_verilog -formal``; it does
**not** enforce SVA properties. Multi-arg function-like macros require the
caller to encode the parameter list in the key (``"foo(x, y)": "..."``).
Full picorv32 top-module FEC remains unmeasured (probable
`UNDETERMINED` — sound, but unconfirmed). See [runs/b4_macro_support/RESULTS.md](../runs/b4_macro_support/RESULTS.md) for the
"What works / does not work / unknown" boundary in detail.

### Blocker status after B4

| Code | Blocker | Status |
|---|---|---|
| ~~B4~~ | `` `define `` / macro plumbing | **B4 fixed** (this section) |
| ~~B6~~ | Multi-module file: caller-driven module-pair selection | **B6 fixed** (next section) |
| B3 | SystemVerilog / sv2v support | Open |
| B7 | Memory abstraction / hierarchical FEC | Open (research) |
| B8 | Full-CPU scale | Open (gated on B6) |
| B9-followup | BMC depth tuning for sound-but-muddy UNDETERMINED cases | Open — not blocking soundness |

---

## 16. B6 follow-up — explicit module selection (strict resolver)

### Problem (sibling to B9)

The pre-B6 module heuristic in
[shared/formal_equivalence.py](../shared/formal_equivalence.py)
silently returned the *last* non-instantiated module when several were
present. On
[benchmarks/designs/picorv32/picorv32.v](../benchmarks/designs/picorv32/picorv32.v)
that meant `picorv32_wb` was auto-selected for any caller who did not pass
`gold_module=...`. Two identical inputs then returned `EQUIVALENT` — but
for a module the caller never intended to verify. This is the same class
of trust failure as B9 (a published `EQUIVALENT` endorses something the
user did not actually request) even though every FEC primitive ran soundly.

### Fix

Three changes to
[shared/formal_equivalence.py](../shared/formal_equivalence.py):

1. **`_discover_modules(code)`** — pure-Python static analysis returning
   `(all_modules, instantiated, top_candidates, helper_modules)` in
   declaration order.
2. **`_resolve_module(code, explicit, role)`** — strict resolver used by
   `formal_equivalence_check`:
   - Explicit name absent from source → `ERROR` with the discovered
     module list.
   - Auto-detect with ≥2 top candidates → `ERROR` with all candidates and
     a `gold_module=...` recovery hint. **Never silently picks one.**
   - Single module or unique top candidate → resolved.
3. **`FECResult.discovered_modules`** — both gold and gate discovery lists
   surfaced so callers (future CLI / Action) can render diagnostics.

`_extract_module_name` retains its historical "pick last" behaviour for
external callers that depend on it, but `formal_equivalence_check` no
longer takes that path.

### Evaluation

8-case labeled benchmark in
[runs/b6_module_selection/](../runs/b6_module_selection/):

| Metric | Value |
|---|---|
| `labeled_case_count` | 8 |
| `false_equivalent_rate` | **0.00** (0 / 8) |
| `false_not_equivalent_rate` | 0.00 (0 / 8) |
| `undetermined_rate` | 0.00 (0 / 8) |
| `timeout_rate` | 0.00 (0 / 8) |
| `mean_runtime_s` | 0.110 |
| `p95_runtime_s` | 0.789 |
| `reproducibility` | byte-identical-verdict |

Full unit suite: **132 passed in 3.03 s** (103 pre-B6 + 29 new B6 tests).

### Soundness vs B9

B6 does not change any FEC primitive. The B9 decision matrix
(`equiv_flow EQUIVALENT` is the only path to a sound `EQUIVALENT` verdict;
miter BMC pass alone is `UNDETERMINED`) is untouched. The strict resolver
runs *before* either engine, so its only effect is to widen the `ERROR`
surface — never the `EQUIVALENT` surface. Pre-B6 a wrong-module silent
selection could produce `EQUIVALENT` on the wrong subject; post-B6 the
caller must specify, or receive `ERROR`. **Bounded BMC success still
never implies forever-equivalence.**

### Boundary

`_discover_modules` is single-source-string analysis. Cross-file
hierarchies, macro-generated instantiations, and SV `interface` /
`package` declarations are not classified — they widen the ambiguity-
ERROR surface, not the EQUIVALENT surface. See
[runs/b6_module_selection/RESULTS.md](../runs/b6_module_selection/RESULTS.md)
for the full "What works / does not work / unknown" boundary.

### Blocker status after B6

| Code | Blocker | Status |
|---|---|---|
| ~~B4~~ | `` `define `` / macro plumbing | **B4 fixed** |
| ~~B6~~ | Multi-module file: caller-driven module-pair selection | **B6 fixed** (this section) |
| B3 | SystemVerilog / sv2v support | Open — next |
| B7 | Memory abstraction / hierarchical FEC | Open (research) |
| B8 | Full-CPU scale | Open (now unblocked by B6) |
| B9-followup | BMC depth tuning for sound-but-muddy UNDETERMINED cases | Open — not blocking soundness |

---

## 18. B9 depth-budget tuning follow-up — `bmc_depth=75` is a safe upgrade

**Date.** 2026-05-12. **Author.** Claude Opus 4.7 (1M context).
**Run dir.** [runs/b9_depth_budget_tuning/](../runs/b9_depth_budget_tuning/).
**Full report.** [runs/b9_depth_budget_tuning/RESULTS.md](../runs/b9_depth_budget_tuning/RESULTS.md).

### What changed

| File | Change |
|---|---|
| [shared/formal_equivalence.py](../shared/formal_equivalence.py) | Added three optional parameters to `formal_equivalence_check`: `bmc_depth: int = 50`, `equiv_induct_depth: int = 10`, `equiv_simple_seq: int = 5`. Plumbed through `_run_equiv_flow` / `_run_miter_flow` / `_build_equiv_script` / `_build_miter_script` and into the corresponding Yosys `-seq N` arguments. Updated three B9-demote-to-`UNDETERMINED` messages to reference the actual depth used. **Auto-mode control flow (the B9 demotion rule) is unchanged.** |
| [tests/unit/test_formal_equivalence.py](../tests/unit/test_formal_equivalence.py) | New `TestB9DepthBudgetTuningPlumbing` (5 pure-Python plumbing tests) and `TestB9DepthBudgetSoundnessInvariant` (3 Yosys-backed soundness invariants at depths 25, 50, 100). |
| [runs/b9_depth_budget_tuning/](../runs/b9_depth_budget_tuning/) | New 4-config × 12-case × 2-rep sweep harness, results.json, 5 CSVs, RESULTS.md, claim_boundaries.md. |

### Soundness contract preserved

Two evidence points:

1. **Empirical:** `false_equivalent_count` is **0 across 96 FEC
   invocations** (4 configs × 12 cases × 2 reps), at `bmc_depth` values
   {50, 75, 100, 150} and `equiv_induct_depth` values {10, 20, 30}.
   The harness's pre-armed halt guard never tripped; `unsafe_configs`
   in `results.json` is empty.
2. **Static:** the B9 demotion rule in the auto branch of
   `formal_equivalence_check` is unchanged by this task. A bare miter
   SAT pass at any depth is still demoted to `UNDETERMINED`; only
   `equiv_flow EQUIVALENT` is a sound path to `EQUIVALENT`. The new
   parameters control *how hard the engine tries*, never *what verdict
   is allowed*. Unit invariants
   `TestB9DepthBudgetSoundnessInvariant.test_b9_contract_holds_at_depth_{25,50,100}_*`
   pin this down at three depths.

### Numbers

From [runs/b9_depth_budget_tuning/results/results.json](../runs/b9_depth_budget_tuning/results/results.json) and [artifacts/runtime_tradeoffs.csv](../runs/b9_depth_budget_tuning/artifacts/runtime_tradeoffs.csv):

| Config | `false_eq` | `und_rate` | verdict stab. | cex extracted | mean (s) | p95 (s) | **`picorv32_pcpi_mul__C` verdict** |
|---|---:|---:|---:|---:|---:|---:|---|
| baseline d50 | **0** | 0.167 | 1.000 | 1.000 | 25.06 | 134.5 | UNDETERMINED |
| **d75 (recommended)** | **0** | **0.125** | 0.917 | 1.000 | 45.81 | 370.6 | **NOT_EQ ✓ (27.7 s / 50.9 s)** |
| d100 | **0** | 0.125 | 0.917 | 1.000 | 37.25 | 204.0 | NOT_EQ ✓ |
| d150 | **0** | 0.167 | 1.000 | 1.000 | 65.12 | 345.0 | NOT_EQ ✓ |

**Headline:** at `bmc_depth >= 75` the original B9 trigger
(`picorv32_pcpi_mul` Case C, MUL ↔ MULH `funct3` swap) deterministically
returns `NOT_EQUIVALENT` with an extracted counterexample, instead of
the safe-but-noisy `UNDETERMINED` at the original depth-50 default.

Full unit suite: **140 passed in 3.87 s** (132 pre-tuning + 8 new B9-depth tests).

### Boundary

- **`picorv32_regs__B` (rename refactor)** is **not** closed by any
  configuration in the sweep, even at `equiv_induct_depth=30`. This is
  a memory-abstraction problem (B7 / Phase 1), not a depth-tuning
  problem.
- The wrapper `timeout_seconds` is **not** strictly wall-clock-bounded
  at deeper BMC. `picorv32_regs__B` at d75 / `timeout=120` ran 370–430 s
  wall-clock; verdict stayed `UNDETERMINED` (sound) but the budget
  contract is not honoured strictly. **Addressed as the next prompt** —
  see [runs/b9_depth_budget_tuning/prompts/next_prompt.md](../runs/b9_depth_budget_tuning/prompts/next_prompt.md).
- One drift case at the recommended depth: `picorv32_regs__C`
  oscillates `NOT_EQUIVALENT` ↔ `UNDETERMINED` between reps at d75 and
  d100. Sound either way (never `EQUIVALENT`); the drift is the same
  wall-clock race as the timeout-overshoot, and is expected to fall
  out of the strict-budget follow-up.

### Blocker status after the tuning follow-up

| Code | Blocker | Status |
|---|---|---|
| ~~B4~~ | `` `define `` / macro plumbing | **B4 fixed** |
| ~~B6~~ | Multi-module file: caller-driven module-pair selection | **B6 fixed** |
| ~~B3A~~ | SystemVerilog audit (parsing matrix, semantic risks) | **B3A complete** (`docs/B3_SYSTEMVERILOG_AUDIT.md`) |
| ~~B3B~~ | Safe-subset SystemVerilog integration into FEC engine | **B3B complete** (this section below; `runs/b3b_sv_integration/`) |
| B3C | sv2v frontend bring-up + ibex-class cohort | Open — `runs/b3b_sv_integration/prompts/next_prompt.md` |
| B7 | Memory abstraction / hierarchical FEC (`regs__B` non-closure) | Open (research) |
| B8 | Full-CPU scale | Open (gated on B6) |
| ~~B9-followup~~ | BMC depth tuning for sound-but-muddy UNDETERMINED on `picorv32_pcpi_mul__C` | **B9-followup fixed** (this section, on the headline case) |
| B9-followup-2 | Strict wall-clock budget enforcement; one drift case at d75 | Open |

---

## B3B — safe-subset SystemVerilog under the B9 contract

The B9 contract — "bounded BMC success never implies forever-equivalence;
engine disagreement demotes to UNDETERMINED" — is the load-bearing
invariant of the FEC engine. B3B extends the engine to accept
SystemVerilog inputs while keeping that invariant dominant.

### What B3B did to the engine

- Added `_preelaborate_sv()` in `shared/formal_equivalence.py`. Runs
  before module resolution and converts SV → V2001 in-place. Downstream
  stages (equiv flow, miter flow, B9 demotion rules) see plain Verilog
  and behave identically to the pre-B3B engine.
- Added three new arguments to `formal_equivalence_check`: `frontend`,
  `include_dirs`, `sv_defines`. Default `frontend="auto"` picks sv2v if
  installed, else yosys-native `-sv`.
- Added an explicit deny-list (interfaces, packages, modports, classes,
  foreach, streaming, unresolved `` `include ``) — refused with
  `status=ERROR` and an actionable message. These are the shapes that
  produce silent semantic loss on the current frontends (B3 audit
  R02 / R03 / R10 / R13) — exactly the shape of a false-EQUIVALENT
  failure.
- Added a STRONG_SV_FEATURES routing gate in
  `foundation/dialect_detector.py`. Weak indicators (`++`/`--` inside
  comment headers, `'0` literals) no longer misroute V2001 files through
  SV conversion. This was a regression discovered during B3B integration
  on picorv32.v.

### Why this keeps B9 dominant

The SV conversion path can produce structurally lossy V2001 (the B3A
audit's c12 interface smoking gun). The B9 contract holds nonetheless:

1. Conversion failure → `status=ERROR`. The engine never silently
   proceeds with unconverted SV.
2. Unsafe-construct detection → `status=ERROR` BEFORE any conversion.
   No lossy frontend is invoked.
3. When conversion succeeds, the converted V2001 enters the existing
   equiv + miter flow with **unchanged** decision logic: a successful
   `equiv_induct` is the only path to EQUIVALENT; a bare miter+SAT
   BMC pass remains UNDETERMINED regardless of frontend.

The `TestB3BB9ContractOnSVPath` unit test runs a deeply-divergent
sequential SV design at `bmc_depth=2` and confirms the engine does NOT
collapse to EQUIVALENT.

### B3B measurements (proof-backed)

Source: `runs/b3b_sv_integration/results/results.json`.

- **false_equivalent_rate = 0.0** across 7 safe-subset mutations + 1
  real-RTL mutation
- **unsafe_construct_detection_rate = 1.0** across 6 deny-list fixtures
- **170/170 unit tests pass** (140 pre-existing + 30 new under
  `TestB3B*`)
- **3/3 FSM real-RTL benchmarks** identity-EQUIVALENT
- **reproducibility = True** across 18 repeated runs
- **runtime_p95 = 2.82 s** at the 16-case scale

### B3B does NOT claim "full SystemVerilog support"

The honest claim is: **safe-subset SystemVerilog is product-ready**.
Production SV with packages / interfaces / modports is refused with
reason rather than silently elaborated. That is the deliberate
trade-off — the B9 contract in action.

Full SV (packages, interfaces, ibex-class modules) becomes available
in B3C, gated on a real sv2v installation. The B9 contract continues
to apply at the FEC stage regardless of frontend.

---

## B3C addendum — sv2v frontend bring-up

`sv2v` 0.0.13 was installed via `brew install sv2v`. The auto-frontend
selector now picks sv2v when present, and the unsafe deny-list is
split into two tiers:

- **HARD-unsafe** (refused on EVERY frontend, including sv2v):
  `class_decl`, `foreach_loop`, `streaming_op`, unresolved `\include`.
  These are non-synthesizable or carry semantic drift across frontends.
  They are the shape of false-EQUIVALENT failures regardless of
  lowering channel.

- **sv2v-required** (refused on yosys_sv; allowed via sv2v):
  `package_decl`, `package_import`, `interface_decl`, `modport_decl`.
  sv2v lowers them deterministically into V2001; yosys-native `-sv`
  silently flattens or fails to parse them (B3 audit R02/R03 — that
  is, the shape of a false-EQUIVALENT failure on the yosys-native
  path). sv2v is the only sound lowering channel for these
  constructs in the current engine.

### Why this is sound

The B9 contract is unchanged: bounded BMC success alone NEVER implies
forever-equivalence, and `equiv_induct` is still the only path to
EQUIVALENT. The B3C change is purely at the **frontend** layer:
sv2v's lowering is verified deterministic (byte-stable across two
runs on ibex_pkg+ibex_alu), and the FEC stage that runs on the
lowered V2001 is the same B9-audited primitive.

### B3C measurements (proof-backed)

Source: `runs/b3c_sv_production/results/results.json`.

- **false_equivalent_rate = 0.0** across 3 production-SV mutations,
  1 ibex_alu mutation, and 2 yosys-sv refusal cases
- **false_not_equivalent_rate = 0.0** across 3 production-SV identity
  runs + 2 ibex_alu identity runs (including real RTL)
- **unsafe_construct_detection_rate = 1.0** across 12 hard-unsafe
  fixture cells (4 fixtures × 3 frontends) + 2 yosys-sv refusal cases
- **178/178 unit tests pass** (170 pre-B3C + 9 new under
  `TestB3CSv2vFrontend`; 1 expected-skip when sv2v is installed)
- **5/5 integration tests pass** in
  `tests/integration/test_sv_real_rtl.py`
- **ibex_alu p95 runtime = 2.64 s** (target ≤ 90 s)
- **sv2v byte-determinism** confirmed on ibex_pkg + ibex_alu (the
  STOP-condition guard from the B3C brief)

### B3C claim boundary

- Supported via sv2v: packages, package imports, interfaces, modports,
  plus the full B3B safe subset.
- Refused on every frontend: classes, foreach, streaming operators,
  unresolved `\include`.
- Real-RTL coverage: ibex_alu.sv (1.4 kLoC) only. Larger ibex
  modules (id_stage, multdiv, core) and other production-SV
  features (clocking blocks, dynamic arrays, randomization,
  covergroups) are NOT in the supported set. They are deferred to
  B3D+.

The honest claim continues to be conservative. The B9 contract
remains dominant: bounded BMC alone is never sufficient for
EQUIVALENT, no matter which frontend ran the conversion.

## B3D — Real RTL Benchmark Expansion + Soundness Gate (2026-05-12)

B3D extends the B3C real-RTL spot-check (one ALU mutation on
`ibex_alu`) into an 8-module / 12-mutation reproducible benchmark
harness. It is an evidence-gathering step on top of the B9-anchored
engine, not a new engine.

### What changed (and did NOT change)

- No engine source files were modified. `shared/formal_equivalence.py`,
  `foundation/sv_converter.py`, `foundation/dialect_detector.py`, and
  the unit / integration test files locked in by B3C are byte-identical
  after B3D.
- B3D adds: 5 new fixtures under `tests/fixtures/sv_real_rtl_benchmark/`,
  one new pytest module (`tests/integration/test_sv_real_rtl_benchmark.py`),
  one new run directory (`runs/b3d_real_rtl_benchmark/`), and a new
  doc (`docs/SYSTEMVERILOG_SUPPORT.md`).
- The B9 contract is unchanged: bounded BMC success alone never implies
  forever-equivalence, and `equiv_induct` is still the only path to
  EQUIVALENT.

### B3D measurements (proof-backed)

Source: `runs/b3d_real_rtl_benchmark/results/results.json`.

- **false_equivalent_count = 0** across 12 behavior-changing mutations
  on 8 modules — both reproducibility passes.
- **identity_soundness_violated_count = 0** — no identity returned
  NOT_EQUIVALENT.
- **mutation_families_covered = 10**: assignment_target_flip,
  bit_slice_flip, branch_condition_flip, case_arm_swap, comparison_flip,
  constant_flip, enable_signal_flip, operator_flip,
  reset_polarity_flip, state_transition_flip.
- **reproducible = True**: digest `3de14b25fcd835ee` matches across two
  back-to-back passes.
- **runtime_p95_seconds = 37.58** (target ≤ 90 s).
- **205 / 205 tests pass** (1 expected-skip — the pre-existing B3C
  "sv2v absent" guard).
- **B3C regression preserved**: `runs/b3c_sv_production/run_eval.py`
  still reports `false_equivalent_rate = 0.0` and
  `ibex_alu_runtime_p95_ok = True` after the B3D changes.

### What the B3D run does NOT prove

- A larger (5–10×) cohort. Twelve mutations is a soundness floor, not a
  statistical guarantee. A 0-false-equivalent rate at this scale is
  necessary but not sufficient.
- Soundness on SV constructs outside the cohort. Classes, foreach,
  streaming concatenation, clocking blocks, covergroups, randomization,
  and dynamic arrays remain refused on every frontend (B3C deny-list),
  but B3D does not add new positive support for them.
- Multi-module / hierarchical equivalence — every module is checked
  in isolation. Deferred to B5+.

### B3D claim boundary

Allowed:

> TapeOut AI has a reproducible real-RTL benchmark harness for the
> formal equivalence engine across a bounded set of RTL/SystemVerilog
> modules. Across the tested identity and mutation cohort, the system
> preserved a 0.0 false-equivalent rate and fails closed to
> UNDETERMINED or ERROR when confidence is insufficient.

Disallowed:

> TapeOut AI fully supports production SystemVerilog.

This claim is NOT supported by B3D evidence and must not be made.
The B9 contract continues to dominate: a degraded frontend, a timeout,
a missing dependency, or any semantically uncertain situation yields
UNDETERMINED or ERROR — never EQUIVALENT.

## B9-followup-2 — strict wall-clock budget enforcement (2026-05-12)

**Date.** 2026-05-12. **Author.** Claude Opus 4.7 (1M context).
**Run dir.** [runs/b9_followup_2_strict_timeout/](../runs/b9_followup_2_strict_timeout/).
**Full report.** [runs/b9_followup_2_strict_timeout/RESULTS.md](../runs/b9_followup_2_strict_timeout/RESULTS.md).

### What changed

| File | Change |
|---|---|
| [shared/formal_equivalence.py](../shared/formal_equivalence.py) | Auto-mode branch (the B5/B9 decision matrix). Before invoking `_run_miter_flow` for the cross-check, compute `elapsed = time.time() - t0` and `remaining = timeout_seconds - elapsed`. If `remaining <= 0`, return `FECResult(status=UNDETERMINED, method=COMBINED, message="Wall-clock budget timeout_seconds=Ns exhausted after equiv_flow (Es elapsed); skipped miter+SAT cross-check to honour the budget. Treating as UNDETERMINED — bounded BMC success alone is never a forever-equivalence proof (B9). Original equiv verdict: <V>.")` — never EQUIVALENT. Otherwise pass `max(1, int(remaining))` to `_run_miter_flow` instead of the full `timeout_seconds`. **One bounded edit** to `formal_equivalence_check`; no helper extracted, no other branch touched. |
| [tests/unit/test_formal_equivalence.py](../tests/unit/test_formal_equivalence.py) | New `TestB9Followup2StrictTimeoutEnforcement` (3 tests). `test_wall_clock_does_not_overrun_budget` patches `_run_yosys_script` so each Yosys call sleeps for `min(timeout_seconds, SLOW)` and asserts wall-clock ≤ `timeout_seconds + 1 s`. `test_miter_cross_check_does_not_get_fresh_budget` inspects the timeout values passed to Yosys and asserts the miter call is either skipped or invoked with a strictly smaller budget. `test_budget_exhaustion_never_returns_equivalent` pins down the B9 invariant under budget exhaustion. |
| [runs/b9_followup_2_strict_timeout/](../runs/b9_followup_2_strict_timeout/) | New task dir: skeleton + deterministic mock reproducer + targeted picorv32_regs__B re-runner + FSM mini cohort + cross-reference to the B3D real-RTL cohort + RESULTS.md + claim_boundaries.md. |

### Soundness contract preserved

Two evidence points:

1. **The new code path is a demote-to-UNDETERMINED branch.** It can
   never promote miter+SAT BMC to EQUIVALENT — when invoked, it
   returns `FECStatus.UNDETERMINED`. Existing B9 demotions
   (`equiv UNDETERMINED + miter EQUIVALENT`,
   `equiv ERROR + miter EQUIVALENT`,
   `equiv NOT_EQ + miter EQUIVALENT`) are unchanged. The miter call
   itself receives a *smaller* timeout, so the worst case for the miter
   result is a Yosys subprocess.TimeoutExpired → parsed as UNDETERMINED.
2. **Empirical:** `false_equivalent_rate = 0` across 24 real-RTL FEC
   invocations (`picorv32_regs__B` rep ×2 + FSM mini cohort 7 cases +
   B3D 8-module × 12-mutation × 2-pass cohort), plus the full
   B9 unit-test suite (`TestB9MiterBmcDoesNotImplyForeverEquivalence`
   and `TestB9DepthBudgetSoundnessInvariant`) still green.

### Numbers

From [runs/b9_followup_2_strict_timeout/results/results.json](../runs/b9_followup_2_strict_timeout/results/results.json):

| Cohort | budget (s) | wall-clock | false_eq | verdict_stable | notes |
|---|---:|---:|---:|---|---|
| mock reproducer (pre-fix) | 2 | 4.19 | 0 | n/a | both Yosys calls received full 2 s |
| mock reproducer (post-fix) | 2 | 2.17 | 0 | n/a | miter skipped; budget value in message |
| `picorv32_regs__B` rep 1 | 120 | 119.11 | 0 | yes | UNDETERMINED; "timeout_seconds=120s" in message |
| `picorv32_regs__B` rep 2 | 120 | 119.34 | 0 | yes | UNDETERMINED; same message shape |
| FSM mini cohort (7 cases) | 30 | ≤ 0.86 | 0 | yes | all within budget |
| B3D real-RTL cohort × 2 passes | per-module | p95 27.77 | 0 | byte-identical digest | unchanged from pre-fix |

Full unit suite: **181 passed, 1 skipped** in 12.67 s (178 pre-existing
+ 3 new B9-followup-2 tests).

### Boundary

- The fix only retargets the auto-mode budget. `method="equiv"` and
  `method="miter"` invoked directly were never the source of the 2×
  overshoot (single Yosys subprocess call each).
- `picorv32_regs__B` remains `UNDETERMINED` — closing it to
  `EQUIVALENT` is a B7-class memory-abstraction problem, deferred to
  the next prompt
  [runs/b9_followup_2_strict_timeout/prompts/next_prompt.md](../runs/b9_followup_2_strict_timeout/prompts/next_prompt.md).
- A future third FEC flow added under `method="auto"` must share the
  same `remaining` budget computation. Today there are exactly two
  flows; adding a third without inheriting this guard would reintroduce
  the overshoot for that path.

### Blocker status after B9-followup-2

| Code | Blocker | Status |
|---|---|---|
| ~~B4~~ | `` `define `` / macro plumbing | **B4 fixed** |
| ~~B6~~ | Multi-module file: caller-driven module-pair selection | **B6 fixed** |
| ~~B3A/B/C/D~~ | SystemVerilog audit + integration + sv2v + benchmark | **B3 fixed (through B3D)** |
| ~~B9-followup-2~~ | Strict wall-clock budget enforcement | **B9-followup-2 fixed** (this section) |
| B7 | Memory abstraction (`picorv32_regs__B` closure) | Open — next |
| B8 | Full-CPU scale | Open (gated on B6/B7) |
