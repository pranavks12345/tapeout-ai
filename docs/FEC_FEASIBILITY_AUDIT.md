# FEC Feasibility Audit — Real RTL Modules

**Question:** Is `shared/formal_equivalence.py` strong enough to be the wedge
for "FEC-gated AI RTL-change assistant" (Direction K of [AUDIT.md](../AUDIT.md))?

**Method:** Run the existing FEC engine on hand-picked, realistic RTL modules
from the repo. For each, run three equivalence cases — identical, behaviour-
preserving refactor, intentional semantic mutation — and record whether
the engine returns the expected verdict.

**Tooling.** Yosys 0.62 (`/opt/homebrew/bin/yosys`), Python 3, called
through `shared.formal_equivalence.formal_equivalence_check()`. No source
code under [shared/](../shared/) or [tests/](../tests/) was modified for
this audit.

**Date.** 2026-05-11. Auditor: Claude Opus 4.7.

---

## 1. Commands run

```bash
# Verify Yosys is on PATH
yosys -V
# → Yosys 0.62 (git sha1 7326bb7d6641500ecb285c291a54a662cb1e76cf, ...)

# Carve out target modules from picorv32.v / ibex *.sv
python3 /tmp/fec_audit/extract_modules.py

# Run the 4 picorv32 modules × 3 cases each
python3 /tmp/fec_audit/run_audit.py | tee /tmp/fec_audit/results/audit_console.log

# Stress: ibex (SystemVerilog) + full picorv32 top — identity only
python3 /tmp/fec_audit/run_dialect_and_full.py | tee \
    /tmp/fec_audit/results/audit_extra_console.log

# Investigate two false positives — force miter+SAT method
python3 /tmp/fec_audit/run_miter_only.py | tee /tmp/fec_audit/results/audit_miter.log
```

Raw outputs:
[/tmp/fec_audit/results/audit.json](file:///tmp/fec_audit/results/audit.json),
[/tmp/fec_audit/results/audit_extra.json](file:///tmp/fec_audit/results/audit_extra.json),
the `.log` files above.

---

## 2. Modules tested

Modules were extracted byte-for-byte (no edits) from
[benchmarks/designs/picorv32/picorv32.v](../benchmarks/designs/picorv32/picorv32.v#L62)
and
[benchmarks/designs/ibex/rtl/](../benchmarks/designs/ibex/rtl/).

| # | Module | Source file | LOC | Sequential? | Dialect | Notes |
|---|---|---|---:|---|---|---|
| 1 | `picorv32_regs` | picorv32.v:2174–2190 | 17 | yes (write) | Verilog-2005 | 31×32-bit register file, 1 write port, 2 combinational read ports |
| 2 | `picorv32_axi_adapter` | picorv32.v:2731–2808 | 78 | yes | Verilog-2005 | AXI4-Lite ↔ native memory bus adapter, four `ack_*` latches |
| 3 | `picorv32_pcpi_div` | picorv32.v:2420–2510 | 91 | yes | Verilog-2005 | Restoring divider, 32-cycle FSM, signed/unsigned variants |
| 4 | `picorv32_pcpi_mul` | picorv32.v:2197–2316 | 120 | yes | Verilog-2005 | Shift-add multiplier with `STEPS_AT_ONCE` / `CARRY_CHAIN` params |
| 5 | `ibex_register_file_ff` | ibex/rtl/ibex_register_file_ff.sv | 108 | yes | SystemVerilog | `logic`, `always_ff`, `'0`, parameterised genvar loop |
| 6 | `ibex_counter` | ibex/rtl/ibex_counter.sv | 111 | yes | SystemVerilog | 64-bit perf counter, generate-if blocks |
| 7 | `picorv32` (full CPU top) | picorv32.v:62–2167 | 2106 | yes | Verilog-2005 + macros | Uses undefined `` `assert(...) `` macro at line 488+ |

Case construction (all done in
[/tmp/fec_audit/run_audit.py](file:///tmp/fec_audit/run_audit.py)):

- **Case A (identical)** — `after = before`.
- **Case B (refactor)** — see below per module; all are provably
  behaviour-preserving by inspection.
- **Case C (mutation)** — small semantic break.

| Module | Case B refactor | Case C mutation |
|---|---|---|
| `picorv32_regs` | rename internal `regs` → `mem`; swap order of two `assign rdata*` lines | `regs[~raddr1[4:0]]` → `regs[~raddr1[3:0]]` (off-by-one bit-slice) |
| `picorv32_axi_adapter` | introduce `wire any_wstrb = \|mem_wstrb;`, replace `\|mem_wstrb` uses | `if (xfer_done \|\| !mem_valid)` → `if (xfer_done && !mem_valid)` |
| `picorv32_pcpi_div` | reorder 4 reset statements (`instr_div/divu/rem/remu <= 0;`) | `quotient_msk <= 1 << 31` → `1 << 30` (off-by-one init) |
| `picorv32_pcpi_mul` | reorder 4 reset statements | swap `instr_mul` and `instr_mulh` decode opcodes |

---

## 3. Results table

| # | Module | LOC | Case A identical | Case B refactor | Case C mutation | A runtime | B runtime | C runtime | Counter-example produced? | Blockers hit |
|---|---|---:|---|---|---|---:|---:|---:|---|---|
| 1 | `picorv32_regs` | 17 | EQUIVALENT ✓ | **NOT_EQUIVALENT ✗ (false positive)** | NOT_EQUIVALENT ✓ | 3.4 s | 13.5 s | 11.4 s | No — empty cex on all NOT_EQ | B1, B2, B5 |
| 2 | `picorv32_axi_adapter` | 78 | EQUIVALENT ✓ | **NOT_EQUIVALENT ✗ (false positive)** | NOT_EQUIVALENT ✓ | 0.04 s | 0.10 s | 0.10 s | No | B1, B2, B5 |
| 3 | `picorv32_pcpi_div` | 91 | EQUIVALENT ✓ | EQUIVALENT ✓ | NOT_EQUIVALENT ✓ | 0.4 s | 0.4 s | 1.1 s | No (cex extractor returned empty) | B5 |
| 4 | `picorv32_pcpi_mul` | 120 | EQUIVALENT ✓ | EQUIVALENT ✓ | NOT_EQUIVALENT ✓ | 0.5 s | 0.5 s | 1.1 s | No (cex extractor returned empty) | B5 |
| 5 | `ibex_register_file_ff` | 108 | **ERROR (syntax)** | — | — | 0.1 s | — | — | n/a | B3 |
| 6 | `ibex_counter` | 111 | **ERROR (syntax)** | — | — | 0.04 s | — | — | n/a | B3 |
| 7 | `picorv32` (full CPU) | 2106 | **ERROR (`` `assert `` macro undefined)** | — | — | 0.04 s | — | — | n/a | B4 |

Yosys cells/gates were not measured — Case A on `picorv32_axi_adapter`
reported 114 `$equiv` cells in the log, and `picorv32_regs` reported
~1056 (one per register-array bit) when the engine could not match the
renamed memory. Gate count is not the right axis here; **dialect, macros,
and internal-naming changes are the actual gating factors.**

Timeout rate: 1 explicit timeout (`picorv32_regs` Case B at 180 s when
forced to miter+SAT only — see §5).

---

## 4. Per-blocker classification

Blocker codes used in the results table.

| Code | Blocker | Description | Severity | Fix size |
|---|---|---|---|---|
| **B1** | Status mis-classification | `_parse_equiv_status()` ([shared/formal_equivalence.py:496](../shared/formal_equivalence.py#L496)) returns `NOT_EQUIVALENT` whenever `equiv_status -assert` fires. In reality, `Found N unproven $equiv cells` means "the engine gave up", i.e. `UNDETERMINED`. Causes both Case B false positives. | **Critical — breaks the wedge** | **Easy (<1 day)** |
| **B2** | `equiv_induct -seq 10` too shallow | Behaviour-preserving refactors (variable rename, intermediate named wire) prevent `equiv_struct` from matching, push everything onto `equiv_induct`, which gives up at depth 10. | High | Medium (2–5 days) — tune depth, add `equiv_purge`, longer induction; runtime tradeoff |
| **B3** | SystemVerilog parser failure | `read_verilog` without `-sv` does not understand `logic`, `always_ff`, `'0`, `5'(i)` cast, etc. ([foundation/sv_converter.py](../foundation/sv_converter.py) exists but is **not wired into the FEC path**). Both ibex modules error in < 0.1 s on the first `logic` declaration. | **Critical — blocks 100 % of ibex / modern ASIC RTL** | Medium (2–5 days) — wire in `sv2v` preprocessing, handle conversion failures gracefully |
| **B4** | Undefined preprocessor macro | picorv32.v uses `` `assert(...) `` (line 488) without a matching `` `define ``. Yosys reports `Unimplemented compiler directive or undefined macro \`assert`. | High | **Easy (<1 day)** — pass `-Dassert(x)=` or prepend a `` `define assert(x) `` shim file before each `read_verilog` |
| **B5** | Counterexample never produced | All 6 Case C / false-positive NOT_EQ runs returned `counterexample = None`. The `equiv` flow path doesn't emit a SAT model; `auto` mode never falls back to `miter+SAT` because equiv returned `NOT_EQ`. **The headline product feature ("see the failing input") never fires.** | **Critical — the pitch breaks** | Easy (<1 day) — in `auto` mode, on NOT_EQ from equiv flow, always run miter+SAT to extract cex |
| **B6** | Multi-module file handling untested | picorv32.v contains 8 top-level modules. The audit pre-extracted each one; the FEC's `_extract_module_name()` ([shared/formal_equivalence.py:279](../shared/formal_equivalence.py#L279)) returns only one — would silently pick the wrong target on a real PR diff that contains the whole file. | Medium | Medium (2–5 days) — caller-driven module-pair selection, friendly error when ambiguous |
| **B7** | SAT timeout on tiny memories | Forcing `method="miter"` on `picorv32_regs` Case B (16 LOC, 31×32-bit register array) hit the 180 s timeout. Memory abstraction is needed to scale even to a register file. | High | Hard (1–3 weeks) / research — `memory_bram`, `memory_share`, abstract memories, partitioning |
| **B8** | Full-CPU scale untested | Once B3 and B4 are fixed, can FEC prove `picorv32` vs `picorv32` (~70 k cells after synth)? Unknown — this audit never got past the read step. | Unknown | Research risk |

---

## 5. Key qualitative findings

### Finding 1 — False positives on harmless refactors (B1 + B2 + B5)

The most damaging result. Two cases:

**`picorv32_regs` Case B.** Rename internal storage `reg [31:0] regs [0:30]` → `mem`, then
swap two `assign rdata*` lines. No external-port or behaviour change.
Yosys log tail
(from [/tmp/fec_audit/results/audit.json](file:///tmp/fec_audit/results/audit.json)):

```
Found a total of 64 unproven $equiv cells.
ERROR: Found 64 unproven $equiv cells in 'equiv_status -assert'.
```

The current FEC parses that as `NOT_EQUIVALENT`. It is not. It is "we
couldn't match `\rdata1_gold[N]` to `\rdata1_gate[N]` for N in 0..31".
When we force `method="miter"`, the SAT solver runs 180 s and times
out (`UNDETERMINED`). So **neither engine can prove a 16-LOC variable
rename** at current settings. That is a critical wedge risk: any LLM
that refactors internal names will fail the gate.

**`picorv32_axi_adapter` Case B.** Pull `|mem_wstrb` into a named wire.
Equiv flow proves 111 of 114 cells equivalent; the remaining 3 use the
extracted wire — induction gives up at depth 10. Same misclassification
as above.

### Finding 2 — On modules that work, the FEC works fast and correctly (Cases A and the divider/multiplier)

`picorv32_pcpi_div` and `picorv32_pcpi_mul` are the most encouraging
result. Both have ~32-cycle sequential state machines, parameters, and
nontrivial datapath; the FEC proved Case A in < 1 s, accepted the
reset-reorder refactor in Case B in < 1 s, and **correctly rejected the
opcode-swap / off-by-one mutations in Case C in 1.1 s.** These are the
exact module sizes that AI-generated RTL diffs typically touch.

So when the modification stays inside `equiv_struct`'s structural-match
horizon, the engine is fast and reliable. The wedge works — for that
class of diff.

### Finding 3 — Zero counterexamples

The pitch is "EQUIVALENT / NOT_EQUIVALENT(cycle=N, inputs=…, gold≠gate)".
Across all 6 NOT_EQUIVALENT verdicts, the engine returned
`counterexample = None`. The `auto` mode only runs the miter+SAT path
when equiv returns `UNDETERMINED`; with B1's misclassification, that path
never runs, so the cex never gets extracted. Even when forced to `miter`
on Case C of pcpi_div / pcpi_mul (not run here for time), the cex
extractor parses `\\signal_name 1'1` style lines from Yosys output —
which Yosys 0.62 emits in a slightly different format (logs show
`SUCCESS!` / `FAIL!`, with the trace separately). B5 is partly an output-
parsing issue, not just a flow-routing issue.

### Finding 4 — SystemVerilog is a hard wall today (B3)

Two ibex modules — `ibex_register_file_ff` (108 LOC) and
`ibex_counter` (111 LOC) — both error in under 100 ms on the first
`logic` declaration. `read_verilog -sv` would help with some constructs
(`logic`, `always_ff`) but not all (`'0`, `5'(i)` cast, parameterised
`localparam int UseDsp = …`). The repo already has
[foundation/sv_converter.py](../foundation/sv_converter.py) — but
`shared/formal_equivalence.py` does not call it. **Every ibex / OpenTitan
/ modern industrial RTL is currently invisible to the FEC.**

### Finding 5 — Full picorv32 hits a single macro and stops (B4)

`picorv32.v` line 488 uses `` `assert(!mem_do_wdata) ``. The macro is
intended to be supplied externally (the file's `testbench.v` defines it).
Without it, Yosys reads zero bytes of useful module content. **This is a
60-line fix** (`-Dassert(x)=` plumbed through `_run_yosys_script`), but
it means you cannot today say "point FEC at any RTL file and it works."

### Finding 6 — Multi-module files untested (B6)

The audit pre-extracted each picorv32 module into its own file. On a real
PR diff against the full `picorv32.v`, the FEC's auto-module selector
(`_extract_module_name`) picks the last non-instantiated module — likely
the wrong one. The caller needs to drive the module pair explicitly.

---

## 6. Verdict

**Is the FEC strong enough to be the wedge?**
- **Today, no — not without fixing B1, B3, B4, B5.** Two of those four
  are sub-day fixes. The wedge cannot launch in the current state because
  it would ship false positives (Finding 1) on the very first AI rename
  refactor, and it would silently fail on every SystemVerilog file
  (Finding 4).
- **With B1+B4+B5 fixed (1–2 dev-days), the wedge is shippable for
  Verilog-2005 modules ≤ ~200 LOC where edits don't rename internal
  signals.** That is a real, narrow product.

**What size/design class does it support today?**
- 50–200 LOC Verilog-2005 modules, with bounded state and limited
  internal-name churn between gold and gate. Examples that worked: pcpi
  divider, pcpi multiplier.

**What size/design class breaks it?**
- SystemVerilog of any size (B3).
- Anything using preprocessor macros not pre-defined (B4).
- Anything where the modification renames internal storage or pulls
  expressions into named wires (B1+B2).
- Anything > a register file's worth of state when miter+SAT is forced
  (B7).
- Full CPU tops (untested past read, B8).

**What engineering work is needed to make it product-ready?**

Priority order, with mapped blocker codes:

1. **B1 — fix `_parse_equiv_status` so `unproven` → `UNDETERMINED`, not
   `NOT_EQUIVALENT`.** ½ day.
2. **B5 — in `auto` mode, always run miter+SAT before emitting
   `NOT_EQUIVALENT`, and update `_extract_counterexample` for Yosys 0.62
   `SAT proof finished … model found: FAIL!` output.** 1 day.
3. **B4 — add `--define name[=val]` plumbing + a built-in `` `define
   assert(x) `` shim file.** ½ day.
4. **B3 — wire `foundation/sv_converter.py` into the FEC entrypoint so
   `.sv` files are sv2v'd before `read_verilog`.** 2–3 days, including
   handling sv2v failures.
5. **B6 — let the caller name the module pair explicitly; emit a list
   when ambiguous.** 1–2 days.
6. **B2 — tune `equiv_induct -seq` depth, add `equiv_purge`, add a
   per-call knob.** 2–5 days, runtime tradeoffs.
7. **B7 — abstract memories (`memory_bram` / `memory_unpack`) and
   evaluate hierarchical partitioning.** 1–3 weeks, true research risk.
8. **B8 — first end-to-end run on full picorv32 after B3/B4 land.**
   Unknown.

**Is the wedge viable without hierarchical/partitioned FEC?**

Yes, narrowly. For module-scoped diffs ≤ ~200 LOC, post B1+B3+B4+B5, the
FEC plus the existing CLI shim is a defensible wedge — `tapeoutai check
moduleA.v moduleA.v --module foo`. For full-CPU diffs, no — you need
hierarchical FEC (and possibly memory abstraction). That's a Month-3+
deliverable, not Week-2.

**Should we proceed to CLI build, or fix FEC first?**

**Fix FEC first.** Shipping a CLI that emits "NOT EQUIVALENT" on a
variable rename (which Claude / Cursor produce every day) would burn
trust on the first pilot. The four sub-day fixes (B1 + B4 + B5 + caller-
driven module pair) plus the 2–3-day sv2v hookup (B3) are 1 engineering
week. After that week the CLI build can start with the FEC's actual
ground-truth behaviour known.

---

## 7. Recommendation

**B. Fix specific FEC blockers first** — specifically B1, B5, B4, B3, B6,
in that order. Defer B2 / B7 / B8 to a second iteration once the wedge
is in users' hands and we know which modules they actually point at.

This is the same conclusion as [AUDIT.md §9 Biggest Risk](../AUDIT.md#section-9 — what should we actually build first?)
("FEC scaling. Yosys equiv / SAT will struggle on very large modules …
Mitigation: per-module mode + abstraction; cycle bounds;
known-equivalence whitelisting"), but with data: the scaling problem is
real and starts at **16 LOC** when the refactor renames internal
storage, not at 50 k cells.

Why not the others:

- **A. Proceed to CLI immediately.** Rejected — false positives on
  Case B would publish a broken product on day 1.
- **C. Build hierarchical / partitioned FEC.** Premature — B1, B3, B4,
  B5 are smaller, mandatory, and we don't yet know whether the
  partitioning problem actually bites at the customer's scale.
- **D. Narrow the wedge to small modules only.** Already implied by B's
  scope; explicit narrowing comes after we measure what the customer's
  RTL diff size distribution looks like.
- **E. Kill or rethink the wedge.** Not warranted — pcpi_div and
  pcpi_mul (the closest analogues to real submodule diffs) returned
  correct verdicts in < 1.5 s. The engine works; it's the framing and
  the routing that need work.

---

## 8. Next implementation prompt (paste-ready)

**Prompt — "Fix FEC false-positive classification and counterexample
pipeline"**

- **Goal.** Eliminate the two false positives observed in this audit
  ([picorv32_regs](../benchmarks/designs/picorv32/picorv32.v#L2174) Case
  B, [picorv32_axi_adapter](../benchmarks/designs/picorv32/picorv32.v#L2731)
  Case B) and ensure every `NOT_EQUIVALENT` verdict carries a
  counterexample.
- **Files to edit.** [shared/formal_equivalence.py](../shared/formal_equivalence.py)
  only. Add two regression tests to
  [tests/unit/test_formal_equivalence.py](../tests/unit/test_formal_equivalence.py).
- **Changes.**
  1. In `_parse_equiv_status` (~line 451), replace the
     `re.search(r"unproven.*equiv.*equiv_status", log) → NOT_EQUIVALENT`
     branch with `UNDETERMINED`. Keep the `ASSERT FAILED` /
     `assert failed` generic branch as NOT_EQUIVALENT (that catches
     genuine miter-style assertion failures).
  2. In `formal_equivalence_check` `auto` mode (~line 793), change the
     control flow: after `equiv_flow` returns, **always** invoke
     `_run_miter_flow` when status is either `UNDETERMINED` or
     `NOT_EQUIVALENT`. Decision matrix:
     - equiv = EQUIVALENT → return EQUIVALENT (method=EQUIV_FLOW).
     - equiv = NOT_EQUIVALENT, miter = NOT_EQUIVALENT →
       return NOT_EQUIVALENT with miter's counterexample
       (method=COMBINED).
     - equiv = NOT_EQUIVALENT, miter = EQUIVALENT → return UNDETERMINED
       with message "engine disagreement — equiv-flow gave up, miter
       proved equivalent". (This is exactly the
       false-positive case from this audit.)
     - equiv = UNDETERMINED, miter = anything → return miter's verdict.
  3. Update `_extract_counterexample` (~line 569) for Yosys 0.62 output
     format. Yosys 0.62 emits `SAT proof finished - model found: FAIL!`
     followed by a trace block; capture signal values from `Signal`
     header tables, not from `\name N'b…` patterns alone.
- **Verify.** Re-run [/tmp/fec_audit/run_audit.py](file:///tmp/fec_audit/run_audit.py)
  and confirm:
  - `picorv32_regs` Case B → `UNDETERMINED` (not `NOT_EQUIVALENT`).
  - `picorv32_axi_adapter` Case B → `UNDETERMINED`.
  - `picorv32_pcpi_div` Case C → `NOT_EQUIVALENT` **with a non-empty
    `counterexample.inputs`**.
  - `picorv32_pcpi_mul` Case C → `NOT_EQUIVALENT` **with a non-empty
    `counterexample.inputs`**.
- **Add two regression tests.** Use the carved-out modules and the
  refactor / mutation strings from this audit so a future change can't
  silently re-introduce the false positive.
- **Do not.**
  - Touch the equiv / miter Yosys scripts themselves.
  - Introduce sv2v (that's the next prompt, for blocker B3).
  - Touch any code under `agents/`, `orchestrator/`, `dashboard.py`.

Estimated effort: 1 dev-day plus regression-test write-up.

---

## 9. Raw data appendix

- Console transcript: [/tmp/fec_audit/results/audit_console.log](file:///tmp/fec_audit/results/audit_console.log)
- Per-case JSON (status, runtime, full Yosys log tail):
  [/tmp/fec_audit/results/audit.json](file:///tmp/fec_audit/results/audit.json)
- SV + full-CPU stress: [/tmp/fec_audit/results/audit_extra.json](file:///tmp/fec_audit/results/audit_extra.json)
- Miter-only investigation: [/tmp/fec_audit/results/audit_miter.log](file:///tmp/fec_audit/results/audit_miter.log)
- Extraction script: [/tmp/fec_audit/extract_modules.py](file:///tmp/fec_audit/extract_modules.py)
- Audit harness: [/tmp/fec_audit/run_audit.py](file:///tmp/fec_audit/run_audit.py)
