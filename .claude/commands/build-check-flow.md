---
description: Design the OSS GitHub-native check flow — the GitHub Action and CLI that wrap the FEC engine into a one-PR-to-install verification check on a hardware repo. Planning-only command; produces a plan doc, not an implementation.
---

# /build-check-flow

Design (do **not** yet implement) the OSS GitHub-native check flow.

The output of this command is a plan doc at
`docs/CHECK_FLOW_PLAN.md` plus a `runs/check_flow_design/` directory
with any prototypes or wireframes referenced from the plan.

**Inputs you need from the user before starting:**

- which scope to plan: minimum viable Action only? Action + CLI?
  Action + CLI + library entry point?
- which target repos are the validation set (a few real open-source
  Verilog/SystemVerilog repos we'd want green on day 1)
- any non-default config the plan must support (most plans should pick
  zero-config defaults)

---

## What the plan must cover

### 1. Install UX

- The exact YAML block a user adds to their repo. Must match the north
  star in
  [.claude/skills/github-native-distribution/SKILL.md](../skills/github-native-distribution/SKILL.md)
  — one `uses:` line, no tokens, no config file.
- The exact CLI invocation for local use: `tapeoutai check`.
- The exit-code contract for both surfaces.

### 2. What the Action does, step by step

- How it determines "the changed RTL" — likely diff vs the PR base SHA.
- How it identifies module pairs (gold = base, gate = head).
- How it invokes the FEC engine from `shared/formal_equivalence.py`.
- Where it writes artifacts (`runs/local/...` inside the runner) and
  how they become workflow-run artifacts visible from the PR.
- How it posts the summary comment on the PR (template in
  [.claude/skills/formal-review/SKILL.md](../skills/formal-review/SKILL.md)).

### 3. Output schema

The plan must explicitly adopt the JSON schema from
[.claude/skills/eval-harness/SKILL.md](../skills/eval-harness/SKILL.md)
for `results.json`. Action artifacts and CLI output read from the same
schema.

### 4. Failure modes

For each, specify the user-visible behavior:

- design uses macros / `` `define`` we don't support yet (B4) →
  `UNDETERMINED` with a clear reason, link to roadmap
- design uses SystemVerilog features we don't support yet (B3) →
  `UNDETERMINED` ditto
- multiple top-level modules / unclear module mapping (B6) →
  `UNDETERMINED` ditto
- Yosys crash / OOM → action fails red, with the Yosys log in artifacts
- timeout → `UNDETERMINED`, runtime recorded, next-action hint

### 5. Trust boundary

Be explicit about what the OSS check **does not** prove:

- only proves equivalence of changed modules
- does not prove system-level behavior
- does not check timing, area, or power
- does not check formal properties (deferred — see EXECUTION_ROADMAP.md)

This belongs in the README the Action publishes alongside the
marketplace listing.

### 6. Validation plan

Per [docs/TESTING_RULES.md](../../docs/TESTING_RULES.md), the plan
must define:

- a target validation set: at least one real OSS RTL repo plus the
  internal FSM/picorv32 benchmark suite
- unit tests for the Action shim and the CLI wrapper
- integration tests: a fixture repo with synthetic PRs (one
  equivalent, one not-equivalent, one undetermined) that the Action
  must classify correctly
- runtime measurement on the validation set
- a `runs/check_flow_*/RESULTS.md` skeleton ready for the
  implementation phase

### 7. Open questions

End with a section listing every decision the plan defers to
implementation. No fake clarity.

---

## What this command does NOT do

- It does not write `action.yml`, the CLI entry point, or any code
  under `cli.py` / a new `tapeoutai/` package. Implementation comes
  later, after the plan is approved.
- It does not change `shared/formal_equivalence.py`.
- It does not promise a launch date.
- It does not invent a config-file format. Defaults first; if a
  config file is needed, the plan justifies it case by case.

---

## Standard task report

Five-section report at the end:

1. Files changed (`docs/CHECK_FLOW_PLAN.md` and anything under
   `runs/check_flow_design/`)
2. Commands run (likely empty — this is a planning command)
3. Tests run (likely empty — this is a planning command)
4. Blockers — every open question that needs a user decision
5. Next prompt — the implementation prompt for the first slice of the
   plan, scoped tight (e.g. "implement just the CLI happy path against
   a synthetic equivalent pair, no Action yet")
