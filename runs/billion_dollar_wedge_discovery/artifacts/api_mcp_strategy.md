# api_mcp_strategy.md

Is API / MCP a wedge, a distribution layer, an integration layer, or a
platform layer for TapeOut AI? And what should we build, when?

This document concludes that **API/MCP is BOTH a wedge dimension and an
infrastructure layer** — and that the MCP server should be in scope from
Day 30, not deferred to Phase 6+.

This is the largest single update relative to the current
[../../../docs/STARTUP_STRATEGY.md](../../../docs/STARTUP_STRATEGY.md),
which currently treats MCP as a non-goal under DEFERRED_WORK.md.

---

## Why MCP matters more than the current strategy says

The current strategy lists "MCP / agent orchestration platform" under
[../../../docs/DEFERRED_WORK.md](../../../docs/DEFERRED_WORK.md) §
"Deferred product surfaces." The reasoning given:

> Why deferred: TapeOut is not a "broad agent platform". The repair
> loop (Phase 6) will use exactly one agent, scoped to one job,
> verified by the engine. Generic orchestration is a category mistake.

That reasoning is **correct for agent orchestration** — and *wrong*
when conflated with MCP-as-a-tool-server. They are not the same thing:

- An **agent orchestration platform** is a multi-agent runtime
  (LangChain / AutoGen / similar). Yes — that is a category mistake.
- An **MCP server** is a thin standardized interface that exposes a
  single function (`fec_check`) as a callable tool to any MCP client
  (Claude / Cursor / Codex / ChipAgents / Silimate / Verisium).

The MCP server is a **distribution layer** for the FEC engine to the
AI-agent ecosystem. It is not an orchestrator. It is not a platform of
agents. It is a 200–500-LoC wrapper that exposes one function.

DEFERRED_WORK.md §"MCP" should be amended (see
[../../../docs/PIVOT_DECISION.md](../../../docs/PIVOT_DECISION.md)).

---

## What the MCP server does

A single MCP tool, exposed by `tapeout-verify`:

```
Tool: fec_check
Description: Run formal equivalence checking on a pair of Verilog/SystemVerilog
modules. Returns one of EQUIVALENT, NOT_EQUIVALENT, UNDETERMINED, ERROR.
Bounded BMC success alone is never EQUIVALENT (B9 contract).

Inputs:
  gold: str (gold/base Verilog or SystemVerilog source)
  gate: str (gate/head Verilog or SystemVerilog source)
  module_name: str | null (explicit module to compare; null = auto-resolve,
    errors on ambiguity per B6)
  frontend: "auto" | "verilog" | "sv2v" | "yosys_sv" (default "auto")
  include_dirs: list[str] | null (search paths for `include)
  sv_defines: dict[str, str] | null (preprocessor defines for sv2v/yosys)
  define_macros: dict[str, str] | null (Verilog macro-shim after conversion)
  bmc_depth: int (default 75)
  equiv_induct_depth: int (default 10)
  timeout_seconds: int (default 60)

Output:
  verdict: "EQUIVALENT" | "NOT_EQUIVALENT" | "UNDETERMINED" | "ERROR"
  primitive: str (e.g., "equiv_induct", "bmc_seq75", "miter+sat")
  runtime_s: float
  budget_s: int
  counterexample: {cycle, inputs, gold_outputs, gate_outputs, differing_outputs, raw_text} | null
  message: str (B9 demotion reason, ERROR cause, or success summary)
  discovered_modules: {gold: [...], gate: [...]} | null
  results_json_path: str (path to the full per-call results.json artifact)
```

That's it. One tool. Documented inputs and outputs. No state. No
multi-agent magic. Pure function over RTL pair → verdict.

---

## Why this is a wedge dimension, not just plumbing

1. **AI agents that edit RTL have no oracle.** Claude / Cursor / Codex /
   ChipAgents / Silimate / Verisium are all generating RTL diffs without
   a trustworthy verification source. The first credible MCP server in
   this space becomes the default.
2. **MCP is the agent → tool standard.** As of 2026, every major coding
   agent supports MCP. The protocol exists. The catalog exists. Adding
   one server is cheap.
3. **The competitor field is empty.** Per
   [research_notes.md §11](research_notes.md#11-mcp-for-eda--early-but-real),
   MCP4EDA (research) wraps synth/sim/wave but not proof. EDA Tools MCP
   listings on mcpmarket are hobby projects. **No proof-grade MCP server
   exists.**
4. **Compounding install base.** Every Claude/Cursor user who installs
   `tapeout-verify` becomes a discovery beachhead for the GitHub Action.
   The two wedges feed each other.
5. **Pricing path is clean.** Free for OSS; metered API for high volume;
   enterprise contract for on-prem MCP.

---

## Why this is NOT a generic MCP wrapper

A "generic MCP wrapper" would expose every Yosys command, every iverilog
flag, every Verilator option — i.e., what MCP4EDA does. That's a tool
shed.

Our MCP server exposes **one function**: `fec_check(gold, gate, ...)`.
It is opinionated, soundness-contracted, and grounded in a measurable
metric. It is not a tool shed; it is a **proof oracle**.

Three things distinguish us from a generic wrapper:

1. **The B9 soundness contract is enforced server-side.** Bounded BMC
   success alone never returns `EQUIVALENT`. This is not a flag the
   caller can override.
2. **The artifact (`results.json` + CEX reproducer) ships with the
   verdict.** Callers don't just get a yes/no; they get re-runnable
   evidence.
3. **The leaderboard captures usage signals.** Optional opt-in
   anonymized aggregate metrics feed the public leaderboard at
   `tapeoutai.dev/leaderboard`.

---

## Security risks

The MCP server runs in two modes:

### Mode 1 — Local execution (default)

The server is a process the user launches on their machine. Yosys runs
in their environment. Source code never leaves their box. No network
exposure.

This is the default for OSS users. Security risk is minimal.

### Mode 2 — Hosted execution (enterprise opt-in)

For enterprise customers who want a managed `verify.tapeoutai.dev`
endpoint:

- TLS in / TLS out, no unencrypted endpoints.
- Per-customer isolated runners (no shared Yosys process between
  tenants).
- Encrypted artifact at rest.
- No log retention of customer RTL beyond the request lifecycle
  (default) or a contractually-agreed retention (per-customer).
- Audit log for compliance (Phase 4+).

The biggest concrete risk: **a customer's RTL is confidential IP**. The
local mode is the safe default for that reason.

---

## How API / MCP becomes the trust layer for other AI-EDA tools

The chain:

1. AI-EDA tool X (ChipAgents / Silimate / Bronco / Verisium / ChipStack)
   produces an RTL change.
2. To claim "this change is safe," X calls `tapeout-verify.fec_check`.
3. X embeds our verdict (or its absence) in its output.
4. Buyer of X sees the verdict; their trust in X compounds.
5. X publishes its `false_equivalent_rate` history on our public
   leaderboard.
6. The leaderboard becomes the *category benchmark*. New AI-EDA tools
   feel forced to publish their scores to compete.
7. We become *the layer underneath* — the trust primitive every AI-EDA
   tool depends on. Stripe shape.

That is how API/MCP becomes infrastructure rather than a feature.

---

## When should MCP be built

| Phase | MCP milestone |
|---|---|
| Day 1–14 | Prototype: single-file MCP server with `fec_check`. Test locally with Claude Code. |
| Day 14–30 | Beta: publish on the Anthropic MCP catalog + Cursor MCP catalog. Get 50 installs from the validation sprint. |
| Day 30–60 | v1.0: stable schema; per-call `results.json` artifacts; install docs in the OSS README. |
| Day 60–120 | Leaderboard integration: opt-in anonymized aggregate. |
| Day 120+ | Enterprise on-prem MCP licensing (Phase 5+). |

This bundles into Phase 2 (GitHub Action MVP) without expanding the
critical path. The MCP server is a 1-week project that piggybacks on the
engine package.

---

## What tools should MCP expose

**Just one:** `fec_check`.

Anti-patterns (do not do):

- Exposing every Yosys command (becomes a tool shed; that's MCP4EDA's
  niche, we are not them).
- Exposing internal engine knobs (per-case knob tuning is exactly the
  failure mode TESTING_RULES.md forbids).
- Exposing a "generate RTL" tool (we are not an RTL generator).
- Exposing a "fix this bug" tool (Phase 6 — and even then, it returns
  a verified patch, not an unverified suggestion).

If we later expose more tools, candidates are:

- `tapeout-verify.replay_cex` — re-simulate a CEX to confirm divergence.
- `tapeout-verify.list_supported_sv` — query the supported SV construct
  set.
- `tapeout-verify.score_tool` — submit a tool name + benchmark cohort
  for leaderboard scoring.

These come in v2+; v1 is just `fec_check`.

---

## How this updates the existing decisions

| Existing decision | What changes |
|---|---|
| [DEFERRED_WORK.md](../../../docs/DEFERRED_WORK.md) §"MCP / agent orchestration platform" | Amend to clarify that **MCP-as-tool-server is not deferred** — only agent orchestration is. Add the `tapeout-verify` MCP server to Phase 2 scope. |
| [STARTUP_STRATEGY.md](../../../docs/STARTUP_STRATEGY.md) §5 | Amend the "Forbidden" list: keep "broad agent platform" forbidden; add explicit MCP server to allowed surfaces. |
| [EXECUTION_ROADMAP.md](../../../docs/EXECUTION_ROADMAP.md) Phase 2 | Add T4-B: "MCP server (`tapeout-verify`) — single tool `fec_check` wrapping the same engine." |
| [SCALING_OPERATING_MODEL.md](../../../docs/SCALING_OPERATING_MODEL.md) Stage 3 | Add MCP catalog listing as a Stage 3 gate. |

These amendments are captured in
[../../../docs/PIVOT_DECISION.md](../../../docs/PIVOT_DECISION.md).

---

## Summary recommendation

| Question | Answer |
|---|---|
| Is API/MCP a wedge, distribution, integration, or platform? | **All four.** Wedge dimension, distribution channel (Anthropic + Cursor MCP catalogs), integration layer for AI-EDA tools, and the kernel of the platform play. |
| Could MCP make this more unique because Claude/Cursor/agents need a verification oracle? | **Yes — and that's the strongest non-obvious argument for moving MCP forward in the roadmap.** No commercial proof-grade MCP server exists. We can be the first. |
| When should MCP be built? | **Day 1–60, parallel to Phase 2 (GitHub Action MVP).** Single-file MCP server; one tool (`fec_check`). |
| What tools should MCP expose? | **Just one: `fec_check`.** Soundness-contracted, deterministic, artifact-emitting. |
| Why is this not a generic MCP wrapper? | Single function, B9-contracted server-side, ships with re-runnable artifact, feeds public leaderboard. Not a tool shed. |
| What are the security risks? | Local mode is the safe default. Hosted enterprise mode requires TLS + isolated runners + audit log. |
| How could this make us the trust layer for other AI-EDA tools? | Every AI-EDA tool calls us; their verdict embeds our proof; the leaderboard makes the call public; we become infrastructure. |

**Net effect on the company's wedge:** the MCP server is the
**non-obvious lift** that takes the current wedge from "proof-backed
PR review GitHub Action" (Wedge A, scored 7.45) to "AI Hardware Trust
Layer" (bundled A + K, scored 7.81 + multi-flywheel). The marginal
effort is small; the strategic differentiation is large.
