# TapeOut AI — Architecture Plan

The product is **proof-backed RTL review for GitHub**. This document is the
ideal architecture for that product, in layers, with explicit phasing.

The B9 soundness contract dominates every layer: a bounded BMC pass never
implies forever-equivalence; `UNDETERMINED` and `ERROR` are first-class
verdicts; `EQUIVALENT` only comes from an unbounded proof primitive
(`equiv_induct`, `tempinduct`, or full `equiv_status -assert`).

---

## Layer 0 — Source of truth

| Concern | Mechanism | Status |
|---|---|---|
| Engine | [shared/formal_equivalence.py](../../../shared/formal_equivalence.py) | NOW (1904 LoC; B1+B4+B5+B6+B9+B3B+B3C land) |
| Unit contract tests | [tests/unit/test_formal_equivalence.py](../../../tests/unit/test_formal_equivalence.py) | NOW (205 passing) |
| Integration / real RTL | [tests/integration/test_sv_real_rtl*.py](../../../tests/integration/) | NOW |
| Run logs | [runs/](../../../runs/) per audit | NOW |

The architecture below sits on top of these. **No layer is allowed to weaken
their contract.**

---

## Layer 1 — Input / change detection (NOW for CLI; NEXT for Action)

Inputs:

- a pair of Verilog/SV files (gold = base, gate = head) — current FEC entrypoint
- a Git diff range (`base SHA` vs `head SHA`) — Phase 2 GitHub Action
- a working tree — Phase 3 CLI

Outputs to Layer 2: `List[(module_name, gold_text, gate_text, include_dirs, sv_defines, define_macros)]`.

Change detection rules:

- Identify modules whose source intersects the diff hunks.
- Skip modules whose only changes are whitespace / comments — `EQUIVALENT` is
  trivial and adds noise; surface them in a "skipped" count only.
- Refuse generated files declared via a top-level config (e.g. files matching
  `.tapeoutai/ignore`). Default: no ignore list.

What the B9 contract gives us here for free: if we cannot identify the
gold/gate module pair unambiguously, we return `ERROR` (B6 strict resolver).
We never silently pick one.

---

## Layer 2 — Frontend handling (NOW for V2001 + safe SV + sv2v SV)

```
Inputs ── classify_dialect ──┐
                              │
                              ├── pure V2001 → pass-through to Yosys
                              │
                              └── SV detected:
                                    ├── hard-unsafe (class, foreach, streaming, unresolved \include) → ERROR (deny-list)
                                    ├── sv2v-required (package, interface, modport, package_import):
                                    │       sv2v installed → sv2v lowering → V2001 → Yosys
                                    │       sv2v absent    → ERROR
                                    └── safe-subset SV → yosys-native -sv lowering
```

This is exactly what `shared/formal_equivalence.py:_preelaborate_sv` already
does. The architecture commitment is: **the deny-list and the sv2v-required
gate are the load-bearing semantic-loss firewall.** Adding new SV constructs
means deciding which side of the gate they go on, with evidence.

### Future SV expansion (B3E and beyond — LATER)

- Production ibex submodules (id_stage, multdiv_fast, decoder) — bring under
  the B3D harness
- `\include` chains end-to-end through ibex_core
- Optional: `yosys-slang` plugin as a third frontend channel for fastness;
  requires a B3-style audit before adoption
- Surelog/UHDM only if customer evidence demands it; not a wedge priority

### What is explicitly NOT in this layer (MAYBE_NEVER)

- Vendor SV elaborators (Synopsys/Cadence) — closes source-code trust
- A new homegrown SV parser — sv2v + yosys-slang exhaust the OSS frontier

---

## Layer 3 — Proof engines

### Layer 3a — FEC (NOW)

The `equiv_flow` cascade (`equiv_make → equiv_struct → equiv_simple →
equiv_induct`) is the *only* path to a sound `EQUIVALENT`. The `miter+SAT`
path is used to:

1. Produce a counterexample on `NOT_EQUIVALENT` (BMC pass within depth N can be
   trusted *as a witness*, never as a proof of safety).
2. Cross-check the equiv path. Disagreement → `UNDETERMINED`.

Knobs (default + tuned set):

- `bmc_depth` (default 50; B9-followup recommendation: 75 once timeout
  enforcement lands)
- `equiv_induct_depth` (default 10; raise per design when needed)
- `timeout_seconds` (currently soft; B9-followup-2 makes it hard)

### Layer 3b — Formal property verification (LATER, Phase 7)

Beyond equivalence: prove user-written SVA / `assert property`. Plan deferred
until after Phase 5 has an eval harness in place. Same B9-style contract:
unbounded primitive required for any positive claim.

### Layer 3c — Simulation as fallback / ground truth (NEXT)

iverilog/Verilator as:

1. CEX validator — every counterexample re-simulates and reproduces the
   divergence end-to-end. Already required by the eval-harness skill's
   `cex_extraction_success_rate` metric.
2. Differential probe for engine sanity — if simulation diverges but FEC says
   EQUIVALENT, that is a B9-class incident.

Not used as a verdict source. The wedge is *proof*, not simulation.

---

## Layer 4 — Verdict policy (NOW; do not weaken)

| Verdict | Allowed sources | Surface |
|---|---|---|
| `EQUIVALENT` | `equiv_flow` returns EQUIVALENT; `equiv_induct` proved; `equiv_status -assert` zero unproven | green ✓; primitive name + runtime; collapsible proof details |
| `NOT_EQUIVALENT` | miter+SAT found a CEX reachable from reset; CEX re-simulates | red ✗; counterexample block (inputs / outputs / cycle / reproducer command) |
| `UNDETERMINED` | engine disagreement; depth/budget exhausted; equiv inconclusive AND miter only proved BMC | yellow ⚠; what-was-tried; "next action" hint |
| `ERROR` | parse failure; unsupported construct (deny-list); ambiguous module resolution; sv2v missing for SV2V_REQUIRED features | dark red ✗; actionable diagnostic + remediation |

**Hard rules** (already enforced in code):

- Bounded BMC pass alone → `UNDETERMINED`, never `EQUIVALENT`
- equiv disagreement with miter → `UNDETERMINED`
- Hard-unsafe SV construct → `ERROR`, even on sv2v frontend

---

## Layer 5 — Artifact system (NEXT for CLI; NEXT for Action)

Every run produces one canonical artifact tree, matching the eval-harness JSON
schema:

```
runs/<run_name>/
  scripts/        # deterministic re-runner
  rtl/            # gold + gate inputs (preserved verbatim)
  logs/           # Yosys + sv2v stderr/stdout (one file per module)
  results/
    results.json  # eval-harness schema (the eight metrics)
  artifacts/
    cex/<module>.{v,vcd}   # counterexample reproducer (NOT_EQUIVALENT only)
    summary.md             # human-readable summary
```

CLI writes to `./runs/local/<timestamp>/`. Action uploads the same tree to
the workflow run via `actions/upload-artifact`.

**Reproducibility commitment:** verdict-level reproducibility, not byte-level.
A second run on the same input produces the same `{status, primitive,
counterexample.cycle, counterexample.differing_outputs}` tuple. This was
empirically observed in B9-followup; we keep advertising the same scope.

---

## Layer 6 — PR review layer (NEXT, Phase 2)

GitHub Action posts a single summary comment per run, matching the
[formal-review skill](../../../.claude/skills/formal-review/SKILL.md)
template. Rules:

- One row per module. No nested rows.
- Verdict only — no editorializing.
- Three icons (✓ ⚠ ✗). No emoji storm.
- Counterexample blocks include a one-line `iverilog … && vvp …` reproducer.
- Artifacts uploaded to the workflow run; the comment links to them.

What this layer **does not** do:

- Hosted state. Comment is plain markdown. History is the workflow-run
  artifacts on GitHub.
- Auto-resolve. Reviewer decides what to do with a yellow/red verdict.
- Suggest patches. AI repair (Phase 6) is gated on the eval harness.

---

## Layer 7 — AI repair loop (LATER, Phase 6)

When the engine says `NOT_EQUIVALENT`, an AI agent proposes a patch. The
engine then verifies the patch. Only proof-verified patches surface to the
user. Hard rules:

- One agent. Scope: one job (consume CEX → propose patch → verify with FEC).
- Bounded retries (≤3) per CEX.
- `repair_success_rate` measured against a labeled set before any user surface.
- A repaired patch that returns `UNDETERMINED` is not a success.
- The agent uses `agents/stage1_healing` prompt patterns as a starting point,
  but the verification harness is the FEC engine, not the existing pipeline.

What we do **not** do here:

- Multi-agent orchestration. (Category mistake — see DEFERRED_WORK.md.)
- Suggest patches without verification. That is exactly what the wedge
  exists to prevent.

---

## Layer 8 — Workflow memory / regression intelligence (MAYBE, Phase 8)

If and only if Phase 6 produces enough verified (CEX → patch) pairs to be
useful, build a **content-addressed proof-artifact store**:

- Storage: a Git-tracked directory (or, later, a small SQLite). Not Neo4j.
- Schema: `(repo, module, commit_sha, mutation_class, verdict, cex_hash,
  repair_patch_hash, status)`.
- Retrieval: similarity over `mutation_class` + module structure → past CEX
  / past repair attempts.
- Reuse from existing repo: the *shape* of `kg/opensource_miner.py`'s
  commit-walk is reusable. The Neo4j substrate is not.

**This is the only KG/RAG path that strengthens the wedge.** It comes after
the wedge has shipped, after evals exist, after AI repair works. Before that,
KG/RAG is a side quest.

What this layer **does not** do:

- Power a generic copilot.
- Power a generic agent platform.
- Replace per-PR FEC. (The store is a hint, never a verdict.)

---

## Cross-cutting: serialization and the FEC blast radius

[PARALLEL_WORKFLOW.md](../../../docs/PARALLEL_WORKFLOW.md) defines the
serialization rules. The architecture commitment is to keep the FEC blast
radius small enough that exactly one engineering session at a time edits
`shared/formal_equivalence.py`, while planning, eval, and surface work
parallelize freely. The recent B3B → B3C → B3D sequence is the proof of
concept.

---

## Layer summary table

| Layer | NOW | NEXT (30d) | LATER (90d) | MAYBE_NEVER |
|---|---|---|---|---|
| 1 input | file pair | git diff in Action; local workdir in CLI | — | hosted state |
| 2 frontend | V2001 + sv2v + yosys-sv (B3A–D) | B3E ibex submodules | yosys-slang | vendor SV elaborators |
| 3a FEC | equiv + miter (B1/B4/B5/B6/B9) | B9-followup-2 timeout; B7 memory abstraction | hierarchical FEC | hand-rolled SAT solver |
| 3b property FV | — | — | SVA / property checks (Phase 7) | full-system FV |
| 3c sim | CEX re-sim by hand | cocotb CEX-replay harness in eval | sim-as-ground-truth in Phase 5 | sim-as-verdict |
| 4 verdict | three + ERROR | — | — | confidence scores |
| 5 artifacts | per-run JSON + logs | CLI writes results.json; Action uploads | counterexample VCDs | hosted artifact DB |
| 6 PR review | — | Action posts summary comment (Phase 2) | per-line annotations (Phase 4) | hosted dashboard |
| 7 AI repair | — | — | one agent, FEC-verified (Phase 6) | multi-agent platform |
| 8 memory | — | — | proof-artifact store (Phase 8, if earned) | KG-first product |
