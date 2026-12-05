# DEFERRED_WORK.md

These are explicit **non-goals** for the current strategy. They exist in
this repo for historical reasons (pre-pivot scaffolding) or as ideas
that surface frequently. Listing them keeps Claude Code and humans from
silently expanding scope.

Do not extend any of these as a side effect of other work. Do not
refactor them. Do not delete them either — they may yet earn their way
back in.

If a user explicitly requests work on a deferred item, push back once
with this doc, then proceed only on explicit confirmation.

---

## Deferred product surfaces

### Dashboard

Files: [dashboard.py](../dashboard.py), [dashboard_preview.html](../dashboard_preview.html).

Why deferred: history lives in workflow-run artifacts on GitHub. A
hosted dashboard adds an account, an auth flow, and a hosting cost
without adding trust. The product is the check, not the dashboard.

### Knowledge graph / KG-first architecture

Files: [kg/](../kg/), [legacy/pd_kg_data.py](../legacy/pd_kg_data.py),
[legacy/load_pd_knowledge_graph.py](../legacy/load_pd_knowledge_graph.py).

Why deferred: the differentiator is *proofs*, not graph reasoning. A
KG might earn its way in later as a memory substrate (Phase 8), but it
is not the product.

### MCP / agent orchestration platform

Files: [orchestrator/](../orchestrator/), [agents/](../agents/),
[foundation/](../foundation/).

Why deferred: TapeOut is not a "broad agent platform". The repair loop
(Phase 6) will use exactly one agent, scoped to one job, verified by
the engine. Generic orchestration is a category mistake.

### Autonomous tapeout / RTL-to-GDS

Why deferred: out of scope. We are the verification layer, not a
flow-replacement product. Stage 4 / physical design work is forbidden.

---

## Deferred enterprise / platform features

### Hosted SaaS backend

Why deferred: the OSS check runs entirely in the user's Action runner.
There is no backend to host yet. Adding one introduces an availability
dependency on us — the opposite of what an OSS distribution promises.

### Auth / SSO / RBAC

Why deferred: there is nothing to authenticate against. When a paying
customer requires it, we build it then.

### Billing

Why deferred: same. OSS check is free. Paid surfaces come later, only
when a contract has been signed contingent on them.

### Custom on-prem deployments

Why deferred: the Action runs anywhere GitHub Actions runs. On-prem
ports are a sales motion, not a product motion. Defer until contract.

---

## Deferred analytical / quality work

### Speculative optimization claims

Examples: "we'll be 10x faster than X", "we expect 95% soundness on Y",
"this should handle most real designs".

Why deferred: numbers without an eval are folklore. Every published
quality number must come from a checked-in `results.json` per
[TESTING_RULES.md](TESTING_RULES.md). If we don't have the number, the
honest answer is "not measured".

### Marketing-grade benchmarks

Why deferred: see above. We publish real metrics from real runs on
labeled sets. Cherry-picked demos go nowhere.

---

## How to revive a deferred item

1. User explicitly requests it.
2. Open a planning doc under `docs/` (e.g. `docs/PLAN_<item>.md`) that
   states *what changed* in the strategy to warrant revival, and what
   the exit criteria are.
3. Add it to [EXECUTION_ROADMAP.md](EXECUTION_ROADMAP.md) with a phase
   and exit criteria.
4. Only then write code.

No deferred item gets revived by accident.
