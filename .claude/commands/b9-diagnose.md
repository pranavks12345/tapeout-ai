---
description: Reusable FEC soundness diagnosis workflow. Use when an FEC verdict is suspect or a benchmark exposes a surprising EQUIVALENT/NOT_EQUIVALENT. Output goes to runs/<audit_name>/ and a docs/B<N>_*.md writeup.
---

# /b9-diagnose

Diagnose a suspected FEC soundness bug end-to-end. Modeled on the B9
audit ([docs/B9_FEC_SOUNDNESS_AUDIT.md](../../docs/B9_FEC_SOUNDNESS_AUDIT.md)).

**Inputs you need from the user before starting:**

- the gold and gate module names (or a pointer to where they live)
- the design they belong to (e.g. `picorv32`, an FSM benchmark, a custom pair)
- the verdict that looked wrong, and what they expected instead
- the audit short-name (used for `runs/<audit_name>/` and `docs/B<N>_*.md`)

If any of these are missing, ask once and stop.

---

## Steps

### 1. Set up the audit directory

```bash
mkdir -p runs/<audit_name>/{rtl,scripts,logs,results}
```

### 2. Carve out the gold / gate pair

Write `runs/<audit_name>/scripts/build_modules.py` that:

- reads the original module from `benchmarks/designs/...`
- writes `runs/<audit_name>/rtl/<mod>_gold.v` (untouched)
- writes `runs/<audit_name>/rtl/<mod>_gate.v` (with the mutation applied)
- writes an iverilog-friendly `*_sim.v` variant if needed

Run it and confirm both files exist and diff cleanly.

### 3. Reproduce the wrong verdict

Write `runs/<audit_name>/scripts/01_reproduce_<short>.py` that:

- imports the FEC engine from `shared/formal_equivalence.py`
- runs all available primitives (equiv_flow, miter_flow, …) on the pair
- writes the Yosys log and the exact emitted `.ys` to `runs/<audit_name>/logs/`
- writes the `FECResult` to `runs/<audit_name>/results/01_repro.json`

**Stop and confirm with the user** if the wrong verdict does not reproduce.

### 4. Establish ground truth by simulation

Write `runs/<audit_name>/rtl/tb_<mod>_compare.v` driving gold and gate in
parallel through reset plus a handful of deterministic transactions.

```bash
iverilog -o runs/<audit_name>/logs/02_tb.vvp \
    runs/<audit_name>/rtl/tb_<mod>_compare.v \
    runs/<audit_name>/rtl/<mod>_gold_sim.v \
    runs/<audit_name>/rtl/<mod>_gate_sim.v
vvp runs/<audit_name>/logs/02_tb.vvp | tee runs/<audit_name>/logs/02_tb.log
```

Record the observed divergences. **The simulation verdict is ground truth
for this audit** — the FEC engine's job is to match it.

### 5. Run the Yosys experiment sweep

Write `runs/<audit_name>/scripts/03_miter_experiments.py` that varies the
relevant knobs (BMC depth, init policy, reset assumption, induction) and
records each outcome to `results/03_miter_experiments.json`.

Build the experiment table in the eventual writeup from this JSON, not
from memory.

### 6. Identify the unsound line

In the failing Yosys log, find the exact line the FEC parser converted
into the wrong verdict. Quote it in the writeup. Map it back to the
parser code in `shared/formal_equivalence.py`.

### 7. Write the diagnosis report

Create `docs/B<N>_<short>_AUDIT.md` with sections:

1. Question
2. Exact commands run
3. Files inspected
4. Exact mutation tested (unified diff)
5. Simulation evidence
6. Yosys log summary per primitive
7. Experiment tables (depth / init / induction)
8. Root cause — the unsound parser line + the contract violation
9. Recommended minimal fix (do not implement here — that's `/fec-fix`)
10. Open questions / blockers

### 8. Standard task report

Output the five-section report (files changed / commands run / tests run /
blockers / next prompt). The "next prompt" should be the `/fec-fix` invocation
for this audit.

---

## Hard constraints

- Source edits limited to `shared/formal_equivalence.py` and
  `tests/unit/test_formal_equivalence.py`. No other source files in this
  workflow.
- All raw evidence stays under `runs/<audit_name>/`. Do not pollute other
  directories with logs.
- Do not implement the fix in this command. `/b9-diagnose` produces a
  report and a recommendation. `/fec-fix` applies the fix.
- Bounded BMC success must not be allowed to map to `EQUIVALENT` — that
  is the standing B9 contract, restated here so it cannot be forgotten.
