---
name: formal-review
description: How TapeOut AI reviews RTL changes — proof-backed PR review, counterexample formatting, and how EQUIVALENT / NOT_EQUIVALENT / UNDETERMINED states should surface to humans. Trigger when the user asks about PR review, GitHub Action output, check-flow UX, or how proof artifacts should be presented.
---

# formal-review

TapeOut AI's product surface is **proof-backed RTL review**. A reviewer (human
or AI) looking at a PR should see, for every changed module:

- the verdict (`EQUIVALENT`, `NOT_EQUIVALENT`, or `UNDETERMINED`)
- the *evidence* behind that verdict
- the *next action* implied by it

Anything that doesn't serve those three goals doesn't belong in the review.

## The three verdicts — how they surface

### `EQUIVALENT`

Meaning: an unbounded proof primitive (induction, `tempinduct`, or full
`equiv_status -assert`) closed. The change does not alter input/output
behavior of the module.

Surface as:

- ✓ check icon, green
- one line: "Proved equivalent under `<primitive>` in `<runtime>`s."
- collapsible "proof details" with the Yosys command sequence and a
  pointer to the run log artifact.
- **no claim of safety beyond the module's public interface.**

### `NOT_EQUIVALENT`

Meaning: a counterexample exists and is reachable from a real reset state.

Surface as:

- ✗ check icon, red
- one line: "Counterexample found at cycle `<N>`."
- a **counterexample block** (see format below) showing the diverging
  inputs and outputs.
- a "next action" hint: link to the AI repair loop (when available) or
  a manual "open in waveform" affordance.

### `UNDETERMINED`

Meaning: neither proof nor counterexample found within the configured
budget. This is honest, not a failure.

Surface as:

- ⚠ check icon, yellow
- one line: "Could not prove or disprove within `<budget>`. Reason: `<reason>`."
- collapsible "what was tried" with each primitive's outcome.
- a "next action" hint: increase budget, narrow the change, request a
  manual review, or fall back to simulation eval.

**Never collapse `UNDETERMINED` into `EQUIVALENT`.** A yellow check is
a feature.

## Counterexample format

A counterexample block is the heart of a `NOT_EQUIVALENT` review. Required
fields:

```
Counterexample
  module:        <module_name>
  reset:         <how reset was applied>
  diverges_at:   cycle <N>
  inputs (cycle 0 .. N):
    <input_signal>: <waveform or table>
    ...
  outputs at cycle N:
    <signal>: gold=<value>  gate=<value>
  reproducer:
    iverilog -o <tb>.vvp <tb>.v <gold>.v <gate>.v && vvp <tb>.vvp
```

Counterexamples should be **deterministic and re-runnable**. If the Yosys
trace uses `x` values, narrow them to concrete values before surfacing.
A reviewer who cannot rerun a counterexample cannot trust it.

## PR summary format

The check writes one summary comment per run. Template:

```markdown
### TapeOut AI — formal review

| Module | Verdict | Primitive | Runtime |
|---|---|---|---|
| `mod_a` | ✓ EQUIVALENT | equiv_induct | 4.1 s |
| `mod_b` | ⚠ UNDETERMINED | bmc seq=50 | 60.0 s (budget) |
| `mod_c` | ✗ NOT_EQUIVALENT | bmc seq=75 | 27.4 s |

**Counterexamples**
- `mod_c`: diverges at cycle 53 on input `pcpi_insn = 0x..._033`. [Reproduce](./artifacts/mod_c_cex.v)

**Artifacts**
- [Full run log](./artifacts/run.log)
- [JSON results](./artifacts/results.json)
```

Rules for the summary:

- One table row per module. No nested rows, no folded "details" inside the
  table.
- Runtime is wall-clock, including Yosys startup. No estimates.
- Artifacts are real links (Action workflow run artifacts), not "see logs".
- No emoji storm. The three check icons above and nothing else.
- Never editorialize ("looks good!", "nice change"). Verdict only.

## What proof artifacts must include

For every run, persist:

- `results.json` — machine-readable verdicts, one entry per module, with
  `module`, `verdict`, `primitive`, `runtime_s`, `yosys_log_path`,
  `cex_path` (if any).
- `run.log` — combined Yosys output, prefixed with the `.ys` scripts that
  were emitted.
- `cex/<module>.{v,vcd}` — counterexample reproducer plus optional waveform,
  if `NOT_EQUIVALENT`.

These are the receipts. Reviewers should be able to download `results.json`
and verify any claim in the summary against it without re-running the tool.

## Anti-patterns to refuse

- A summary that reports `EQUIVALENT` without naming the primitive.
- A summary that hides `UNDETERMINED` modules so the row count looks better.
- A counterexample that cannot be re-simulated standalone.
- A "confidence score" or "this looks safe" sentence. Either we proved it
  or we didn't.
- Re-running with looser settings until the verdict flips. That is exactly
  the B9 failure mode.

---

## Critical testing rules — binding on every review surface change

Operates under [docs/TESTING_RULES.md](../../../docs/TESTING_RULES.md).
Specifically:

- Any change to summary formatting, counterexample formatting, or
  verdict surfacing must include at least one fixture-driven test that
  asserts the surface for each of the three verdicts.
- Counterexamples surfaced to users must be re-simulated and confirmed
  reproducible before the change ships. CEX quality is a measured
  metric, not an assumption.
- Marketing language ("safe", "clean", "looks good") is forbidden in
  any user-facing output. Verdict only.
- A change to the review surface that lacks a `RESULTS.md` is not
  shippable. Default verdict on that RESULTS is **"not product-ready"**.
