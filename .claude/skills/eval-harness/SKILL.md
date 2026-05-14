---
name: eval-harness
description: How to design, run, and report TapeOut AI evals. Trigger when the user asks for an eval, benchmark, soundness-rate measurement, repair-success measurement, or any "how good is our FEC" question. Owns the metric definitions and the required JSON output schema.
---

# eval-harness

Every claim TapeOut makes about FEC quality must be backed by a checked-in
eval. This skill owns the metric definitions, the JSON schema, and the
"what counts as a real result" rules.

## Required metrics

All evals on labeled benchmarks must report at least these eight numbers.
No subset is acceptable.

| Metric | Definition |
|---|---|
| `false_equivalent_rate` | fraction of labeled-`NOT_EQUIVALENT` pairs the engine declared `EQUIVALENT`. **Target: 0. Any non-zero is a release-blocker.** |
| `false_not_equivalent_rate` | fraction of labeled-`EQUIVALENT` pairs the engine declared `NOT_EQUIVALENT`. |
| `undetermined_rate` | fraction of pairs that returned `UNDETERMINED` regardless of label. Honest, not a failure — but a number to track. |
| `cex_extraction_success_rate` | of pairs reported `NOT_EQUIVALENT`, fraction for which the counterexample re-simulates and reproduces the divergence end-to-end. |
| `timeout_rate` | fraction of pairs hitting the configured wall-clock budget. |
| `mean_runtime_s` | mean wall-clock over the full set (including timeouts at the budget value). |
| `p95_runtime_s` | 95th-percentile wall-clock. |
| `repair_success_rate` | (when repair loop is in scope) fraction of `NOT_EQUIVALENT` pairs the AI repair loop turned into a verified-`EQUIVALENT` patch. |

## Required JSON output schema

Every eval run produces `runs/<eval_name>/results/results.json` matching:

```json
{
  "eval_name": "fsm_100_baseline",
  "git_sha": "abc1234",
  "started_at": "2026-05-11T19:37:00Z",
  "finished_at": "2026-05-11T19:42:13Z",
  "engine_version": "shared/formal_equivalence.py@<sha>",
  "config": {
    "bmc_depth": 50,
    "induction_depth": 10,
    "timeout_s": 60
  },
  "metrics": {
    "false_equivalent_rate": 0.0,
    "false_not_equivalent_rate": 0.02,
    "undetermined_rate": 0.18,
    "cex_extraction_success_rate": 1.0,
    "timeout_rate": 0.06,
    "mean_runtime_s": 7.4,
    "p95_runtime_s": 41.2,
    "repair_success_rate": null
  },
  "cases": [
    {
      "case_id": "fsm_007_swap_state",
      "label": "NOT_EQUIVALENT",
      "verdict": "NOT_EQUIVALENT",
      "primitive": "bmc_seq75",
      "runtime_s": 27.4,
      "cex_reproduces": true,
      "log_path": "logs/fsm_007.log"
    }
  ]
}
```

Notes:

- `repair_success_rate` is `null` if the repair loop wasn't in scope, **not**
  zero. Zero means it tried and failed; null means it didn't try.
- `cases` is the full per-case record. Aggregate metrics must be reproducible
  from `cases` alone.
- `git_sha` is mandatory — a result without a SHA is not a result.

## Required directory layout

```
runs/<eval_name>/
  scripts/      # the runner, deterministic and re-runnable from a clean clone
  rtl/          # input pairs (or pointers to benchmarks/designs/)
  logs/         # one log per case
  results/
    results.json
    summary.md  # human-readable summary generated from results.json
```

## What counts as a real result

A number is publishable only if **all** of the following are true:

1. `results.json` is checked in (or attached to a CI run that is itself
   referenced from the commit).
2. The runner script in `scripts/` produces a byte-identical (modulo
   timestamps) `results.json` on a clean run.
3. The set of cases is *fully labeled* — no "we don't know the ground truth"
   entries silently mixed in.
4. Counterexamples have been independently re-simulated; the
   `cex_reproduces` field is not just copied from the engine's claim.

A number from a one-off run that isn't checked in is **not measured**.
Treat it as folklore and re-run it before quoting it.

## When to run an eval

Mandatory:

- Before claiming any FEC quality number in a doc, README, commit message,
  PR body, or external surface.
- After every change to `shared/formal_equivalence.py`.
- Before changing the default config (BMC depth, induction depth, timeout).
- As part of the "next prompt" of any FEC soundness audit.

Optional (encouraged):

- Weekly regression on the canonical FSM + picorv32 set.

## Anti-patterns to refuse

- Reporting only mean runtime without the soundness rates. Speed without
  soundness is not a number we publish.
- Reporting a soundness rate over an unlabeled set ("100% of designs
  passed" — passed *what*?).
- "Spot-checked, looks fine." Either it's in `results.json` or it isn't.
- Tuning per-case knobs until the rates look good. The config is uniform
  across the set.

---

## Critical testing rules — binding on every eval

This skill operates under the repository-wide
[docs/TESTING_RULES.md](../../../docs/TESTING_RULES.md). In particular:

- **False `EQUIVALENT` rate must be 0.** Any non-zero is a release-blocker.
- Every eval task must produce `runs/<eval_name>/RESULTS.md` with the
  product-readiness verdict line. Default to **"not product-ready"**
  unless all eight items in TESTING_RULES.md §2 are satisfied.
- All eight metrics in §3 above are mandatory. A subset is not a result.
- An eval that hasn't been re-run for reproducibility (two passes
  producing equivalent JSON modulo timestamps) is "not measured."
- Unsupported claims are forbidden. If a number isn't in `results.json`,
  it doesn't get quoted.
