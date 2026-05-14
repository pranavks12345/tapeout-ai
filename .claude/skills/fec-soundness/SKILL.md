---
name: fec-soundness
description: Diagnose and fix FEC (formal equivalence checking) soundness bugs. Trigger when the user mentions a false EQUIVALENT, false NOT_EQUIVALENT, an UNDETERMINED that should be resolved, or a suspected unsoundness in the Yosys-based FEC engine.
---

# fec-soundness

The FEC engine is the load-bearing primitive for the entire product. A
**false `EQUIVALENT`** silently endorses a behavior-changing RTL change and is
fatal — see [docs/B9_FEC_SOUNDNESS_AUDIT.md](../../../docs/B9_FEC_SOUNDNESS_AUDIT.md)
for the most recent incident and the contract that prevents it.

This skill encodes the discipline that keeps the engine sound.

## Blast radius

**Allowed files** (edit freely):

- [shared/formal_equivalence.py](../../../shared/formal_equivalence.py)
- [tests/unit/test_formal_equivalence.py](../../../tests/unit/test_formal_equivalence.py)
- Anything under `runs/<audit_name>/` (audit logs, scripts, RTL fixtures, JSON results)
- New file: `docs/B<N>_*.md` for the audit writeup

**Forbidden during FEC work** (do not touch unless explicitly asked):

- `shared/` files other than `formal_equivalence.py`
- `orchestrator/`, `agents/`, `foundation/`, `kg/`, `dashboard.py`
- `cli.py`, `main.py`
- `benchmarks/run_*.py` harnesses (read them, don't edit)
- Any `Stage 2/3/4` pipeline code

If a fix appears to require editing a forbidden file, stop. Report the
constraint to the user and ask for explicit approval.

## The non-negotiable contract

**Bounded BMC success alone must NEVER imply forever-equivalence.**

This is the B9 rule. Concretely, in `shared/formal_equivalence.py`:

- A `sat ... -prove ... -seq N` that returns `"no model found: SUCCESS!"`
  proves only "no counterexample within `N` cycles from the chosen initial
  state". On any sequential design, that is BMC — *not* a proof.
- BMC success → `FECStatus.UNDETERMINED` with a reason that names the depth.
- The only paths to `FECStatus.EQUIVALENT` are unbounded primitives:
  `equiv_induct` (k-induction success), `sat -tempinduct` (temporal
  induction success), or a full `equiv_status -assert` pass.

Do not weaken this. If a benchmark needs `EQUIVALENT` and only BMC succeeds,
the right move is to strengthen the proof primitive, not the reporting.

## Process

Follow this order. Skipping a step is how unsound fixes ship.

### 1. Reproduce

- Carve the gold and gate modules out of the original design into
  `runs/<audit_name>/rtl/`.
- Write a `scripts/01_reproduce_*.py` that calls the FEC engine on the
  exact pair and dumps the Yosys log, the emitted `.ys` script, and the
  returned `FECResult` to `runs/<audit_name>/logs/` and `results/`.
- Confirm you can reproduce the wrong verdict before doing anything else.

### 2. Log

- Every command run goes into `runs/<audit_name>/logs/`.
- Every machine-readable result goes into `runs/<audit_name>/results/*.json`.
- Every script lives in `runs/<audit_name>/scripts/` and is re-runnable from
  a clean checkout.

### 3. Diagnose

- Establish **ground truth** independently: simulate gold and gate side by
  side with a deterministic testbench (`iverilog` + `vvp`) and confirm
  whether the RTL is actually behavior-changing.
- Read the Yosys log line by line. Identify the exact line the FEC parser
  used to reach its verdict.
- If the verdict was `EQUIVALENT`, ask: was that line a bounded check? An
  unbounded one? A `equiv_status -assert` pass?
- If the verdict was `NOT_EQUIVALENT`, ask: was the counterexample
  reachable from a real reset state, or only from a pathological init?

### 4. Regression test

Write the failing test **before** the fix. The test belongs in
`tests/unit/test_formal_equivalence.py` and should:

- Use a tiny synthetic pair (preferred) or the carved gold/gate from
  step 1 (fallback).
- Assert the *contract*, not a specific runtime. Example: "this pair
  must NOT return `EQUIVALENT`" — leaving `NOT_EQUIVALENT` and
  `UNDETERMINED` both acceptable.

### 5. Minimal fix

- Smallest possible diff to `shared/formal_equivalence.py`.
- No drive-by cleanup, no rename refactors, no new abstractions.
- If the fix needs a new helper, inline it once first; extract only if a
  second caller appears in the same change.

### 6. Tests

- Run the full FEC unit test suite: `python3 -m pytest tests/unit/test_formal_equivalence.py -q`
- Re-run the original audit harness from step 1 and confirm the verdict
  has flipped (or correctly become `UNDETERMINED`).
- Run any picorv32 / FSM benchmark touched by the change.

### 7. Report

Use the standard task report format from
[CLAUDE.md](../../../CLAUDE.md#every-major-task-must-output) plus, for
soundness audits, a `docs/B<N>_*.md` writeup that includes:

- exact commands run
- files inspected
- the mutation tested
- simulation ground truth
- Yosys log evidence
- experiment tables
- the minimal fix diff
- post-fix verification

## Posture reminders

- Proof-first: when in doubt, return `UNDETERMINED` with a clear reason.
  Silence is worse than honesty.
- Do not tune knobs (BMC depth, init policy) to make a specific benchmark
  pass. Tune the *contract*; benchmarks follow.
- Yosys is the source of truth for what was actually proven. The FEC
  parser is just a translator — it must not invent confidence the log
  doesn't support.

---

## Critical testing rules — binding on every FEC change

Operates under [docs/TESTING_RULES.md](../../../docs/TESTING_RULES.md). For
any change to `shared/formal_equivalence.py`:

- **False `EQUIVALENT` rate must be 0** on the FSM and picorv32 labeled
  sets. Non-zero blocks the change.
- The new regression test must **fail without the fix**. A fix with a
  trivially-passing test is not a fix.
- `runs/<audit_name>/RESULTS.md` is required. Default verdict is **"not
  product-ready"** until all eight TESTING_RULES.md §2 items are
  satisfied — including the negative case, the real RTL case, and the
  full eight metrics from §3.
- Bounded BMC success → `UNDETERMINED`, never `EQUIVALENT`. Restated.
- If post-fix the engine exposes a *new* false `EQUIVALENT` on any
  other case in the benchmark set, the change is reverted and the task
  reopened — even if the original target case now passes.
