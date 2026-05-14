# ARCHITECTURE_ROADMAP.md — TapeOut AI

The layered architecture for the product and the sequencing for getting
there. Pairs with [EXECUTION_ROADMAP.md](EXECUTION_ROADMAP.md) (which
lists *phases and exit criteria*) and
[runs/strategy_full_repo_audit/artifacts/architecture_plan.md](../runs/strategy_full_repo_audit/artifacts/architecture_plan.md)
(which lists *layers and what each one is allowed to do*).

Last reviewed: 2026-05-12 (strategy_full_repo_audit).

---

## Layers (eight)

```
┌──────────────────────────────────────────────────────────────────┐
│ 8. Workflow memory / regression intelligence  (Phase 8, maybe)   │
├──────────────────────────────────────────────────────────────────┤
│ 7. AI repair loop  (Phase 6)                                     │
├──────────────────────────────────────────────────────────────────┤
│ 6. PR review surface  (Phase 2 + Phase 4)                        │
├──────────────────────────────────────────────────────────────────┤
│ 5. Artifact system (results.json + logs + cex/*)  (Phase 2/3)    │
├──────────────────────────────────────────────────────────────────┤
│ 4. Verdict policy: EQUIVALENT/NOT_EQUIVALENT/UNDETERMINED/ERROR  │
├──────────────────────────────────────────────────────────────────┤
│ 3a FEC | 3b Property FV (Phase 7) | 3c Simulation (CEX replay)   │
├──────────────────────────────────────────────────────────────────┤
│ 2. Frontend: V2001 | sv2v | yosys-sv | deny-list                 │
├──────────────────────────────────────────────────────────────────┤
│ 1. Input / change detection (PR diff | local workdir | files)    │
└──────────────────────────────────────────────────────────────────┘
```

For each layer's "now / next / later / maybe never" decomposition, see
[architecture_plan.md §"Layer summary table"](../runs/strategy_full_repo_audit/artifacts/architecture_plan.md).

---

## Time horizon

| Horizon | Layers active | Surfaces |
|---|---|---|
| **Day 0 (today)** | 2, 3a, 4, partial 5 (per-run artifacts under `runs/`) | Python API only |
| **30 days** | + strict timeout (4); + B3E cohort (2); + eval harness MVP (5) | Python API + `make eval` |
| **60 days** | + GitHub Action MVP (1, 5, 6); + CLI (1, 5); + CEX quality (4) | Action + CLI |
| **90 days** | + CI eval gate (5); + first public README; + B7 memory abstraction research (3a) | Public OSS |
| **180 days** | + AI repair loop (7) gated on eval-harness stability | Repair-verified patches |
| **Later** | + Property FV (3b, Phase 7) | Property checks |
| **Maybe** | + Workflow memory (8, Phase 8) | Regression intelligence |

The "later / maybe" rows are aspirational. They do not enter the
implementation queue without:

1. A passing eval harness on the layer below
2. An explicit user decision
3. Updates to [EXECUTION_ROADMAP.md](EXECUTION_ROADMAP.md) with new
   phase exit criteria

---

## Dependencies between layers

- Layer 1 (input detection) depends on Layer 2 (frontend) because we need
  to know if a file is V2001 or SV before deciding whether to require
  sv2v.
- Layer 3a (FEC) is the only layer that produces verdicts. Layer 4
  (policy) is *enforcement*, not generation.
- Layer 5 (artifacts) is downstream of Layer 4. The summary comment
  (Layer 6) reads only from results.json, never directly from the
  engine.
- Layer 7 (AI repair) consumes Layer 5 (CEX from artifacts) and produces
  patches that re-enter Layer 3a (FEC) for verification. **Repair without
  re-verification is forbidden.**
- Layer 8 (memory) is purely advisory to Layer 7. It does not enter the
  Layer 3a / 4 verdict path.

---

## What every layer must satisfy

Per [TESTING_RULES.md](TESTING_RULES.md):

1. Unit tests for the layer's contract.
2. At least one real RTL case exercising the layer.
3. At least one negative / broken case.
4. Failure-mode documentation.
5. JSON benchmark artifact (where verdicts are produced).
6. Explicit claim boundary: what works / what does not work / what is
   unknown.
7. Mean and p95 runtime measurement (where wall-clock matters).
8. **`false_equivalent_rate = 0`** if the layer touches the verdict
   chain.

A layer that misses any of these is "not product-ready" by default,
regardless of how clean its code looks.

---

## Hard architectural commitments

These cannot be relaxed without a CLAUDE.md amendment:

| Commitment | Where enforced |
|---|---|
| The only path to `EQUIVALENT` is an unbounded proof primitive (`equiv_induct` / `tempinduct` / `equiv_status -assert`). | `shared/formal_equivalence.py:formal_equivalence_check` auto branch |
| Bounded BMC pass alone demotes to `UNDETERMINED`. | Same; B9 contract |
| Hard-unsafe SV constructs are refused with `ERROR` on every frontend. | `foundation/dialect_detector.py:hard_unsafe_sv_features` |
| Ambiguous module resolution returns `ERROR` (B6 strict resolver). | `shared/formal_equivalence.py:_resolve_module` |
| Reproducibility is verdict-level, not byte-level. | B9-followup `RESULTS.md §8` |
| One agent in Phase 6, scope = "consume CEX, propose patch, verify with FEC". | This doc + agent_reuse_audit.md |
| Memory layer (Phase 8) is advisory to the repair loop, not a verdict input. | This doc + kg_rag_reuse_audit.md |

---

## What architectural changes require what evidence

| Change | Required evidence |
|---|---|
| New SV construct on the supported list | Identity+mutation pair under `runs/b3X_*/`; eight-metric results.json; `false_equivalent_rate = 0` |
| New frontend (e.g. yosys-slang) | New B-number audit doc; semantic-risk table per B3 audit; deny-list update with reason |
| New proof primitive | B-number audit doc; regression test that fails without the primitive; full unit suite still green; eval-harness rerun |
| Loosening the B9 contract | **Forbidden.** Requires a CLAUDE.md amendment first. |
| Removing a DEFER component | Cleanup PR with grep evidence of zero use; staged commits each green on the full test suite |

---

## Cross-references

- Phases + exit criteria: [EXECUTION_ROADMAP.md](EXECUTION_ROADMAP.md)
- Hard rules + reporting standard: [CLAUDE.md](../CLAUDE.md)
- Testing discipline: [TESTING_RULES.md](TESTING_RULES.md)
- Strategy + wedge: [STARTUP_STRATEGY.md](STARTUP_STRATEGY.md)
- Reuse decisions: [KG_RAG_REUSE_DECISION.md](KG_RAG_REUSE_DECISION.md),
  [AGENT_REUSE_DECISION.md](AGENT_REUSE_DECISION.md)
- 30/60/90 plan: [runs/strategy_full_repo_audit/artifacts/roadmap_30_60_90.md](../runs/strategy_full_repo_audit/artifacts/roadmap_30_60_90.md)
- Layer-by-layer plan: [runs/strategy_full_repo_audit/artifacts/architecture_plan.md](../runs/strategy_full_repo_audit/artifacts/architecture_plan.md)
