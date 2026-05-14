# B3 SystemVerilog / sv2v Audit — RESULTS

Audit only. No feature implementation. No product UX. No CLI / GitHub
Action / AI repair / dashboard / KG work. Scope follows the task brief
and CLAUDE.md priority order (B3A in front of B3B / OSS check flow).

## Executive summary

The TapeOut repo contains two disconnected SV layers:

1. **`shared/formal_equivalence.py`** — the product FEC engine. It has
   **zero** SV awareness. It writes RTL strings to `gold.v`/`gate.v`
   and calls `yosys read_verilog` without `-sv`, without sv2v, without
   `+incdir`, without `+define+`. Every SV input is rejected at the
   parser.
2. **`foundation/sv_converter.py`** + **`foundation/dialect_detector.py`** —
   pre-pivot scaffolding (CLAUDE.md §6 marks `foundation/` as
   pre-pivot legacy). The shim wraps `sv2v`, but `sv2v` is **not
   installed**. The dialect detector is content-based and correct.
   These modules are only called from `foundation_orchestrator.py`,
   never from the FEC engine.

Verified via end-to-end runs:
- 12 hand-written SV constructs → `formal_equivalence_check()` → 12/12
  `ERROR` at `read_verilog`.
- 9 mutation pairs through the strongest viable fallback
  (yosys-native `-sv` as converter) → 0 false EQUIVALENT, 7
  NOT_EQUIVALENT, 2 UNDETERMINED. B9 soundness contract holds.
- 5/5 synthetic FSM benchmark `.sv` files parse under yosys-native
  `-sv`; 4/5 ibex production RTL files fail (packages, +incdir).

**Production-readiness verdict: not product-ready.**

## Existing capability summary

| Layer | Path | What it does | Wired into FEC? |
| ----- | ---- | ------------ | --------------- |
| Dialect detection | `foundation/dialect_detector.py` | Content-based SV vs V2001 classifier. Detects 25 distinct SV features by regex. | No |
| SV→V converter shim | `foundation/sv_converter.py` | Wraps `sv2v` binary; sha256-keyed cache. Returns ERROR if sv2v absent. | No |
| Orchestrator pre-parse | `foundation/foundation_orchestrator.py:154` | Calls converter before parser, raises with feature list if parse yields empty AST. | Pipeline only (not FEC) |
| FSM extractor pre-parse | `foundation/foundation_orchestrator.py:332` | Calls converter before FSM regex extraction. | Pipeline only (not FEC) |
| Yosys-native `-sv` | yosys 0.62 (installed) | Handles a useful subset; cannot do packages, mis-elaborates interfaces. | No |
| sv2v binary | (not installed) | — | No |
| yosys-slang plugin | (not installed) | — | No |
| FEC engine | `shared/formal_equivalence.py` | The product surface. Writes `.v` files, runs `read_verilog` (no flags). | — |

## What already works

- **Yosys-native `-sv` for synthetic SV.** 5/5 FSM benchmark `.sv`
  files (FSM96–FSM100) parse cleanly. 10/12 hand-written audit
  constructs parse (artifacts/construct_matrix.csv).
- **`-sv -formal` flag** correctly accepts `assert (...)` statements
  on c09; without `-formal`, the assertion errors.
- **Yosys-as-converter (read_verilog -sv ; write_verilog -noattr)** as
  a degraded fallback: 11/12 constructs convert; 10/12 reach
  EQUIVALENT after conversion under identical gold==gate input.
- **Soundness under the lossy converter**: 0/9 false EQUIVALENT across
  mutation pairs. The B9 contract (bounded BMC success ≠ forever
  equivalence) holds even when the SV frontend is degraded — k-induction
  in equiv_induct returns UNDETERMINED for c10 and c12 rather than
  silently endorsing them.
- **Content-based dialect classifier**. Correctly flags ibex modules
  and FSM `.sv` files as SystemVerilog and lists the actual features
  used.

## What is incomplete or unsafe

- **FEC engine** does not call into the sv2v shim, has no `-sv` flag, and
  has no `+incdir` API. Caller-passed SV produces ERROR with a
  parser-level diagnostic. This is the dominant gap.
- **sv2v not installed and no graceful fallback** to yosys-native `-sv`.
  Orchestrator simply re-feeds the unconverted SV file to the parser
  and crashes.
- **Interfaces / modports are silently mis-elaborated** by yosys-native.
  `bus_if` becomes an empty module; `\b.data`/`\b.valid` become
  disconnected wires inside producer and consumer. The exact shape of
  a false-EQUIVALENT bug; current B9 contract demoted it to
  UNDETERMINED in our mutation run, but this should not be relied on.
- **Packages / imports cannot be parsed.** Yosys-native fails with
  `TOK_PACKAGESEP`. Blocks 4/5 sampled ibex modules.
- **No `+incdir` support** anywhere in the FEC API.
  `prim_assert.sv` (1.4kLoC of ibex) cannot resolve includes.
- **Zero SV unit tests.** 0/140 tests in
  `tests/unit/test_formal_equivalence.py` exercise any SV construct.

## Semantic-risk analysis (top items)

Full table in `artifacts/semantic_risks.csv`. The highest-priority
risks for false EQUIVALENT:

- **R02 (interfaces)** — HIGH. Lossy elaboration produces disconnected
  wires; two equally-lossy designs may match. Mitigation: refuse FEC on
  any design containing `interface`/`modport` until sv2v or yosys-slang
  is integrated.
- **R10 (`include / +incdir)** — HIGH. Silently-missing include strips
  assertions / parameters; if the same file is missing on both gold and
  gate, they look equivalent. Mitigation: ERROR loudly on unresolved
  include.
- **R13 (classes / foreach / OOP)** — HIGH. Not synthesizable; if one
  side ignores them and the other does not, false EQUIVALENT. Mitigation:
  refuse non-synthesizable inputs.
- **R03 (packages / imports)** — currently NO false-EQUIVALENT danger
  (file simply fails to parse). Becomes MEDIUM once we add a frontend
  that *partially* supports packages.

## Production-readiness verdict

**NOT product-ready.** Two flips needed:

1. The FEC engine must elaborate SV — either via a wired sv2v
   dependency or yosys-native `-sv` fallback with explicit
   UNDETERMINED-on-degrade semantics.
2. Unsafe constructs (interfaces, classes, unresolved includes) must
   produce ERROR or UNDETERMINED with a reason — never silent
   EQUIVALENT.

See `artifacts/readiness_assessment.md` for the full justification
and `artifacts/claim_boundaries.md` for the explicit
works / doesn't / unknown ledger.

## Recommended next step

**Run B3B as scoped in `docs/B3_IMPLEMENTATION_PLAN.md`**. The plan
focuses on the smallest delta that puts SV behind the same B9-style
soundness contract as plain Verilog. The exact next-session prompt
is in `prompts/b3b_next_prompt.md`.

## Files changed

- (new) docs/B3_SYSTEMVERILOG_AUDIT.md
- (new) docs/B3_IMPLEMENTATION_PLAN.md
- (new) runs/b3_sv_audit/RESULTS.md
- (new) runs/b3_sv_audit/results/results.json
- (new) runs/b3_sv_audit/results/fec_sv_results.json
- (new) runs/b3_sv_audit/results/yosys_converter_results.json
- (new) runs/b3_sv_audit/results/yosys_converter_mutation_results.json
- (new) runs/b3_sv_audit/artifacts/{construct_matrix,semantic_risks,toolchain_availability,real_rtl_targets}.csv
- (new) runs/b3_sv_audit/artifacts/{readiness_assessment,claim_boundaries}.md
- (new) runs/b3_sv_audit/snippets/c0[1-9]*.sv, c1[0-2]*.sv (12 audit construct snippets)
- (new) runs/b3_sv_audit/run_construct_tests.sh
- (new) runs/b3_sv_audit/run_fec_tests.py
- (new) runs/b3_sv_audit/run_yosys_sv_converter.py
- (new) runs/b3_sv_audit/run_yosys_converter_mutation.py
- (new) runs/b3_sv_audit/logs/* (yosys log per construct/mode)
- (new) runs/b3_sv_audit/prompts/b3b_next_prompt.md

No edits to `shared/formal_equivalence.py` or the unit test suite — the
task brief permits only audit-driven micro-fixes, and none were
required.

## Commands run

```
# 1. Inventory
which sv2v yosys slang surelog uhdm
yosys -V
grep -r --include='*.py' -E '(sv2v|systemverilog|\.sv\b|yosys-slang|slang|surelog|uhdm)' .

# 2. Construct matrix (Yosys -sv / -sv -formal across 12 snippets)
bash runs/b3_sv_audit/run_construct_tests.sh

# 3. End-to-end FEC on SV snippets (12 identical-run + 12 mutation)
python runs/b3_sv_audit/run_fec_tests.py

# 4. Yosys-as-converter feasibility (identical gold==gate)
python runs/b3_sv_audit/run_yosys_sv_converter.py

# 5. Yosys-as-converter under mutation (soundness hunt)
python runs/b3_sv_audit/run_yosys_converter_mutation.py

# 6. Real RTL audit (5 FSM + 5 ibex modules)
python runs/b3_sv_audit/run_real_rtl_audit.py
```

## Tests run

- 12 audit construct snippets × 3 Yosys modes = 36 frontend probes
  (artifacts/construct_matrix.csv)
- 12 audit constructs × identical + mutation through FEC engine = 24
  FEC runs (results/fec_sv_results.json)
- 12 audit constructs through Yosys-as-converter into FEC = 12 runs
  (results/yosys_converter_results.json)
- 9 mutation pairs through Yosys-as-converter into FEC = 9 runs
  (results/yosys_converter_mutation_results.json)
- 10 real-RTL files (5 FSM, 5 ibex) parsed by Yosys-native -sv
  (artifacts/real_rtl_targets.csv)

All passed in the sense that the audit completed. The soundness-relevant
result is: **0 false EQUIVALENT across all 21 mutation-bearing runs.**

## Blockers

- **sv2v not installed.** Cannot evaluate sv2v on real ibex without
  installing it. B3B will require installation as part of CI bring-up.
- Out of scope per brief: any production-grade fix.

## Next prompt

See `runs/b3_sv_audit/prompts/b3b_next_prompt.md`. Short form: B3B is
the engine-level wiring (`-sv`, sv2v, +incdir, +define+ surface area on
`formal_equivalence_check`), plus SV unit/integration tests, plus the
mutation-soundness eval on at least one ibex-class module.

## Product-readiness verdict

**not product-ready** — only items 7 (JSON artifact) and 8 (explicit
claim boundaries) of the eight CLAUDE.md §5 gates are fully satisfied
for the audit deliverable. Items 1–6 (unit/integration/real
RTL/negative/runtime/failure-mode) are deferred to B3B because no
implementation occurred in B3A.
