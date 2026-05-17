# COMPETITIVE_POSITIONING.md

**Date.** 2026-05-13.
**Status.** Refines and extends the prior
[runs/strategy_full_repo_audit/artifacts/competitive_positioning.md](../runs/strategy_full_repo_audit/artifacts/competitive_positioning.md)
in light of the billion-dollar-wedge audit.

This doc states **the defensible lane**, **who's in it**, **what they can
copy**, **what they cannot**, and **what we must prove technically**.

---

## The defensible lane

> **Formal-first + GitHub-native + MCP-distributed + fail-closed proof
> artifacts + public leaderboard.**

Five terms, all necessary, none sufficient.

| Term | What it does | Where competitors can't follow without giving something up |
|---|---|---|
| Formal-first | Every verdict is a proof primitive output, never an LLM judge. B9 contract dominates. | LLM-judge architectures (ChipAgents / Silimate / Verisium / ChipStack) would have to retrofit a proof primitive — painful for them. |
| GitHub-native | The Action runs entirely in the user's runner. No backend, no account. | Cadence / Synopsys / Siemens can't follow without cannibalizing seat licenses. |
| MCP-distributed | A single MCP tool `fec_check` is callable by any AI agent in the Claude / Cursor / Codex / ChipAgents catalog. | No commercial proof-grade MCP server exists today. MCP4EDA (research) and EDA Tools MCP (hobby) don't have the soundness primitive. |
| Fail-closed proof artifacts | `results.json` + signed audit-ledger entries + re-runnable CEX. | Tools that ship green/red without receipts ship a black box. |
| Public leaderboard | Continuously-updated `false_equivalent_rate` per AI-RTL tool per cohort. | Tool vendors can't credibly self-judge; an academic benchmark (VerilogEval / RTLLM / CVDP) is not commercially maintained. |

The combination of all five is the lane. Any single term has competitors;
the five together do not.

---

## Category map

| Category | Examples | Their game | Why we are different |
|---|---|---|---|
| **Commercial enterprise FEC** | Cadence Conformal, Synopsys Formality | Top-down sales; closed-source proof engines; per-seat licenses ($50k–$500k) | OSS-first; GitHub-native install; OSS proof substrate (Yosys); free at the wedge |
| **AI hardware copilot** | ChipAgents, Silimate, PrimisAI RapidGPT, Moores Lab, Synopsys Copilot, Siemens RTL Code Agent | Generate / suggest RTL edits; LLM-judge quality | We do not generate; we prove. Different layer of the stack. They call us; we don't compete with them on productivity. |
| **AI verification copilot** | Bronco, Verisium, ChipStack, VSO.ai, Questa One, Moores Lab VerifAgent | UVM gen + sim debug + RCA | We consume RTL diffs and emit proofs. They consume sim outputs and emit suggestions. Possible integration; not competition. |
| **Spec-to-RTL drift catch** | Visibl Semiconductors (YC W26) | On-prem closed-source Monitor + Investigate + Propose + Gate | We are OSS + GitHub-native + proof-backed. Visibl's "Gate" is a workflow gate, not a proof gate. |
| **RTL security verification** | Caspia CODAx | Pattern-match (150+ CWE-shape rules) on RTL | Different verdict type (security vs equivalence). Possible side-by-side integration. |
| **Formal property tools** | JasperGold, OneSpin, Real Intent | Property verification IP for safety-critical sub-blocks | We start at equivalence (Phase 0); property verification is Phase 7. Possible upstream integration. |
| **EDA dashboards** | Various | UI on top of existing flows | Dashboards don't gate merges. Reviews live in PRs. We are PR-native. |
| **Open-source FEC primitives** | Yosys EQY, SymbiYosys, sv2v, cocotb, Verilator | Primitives, not products | We build on top of these. Substrate, not competitors. |
| **MCP-for-EDA (research / hobby)** | MCP4EDA (arXiv 2507.19570), EDA Tools MCP, Gateflow-Plugin | MCP wrappers around synthesis / simulation / waveform | Different scope. Our MCP exposes a proof primitive; theirs expose tool sheds. |
| **Academic AI repair** | RTLFixer, R3A, SpecLoop, RTL-Repair, FixRTL | Research-stage AI patch generation with formal feedback | We bake the soundness contract into a commercial product. Phase 6 in our roadmap. |

---

## Direct competitor profiles

### Visibl Semiconductors (closest direct competitor)

| Dimension | Visibl | TapeOut |
|---|---|---|
| Distribution | On-prem; closed-source | OSS; GitHub-native; MCP-distributed |
| Customer | Mid-to-large chip cos with formal specs | OSS + small / medium chip teams + frontier AI-RTL editors |
| Verdict type | Workflow gate based on AI suggestion | Proof primitive verdict (EQUIVALENT / NOT_EQUIVALENT / UNDETERMINED) |
| Soundness metric | Implicit | Measurable `false_equivalent_rate` |
| Install motion | Enterprise sales | One PR; free; MCP catalog |
| Trust model | "We catch drift before respin" | "We prove what AI ships" |
| Sells against | Engineering procurement | Engineer's curiosity → eng manager's budget → compliance officer's mandate |

**Conclusion.** Visibl wins enterprise procurement at established
chip-co accounts. We win bottom-up + frontier AI-RTL teams + OSS
chip projects + AI-EDA tool integrations. Possible eventual
partnership: Visibl alerts on drift, we provide the proof verdict
on the proposed fix.

### Cadence Conformal / Synopsys Formality (incumbent FECs)

Direct competitors on the *verdict primitive*. Differences:

- They are closed-source; we are OSS.
- They cost $50k–$500k/seat/year; we are free at the wedge.
- They are not GitHub-native; we are.
- They do not have a public soundness benchmark; we publish ours.
- They sell into procurement; we install in one PR.

To copy us, they would have to give up the per-seat revenue model
that funds them. Structural moat, not feature moat.

### ChipAgents / Silimate / Bronco / Moores Lab

Not direct competitors on the *primitive*. They sell productivity;
we sell trust. The likely future: each integrates our MCP for the
verification part of their loop, and each publishes a soundness
score on our public leaderboard.

If any of them launches a proof-grade MCP or GitHub Action with
comparable soundness AND with a stable install motion within 6
months, that triggers a kill criterion (see
[runs/billion_dollar_wedge_discovery/artifacts/kill_criteria.md](../runs/billion_dollar_wedge_discovery/artifacts/kill_criteria.md)).

---

## What competitors can copy

In order of ease:

1. **The Yosys-based FEC primitive.** OSS; anyone can call it.
   *Mitigation:* the moat is the **soundness contract + audit chain
   + reproducible cohort**, not the primitive. A naïve copy hits a
   false-EQUIVALENT on the first sequential design.

2. **The Action surface + PR comment template.** Markdown + YAML;
   plausibly cloned in a weekend. *Mitigation:* surface is only as
   good as the engine + the audit chain + the MCP install base +
   the leaderboard. A hollow clone is a hollow demo.

3. **The MCP tool signature** (`fec_check(gold, gate, ...) -> verdict`).
   Easy to wrap. *Mitigation:* the soundness contract behind it
   (server-side B9) + the catalog presence + the artifact emission.

4. **The eval JSON schema.** Public via
   [.claude/skills/eval-harness/](../.claude/skills/eval-harness/SKILL.md).
   *Mitigation:* publishing the schema **is** the moat — copies
   have to publish their numbers in our format, which makes
   head-to-head comparison possible and embarrassing for hand-wavy
   claims.

5. **The leaderboard idea.** Anyone can publish a leaderboard.
   *Mitigation:* the leaderboard's credibility is the audit chain
   + the reproducible cohort + the time-series of public re-runs.
   Newer leaderboards have to either match our methodology or
   explain why theirs is better.

---

## What competitors cannot easily copy

1. **A reproducible, labeled, real-RTL benchmark cohort with a digest.**
   B3D's `digest 3de14b25fcd835ee` is a real thing on real OSS RTL.
   Building this for a new tool is months of work — and it has to
   come with a soundness contract or it's a vanity number.

2. **A B-number audit chain.** Every soundness failure mode we have
   ever found (B1, B4, B5, B6, B9, B3A–D, B9-followup-1, B9-followup-2)
   is a checked-in written audit of a failure mode the engine no
   longer has. Competitors arriving later must walk the same chain.

3. **The fail-closed reputation.** Trust is earned one PR at a time;
   a single shipped false-EQUIVALENT torches it. The bar is
   asymmetric — exactly how we want it.

4. **Process discipline encoded as skills/commands** ([.claude/skills/](../.claude/skills/) +
   [.claude/commands/](../.claude/commands/)). The B9 contract is
   not just code — it's a `.claude/skills/fec-soundness/` that
   future contributors invoke. Structural commitment harder to
   copy than the code.

5. **The combined install motion** — Action + CLI + MCP + leaderboard
   + audit-ledger. Each is small; the *combination* compounds.

6. **The pricing power.** OSS-first distribution funds enterprise
   contracts later. An incumbent ships a free Action only by
   cannibalizing margin. They face a structural choice we don't.

---

## What we must prove technically

| Claim | Evidence today | Required before claim is public |
|---|---|---|
| `false_equivalent_rate = 0` on labeled real-RTL | B3D: 12 mutations, 0 false EQ, reproducible | B3E ≥ 60 mutations, same digest format |
| CEX re-simulates end-to-end | B9-followup-2: 4/4 had empty `differing_outputs` (parser gap) | Parser fix + `cex_extraction_success_rate ≥ 0.8` |
| p95 ≤ N seconds on real RTL | B3D p95 = 37.58 s; B3C ibex_alu p95 = 2.64 s | B9-followup-2 strict timeout already shipped |
| Reproducible across runs | Verdict-level 12/12 across 2 passes | Continue advertising verdict-level only |
| GitHub Action installs in one PR | Not yet built | Phase 2 T4 |
| MCP server installable on Claude / Cursor catalog | Not yet built | Phase 2 T4-B |
| Eval-harness CI gate | Not yet built | Phase 5 T7 |
| First leaderboard publication | Not yet built | Phase 3 T6-B |
| Signed audit-ledger entry | Not yet built | Phase 4 T-Audit |

---

## Defensibility — one sentence

**A verification tool is defensible to the extent that its `false-safe
rate` is measurable, traceable to a checked-in run log, *and lower than
every competing tool's measured rate*.**

A leaderboard is defensible to the extent that its **methodology** is
public and reproducible.

An audit ledger is defensible to the extent that **regulated buyers
accept its format** as compliance evidence.

The triple — soundness contract + public benchmark + signed audit
artifact — is the moat. Each one is hard; the three together compound.

---

## What public OSS adoption could look like

Sequence (refined from the prior strategy audit):

1. **Phase 2 GA.** Action on the marketplace. MCP server on the Anthropic
   + Cursor catalogs. README with three working PR examples on a public
   picorv32 fork. No marketing hype.
2. **First 10 external users.** Engineers at small chip teams + frontier
   AI-RTL editors. Hand-held via GitHub issues. Track which RTL
   constructs surface as UNDETERMINED / ERROR; feed into B3F+.
3. **First 100 stars.** Bug reports become the eval set. We add a
   weekly-rebuilt benchmark cohort from anonymized failures.
4. **First leaderboard run.** Three named AI-RTL tools' soundness
   scores published. We let the data speak.
5. **First named adoption** (a public chip project running our Action
   on main). README case study, with permission.
6. **First enterprise pilot.** Compliance-driven; signed-artifact spec
   in use.

Anti-pattern to avoid (still applies from the prior audit): chasing
OpenROAD / OpenLane partnership announcements before organic OSS
adoption.

---

## Anchor

Everything above operates under the unchanged invariants:

- The B9 contract.
- [TESTING_RULES.md](TESTING_RULES.md).
- [CLAIM_BOUNDARY_STANDARD.md](CLAIM_BOUNDARY_STANDARD.md).
- [OSS_RELEASE_GATES.md](OSS_RELEASE_GATES.md).

A defensive lane that violates any of these is not defensible at all.
