# B3 SystemVerilog / sv2v Capability Audit

Scope: audit and verification only. Owner: B3A.
Evidence: `runs/b3_sv_audit/` — all numbers in this doc are traceable
to a checked-in run log (CLAUDE.md §4 hard rule).

---

## 1. Why this audit exists

CLAUDE.md §3 lists B3 (SystemVerilog / sv2v) as the fourth priority,
behind FEC soundness, macros, and module selection. The repo has both
SV-detection and sv2v-wrapper code in `foundation/`, and the audit
question was: *what actually works today, and what is scaffolding?*

The audit answer is: **the FEC engine has zero SV awareness, the
existing SV scaffolding is wired only to pre-pivot orchestrator code,
and the `sv2v` binary the scaffolding depends on is not installed.**

This document records what was checked, what was found, and what the
B9 soundness contract is doing for us today.

## 2. Existing code inspection

| Module | Lines | Purpose | Wired into FEC? |
| ------ | -----:| ------- | --------------- |
| `foundation/dialect_detector.py` | 167 | Content-based SV vs V2001 classifier. 25 SV-only feature patterns. `detect_dialect(text)` and `detect_dialect_file(path)`. | No |
| `foundation/sv_converter.py` | 191 | Wraps `sv2v` binary via subprocess; sha256-keyed cache; `convert_sv_to_v(path)`, `convert_files_if_needed(paths)`. Returns ERROR when sv2v absent. | No |
| `foundation/foundation_orchestrator.py:150–215` | — | Calls `convert_files_if_needed` before Pyverilog parse; raises with feature list if AST is empty. | Pipeline only (pre-pivot) |
| `foundation/foundation_orchestrator.py:332–337` | — | Same conversion before FSM regex extraction. | Pipeline only (pre-pivot) |
| `benchmarks/run_10_fsms_full.py:46` | — | Picks `.v` or `.sv` files; relies on the orchestrator to convert. | Pipeline only |
| `shared/formal_equivalence.py` | 1611 | Product FEC API. Reads RTL via `yosys read_verilog` (no `-sv`). | — |

Decision rule of the dialect detector: any SV-only feature found ⇒
SYSTEMVERILOG; otherwise if `module` keyword present ⇒ VERILOG_2001;
else UNKNOWN. File extension is recorded but does not drive
classification. This is the correct content-first approach.

Decision rule of the converter shim: try `sv2v <path>`; on success
write a temp `.v`, cache by sha256; on failure return an explicit
`ConversionResult(success=False, error=...)`. `convert_files_if_needed`
falls back to the **original** SV file on failure — at which point the
downstream parser fails. There is **no fallback to yosys-native -sv**.

## 3. Toolchain audit

(`runs/b3_sv_audit/artifacts/toolchain_availability.csv`)

| Tool | Installed? | Path / version |
| ---- | ---------- | -------------- |
| yosys | yes | `/opt/homebrew/bin/yosys` — Yosys 0.62 (git 7326bb7d) |
| sv2v | **no** | — |
| yosys-slang | no | no plugin in `/opt/homebrew/share/yosys/plugins/` |
| slang | no | — |
| surelog | no | — |
| uhdm | no | — |
| verific | partial | `verific` command exists in Yosys; full library not bundled in this open build |

Yosys 0.62 `read_verilog`:
- `-sv` enables "a small subset of SystemVerilog"
- `-sv -formal` accepts `assert/assume/cover` statements
- no `-Idir` / `+incdir` support equivalent to sv2v's `--incdir`
- no `package`/`import` support

## 4. Construct compatibility matrix

Methodology: 12 hand-written SV snippets (≤30 LoC each, all
synthesizable) covering the constructs listed in the task brief. Each
snippet processed by Yosys in three modes: V2001 (`read_verilog`),
SV (`read_verilog -sv`), SV+formal (`read_verilog -sv -formal`).
Result: PASS / PARSE_FAIL / SYNTH_FAIL.

Full data: `runs/b3_sv_audit/artifacts/construct_matrix.csv`. Summary:

| Construct | V2001 | -sv | -sv -formal |
| --------- | ----- | --- | ----------- |
| logic | PARSE_FAIL | PASS | PASS |
| always_comb | PARSE_FAIL | PASS | PASS |
| always_ff | PARSE_FAIL | PASS | PASS |
| typedef enum | PARSE_FAIL | PASS | PASS |
| packed struct | PARSE_FAIL | PASS | PASS |
| localparam (SV form) | PARSE_FAIL | PASS | PASS |
| generate | PARSE_FAIL | PASS | PASS |
| unique case | PARSE_FAIL | PASS | PASS |
| assert | PARSE_FAIL | PASS¹ | PASS |
| multidim array | PARSE_FAIL | PASS | PASS |
| **package + import** | PARSE_FAIL | **PARSE_FAIL** | **PARSE_FAIL** |
| **interface / modport** | PARSE_FAIL | PASS² | PASS² |

¹ Parses but the `assert(...)` is silently dropped without `-formal`.
² Parses but **silently mis-elaborates** — `bus_if` becomes an empty
module and `\b.data`/`\b.valid` become unconnected per-instance wires.
Verified by reading the `write_verilog` output (see
`runs/b3_sv_audit/run_yosys_sv_converter.py` and the per-construct
log).

This c12 result is the most important semantic finding in this audit.
"Parses successfully" and "soundly elaborated" are not the same thing.

## 5. FEC end-to-end on SV (the product question)

`runs/b3_sv_audit/run_fec_tests.py` calls `formal_equivalence_check()`
on each of the 12 audit snippets:

- 12/12 identical-run results: **ERROR** (parser rejects `logic` on
  line 2 of every snippet).
- 12/12 mutation-run results: **ERROR**.
- 0/12 false EQUIVALENT (because no EQUIVALENT was issued at all).

Data: `runs/b3_sv_audit/results/fec_sv_results.json`.

The error messages all point to `/tmp/fec_*/gold.v:2` `unexpected
TOK_ID`. The FEC engine writes RTL to plain `.v` files and calls
`yosys read_verilog` without `-sv`. There is no path from a user SV
input to a FEC verdict today.

## 6. Yosys-native as a degraded converter

`runs/b3_sv_audit/run_yosys_sv_converter.py` pipes each SV snippet
through `yosys -p 'read_verilog -sv X; proc; opt_clean; write_verilog
-noattr Y'` and feeds the resulting `Y` back to
`formal_equivalence_check()` with identical gold==gate:

| Outcome | Count |
| ------- | ----- |
| convert ok | 11/12 |
| convert fail | c11 (package) |
| FEC EQUIVALENT after convert | 10/12 |
| FEC ERROR after convert | c09_assert (assertion-in-proc pipeline) |

`run_yosys_converter_mutation.py` runs the same converter on the
gold and a single-mutation gate, then feeds **both** to FEC. The
question: does the lossy frontend produce false EQUIVALENT on a
genuine semantic mutation?

| Construct | Mutation | Final FEC | False EQUIV? |
| --------- | -------- | --------- | ------------ |
| c01_logic | + → − | NOT_EQUIVALENT | no |
| c02_always_comb | ^ → & | NOT_EQUIVALENT | no |
| c03_always_ff | drop reset | (convert fail) | n/a |
| c04_typedef_enum | wrong state target | NOT_EQUIVALENT | no |
| c05_packed_struct | swap hi/lo | NOT_EQUIVALENT | no |
| c06_localparam | mask 1s→0s | NOT_EQUIVALENT | no |
| c07_generate | xor → or | NOT_EQUIVALENT | no |
| c08_unique_case | drop arm | NOT_EQUIVALENT | no |
| c10_multidim_array | swap idx | **UNDETERMINED** | no |
| c12_interface | drop data | **UNDETERMINED** | no |

Data: `runs/b3_sv_audit/results/yosys_converter_mutation_results.json`.

**Zero false EQUIVALENT across 9 mutations.** The two UNDETERMINEDs
are exactly where the B9 contract is doing useful work: c12's
interface elaboration is structurally lossy, but `equiv_induct`
refused to close it — UNDETERMINED is the right verdict.

This is not evidence that the path is product-ready; it is evidence
that the soundness contract is robust enough to absorb a degraded
frontend. The audit recommendation is still to add an honest SV
elaborator (sv2v / yosys-slang) and treat yosys-native as a strict
fallback that *must* return UNDETERMINED on any unsupported construct.

## 7. Real RTL targets

Sample: 5 FSM benchmark `.sv` files + 5 ibex production RTL `.sv`
files. Full table in `runs/b3_sv_audit/artifacts/real_rtl_targets.csv`.

| Category | Total | yosys -sv PASS | WARN | FAIL |
| -------- | -----:| --------------:| ----:| ----:|
| FSM benchmark | 5 | 5 | 0 | 0 |
| ibex (sample) | 5 | 0 | 1 | 4 |

ibex failure modes:
- `ibex_alu.sv` — `TOK_PACKAGESEP` (uses `ibex_pkg::*`)
- `ibex_compressed_decoder.sv`, `ibex_branch_predict.sv`,
  `ibex_decoder.sv` — `Can't open include file 'prim_assert.sv'`
- `ibex_register_file_ff.sv` — WARN (memory→register list, acceptable)

This bounds the current ceiling at "synthetic FSM-style SV". picorv32
is plain Verilog and is not an SV target.

## 8. Semantic-risk analysis

Full table: `runs/b3_sv_audit/artifacts/semantic_risks.csv`. Highest
priorities:

- **R02 interfaces** — HIGH false-EQUIVALENT danger; refuse FEC until
  real elaborator wired.
- **R10 `include / +incdir** — HIGH; silently-missing include strips
  assertions or parameters.
- **R13 classes / OOP / foreach** — HIGH; not synthesizable, but if
  one frontend silently ignores them, false EQUIVALENT.
- **R03 packages / imports** — currently NO danger (parse fails); becomes
  MEDIUM once any frontend partially supports them.
- **R01 assertions** — LOW for FEC (assertions aren't in synthesized
  state) but blocks property-driven repair.

For each risk the CSV lists: explanation, false-EQUIVALENT danger
level, safe-handling strategy, and the recommended fallback verdict
(ERROR vs UNDETERMINED).

## 9. Production-readiness verdict

**NOT product-ready** for formal-first SV FEC.

Justification:
1. Zero SV path through the product API works on any tested input.
2. sv2v dependency is unenforced and unavailable on this machine.
3. The nearest fallback (yosys-native) silently mis-elaborates
   interfaces — a shape that under different mutation patterns could
   yield false EQUIVALENT.
4. Zero SV regression tests guard the engine.

What flips this to "product-ready" is enumerated in
`docs/B3_IMPLEMENTATION_PLAN.md` and the eight CLAUDE.md §5 gates.

## 10. References

- `runs/b3_sv_audit/RESULTS.md` — execution log + commands
- `runs/b3_sv_audit/results/results.json` — machine-readable summary
- `runs/b3_sv_audit/artifacts/construct_matrix.csv`
- `runs/b3_sv_audit/artifacts/semantic_risks.csv`
- `runs/b3_sv_audit/artifacts/toolchain_availability.csv`
- `runs/b3_sv_audit/artifacts/real_rtl_targets.csv`
- `runs/b3_sv_audit/artifacts/readiness_assessment.md`
- `runs/b3_sv_audit/artifacts/claim_boundaries.md`
- `docs/B3_IMPLEMENTATION_PLAN.md` — B3B engineering plan
- `docs/B9_FEC_SOUNDNESS_AUDIT.md` — the B9 contract this audit relies on
