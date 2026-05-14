# SystemVerilog support — TapeOut AI FEC engine

This document is the single source of truth for what SystemVerilog the
FEC engine accepts, what it refuses, and where the boundary is drawn.
It is derived from the B3B → B3C → B3D evidence and is updated only
when a new run log changes the picture.

The B9 soundness contract dominates everything below: where confidence
in soundness is insufficient, the engine returns `UNDETERMINED` or
`ERROR`. It never silently accepts a degraded path as `EQUIVALENT`.

## Pipeline (today)

```
SV source ── dialect_detector ──┐
                                │
                                ├─ no SV features → pass-through to Yosys-V2001
                                │
                                └─ SV features detected:
                                     ├─ hard-unsafe? → ERROR (deny-list, every frontend)
                                     ├─ sv2v-required? + sv2v available → sv2v lowering
                                     ├─ sv2v-required? + sv2v missing  → ERROR
                                     └─ safe subset → yosys-native -sv lowering
```

`auto` is the default `frontend` arg of
`shared/formal_equivalence.formal_equivalence_check`. With sv2v
installed and any SV feature detected, `auto` selects sv2v. With sv2v
not installed, `auto` falls back to yosys-native `-sv` for the
safe subset and refuses the sv2v-required set with `ERROR`.

## Construct support matrix

### Supported via the sv2v lowering path

These are accepted on the sv2v frontend and have been exercised by an
identity-and-mutation pair in B3C or B3D with no false EQUIVALENT.

- `logic` typed ports / nets
- `typedef enum`
- `typedef` and packed `struct` (typedef + localparam usage)
- `package … endpackage`
- `import pkg::*` package imports
- `interface … endinterface` with `modport`
- `always_ff`, `always_comb`
- `unique case` and `priority case`
- `generate` blocks with `genvar` and `for` loops
- packed multi-dimensional vectors
- unpacked array memories
- `'0`, `'1`, `'x` and `'{...}` apostrophe literals
- `$bits`, `$clog2`, `$size`
- `parameter` and `localparam` (including derived `localparam int IdxW
  = $clog2(N)` style)

### Supported via yosys-native `-sv` (safe subset)

Strictly smaller than the sv2v set. Yosys-native silently flattens or
refuses package / interface / modport constructs — the engine therefore
refuses those on this path. The safe subset is what survives without
silent semantic loss.

- `logic` typed ports / nets
- `typedef enum`
- `always_ff`, `always_comb`
- `unique case` and `priority case`
- `generate` with `genvar`
- packed `struct`
- `localparam`

### Refused on every frontend (B3C deny-list)

- `class … endclass` (non-synthesizable; silent ignore = false-EQUIVALENT
  risk)
- `foreach` loops
- streaming concatenation operators (`{<<{…}}`, `{>>{…}}`)
- unresolved `\`include` directives — missing-include must be loud, not
  silently treated as a no-op

### Constructs not in scope and not tested

These remain on the "untested → must surface as UNDETERMINED or ERROR"
side of the line. The engine has not been evaluated on them and no
soundness claim is made.

- clocking blocks
- dynamic arrays
- queues and associative arrays
- covergroups and `cover property`
- concurrent assertion forms (`assert property`, `assume property`)
- randomization (`rand`, `randc`, `randomize()`)
- user-defined classes (beyond the always-refused `class_decl` deny)
- interface arrays
- bind statements
- virtual interfaces

## What the user gets to control

`formal_equivalence_check(...)` exposes the keyword arguments that
matter for SV input:

- `frontend = "auto" | "verilog" | "sv2v" | "yosys_sv"` — pick the
  frontend explicitly. `auto` is the recommended default; the explicit
  forms are for diagnostics.
- `include_dirs = [path, ...]` — search path for `\`include`. Missing
  includes are refused with ERROR (R10 protection).
- `sv_defines = {NAME: BODY, ...}` — preprocessor defines passed to
  sv2v and yosys. Empty body means a bare `\`define NAME` is set.
- `define_macros = {NAME: BODY, ...}` — Verilog macro-shim applied
  AFTER conversion. Used for the B4 assertion-family auto-expansion
  (so `\`assert(expr)` does not stop the parser).

## Evidence trail

Every claim above is backed by a checked-in run log.

| claim                                        | evidence                                      |
| --------------------------------------------- | --------------------------------------------- |
| sv2v lowering accepts package + interface     | `runs/b3c_sv_production/results/results.json` |
| sv2v real-RTL: ibex_alu identity + mutation   | `runs/b3c_sv_production/results/results.json` |
| sv2v deny-list refuses class/foreach/stream   | `runs/b3c_sv_production/results/results.json` |
| sv2v byte-determinism on ibex_pkg+ibex_alu    | `runs/b3c_sv_production/results/results.json` |
| 8-module real-RTL benchmark, 12 mutations     | `runs/b3d_real_rtl_benchmark/results/results.json` |
| 10 mutation families, 0 false equivalents     | `runs/b3d_real_rtl_benchmark/results/results.json` |
| reproducible: identical digest across 2 passes| `runs/b3d_real_rtl_benchmark/artifacts/reproducibility_report.md` |

## Disallowed claims

- "TapeOut AI fully supports production SystemVerilog."

  Not supported by the B3C / B3D evidence. The supported set is the
  bounded sv2v cohort above; constructs outside it are explicitly out
  of scope.

- "Equivalent on any SV design with packages and interfaces."

  Equivalent only on the constructs listed above, and only at the
  module-scoped level. Multi-module hierarchies with blackboxes,
  memories, and interconnect are a separate workstream.

## What to do when a construct is not supported

The engine will return either:

- `ERROR` with a deny-list reason in the message — the design needs to
  be rewritten without that construct, or the dependency added to
  `include_dirs`.
- `UNDETERMINED` — the engine cannot close equivalence at the chosen
  depth. Increase `equiv_induct_depth` (sound at any depth, more
  expensive) or treat the result as the honest "I cannot prove this"
  it is.

What the engine will NOT do:

- Silently downgrade a construct to a no-op or a constant.
- Return EQUIVALENT after a frontend failure, timeout, missing
  dependency, or partial elaboration.
- Bias toward EQUIVALENT for a cleaner-looking table.

If you encounter a case where the engine returned EQUIVALENT and you
suspect it should not have, file it as a B9-class soundness incident
(see `docs/B9_FEC_SOUNDNESS_AUDIT.md` for the diagnosis workflow).
