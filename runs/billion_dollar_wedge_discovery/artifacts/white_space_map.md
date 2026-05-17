# white_space_map.md

Where the AI-EDA / RTL-verification market is **saturated**, where it has
**moderate density**, and where it is **empty enough for a venture-scale
wedge to fit**.

Derived from [research_notes.md](research_notes.md) and
[competitor_overlap_matrix.csv](competitor_overlap_matrix.csv).

---

## Saturated lanes — do NOT enter as the company

| Lane | Who already owns / contests it |
|---|---|
| Spec-to-RTL generation copilot | ChipAgents, Silimate, PrimisAI/RapidGPT, Moores Lab, Siemens RTL Code Agent, Synopsys Copilot |
| UVM testbench / scoreboard / assertion gen | Bronco, ChipStack (Cadence), Verisium, Moores Lab VerifAgent, Questa One |
| Waveform / log root-cause analysis | Bronco, Verisium, Synopsys Verdi-class, Cadence Debug |
| RTL → GDSII / physical-design automation | Tattvam AI, DSO.ai, Cadence Cerebrus, Moores Lab |
| Spec-to-RTL drift catch (enterprise on-prem) | Visibl Semiconductors |
| Closed-source enterprise FEC (signoff seat license) | Synopsys Formality, Cadence Conformal |
| Property-verification IP libraries | JasperGold, OneSpin, Real Intent |

A startup that *adds another product* in any of these lanes is a feature in
disguise. We don't enter these as the primary wedge.

---

## Moderate-density lanes — viable as adjacent surfaces, not the wedge

| Lane | Who's there | Why it's not the wedge |
|---|---|---|
| RTL security pattern verification | Caspia CODAx, academic HT detection | Different verdict type; narrower buyer; adjacent integration target |
| AI repair / RTL bug fix with formal feedback | Academic only (RTLFixer / R3A / SpecLoop / RTL-Repair / FixRTL) | Right answer for Phase 6 — but cannot be the *first* product. A repair tool without a credible verification gate has nothing to be a repair *of* |
| FPGA / embedded firmware-hardware co-verification | OSS (cocotb + Verilator) + various academic | Possible adjacency for Phase 4+; not the company |
| OSS chip community tools (TinyTapeout / Efabless / Zero-to-ASIC) | Community projects | These are our distribution channels, not the wedge |

---

## Empty lanes — candidate billion-dollar wedges

The following white spaces are **empty in the public commercial landscape
as of 2026-05-13** (per the research notes). Each is a candidate for the
primary wedge:

### W1. Proof-backed RTL PR review (OSS GitHub-native)

- **Empty because:** Visibl is closest but on-prem closed-source; no
  incumbent ships a GitHub Action because doing so torpedoes their seat
  license; no AI-EDA startup ships proof verdicts because their
  architectures (LLM judge) cannot.
- **Why we fit:** the B9-sound FEC engine + SV cohort + reproducible
  digest + eval-harness discipline + GitHub-native distribution skill.
- **Status of the current wedge:** this is what TapeOut already does. The
  question is whether it is *enough* on its own.

### W2. Verification oracle MCP for AI agents that edit RTL

- **Empty because:** Claude / Cursor / Codex / ChipAgents / Silimate /
  Verisium / ChipStack / Bronco all produce RTL edits — and *none* of
  them have a trustworthy oracle for "is this edit safe?" today. They
  self-judge or rely on simulation pass/fail with unmeasured coverage.
  MCP4EDA (research) wraps synth + sim but not proof.
- **Why we fit:** our `formal_equivalence_check(gold, gate)` is the most
  natural function signature for an MCP tool the world has not yet seen.
  Soundness contract behind it is what makes it trustworthy.
- **Status:** unbuilt. Direct add-on to the engine; low marginal cost.

### W3. Public AI-RTL trust leaderboard / benchmark platform

- **Empty because:** every AI-EDA vendor reports numbers on its own
  benchmark; academic benchmarks (VerilogEval / RTLLM / RTL-Repo / CVDP)
  are not commercially maintained; nobody is the neutral oracle that
  scores AI-EDA tools against each other on a soundness contract.
- **Why we fit:** our eval-harness JSON schema + reproducible digest
  discipline + B9 contract is the *substrate* for "did the AI tool's
  output survive a real proof verdict?" Publishing this regularly is
  cheap and compounding.
- **Status:** unbuilt. Phase 5 eval-harness MVP is the precursor.

### W4. Audit / attestation layer for AI-touched RTL (compliance)

- **Empty because:** automotive (ISO 26262), aerospace (DO-254), and
  defense (CMMC, ITAR-adjacent) hardware programs are starting to face
  the question "what did the AI touch and what proves it didn't break
  behavior?" The compliance answer today is "we don't know" or "manual
  review". No commercial vendor offers signed proof artifacts as
  compliance evidence.
- **Why we fit:** our `results.json` + reproducible re-run is already
  the shape of an audit ledger entry — sign it, store it, and
  regulated buyers will pay for an attestation tier.
- **Status:** unbuilt; longer-horizon enterprise expansion vector.

### W5. Reproducible eval / regression intelligence for verification teams

- **Empty because:** every chip team has a regression set; no commercial
  vendor turns those regressions into a *living, comparable, queryable*
  intelligence layer that surfaces "which classes of bug recur, which
  CEX shapes generalize, which AI-tools cause which regressions." This
  is workflow-memory, but commercial.
- **Why we fit:** the Phase 8 substrate. Compounds once we have
  Phase 6 (AI repair) producing verified pairs and Phase 5 (eval) shipped.
- **Status:** unbuilt; later expansion.

### W6. Verified AI repair loop for RTL (commercial)

- **Empty because:** academic only. RTLFixer / R3A / SpecLoop / RTL-Repair
  / FixRTL show the recipe works; nobody ships it productized with a
  measured `repair_success_rate` and *verified-EQUIVALENT patches*
  surfacing to users. ChipAgents/Silimate ship repair as part of their
  copilot — but with no soundness gate.
- **Why we fit:** the most natural extension of our wedge —
  `EQUIVALENT or UNDETERMINED → AI patch → re-verify`. The verification
  layer we already own is what makes the repair trustworthy.
- **Status:** Phase 6. Not the *first* wedge.

### W7. Frontend / SystemVerilog semantic-risk lowering layer

- **Empty because:** sv2v exists as an OSS lowering tool but does not
  publish a semantic-risk taxonomy of which lowerings are safe. Yosys
  has no equivalent. The B3A / B3 audits we wrote are themselves
  unique IP — nobody else has a checked-in audit of SV semantic loss
  with named hard-unsafe constructs.
- **Why we fit:** B3A/B3B/B3C/B3D evidence chain + dialect_detector +
  sv_converter wrap-around.
- **Status:** part of our engine; not stand-alone wedge material.

### W8. Customer segments incumbents ignore

| Segment | Why incumbents ignore it | Why we win there |
|---|---|---|
| Small / medium chip teams (10–100 engineers) | Below $5M EDA spend threshold; sales team won't visit | OSS install = $0 friction; pricing tier matches their budget |
| OSS chip projects (picorv32, ibex, OpenRISC, OpenC910, ChipsAlliance) | No revenue; not in CRM | Each becomes a public success story + future enterprise reference |
| TinyTapeout / Zero-to-ASIC educational | Hobby budget | Builds the future engineer pipeline; community moat |
| FPGA + embedded hardware teams | Different toolchain (Vivado / Quartus) | sv2v + Yosys make their flow accessible; OSS GitHub Action is at home in their CI |
| AI-EDA tool builders themselves | They are vendors, not customers — incumbents see them as competitors | MCP + leaderboard make us their oracle; we benefit when they grow |
| Compliance / audit firms (ISO 26262, DO-254) | Not chip teams — different buyer persona | Signed proof artifact is exactly what audit firms want; new buyer |

---

## Cross-layer white spaces

These cut across multiple layers and are *especially* underserved:

1. **Trust as a category.** "AI Hardware Trust Layer" / "Proof Layer for
   AI-Era Hardware" is currently nobody's stated category. Caspia owns
   security trust; we can own behavioral / equivalence trust.
2. **Proof artifacts as a public format.** No vendor publishes a
   re-runnable proof artifact spec that other tools should consume. Our
   `results.json` schema + CEX reproducer format can become that spec.
3. **OSS + AI-agent + GitHub-native triple.** All three together (free,
   programmatic/MCP, PR-native) is empty; each pair has incumbents but
   the triple is novel.
4. **Soundness benchmarking.** No public, neutral, continuously-updated
   leaderboard for "did this AI tool's output survive a proof verdict?"
   Owning this *is* a defensible category.

These cross-layer spaces inform the **category-creation strategy** (see
[category_creation_options.md](category_creation_options.md)).

---

## Output to next layer of analysis

The wedge candidates in [wedge_candidates.md](wedge_candidates.md) are
sized against this white-space map:

- Candidates in *saturated lanes* (e.g. generic AI repair, generic AI
  verification, generic AI copilot) are graded down.
- Candidates that **own a cross-layer white space** (W1 + W2 + W3 + W4
  together) are graded up.
- Candidates that **enable a category name** are graded up.
- Candidates that depend on building in a *moderate-density lane* are
  graded down unless they are explicit Phase 2+ expansion.
