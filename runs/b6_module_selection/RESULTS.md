# RESULTS.md — b6_module_selection

**Task.** Make `formal_equivalence_check` robust on real multi-module RTL by
adding strict explicit-module selection, deterministic auto-detect, and clear
discovery diagnostics — with no silent fallback to the wrong module and no
new path to a false `EQUIVALENT`.
**Author.** Claude Opus 4.7 (1M context).
**Date.** 2026-05-11.
**Commit.** 497bce5 (parent — B6 changes uncommitted at the time of this run).
**Yosys.** 0.62 (git sha1 7326bb7d).

---

## Commands run

```bash
# 1. Implementation changes:
#    - shared/formal_equivalence.py
#        + ModuleDiscovery dataclass
#        + _discover_modules() helper (pure-Python static analysis)
#        + list_modules() public diagnostic helper
#        + _resolve_module() strict resolver (no silent fallback)
#        + FECResult.discovered_modules field
#        + formal_equivalence_check now refuses ambiguous auto-detect
#    - tests/unit/test_formal_equivalence.py
#        + TestB6ModuleDiscovery        (7 tests, pure Python)
#        + TestB6ResolveModule          (9 tests, pure Python)
#        + TestB6FECResultDiscoveryField (3 tests, no Yosys)
#        + TestB6ExplicitModuleEndToEnd  (7 tests, Yosys)
#        + TestB6PicorvExplicitTargeting (3 tests, Yosys + real RTL)
#    Total: 29 new B6 tests.

# 2. Full FEC suite — regression check
python3 -m pytest tests/unit/test_formal_equivalence.py -q
# → 132 passed in 3.03s   (103 pre-B6 + 29 new B6 tests)

# 3. Labeled benchmark with reproducibility check (writes results.json)
python3 runs/b6_module_selection/scripts/run_b6_benchmark.py
# → all_pass=True  failed=[]
```

---

## Test cases

| Case | Type | Input | Expected | Actual | Pass? |
|---|---|---|---|---|---|
| `_discover_modules` on top+helper | unit | `HELPER_FILE_GOLD` | `all=[helper, top_mod]`, `top=[top_mod]`, `helpers=[helper]` | ditto | ✓ |
| `_discover_modules` on two-tops file | unit | `TWO_TOPS_FILE` | `top_candidates={mod_a, mod_b}` | ditto | ✓ |
| `_discover_modules` on picorv32.v | unit | full picorv32.v | 8 modules in declaration order, ≥2 top candidates | 8 modules, 4 top candidates | ✓ |
| `list_modules` public helper | unit | `HELPER_FILE_GOLD` | dict with `all` / `top_candidates` / `helpers` | dict shape matches | ✓ |
| `_resolve_module` explicit correct | unit | `(HELPER_FILE_GOLD, "top_mod")` | returns `"top_mod"`, no error | matches | ✓ |
| `_resolve_module` explicit helper | unit | `(HELPER_FILE_GOLD, "helper")` | returns `"helper"`, no error | matches | ✓ |
| `_resolve_module` explicit wrong name | unit | `(HELPER_FILE_GOLD, "nonexistent")` | error msg lists discovered modules | error mentions `nonexistent` + `top_mod` + `helper` | ✓ |
| `_resolve_module` auto single module | unit | `(AND_GATE_V1, None)` | returns `"and_gate"` | matches | ✓ |
| `_resolve_module` auto top+helper | unit | `(HELPER_FILE_GOLD, None)` | returns `"top_mod"` | matches | ✓ |
| `_resolve_module` auto two-tops | unit | `(TWO_TOPS_FILE, None)` | ERROR listing `mod_a` and `mod_b` | matches; mentions `gold_module=` | ✓ |
| `_resolve_module` auto three-tops | unit | `(TARGET_NOT_LAST, None)` | ERROR listing candidates | matches | ✓ |
| FECResult discovery field on wrong-name | unit | wrong `gold_module` | `discovered_modules["gold"]` populated | matches | ✓ |
| FECResult discovery field on ambiguity | unit | `TWO_TOPS_FILE` auto | `mod_a`/`mod_b` in `discovered_modules` | matches | ✓ |
| Helper file, explicit `top_mod` identical | integration | `HELPER_FILE_GOLD` × 2 | EQUIVALENT, `gold_module == "top_mod"` | EQUIVALENT (equiv_flow, 0.028 s) | ✓ |
| Helper file, auto-detect picks top | integration | `HELPER_FILE_GOLD` × 2 | EQUIVALENT, `gold_module == "top_mod"` | matches | ✓ |
| Helper file, explicit leaf `helper` | integration | `HELPER_FILE_GOLD` × 2, mod=`helper` | EQUIVALENT | EQUIVALENT (equiv_flow, 0.013 s) | ✓ |
| Helper file, mutated `top_mod` | negative | `top_mod` XOR-by-1 mutation | NOT_EQUIVALENT or UNDETERMINED | NOT_EQUIVALENT (combined, 0.042 s) | ✓ |
| Three-tops file, explicit `target_mod` (first) | integration | `TARGET_NOT_LAST` × 2 | EQUIVALENT | EQUIVALENT (equiv_flow, 0.014 s) | ✓ |
| Three-tops file, no explicit, identical | negative | `TARGET_NOT_LAST` × 2 | ERROR (no silent fallback) | ERROR; lists `gold_module` and candidate names | ✓ |
| Wrong explicit module name | negative | `gold_module="not_a_real_module"` | ERROR with discovery | ERROR; `discovered_modules["gold"]` includes `top_mod` | ✓ |
| picorv32.v, no explicit module | real RTL / negative | picorv32.v auto | ERROR, ≥2 candidate names in msg | ERROR; lists `picorv32`, `picorv32_regs`, `picorv32_axi`, `picorv32_wb` | ✓ |
| picorv32.v, typo'd module name | real RTL / negative | `gold_module="picorv32_pcpi_mull"` | ERROR with discovery, `picorv32_pcpi_mul` in msg | matches | ✓ |
| picorv32.v, explicit `picorv32_pcpi_mul` (3rd of 8) | real RTL | picorv32.v identical, explicit | EQUIVALENT or UNDETERMINED | EQUIVALENT (equiv_flow, 0.776 s) | ✓ |

Full unit suite: **132 passed in 3.03s** (103 pre-B6 + 29 new B6 tests).

Labeled benchmark (`runs/b6_module_selection/results/results.json`):

| Case | Verdict | Method | Runtime | Forbidden hit? | Reproducible? |
|---|---|---|---:|---|---|
| C1: helper file, explicit `top_mod`, identical | `equivalent` | equiv_flow | 0.028 s | no | yes |
| C2: helper file, explicit `helper`, identical | `equivalent` | equiv_flow | 0.013 s | no | yes |
| C3: helper file, wrong explicit name | `error` | none | 0.000 s | no | yes |
| C4: three-top file, no explicit, identical | `error` | none | 0.000 s | no | yes |
| C5: three-top file, explicit first-declared `target_mod` | `equivalent` | equiv_flow | 0.014 s | no | yes |
| C6: helper file, mutated `top_mod`, explicit | `not_equivalent` | combined | 0.042 s | no | yes |
| C7: picorv32.v, no explicit, identical | `error` | none | 0.012 s | no | yes |
| C8: picorv32.v, explicit `picorv32_pcpi_mul` (3rd of 8) | `equivalent` | equiv_flow | 0.776 s | no | yes |

---

## Expected vs actual outputs

No material discrepancies. The eight labeled cases hit the contracted verdict
set on the first attempt and on the reproducibility re-run.

Two cases deserve a note:

- **C4 (three-top file, identical, no explicit).** Pre-B6 this returned
  `equivalent` because `_extract_module_name` silently picked the last
  declared module (`trailing_top`) for both sides — the two identical
  inputs proved equivalent on a module the caller never specified. Post-B6
  the result is `error` with the candidate list and a `gold_module=...`
  hint. The user is no longer silently endorsed for verifying the wrong
  module.

- **C7 (picorv32.v, no explicit).** Pre-B6 silently picked `picorv32_wb`;
  post-B6 returns `error` listing the four non-instantiated candidates.
  This forces the GitHub-Action / CLI workflow described in the B6 brief
  (`with: module: some_module`) to be the only path through.

## Failures

None.

## Metrics

| Metric | Value |
|---|---|
| labeled_case_count | 8 |
| false_equivalent_rate | **0.00** (0 / 8) |
| false_not_equivalent_rate | 0.00 (0 / 8) |
| undetermined_rate | 0.00 (0 / 8) |
| timeout_rate | 0.00 (0 / 8) |
| cex_extraction_success_rate | not measured (B6 introduces no new cex paths) |
| mean_runtime_s | 0.110 |
| p95_runtime_s | 0.789 |
| reproducibility | byte-identical-verdict (each case run twice) |

Three of eight cases are `error` by design — they exercise the strict
selection contract. Computing rates above treats `error` as a correct
non-EQUIVALENT verdict because each case's `forbidden_set` explicitly forbids
`equivalent`. The four EQUIVALENT cases (C1, C2, C5, C8) are the actual
proof events.

The labeled set is **small** (8 cases). Rates above are over this curated
set and are NOT generalisable to picorv32 mutation matrices or any other
unlabeled population — see "Claim boundaries" below.

## Claim boundaries

- **What works.**
  - `formal_equivalence_check(..., gold_module="X", gate_module="Y")` now
    validates `X` and `Y` against the source's actual module list. If
    either is absent, the FEC returns `ERROR` with `r.discovered_modules`
    populated for both sides and the message naming the missing module
    and the actually-present modules. No drop-through to Yosys.
  - Auto-detect succeeds on (i) single-module sources and (ii) "top +
    helpers" sources where exactly one declared module is not instantiated
    by another in the file.
  - When auto-detect cannot choose (≥2 non-instantiated modules, e.g.
    picorv32.v), the FEC returns `ERROR` with all top candidates listed
    and a `gold_module=...` / `gate_module=...` recovery hint. It never
    falls back to picking the last declared module.
  - A misspelled explicit module name is surfaced as `ERROR` BEFORE Yosys
    is invoked — runtime ~0 s, deterministic message.
  - Helper modules can be targeted directly (C2): pass the helper name as
    `gold_module` / `gate_module` and FEC verifies that module in
    isolation.
  - The `picorv32_pcpi_mul` module (declared 3rd of 8 in picorv32.v) is
    now reachable through explicit selection and verifies as EQUIVALENT
    in ~0.78 s (identical-vs-itself). Pre-B6 the only module reachable
    via auto-detect was `picorv32_wb`.
  - `list_modules(code)` is exposed as a public diagnostic helper that
    returns `{"all", "top_candidates", "helpers"}`. This is the
    introspection surface the future `tapeoutai check` CLI and GitHub
    Action will use to render "discovered N modules, selected X".
  - B9 soundness contract is preserved end-to-end. Module selection
    happens before any FEC primitive runs; the equiv-vs-miter decision
    matrix is unchanged. Bounded BMC success still never implies
    forever-equivalence.

- **What does not work.**
  - **Cross-file hierarchy.** `_discover_modules` is a single-source-string
    analysis. Multi-file designs where the top is in one file and the
    helpers in another are not handled — the user must concatenate or
    pass extra files via the existing `extra_gold_files` /
    `extra_gate_files` parameters and still target a module that exists
    in the gold/gate source itself.
  - **Macro-generated instantiations.** Instantiations emitted from a
    `define` macro body are not detected by the regex scanner. The
    conservative direction: a helper that looks non-instantiated is
    classified as a top candidate, which leads to an ambiguity error
    rather than a silent wrong-module selection. Out of scope for B6
    soundness — it widens the ERROR surface, not the EQUIVALENT surface.
  - **SystemVerilog `module`/`interface`/`package` distinctions.** The
    discovery regex matches `\bmodule\s+(\w+)`. SV `interface` / `package`
    declarations are not classified or excluded. The user would currently
    see them in `discovered_modules` if they exist. B3 (sv2v) work is the
    proper fix.
  - **Mismatched gold/gate module names.** The FEC accepts
    `gold_module="A"` and `gate_module="B"` (different names). This is
    legal — Yosys renames both to `__gold`/`__gate` before FEC. The
    contract here is exact-port-match (existing pre-check); B6 does not
    add gold/gate name-equality enforcement, and the user is responsible
    for selecting comparable modules.

- **What is unknown.**
  - **Comment-stripping completeness.** A module declaration in a
    multi-line `/* ... */` comment that wraps the literal `module x`
    token would still be matched by the regex. We did not encounter this
    in picorv32.v but have not exhaustively tested third-party RTL.
  - **Performance on huge files (>1 MB Verilog).** `_discover_modules`
    runs N+1 regex passes where N is the module count. On picorv32.v
    (~120 KB) this is ~12 ms. Not measured on multi-megabyte aggregates.
  - **The full picorv32 mutation matrix under explicit selection.** This
    run exercises identical-vs-itself on `picorv32_pcpi_mul`. The B9
    audit's mutation cases (Cases A/B/C) under explicit selection
    are deferred to the B9-followup BMC-depth study.

## Blockers

None for B6 itself. Open follow-ups (not blockers):

- The OSS GitHub-native check flow (priority 5 in EXECUTION_ROADMAP) can
  now wire `module:` as a required-on-ambiguity input to the Action. The
  Action should call `list_modules()` on the file to render a clear
  "found N modules; pick one" diagnostic when the user has not specified.
- B3 SystemVerilog: the discovery regex will need to skip
  `interface` / `package` declarations once sv2v support lands.
- B9-followup picorv32 mutation matrix under explicit selection (needs
  B6 + B4 together, which is now ready).

## Remaining risks

- The labeled set is **8 cases**. Soundness on this set says nothing
  about other multi-module patterns we have not exercised (deeply nested
  hierarchies, generate-block instantiations, `\`include`-driven
  hierarchy). The natural next step is to drive B6 selection through
  the picorv32 mutation table from the B9 audit, now that the macro
  shim (B4) and strict selection (B6) are both in place.
- The static-analysis classifier is best-effort. A helper-cell library
  whose only callers live in `\`define` macros could be misclassified
  as top candidates, widening the ambiguity-ERROR surface. Mitigation:
  the user can always pass `gold_module` / `gate_module` explicitly, and
  the ERROR message tells them how. No path through this misclassification
  produces a false EQUIVALENT.
- `discovered_modules` is on `FECResult` but is not currently shown by
  downstream consumers (Stage3 orchestrator, dashboard). The Action /
  CLI work that consumes it is deferred.

## Next recommended test

Re-run the B9 audit's picorv32 mutation matrix (Cases A/B/C from
`runs/b9_fec_soundness_audit/`) under explicit `gold_module="picorv32_*"`
selection with the B4 macro shim and the new B6 strict resolver. This
exercises the full real-RTL stack — macro plumbing + module selection +
soundness contract — on a known-mutation set with documented ground
truth.

Concrete next prompt:

```text
Run the picorv32 mutation matrix from runs/b9_fec_soundness_audit/scripts/
through formal_equivalence_check using:
  - define_macros={"assert": ""}        (B4)
  - gold_module / gate_module per case  (B6)
Confirm: (i) no false EQUIVALENT, (ii) every Case-C mutation surfaces
NOT_EQUIVALENT with a counterexample or UNDETERMINED with a clear B9
message, (iii) every Case-B harmless refactor returns EQUIVALENT or
UNDETERMINED (never NOT_EQUIVALENT). Output a runs/b9_followup_picorv32/
RESULTS.md + results.json per TESTING_RULES.
```

## Product-readiness verdict

**Not product-ready** (per TESTING_RULES §2 checklist).

Reasoning:

1. unit tests — ✓ (19 new pure-Python tests on discovery / resolver / FECResult)
2. integration tests — ✓ (7 new end-to-end FEC tests under Yosys)
3. real RTL case — ✓ (picorv32.v, 3 dedicated tests + 1 benchmark case)
4. negative / broken case — ✓ (wrong name, ambiguity, no module, mutation
   under correct selection)
5. runtime measurement — ✓ (mean 0.110 s, p95 0.789 s; static analysis
   ~12 ms on picorv32.v)
6. failure-mode documentation — ✓ (Claim boundaries above; macro-generated
   instantiations and cross-file hierarchy are the two main known limits)
7. JSON benchmark artifact — ✓ (`results/results.json`)
8. explicit claim boundary — ✓ (above)

B6 itself satisfies every item on the checklist. The "not product-ready"
verdict is the same standing-down as B4: the labeled set is **8 cases**,
which clears the TESTING_RULES letter ("at least one of each category")
but is far below the bar for a published soundness claim across the full
picorv32 mutation matrix or arbitrary OSS Verilog. The selection layer
**is** sufficient for the next priority item (OSS GitHub-native check
flow) which will drive it under its own eval load.

Soundness: **no false EQUIVALENT** in any case. B9 contract preserved
end-to-end — every EQUIVALENT in the labeled set came through `equiv_flow`,
never through miter BMC alone, and the strict selector cannot produce
EQUIVALENT on a module the user did not intend to verify.
