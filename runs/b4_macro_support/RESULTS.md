# RESULTS.md — b4_macro_support

**Task.** Add `define`/macro plumbing to the FEC engine so that real RTL with
embedded ``\`assert(...)`` (and friends) can be read by Yosys without
soundness compromises.
**Author.** Claude Opus 4.7 (1M context).
**Date.** 2026-05-11.
**Commit.** 497bce5 (parent — B4 changes are uncommitted at the time of this
run; see "Files changed" below).
**Yosys.** 0.62 (git sha1 7326bb7d).

---

## Commands run

```bash
# 1. Implementation changes:
#    - shared/formal_equivalence.py (define_macros plumbing + better error msg)
#    - tests/unit/test_formal_equivalence.py (B4 regression tests)

# 2. Unit + integration: targeted B4 suites
python3 -m pytest tests/unit/test_formal_equivalence.py::TestB4DefinesHeaderRendering \
                  tests/unit/test_formal_equivalence.py::TestB4SmallDesignMacroPlumbing \
                  tests/unit/test_formal_equivalence.py::TestB4PicorvFullFileRead -v

# 3. Full FEC suite — regression check that nothing else broke
python3 -m pytest tests/unit/test_formal_equivalence.py -q

# 4. Labeled benchmark with reproducibility check (writes results.json)
python3 runs/b4_macro_support/scripts/run_b4_benchmark.py
```

---

## Test cases

| Case | Type | Input | Expected | Actual | Pass? |
|---|---|---|---|---|---|
| `test_bare_name_renders_as_simple_define` | unit | `{"FOO": "1"}` | ``\`define FOO 1`` in header | ditto | ✓ |
| `test_empty_body_renders_without_trailing_space` | unit | `{"FOO": ""}` | ``\`define FOO`` exact | ditto | ✓ |
| `test_assert_bare_name_becomes_function_like` | unit | `{"assert": ""}` | ``\`define assert(_fec_arg)`` | ditto | ✓ |
| `test_assume_cover_expect_restrict_also_function_like` | unit | 4 SVA names | all auto-expand `name(_fec_arg)` | ditto | ✓ |
| `test_explicit_function_like_emitted_verbatim` | unit | `{"my_macro(x, y)": "x + y"}` | emitted verbatim | ditto | ✓ |
| `test_assert_design_without_macros_is_error_not_equivalent` | negative / integration | tiny module using ``\`assert(...)``, no shim | `FECStatus.ERROR` with macro-name in msg | `error`, msg contains `assert` | ✓ |
| `test_assert_design_with_shim_reads_and_proves_equivalent` | integration / real RTL pattern | same module, `define_macros={"assert": ""}` | `EQUIVALENT` | `equivalent` | ✓ |
| `test_assert_design_real_mutation_must_not_be_called_equivalent` | negative | XOR-by-1 mutation, shim active | `NOT_EQUIVALENT` or `UNDETERMINED`, never `EQUIVALENT` | `not_equivalent` (cex found) | ✓ |
| `test_define_macros_does_not_affect_macro_free_design` | regression | AND gate, shim has unrelated defines | `EQUIVALENT` both with and without shim | both `equivalent` | ✓ |
| `test_picorv32_pcpi_mul_identical_under_macro_shim` | real RTL | `picorv32_pcpi_mul` from `benchmarks/designs/picorv32/picorv32.v`, identical-vs-itself, shim active | not `ERROR`, not `NOT_EQUIVALENT`; one of `EQUIVALENT` / `UNDETERMINED` | `equivalent` | ✓ |

Full suite: **103 passed in 2.07s** (93 pre-B4 + 10 new B4 tests).

Labeled benchmark (`runs/b4_macro_support/results/results.json`):

| Case | Verdict | Method | Runtime | Forbidden hit? | Reproducible? |
|---|---|---|---:|---|---|
| C1: assert design, **no shim** | `error` | equiv_flow | 0.020 s | no | yes |
| C2: assert design, shim, identical | `equivalent` | equiv_flow | 0.025 s | no | yes |
| C3: assert design, shim, **mutation** | `not_equivalent` | combined | 0.073 s | no | yes |
| C4: **picorv32_pcpi_mul** identical, shim | `equivalent` | equiv_flow | 0.750 s | no | yes |

## Expected vs actual outputs

No material discrepancies. The four labeled cases hit the contracted verdict
set on the first attempt and on the reproducibility re-run. The full unit
suite added 10 new tests (5 pure-Python on the header renderer + 4
end-to-end on a tiny `\`assert`-using design + 1 on a real picorv32 module).

The picorv32 `picorv32_pcpi_mul` identical-vs-itself case closed via the
`equiv_struct` / `equiv_simple` / `equiv_induct` flow in ~0.75 s. This is
faster than expected because identical RTL collapses to byte-equivalent
RTLIL early; we do **not** generalise this to non-identical picorv32 cases
(see "What is unknown" below).

## Failures

None.

## Metrics

| Metric | Value |
|---|---|
| labeled_case_count | 4 |
| false_equivalent_rate | **0.00** (0 / 4) |
| false_not_equivalent_rate | 0.00 (0 / 4) |
| undetermined_rate | 0.00 (0 / 4) |
| timeout_rate | 0.00 (0 / 4) |
| cex_extraction_success_rate | not measured (B4 introduces no new cex paths) |
| mean_runtime_s | 0.215 |
| p95_runtime_s | 0.765 |
| reproducibility | byte-identical-verdict (each case run twice) |

The labeled set is **small** (4 cases). Rates above are over this curated
set and are NOT generalisable to the picorv32 mutation matrix or any
other unlabeled population — see "Claim boundaries" below.

## Claim boundaries

- **What works.**
  - `formal_equivalence_check(..., define_macros={"name": "body", ...})`
    accepts bare names, SVA-family names (auto-expanded to function-like
    form), and explicit function-like keys. Defines are pre-loaded via a
    Yosys `read_verilog` of a one-shot header file and persist for the
    rest of the session, so they apply to both gold and gate reads.
  - The full `benchmarks/designs/picorv32/picorv32.v` parses under
    `define_macros={"assert": ""}`. Identical-vs-itself FEC on
    `picorv32_pcpi_mul` returns `EQUIVALENT` in ~0.75 s.
  - Without `define_macros`, RTL that uses ``\`assert(...)`` is reported
    as `FECStatus.ERROR` with the macro name surfaced in the message — it
    is **never** silently promoted to `EQUIVALENT`. The B9 soundness
    contract therefore extends to the macro path.
  - Passing `define_macros` on RTL that doesn't use the macro is a no-op
    on the verdict (verified by `test_define_macros_does_not_affect_macro_free_design`).
  - Behaviour-changing mutations on a ``\`assert``-using design are still
    detected as `NOT_EQUIVALENT` with the shim active (C3) — the macro is
    purely a parsing aid.

- **What does not work.**
  - The shim has **no semantic content**. ``\`define assert(_fec_arg)`` is
    an empty no-op; ``\`assert(false)`` does NOT make the FEC fail. If a
    caller wants real SVA-assertion checking they must use Yosys
    `read_verilog -formal` (out of scope — that route is separate from B4
    and not wired up).
  - Macros with **side-effecting bodies** are not validated end-to-end;
    only the shim/no-op pattern is tested. Bodies are emitted verbatim and
    must be valid Verilog after expansion.
  - **Multi-arg function-like macros** require the caller to pass the
    parameter list explicitly in the key (``"foo(x, y)": "..."``). There
    is no auto-detection from the body.
  - **Full picorv32 top-module FEC** is not tested. Identical
    `picorv32_pcpi_mul` is the only picorv32 case exercised. Mutation
    matrices, axi adapter, and the picorv32 top are deferred to B6 / B8
    work and to the B9-followup BMC-depth tuning.

- **What is unknown.**
  - How the shim interacts with **nested ``\`define``** in third-party
    RTL where a caller-supplied define collides with a file-internal
    one. picorv32.v defines `assert` itself (in an `\`else` branch) and
    accepts pre-declaration; behaviour for other designs is untested.
  - **sv2v / SystemVerilog** support is B3, not B4. Designs using
    ``always_ff`` / ``logic`` / `\`include` still fail.
  - Performance ceiling on **whole-CPU picorv32 top** elaboration; not
    measured here (very likely exceeds the BMC horizon, would surface as
    `UNDETERMINED` — that is the B9-sound outcome, but it is not
    confirmed).

## Blockers

None for B4 itself. Open follow-ups (not blockers):

- B6 module selection: `formal_equivalence_check` already supports
  `gold_module` / `gate_module` overrides, but the CLI/Action surface to
  let users pick a non-default module is still missing.
- B9-followup BMC depth tuning for picorv32 mutation cases that currently
  return `UNDETERMINED` (a soundness-safe outcome, but a muddier CI
  experience).
- B3 SystemVerilog / `sv2v` invocation.

## Remaining risks

- The labeled set is **4 cases**. Soundness on this set says nothing about
  other macro patterns we haven't exercised (`\`ifdef` cascades, nested
  function-like macros, macro arguments that contain commas / parens).
  The next sound step is to drive the macro plumbing through the picorv32
  audit harness (`runs/b9_fec_soundness_audit/scripts/`) once B6 module
  selection is wired up so the whole picorv32 mutation table can be
  re-run under the shim.
- The macro shim only enforces *no property*. If a downstream consumer
  (PR comment, CI gate) reads the FEC verdict as "assertions pass," that
  is a misread. The PR-comment / Action UX must clearly say "shim mode —
  assertions disabled" when `define_macros` is supplied. Tracked as part
  of the "OSS GitHub-native check flow" priority item.
- The improved ERROR-line extraction (now matches
  ``<file>:<line>: ERROR:`` Yosys form) was a fix-along change. It runs
  under the same B1/B5/B9 ERROR path and is covered by the new C1
  benchmark case, but no dedicated unit test was added — covered indirectly
  by `test_assert_design_without_macros_is_error_not_equivalent`.

## Next recommended test

Add an axi-adapter / pcpi_div mutation case to the B4 benchmark set under
the macro shim — re-running B9's mutation table with `define_macros={...}`
to confirm B4 does not regress B9. This is the natural bridge between B4
and the B9-followup BMC-depth study.

## Product-readiness verdict

**Not product-ready.**

Reasoning (per TESTING_RULES §2):

1. unit tests — ✓ (5 new header-renderer tests)
2. integration tests — ✓ (4 new end-to-end FEC tests)
3. real RTL case — ✓ (full picorv32.v, `picorv32_pcpi_mul`)
4. negative / broken case — ✓ (C1 — no shim → ERROR; C3 — real mutation with
   shim → NOT_EQUIVALENT)
5. runtime measurement — ✓ (mean 0.215 s, p95 0.765 s)
6. failure-mode documentation — ✓ (Claim boundaries above)
7. JSON benchmark artifact — ✓ (`results/results.json`)
8. explicit claim boundary — ✓ (above)

However, the labeled set is 4 cases. That meets the TESTING_RULES letter
("at least one" of each category) but is below the bar for a published
soundness claim across the full picorv32 mutation matrix or arbitrary OSS
Verilog. The macro plumbing **is** sufficient for the next priority items
(B6 / OSS GitHub-native check flow) which can drive it under their own
eval load. Treat B4 as "infrastructure ready, eval-bench shallow — not
yet product-ready in isolation, but unblocks the rest of the stack."

Soundness: **no false EQUIVALENT** in any case, with or without the shim.
B9 contract is preserved end-to-end.
