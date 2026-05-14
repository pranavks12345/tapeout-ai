# Product Wedge

## The wedge in one sentence

**TapeOut AI is a one-PR-to-install GitHub Action that, for every RTL change
on a pull request, returns one of `EQUIVALENT`, `NOT_EQUIVALENT` (with a
re-simulatable counterexample), or `UNDETERMINED` — so reviewers (human
or AI) never merge a behavior-changing edit by accident.**

## First user

A single hardware engineer at a serious chip company who is using Claude /
Cursor / Codex to edit RTL and is *already nervous* about reviewing
AI-generated diffs. Not a buyer. Not a champion. A user who can install us
on a Friday from a public repo's README without a sales call.

Concrete first-user profile:

- Works in an OSS or internal Verilog/SystemVerilog repo that builds on
  Yosys/iverilog-class open tooling
- Reviews 1–5 RTL PRs/week, at least one of which is AI-assisted
- Trusts proof-grade tools more than copilots
- Will not install anything that requires an account before producing value

## First workflow

```
Engineer opens a PR that modifies one Verilog module.
   ↓
GitHub Action runs:  tapeoutai/check@v1
   ↓
For each changed module:
   - extract gold (base) and gate (head) text
   - run formal_equivalence_check(gold, gate, frontend="auto")
   - record verdict + (if NOT_EQUIVALENT) counterexample
   ↓
Action posts a single summary comment on the PR with a per-module table
plus a counterexample block for every NOT_EQUIVALENT row, and uploads
results.json + cex/* as workflow artifacts.
   ↓
Reviewer decides: merge ✓, fix ✗, or escalate ⚠.
```

No login. No backend. No API key. No config file.

## First CLI

```
$ tapeoutai check
Analyzing changes vs origin/main...
  picorv32_pcpi_div   ✓ EQUIVALENT       equiv_induct   0.39s
  picorv32_pcpi_mul   ⚠ UNDETERMINED     bmc seq=50    60.0s (budget; see UNDETERMINED reason)
  picorv32_axi_adapter ✗ NOT_EQUIVALENT  miter          0.10s

3 modules checked: 1 equivalent, 1 undetermined, 1 not equivalent
Counterexample: runs/local/cex/picorv32_axi_adapter.v
Exit code: 1
```

Exit codes: `0` if all `EQUIVALENT` (no `NOT_EQUIVALENT` and either zero
`UNDETERMINED` or `--undetermined-as=pass`); `1` if any `NOT_EQUIVALENT`; `2`
if any `UNDETERMINED` under default policy.

The CLI is the same engine the Action calls; `results.json` is byte-identical
modulo timestamps.

## First GitHub Action behavior

Minimal install (the north star — exact text):

```yaml
# .github/workflows/tapeoutai.yml
name: tapeoutai
on: pull_request
jobs:
  formal-review:
    runs-on: ubuntu-latest
    steps:
      - uses: actions/checkout@v4
        with: { fetch-depth: 0 }
      - uses: tapeoutai/check@v1
```

Behavior:

- Reads the PR's base SHA and head SHA from `${{ github.event.pull_request }}`.
- Discovers changed `*.v` / `*.sv` files via `git diff --name-only`.
- For each, identifies modules whose source intersects the diff.
- Runs FEC on each pair.
- Posts one summary comment (replacing the prior one on the same PR).
- Uploads artifacts via `actions/upload-artifact@v4`.

Failure modes (must be unsurprising):

- `ERROR` from a missing macro / sv2v construct → comment lists it as
  `ERROR` with a one-line "what to do" link to the docs section. Action
  exits 0 (errors are not failures by default; configurable).
- Yosys crash → Action exits non-zero with the Yosys log surfaced.
- Timeout → `UNDETERMINED`, with the budget noted.

## First demo

One self-contained walkthrough recorded against `picorv32`:

1. Fork picorv32 to a fresh GitHub account.
2. Add the workflow file above.
3. Open three PRs:
   - **PR A:** rename a register inside `picorv32_pcpi_div` (behavior-preserving) → expect EQUIVALENT (the engine handles this case in 0.4 s).
   - **PR B:** swap MUL / MULH funct3 decode (the B9 trigger) → expect UNDETERMINED. *This is the demo's load-bearing moment:* TapeOut catches what every other reviewer would miss as "cosmetic", and refuses to call it safe.
   - **PR C:** introduce a real bug in `picorv32_axi_adapter` (`||` → `&&`) → expect NOT_EQUIVALENT with a re-simulatable counterexample.
4. Record the three PR comments side-by-side. That is the entire demo. No
   slideware.

## First public README claim

The exact text we are allowed to publish today:

> **TapeOut AI is a GitHub Action that runs formal equivalence checking on
> RTL pull requests. For every changed module, it returns `EQUIVALENT`,
> `NOT_EQUIVALENT` (with a re-simulatable counterexample), or
> `UNDETERMINED`. The check runs entirely inside your GitHub Action runner
> — no account, no backend, no API key.**
>
> *Bounded scope:* module-level equivalence on Verilog-2001 and a documented
> subset of SystemVerilog (via sv2v). See SystemVerilog support for the
> exact construct list. Hard-unsafe SV constructs (classes, foreach,
> streaming concatenation, unresolved includes) are refused with `ERROR`
> rather than silently elaborated.
>
> *Built on:* Yosys, sv2v, iverilog. Open source.

## Claims we must NOT make

Forbidden because they are not backed by `results.json` or because they
would re-introduce the B9 failure mode:

- "Full SystemVerilog support." (B3D denies this explicitly.)
- "Whole-system / SoC equivalence." (Per-module only; hierarchical
  equivalence is Phase 4+.)
- "Catches all RTL bugs." (We catch *equivalence-violating* bugs at the
  module level. Functional bugs that match between gold and gate are not
  in scope.)
- "Faster than commercial FEC." (We have no apples-to-apples comparison.)
- "Verified at scale." (Until Phase 5's eval harness publishes >100-case
  numbers, this is folklore.)
- "AI auto-fixes your RTL." (AI repair is Phase 6 and requires Phase 5
  evals first.)
- Any specific soundness percentage that isn't traceable to a checked-in
  `results.json` per [docs/TESTING_RULES.md](../../../docs/TESTING_RULES.md).

## Why this wedge is correct

1. It is **the smallest thing that proves we can build the rest**. If we
   can publish EQUIVALENT / NOT_EQUIVALENT / UNDETERMINED truthfully across
   real PRs, every other product surface (AI repair, formal properties,
   regression memory) inherits the trust.
2. It is **bottom-up** — installs in one PR, runs in one Action job, no
   procurement cycle.
3. It is **measurable** — `false_equivalent_rate` is the single number
   that determines whether the wedge is alive.
4. It is **defended by the B9 contract** — a competitor can ship a tool
   that calls AI-generated RTL "equivalent" too quickly. We can credibly
   refuse to.

## Why other framings are wrong

- "AI hardware copilot" — already crowded; can't be measured; conflates the
  generator and the verifier.
- "EDA dashboard for AI-edited RTL" — dashboards don't gate merges.
- "Hosted SaaS verification" — adds account, billing, latency before the
  first verdict. Friction kills bottom-up adoption.
- "Formal verification consultancy" — neither defensible nor scalable; the
  proof is the product, not the service.

## North-star metric

`false_equivalent_rate = 0.0` on a labeled real-RTL set, reproducibly,
across every commit to `shared/formal_equivalence.py`.

Everything else is downstream of this number.
