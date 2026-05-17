# wedge_candidates.md — 21 candidate company wedges

Generated against the white-space map and competitor matrix. Each
candidate has a one-line description, first user, first buyer, painful
workflow, why-now, defensibility, repo fit, MVP plan, distribution +
expansion + pricing path, risks, YC/investor story, kill criteria,
validation questions.

The shortlist (top 5) is in [top_5_wedge_memos.md](top_5_wedge_memos.md).

---

## A. Proof-backed RTL PR review (current wedge)

- **One-liner.** One-PR-to-install GitHub Action that returns
  `EQUIVALENT` / `NOT_EQUIVALENT` / `UNDETERMINED` per changed module.
- **First user.** A hardware engineer at an OSS or internal Verilog/SV
  repo that uses Claude/Cursor/Copilot to edit RTL.
- **First buyer.** Same engineer (free); paid tier later.
- **Painful workflow.** Reviewing AI-generated diffs by eye and trusting
  unit tests for behavior preservation.
- **Why now.** AI-generated RTL is already in production at frontier
  shops; reviewers don't trust the diff but can't disprove it.
- **Why venture-scale.** Becomes the platform around which Phases 2–8
  (CLI, MCP, repair, audit, memory) compound.
- **Why competitors don't own.** Visibl is closest but on-prem closed.
  Cadence/Synopsys can't ship a free Action without cannibalizing
  seat-license revenue. ChipAgents/Silimate don't ship proof verdicts.
- **Why competitors could copy.** The Action surface is markdown +
  YAML. The moat must be the soundness contract + audit chain + eval
  cohort.
- **Proof/FEC fit.** Core engine = wedge.
- **SV fit.** `_preelaborate_sv` + dialect_detector + sv2v already plumbed.
- **Old KG/RAG.** Not needed for MVP. Phase 8 only.
- **Old agents.** Not needed for MVP. Phase 6.
- **API/MCP.** Distribution channel for AI agents (W2).
- **14-day MVP.** Action runner + summary comment + artifact upload
  on fixture repo.
- **30-day MVP.** Three demo PRs on public picorv32 fork; marketplace
  listing draft.
- **90-day MVP.** Marketplace v1 + 10 OSS adopters + eval-harness CI gate.
- **Distribution.** GitHub Marketplace + OSS chip community + Hacker
  News post on "did AI break your RTL?" demo.
- **Enterprise path.** Hosted artifact archive → audit trail → ISO 26262
  attestation tier.
- **Pricing.** OSS free; team $20–200/user/mo; enterprise $50k–$1M/yr.
- **Technical risk.** SV coverage outside ibex_alu cohort is unknown;
  full picorv32 top still UNDETERMINED at scale.
- **Market risk.** Adoption curve too shallow if AI-RTL isn't yet
  large fraction of PRs at potential buyers.
- **Competition risk.** Visibl's drift-catch framing wins enterprise
  procurement; ChipAgents adds a "verify" tab.
- **YC story.** "GitHub Action for chip verification. Engineer installs
  it Friday; their AI-generated RTL gets a proof verdict. We're the
  first verification primitive ChipAgents/Cursor/Claude can call to
  know they didn't break anything."
- **Kill criteria.** <1,000 OSS users in 12 months despite free
  install; ≥1 reported false EQUIVALENT in the wild; incumbent
  ships GitHub Action with comparable soundness.
- **Validation questions.**
  - "How many RTL PRs/week do you review where the diff was written
    or assisted by AI?"
  - "What signal would you need from a tool to trust an AI-edited
    diff at merge time?"
  - "Would you install a GitHub Action that ran formal equivalence
    in your CI for free?"

## B. Independent verification firewall for AI-generated RTL from any tool

- **One-liner.** "We're the proof layer for every AI-EDA tool's
  output." Acts as a third-party verdict source that ChipAgents /
  Silimate / Cursor / Claude / Bronco can call.
- **First user.** Tool builder (e.g. AI-EDA startup CTO) who needs a
  soundness gate they can publish in their own marketing.
- **First buyer.** Same — or the chip-team that wants to know which
  AI-EDA tool's output is safe.
- **Painful workflow.** AI-EDA tool builders self-judge; chip teams
  cannot tell which AI tool's output is actually safe.
- **Why now.** AI-EDA tool fragmentation is rising fast; no neutral
  oracle exists.
- **Why venture-scale.** Becomes pricing-power infrastructure (Stripe-
  shape) — every AI-EDA tool that grows feeds our usage curve.
- **Why competitors don't own.** ChipAgents/Silimate can't credibly
  judge themselves; Cadence/Synopsys won't audit competitors.
- **Why competitors could copy.** Cadence could pivot Conformal to be
  cloud + API-priced. The structural moat is OSS + bottom-up.
- **Repo fit.** Engine + MCP + leaderboard.
- **14-day MVP.** Hosted endpoint at `verify.tapeoutai.dev` plus a
  `tapeout-verify` MCP server.
- **30-day MVP.** Three named AI-EDA tools running their output
  through us as a public credibility signal.
- **90-day MVP.** A public leaderboard at `tapeoutai.dev/leaderboard`.
- **Distribution.** API + MCP + leaderboard PR.
- **Enterprise path.** Same as A plus tool-vendor co-marketing.
- **Pricing.** Free for OSS / starter; metered API for high volume;
  enterprise contract for compliance tier.
- **Technical risk.** Same as A.
- **Market risk.** Tool vendors won't admit they need a third-party
  oracle.
- **Competition risk.** ChipAgents could spin up its own "leaderboard."
- **YC story.** "Stripe for AI-EDA trust."
- **Kill criteria.** Zero AI-EDA tools willing to be benchmarked
  in 90 days.
- **Validation questions.**
  - "Would you publish a `false_equivalent_rate` number on your tool's
    output if a third party ran it?"
  - "Would you pay $X/month to have your tool's output continuously
    benchmarked against competitors on a public leaderboard?"

## C. Open-source RTL CI platform / GitHub-native EDA checks

- **One-liner.** Vercel-for-chips: a curated bundle of OSS EDA checks
  (FEC + lint + Verilator sim + cocotb + sv2v) wrapped as one
  one-PR-install GitHub Action.
- **First user.** TinyTapeout / Zero-to-ASIC / Efabless / FPGA OSS
  developer.
- **First buyer.** Same (free); paid tier for private repos /
  faster runners.
- **Painful workflow.** OSS chip teams glue OSS EDA tools by hand;
  rarely run them in CI.
- **Why now.** OSS chip community is growing (TinyTapeout > N
  thousands of designs).
- **Why venture-scale.** Defensible if we own the *standard* — the
  artifact format + Action template + leaderboard.
- **Why competitors don't own.** Cadence/Synopsys don't care about
  OSS hobbyists. Incumbents don't ship GitHub Actions.
- **Why competitors could copy.** YosysHQ itself could ship a
  better-curated Action.
- **Repo fit.** Engine + benchmarks + Action skeleton.
- **MVP.** Bundle FEC + Verilator + cocotb starter; ship as one Action.
- **Distribution.** TinyTapeout / Zero-to-ASIC community first.
- **Pricing.** OSS free; team faster runner; enterprise private repo.
- **Risks.** Could end up as a thin wrapper without enough proof
  differentiation (becomes feature in disguise).
- **YC story.** "Vercel for chips — but proof-backed."
- **Kill criteria.** OSS chip community adoption flat after 6 months.
- **Validation questions.**
  - "Do you run any EDA tool in CI today?"
  - "What stops you?"

## D. SystemVerilog semantic-risk frontend / safe lowering layer

- **One-liner.** A library + service that classifies SV constructs by
  semantic risk and refuses to silently lossy-lower them.
- **First user.** Anyone who writes SV and integrates with Yosys-based
  tools.
- **First buyer.** Tool vendors who need a safe lowering library.
- **Painful workflow.** sv2v + yosys-native have silent semantic loss
  on packages / interfaces / modports; teams discover this in prod.
- **Why now.** Adoption of OSS SV stack is rising; B3A audit shows
  the gap.
- **Why venture-scale.** Probably *not* — too narrow as a standalone
  company; better as a competitive moat dimension of A.
- **Repo fit.** Excellent (dialect_detector + sv_converter + B3 docs).
- **YC story.** Weak — too narrow.
- **Verdict.** Component of A, not standalone wedge.

## E. Counterexample explanation + debug intelligence

- **One-liner.** Make `NOT_EQUIVALENT` reviews actionable — explain the
  CEX in plain language, link to the offending RTL line, suggest a fix.
- **First user.** Reviewer of an AI-edited diff.
- **First buyer.** Same.
- **Painful workflow.** Yosys CEXes are raw waveform-shaped and hard
  to read.
- **Why now.** AI can do the explanation cheaply.
- **Why venture-scale.** Standalone weak; strong feature inside A or H.
- **Repo fit.** Good (CEX rendering work + Phase 4 plan).
- **Verdict.** Feature of A.

## F. Workflow memory / proof KG for hardware teams

- **One-liner.** Workflow-memory that remembers which AI-introduced
  mutations recur, which CEXes generalize, which classes of bug AI
  tends to introduce.
- **First user.** Verification lead.
- **First buyer.** Enterprise — team subscription tier.
- **Painful workflow.** Same bugs recur; no shared lesson learned.
- **Why now.** Once enough proof verdicts exist (Phase 6+), this
  compounds.
- **Why venture-scale.** Strong if Phase 8 lands — true data moat.
- **Repo fit.** Will salvage kg/opensource_miner shape; not now.
- **Verdict.** Phase 8 expansion of A, not the wedge.

## G. Verified AI repair loop for RTL

- **One-liner.** When the engine says `NOT_EQUIVALENT`, an AI agent
  proposes a patch; the engine re-verifies; only proof-verified
  patches surface.
- **First user.** AI-RTL editor (Cursor user, Claude Code user).
- **First buyer.** Same.
- **Painful workflow.** Today's AI-edit-then-LLM-judge loop produces
  patches that look right but break behavior.
- **Why now.** Academic literature (RTLFixer / R3A / SpecLoop) has
  the recipe; nobody ships it commercially with a soundness gate.
- **Why venture-scale.** Strong if measurable `repair_success_rate`
  on a labeled set.
- **Repo fit.** Engine substrate; agents/stage1_healing salvageable
  for prompt patterns.
- **Distribution.** Comes for free with A; available as MCP tool too.
- **MVP.** Bounded repair loop calling the engine; ≤3 retries; only
  surface verified patches.
- **Verdict.** Phase 6 expansion of A. Not the wedge.

## H. Eval / benchmark platform for AI-EDA tools

- **One-liner.** Public, neutral, continuously-updated leaderboard for
  AI-EDA tools' output, with proof-backed scores.
- **First user.** AI-EDA tool buyer (chip-team eng manager).
- **First buyer.** Same — and tool vendors who want to publish their
  scores.
- **Painful workflow.** Every AI-EDA vendor reports its own numbers;
  no apples-to-apples.
- **Why now.** Fragmentation of AI-EDA tools is rising; no neutral
  oracle exists.
- **Why venture-scale.** Owning the *category benchmark* is
  category-defining (CommonCrawl / MLPerf / SWE-bench shape).
- **Repo fit.** Eval-harness JSON schema + reproducibility digest.
- **Distribution.** Public leaderboard URL + tool-vendor co-publication.
- **MVP.** Run each public AI-RTL benchmark through our engine on
  three named tools; publish.
- **Enterprise path.** Custom benchmarks for buyer due diligence.
- **Pricing.** Free public leaderboard; pricing for vendor placement
  / private benchmarks / due-diligence consulting.
- **Verdict.** Strong wedge candidate; complements A; could be the
  *credibility flywheel* around A.

## I. Post-silicon debug / bring-up intelligence

- **One-liner.** AI-assisted post-silicon bring-up: parse silicon logs,
  correlate with RTL changes, surface the bug.
- **Repo fit.** Weak — we don't have a silicon side.
- **Verdict.** Out of scope.

## J. FPGA / embedded hardware CI verification for small teams

- **One-liner.** GitHub-native CI for FPGA + embedded hardware (Verilator
  + cocotb + OSS toolchain).
- **Repo fit.** Good substrate.
- **Verdict.** Adjacent — possibly Phase 4+ surface of A. Not the wedge.

## K. Formal-proof API/MCP server for coding agents (verification oracle)

- **One-liner.** A Model Context Protocol server that exposes
  `formal_equivalence_check(gold, gate)` as a callable tool for
  Claude/Cursor/Codex/agents that edit RTL.
- **First user.** Anyone using Claude Code / Cursor / Codex to edit RTL.
- **First buyer.** Same (free during alpha); pay-per-call for high volume.
- **Painful workflow.** AI agents that edit RTL today have no
  trustworthy oracle for "did I break behavior?"
- **Why now.** MCP is rapidly becoming the standard interface between
  agents and external tools; MCP4EDA (research) shows the pattern works
  but lacks proof.
- **Why venture-scale.** Becomes the de facto verification call inside
  every AI-EDA agent's loop. Compounding usage.
- **Why competitors don't own.** ChipAgents/Silimate are closed-ecosystem;
  Visibl is on-prem; Cadence/Synopsys don't ship MCP servers; MCP4EDA
  has no proof primitive.
- **Why competitors could copy.** Wrapping `formal_equivalence_check` is
  trivial. The moat is the soundness contract behind it + the install
  base of MCP clients.
- **Repo fit.** Excellent — `formal_equivalence_check` is the perfect
  MCP tool signature.
- **14-day MVP.** Single-file MCP server exposing `fec_check(gold, gate,
  bmc_depth)` returning `(verdict, primitive, runtime_s, cex)`.
- **30-day MVP.** Public install at `claude.ai/mcp/tapeout-verify` (or
  github.com/tapeoutai/mcp-verify), Cursor extension docs.
- **90-day MVP.** Measured "agent-loop assist rate" (how many times the
  MCP call resulted in a safe patch).
- **Distribution.** Anthropic MCP catalog + Cursor MCP catalog +
  hacker-news demo "Claude can now verify your RTL edits."
- **Enterprise path.** Same as A; plus on-prem MCP licensing for
  closed-ecosystem chip cos.
- **Pricing.** Free for OSS; metered API; enterprise contract.
- **Verdict.** Strong wedge candidate — non-obvious, defensible, fits.

## L. Internal AI hardware governance / audit layer for enterprises

- **One-liner.** "We tell your VP of Engineering which RTL was touched
  by which AI tool, and whether that change was proof-verified."
- **First user.** VP Engineering / Chief Trust Officer at a chip co.
- **First buyer.** Same.
- **Painful workflow.** Today, AI-touched IP enters production with no
  audit trail.
- **Why now.** Compliance / IP-protection / liability pressure is rising
  as AI-edits scale.
- **Why venture-scale.** Compliance is a real budget line (ISO 26262
  certification alone costs millions per chip program).
- **Repo fit.** Eval-harness `results.json` + reproducibility digest
  becomes the audit ledger entry.
- **MVP.** Signed `results.json` artifact + immutable archive + audit
  UI for governance reviewers.
- **Distribution.** Enterprise sales — but AFTER the bottom-up A flywheel
  establishes trust.
- **Pricing.** Enterprise contract $100k–$1M/yr.
- **Verdict.** Strong Phase 2 expansion of A. Not the first wedge —
  enterprise procurement is slow.

## M. Hardware security verification for AI-edited RTL (CWE / Trojan)

- **One-liner.** Catch security regressions in AI-edited RTL (info-flow
  leaks, timing side channels, Trojan-shape patterns).
- **First user.** Security-conscious chip team.
- **First buyer.** Same.
- **Painful workflow.** Today's RTL review doesn't check security
  properties.
- **Why now.** Caspia has staked the security-verification flag;
  AI-edits raise the stakes.
- **Why venture-scale.** Plausible but narrower buyer; Caspia owns
  the early lead.
- **Repo fit.** We can layer security pattern checks on top of FEC;
  but our DNA is behavioral equivalence, not security.
- **Verdict.** Adjacent — possible Phase 7 surface or partnership with
  Caspia.

## N. DFT / test-pattern intelligence

- **One-liner.** AI-driven DFT pattern generation + test coverage.
- **Repo fit.** Weak.
- **Verdict.** Out of scope (Synopsys TSO.ai owns this lane).

## O. Analog / mixed-signal verification assistant

- **One-liner.** AI for analog circuit verification.
- **Repo fit.** None (we're digital RTL).
- **Verdict.** Out of scope (ASO.ai + others own this lane).

## P. Spec-to-proof / requirements-to-verification traceability

- **One-liner.** Map natural-language requirements to formal properties
  + proof verdicts.
- **First user.** Verification lead at safety-critical chip co.
- **First buyer.** Same.
- **Painful workflow.** Traceability matrices today are manual.
- **Why now.** ISO 26262 / DO-254 require traceability; AI can
  partially close the gap.
- **Repo fit.** Adjacent to Phase 7 (property verification).
- **Verdict.** Phase 7+ surface; not the wedge.

## Q. AI safety layer for chip design flows

- **One-liner.** Catch AI hallucinations / unsafe patterns in any
  AI-EDA output.
- **Repo fit.** Subset of B / K / H.
- **Verdict.** Subsumed by B and K.

## R. Simulation + formal unified evidence lake

- **One-liner.** One artifact lake for proof verdicts + simulation
  results + waveforms; queryable + comparable across PRs.
- **Repo fit.** Phase 8 substrate.
- **Verdict.** Subsumed by F.

## S. Open-source EDA developer platform / Vercel for chips

- **One-liner.** Same as C but framed broader — a dev platform for
  chip teams.
- **Verdict.** Same as C — restrictive standalone; risk of becoming
  a thin wrapper.

## T. AI-generated hardware benchmark / certification platform

- **One-liner.** Same shape as H — but reframed as certification
  body, not just a leaderboard.
- **First user.** Tool buyer / compliance officer.
- **First buyer.** Same.
- **Why now.** Same as H.
- **Why venture-scale.** Certification bodies (UL, TÜV, etc.) generate
  meaningful revenue; this is one of them for AI-RTL.
- **Repo fit.** Same as H.
- **Verdict.** Combine with H + L for the enterprise / compliance
  tier.

## U. Frontend semantic equivalence / SV-conversion validation

- **One-liner.** Verify that sv2v / yosys-slang / Surelog conversions
  preserve semantics.
- **Repo fit.** B3 audit IP.
- **Verdict.** Defensive moat dimension; not the wedge.

## V. Regression triage and failure clustering for verification teams

- **One-liner.** Cluster simulation regression failures; surface
  root-cause classes.
- **Repo fit.** Adjacent to Bronco's lane.
- **Verdict.** Partnership with Bronco; not the wedge.

## W. Enterprise "trust ledger" for hardware design changes

- **One-liner.** Like L but explicitly framed as a ledger
  (per-commit, signed, append-only).
- **Repo fit.** Same as L.
- **Verdict.** Subsumed by L.

---

## Shortlisting decision

After scoring (see [wedge_scorecard.csv](wedge_scorecard.csv)), the top
5 candidates are:

1. **A + K + H bundled** — proof-backed PR review + verification-oracle
   MCP + AI-RTL trust leaderboard. (This is the "one-of-one" company.)
2. **A alone** — current wedge isolated.
3. **B (the firewall framing)** — same engine, different sales motion.
4. **H alone** — leaderboard-first framing.
5. **L (audit/attestation)** — enterprise tier alone.

Detailed memos for these five are in
[top_5_wedge_memos.md](top_5_wedge_memos.md). The verdict on the
current wedge (A alone vs A+K+H bundle) is in
[current_wedge_verdict.md](current_wedge_verdict.md).
