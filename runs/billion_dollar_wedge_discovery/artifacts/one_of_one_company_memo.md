# one_of_one_company_memo.md

The most ambitious but still believable version of the company.

This is the answer to "what do we become if everything works?"

---

## The company in 25 words

**TapeOut AI is the AI Hardware Trust Layer — the proof-backed
verification infrastructure every AI-EDA tool and every chip team
ends up depending on.**

## What we uniquely own

1. **The only OSS, GitHub-native, MCP-accessible, formally-sound RTL
   verdict layer.**
2. **The de facto `results.json` artifact format** that other AI-EDA
   tools, compliance audit firms, and regulated buyers cite.
3. **The public AI-RTL trust leaderboard** that prices AI-EDA tools
   against each other on measurable `false_equivalent_rate`.
4. **The B9 soundness contract** — published, regression-tested, and
   audit-trailed. Every other proof claim in the AI-EDA space lives
   in our shadow.
5. **The audit-ledger spec** — signed proof artifacts that ISO 26262 /
   DO-254 / CMMC reviewers accept as evidence.

## What we become if everything works

In 7 years, TapeOut AI is:

- The verification primitive embedded inside every Claude / Cursor /
  Codex / ChipAgents / Silimate / Verisium / Bronco / ChipStack
  agent that edits RTL.
- The default GitHub Action / GitLab CI integration on every chip
  repo, OSS and private.
- The standard-bearer for "what does it mean for an AI-touched RTL
  change to be safe?" — the way SARIF is the standard for static-
  analysis output and SBOM/SPDX is the standard for software supply
  chain.
- The trust authority every regulated chip program (automotive,
  aerospace, defense, datacenter, mobile) consults for compliance
  evidence on AI-touched IP.
- The neutral oracle whose leaderboard the entire AI-EDA market is
  benchmarked against.
- A 200–500-person company at $250M–$1B+ ARR with a public OSS
  presence, an enterprise compliance product, and a programmatic
  API / MCP business.

## Why enterprises care

Three durable reasons:

1. **Liability.** Once AI-touched RTL ships in a car / plane / defense
   system, *someone* will be held responsible for the change. The
   audit ledger is the artifact a CTO points to when asked "what
   proves this AI edit was safe?"
2. **Compliance.** ISO 26262 / DO-254 / CMMC certifications require
   traceability of every change. AI-touched RTL has no traceability
   today; we provide it.
3. **IP protection / governance.** Chip IP is the most valuable
   asset of a chip company. The VP of Engineering wants to know what
   AI touched it. Our ledger answers that.

## Why AI agents need us

AI agents that edit RTL today are blind: they generate / refactor /
repair without a trustworthy verdict source. Their internal LLM judges
are unreliable (the B9 failure shape). Their reliance on simulation
pass/fail is shallow (coverage is unmeasured). They need an oracle.

We are the oracle.

The MCP integration makes this explicit: a single MCP call —
`tapeout-verify.fec_check(gold, gate)` — returns
`(EQUIVALENT | NOT_EQUIVALENT | UNDETERMINED)` with a counterexample
or a proof artifact. Every agent loop that wants to claim "I didn't
break behavior" calls us.

## Why incumbents integrate rather than crush

The structural reasons:

| Incumbent | Why they integrate, not crush |
|---|---|
| Cadence Conformal | To ship a GitHub-native Action they would have to give up the per-seat $50k–$500k Conformal license model. Integrating with TapeOut (acquire / partner) preserves margin. |
| Synopsys Formality | Same. |
| Siemens Questa One | Same. |
| Cadence ChipStack | Their agent calls our MCP for the proof part of its loop. We make them better; they help us scale. |
| Synopsys.ai Copilot | Same. |
| Visibl | Their Monitor → Investigate → Propose → Gate loop lacks a proof gate. Integrating with TapeOut closes that gap. |
| ChipAgents / Silimate / Bronco / Moores Lab | Each adds a "verified by TapeOut" badge to their output and gains credibility. |

The only viable kill move is an acquisition — and at that point, we
have already won.

## Why this becomes infrastructure

Infrastructure is what stays after the application layer churns. The
AI-EDA application layer (RTL gen, RTL repair, UVM gen, RCA, copilots)
will see dozens of new entrants in the next 3 years. Most will fail.
The ones that survive will all need *the same things*: a trustworthy
verdict source, a public credibility metric, a compliance artifact
format.

Those are the three things we are building. We are the *layer*,
not an *application*.

## What data / proof / artifact moat compounds

| Asset | How it compounds |
|---|---|
| `results.json` corpus | Every Action / CLI / MCP call adds to it. Becomes the largest labeled corpus of proof verdicts on AI-touched RTL. Phase 8 workflow memory drinks from this well. |
| B-number audit chain | Every soundness incident becomes a regression test + a B-number audit doc. The trail is the moat. Competitors arriving later have to walk the same chain. |
| Reproducibility digest (`3de14b25fcd835ee` and successors) | Anchors every claim we publish to a runnable artifact. Competitors that don't publish digests lose the comparison. |
| Leaderboard history | A multi-quarter time series of AI-EDA tool soundness. Buyers cite our history. |
| Audit ledger | Once one regulated buyer accepts the format, every subsequent buyer in the same vertical follows. The format becomes the standard via adoption ratchets. |

These are *data-shape moats*, not feature moats. They compound with
usage, not with engineering.

## What product surface becomes the standard

| Surface | Path to standard |
|---|---|
| `results.json` schema | Adopted by AI-EDA tool vendors (forced by leaderboard) → cited by auditors → embedded in regulated workflows. |
| `cex/<module>.{v,vcd}` reproducer | Adopted by chip teams as the universal "show me the bug" format. |
| `tapeout-verify` MCP signature | Becomes the canonical interface AI agents use for "is this RTL change safe?" |
| Audit ledger entry (signed proof + commit SHA + verdict) | Becomes the SBOM-shape standard for AI-touched hardware. |

## What public benchmark / OSS motion gives us credibility

- **The leaderboard at `tapeoutai.dev/leaderboard`.** Quarterly
  re-runs of CVDP / VerilogEval / RTLLM / our own cohort on the
  output of named AI-RTL tools. Public, neutral, reproducible.
- **Real-RTL benchmark cohort.** Already digest-pinned at
  `3de14b25fcd835ee`; will grow 5–10× by Phase 2 GA.
- **B-number audit doc chain.** Every soundness incident is a public
  audit doc on the repo.
- **OSS chip community wins.** picorv32 fork + ibex fork +
  TinyTapeout adoption + ChipsAlliance integration.
- **Conference presence.** DAC 2027+ talks specifically on soundness
  rates; DVCon panels on AI-RTL trust.

## What enterprise motion gives us revenue

In order:

1. **Pro tier ($50/user/mo).** Comes from the OSS funnel. Self-serve.
2. **Team tier ($1k–$10k/mo).** Comes from Pro teams that want
   private repos / multi-repo dashboards / regression intelligence.
3. **Enterprise tier ($100k–$1M/yr).**
   - Compliance buyer (ISO 26262, DO-254, CMMC).
   - IP-protection / governance buyer at chip cos.
   - Tool-vendor licensing for high-volume MCP usage.
4. **Marketplace placement / certification fees.** Tool vendors pay
   for verified leaderboard placement + certification stamps.

A plausible Year 5 revenue mix at $100M ARR:

- Pro/Team self-serve: $20M
- Enterprise compliance contracts: $50M (50 × $1M avg)
- API/MCP metered: $20M
- Certification fees + marketplace: $10M

## Tagline

**"We prove what AI ships."**

Already in [../../../docs/STARTUP_STRATEGY.md](../../../docs/STARTUP_STRATEGY.md). Preserved.

Brand alt: **"The trust layer for AI-era hardware."** (For
enterprise / compliance audiences.)

## What stops the company

Failure modes in order of severity:

1. **One published false EQUIVALENT on a real user repo.** Torches
   trust permanently. Mitigation: the B9 contract + regression
   suite + roll-back-on-incident policy.
2. **Incumbent ships a free GitHub Action with comparable soundness
   before we have audit-ledger / MCP differentiation.** Unlikely
   (cannibalizes their seat licenses), but possible. Mitigation:
   ship MCP + leaderboard first.
3. **AI-RTL adoption stalls at frontier shops.** Then the AI-edits-
   need-trust premise weakens. Mitigation: extend the trust layer
   to *human-written* RTL too; the proof primitive doesn't care
   who wrote the diff.
4. **Compliance buyers don't accept signed proof artifacts.**
   Mitigation: get one regulated buyer to use it before broadening;
   make the spec audit-firm-friendly from day 1.
5. **OSS adoption stays at the hobbyist tier.** Mitigation:
   handpick the first 50 chip teams; concentrate on real production
   PR cohorts; publish the case studies.

## What success looks like at each year

| Year | Public signal |
|---|---|
| 1 | 5,000 GitHub Action installs; 3 named AI-EDA tools on the leaderboard; first 10 paying Pro teams; B-number audit chain at B12+. |
| 2 | 25,000 installs; 10 AI-EDA tools on the leaderboard; first enterprise contract signed; audit-ledger spec published. |
| 3 | 100,000 installs; first 5 enterprise contracts; first regulated buyer using the audit ledger in production; MCP installed by 1+ frontier AI agent. |
| 5 | 500,000 installs; 50+ enterprise contracts; MCP is a default integration on Claude/Cursor/Codex; the leaderboard is the cited standard at DAC. |
| 7 | 1M+ installs; the artifact format is referenced by ISO 26262 / DO-254 / CMMC guidance; AI-EDA tool vendors compete on our leaderboard. |

## The category in one sentence

**The AI Hardware Trust Layer is the verification infrastructure that
sits underneath every AI-EDA tool, every chip team's CI, and every
regulated chip program — proving what AI ships.**

That is the company we are choosing to build.
