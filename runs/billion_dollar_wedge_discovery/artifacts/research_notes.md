# research_notes.md — competitive landscape + market intel

**Date.** 2026-05-13.
**Source.** WebSearch + WebFetch on 2026-05-13.
**Scope.** AI-EDA startups, EDA incumbents, OSS verification ecosystem, MCP-for-EDA, AI repair / formal-feedback-loop research, hardware security AI, RTL eval benchmarks.

This file is the input substrate for [white_space_map.md](white_space_map.md),
[competitor_overlap_matrix.csv](competitor_overlap_matrix.csv), and the
top-level [docs/COMPETITIVE_POSITIONING.md](../../../docs/COMPETITIVE_POSITIONING.md).
Conclusions in those derived files cite these notes by section number.

---

## 1. ChipAgents / Alpha Design AI

- Flagship: ChipAgents — multi-agent AI for RTL design + verification.
- 2026 launch: **Root Cause Analysis (RCA)** with multi-agent teams at DVCon 2026.
- CEO: Prof. William Wang, UCSB Mellichamp Chair in AI / LLMs.
- Positioning: "world's first AI agent for chip design and verification."
- DAC 2026 affiliate. Strong academic pedigree.
- Pitch numbers: "10x productivity"; auto-completes Verilog; generates testbenches.
- **Implications for us.** Broad agentic platform; competes on every front;
  classic enterprise sales motion. Not GitHub-native. No public proof primitive.
  Their soundness claim is implicit (LLM judge), not measurable.
- Sources: [chipagents.ai](https://chipagents.ai/), [PR Newswire launch](https://www.prnewswire.com/news-releases/introducing-chipagents-the-worlds-first-ai-agent-for-chip-design-and-verification-302267497.html), [Semiwiki CEO interview](https://semiwiki.com/eda/353206-ceo-interview-with-dr-william-wang-of-alpha-ai-design/), [Crunchbase](https://www.crunchbase.com/organization/alpha-design-ai), [DAC 2026 page](https://dac.com/2026/affiliates/chipagents).

## 2. Silimate (YC)

- Founders: Ann Wu, Akash Levy (2023).
- Product: AI copilot for frontend chip design — bug ID, root-cause, PPA optimization.
- Claimed: **40x faster iteration**; **autonomous spec-to-design** as the long arc.
- **Already deployed at multiple Fortune 500 + chip unicorns building GPUs / CPUs / AI accelerators**. Profitable. Hiring.
- Enterprise sales motion (on-prem; chip IP can't leave the perimeter).
- **Implications for us.** Established, well-positioned, growing. Competes for the
  same engineer's attention but inside the enterprise perimeter. We win on
  bottom-up + free + proof artifacts; they win on tight integration with existing
  enterprise EDA flows. Not the same buyer until much later for us.
- Sources: [Stanford Daily on Silimate CEO](https://stanforddaily.com/2026/03/11/silimate-ceo-pioneers-ai-debugger/), [YC company page](https://www.ycombinator.com/companies/silimate/jobs/PRvRknO-chip-software-engineer).

## 3. Bronco AI (YC)

- Mission: "AI silicon verification engineers" — find bugs, drive coverage,
  help chip companies ship on time.
- Tech: AI agents for verification planning, testbench bring-up, simulation
  debug. **Indexes regressions in minutes, parses 100k+ log lines + ~20 GB
  waveforms to find root cause in <10 min**.
- Funding: YC, 8VC, Elad Gil, SV Angel, Contrary. **$500k pre-seed** (mid-2025).
  Small team, revenue traction reported.
- **Implications for us.** Adjacent but in a different layer of the stack —
  they consume simulation logs and UVM regressions; we consume RTL diffs and
  produce proof verdicts. Possible integration partner (their root cause +
  our proof verdict = full review), more than competitor.
- Sources: [bronco.ai](https://www.bronco.ai/), [YC company page](https://www.ycombinator.com/companies/bronco-ai), [Semiwiki wiki](https://semiwiki.com/wikis/company-wikis/bronco-ai-wiki/), [Crunchbase](https://www.crunchbase.com/organization/bronco-ai), [F4.fund startup page](https://f4.fund/startups/bronco).

## 4. Tattvam AI

- Founders: Bragadeesh Suresh Babu (turned down Google TPU), Lannan Jiang.
- Funding: **$1.7M pre-seed** led by Seedcamp + EWOR + Entropy + Concept + Stan Boland (semiconductor angel). India-based.
- Surface: **RTL → GDSII automation** — focuses on the *physical design* stage.
  "Years to weeks" pitch.
- **Implications for us.** Different layer of the stack (Stage 4 / physical
  design, which CLAUDE.md §4 explicitly forbids). Not a head-to-head. Their
  weakness becomes our opening if they later need a verification gate inside
  their flow.
- Sources: [EE Times](https://www.eetimes.com/startup-wants-to-speed-up-chip-design-with-ai-in-rtl-to-gdsii-path/), [Business Standard](https://www.business-standard.com/companies/start-ups/tattvam-ai-raises-1-7-million-to-speed-up-semiconductor-chip-design-126022600775_1.html), [StartupNews $1.7M](https://startupnews.fyi/2026/02/25/tattvam-ai-1-7m-pre-seed-chip-design/).

## 5. Visibl Semiconductors (YC W26) — closest competitor

- Founders: Bryce Neil (ex-Deloitte Omnia AI), Jordon Kashanchi (ex-MSFT, Arm, Intel).
- Pitch: "AI coordination layer for chip design — catches spec-to-RTL drift
  before it triggers a **$20M respin**." TAM cited $18B–$24B → $30B by early
  2030s.
- Product loop: **Monitor → Investigate → Propose → Gate**. Continuously
  watches spec + RTL + CI + docs for drift; generates cases; proposes diffs;
  requires human approval to land.
- Deployment: **on-prem only** — explicit positioning that chip IP can't
  leave the perimeter.
- **Implications for us.** This is the closest direct competitor. Differences:
  - Visibl: on-prem, enterprise sales, closed-source, drift-tracking, no
    public proof primitive.
  - TapeOut: OSS, GitHub-native, free, **proof-backed** (measurable
    `false_equivalent_rate = 0`), no install friction, public artifact trail.
  - Visibl's TAM framing (spec-to-RTL drift) is too narrow for the OSS
    wedge; it presumes a customer who already has a formal spec doc, which
    is the minority of teams. We do not require that.
  - **The "Monitor → Investigate → Propose → Gate" loop is a superset of
    where TapeOut wants to be** — except their "Gate" is a workflow gate,
    not a proof gate. If they reach proof-grade, they become a direct threat.
- Sources: [Visibl launch on YC](https://www.ycombinator.com/launches/PU8-visibl-semiconductors-the-first-ai-enabled-coordination-layer-for-chip-design), [YC company page](https://www.ycombinator.com/companies/visibl-semiconductors), [StartupHub Claude's Corner](https://www.startuphub.ai/ai-news/claudes-corner/2026/claudes-corner-visibl-semiconductors-yc-w2026), [BatchPro](https://www.batchpro.co/company/visibl-semiconductors), [LinkedIn launch post](https://www.linkedin.com/posts/y-combinator_visibl-semiconductors-yc-w26-is-building-activity-7430280268252590081-UBoI).

## 6. Caspia Technologies / CODAx

- Flagship: **CODAx — RTL security analyzer**. Recognizes **150+ insecure
  coding practices** in IP/SoC RTL; "agentic silicon security verification."
- Adjacent but distinct: security/CWE-shape detection on RTL, not behavioral
  equivalence.
- **Implications for us.** Different verdict type (security pattern match,
  not proof). Possible integration partner ("we tell you it's equivalent,
  they tell you it's not insecure"). Not direct competition for proof-backed
  PR review.
- Sources: [Caspia CODAx launch on PR Newswire](https://www.prnewswire.com/news-releases/caspia-launches-new-rtl-security-analyzer-enabling-agentic-silicon-security-verification-302695563.html), [EE Journal coverage](https://www.eejournal.com/industry_news/caspia-launches-new-rtl-security-analyzer-enabling-agentic-silicon-security-verification-2/).

## 7. PrimisAI / RapidGPT

- Older (founded ~2023). Premium release 2024.
- Natural-language → Verilog; "Language-to-Code, Language-to-Verification";
  on-prem deployment for IP-sensitive teams.
- **Implications for us.** Solidly in the RTL-generation lane, not the
  verification-firewall lane. Older codebase; less momentum than Silimate
  or ChipAgents.
- Sources: [PrimisAI press](https://www.design-reuse.com/news/15778-primisai-unveils-premium-version-of-rapidgpt-redefining-hardware-engineering/), [docs.primis.ai](https://docs.primis.ai/).

## 8. Moores Lab AI

- Founders: Shelly Henry, Shashank Chaurasia, Sirish Munipalli (industry vets,
  45+ years combined semiconductor experience).
- Pitch: **end-to-end agentic AI for the entire chip-design lifecycle — 7x
  faster, 86% lower cost**.
- First product: **VerifAgent™** — UVM testbench + scoreboard + assertion +
  coverage generation.
- **Implications for us.** Broad ambition (full lifecycle), starts at the
  same place ChipAgents/Bronco do — UVM verification productivity. No public
  proof primitive. Enterprise positioning.
- Sources: [mooreslab.ai](https://www.mooreslab.ai/), [Semiwiki coverage](https://semiwiki.com/artificial-intelligence/362278-moores-labai-agentic-ai-and-the-new-era-of-semiconductor-design/), [Moores Lab blog](https://www.mooreslab.ai/blog-posts/who-is-moores-lab).

## 9. Incumbents — Cadence + Synopsys + Siemens

### Cadence

- **Cerebrus** — RL-driven design-space-optimization (RTL → PPA).
- **Verisium** — AI-driven verification (testbench, debug). Counterpart to
  Synopsys VSO.ai.
- **Conformal** — closed-source FEC tool, RTL → P&R signoff. Enterprise license.
- **ChipStack** (acquired Nov 2025) → **ChipStack AI Super Agent** for
  front-end design + verification.
- Combined Cadence + Siemens unification expected H1 2026 per public press.
- Sources: [Cadence Cerebrus](https://www.cadence.com/en_US/home/explore/logic-equivalence-checking.html), [Cadence Conformal](https://www.cadence.com/en_US/home/tools/digital-design-and-signoff/logic-equivalence-checking/conformal-equivalence-checker.html), [Futurum on ChipStack](https://futurumgroup.com/insights/can-cadence-shorten-chip-design-timelines-with-chipstack-ai/), [NextPlatform Cadence AI](https://www.nextplatform.com/ai/2026/04/16/the-embrace-of-ai-in-design-transforms-cadence-and-its-customers/5217962).

### Synopsys

- **DSO.ai** — design-space optimization (P&R focus).
- **VSO.ai** — verification-space optimization (up to 10x productivity).
- **ASO.ai** — analog space optimization (analog IP migration, sizing).
- **TSO.ai** — test signoff (DFT/ATPG).
- **3DSO.ai** — 3D integration.
- **Formality** — closed-source FEC tool, RTL → netlist signoff.
- **Synopsys.ai Copilot** — generative AI for chip development.
- Sources: [DSO.ai](https://www.synopsys.com/ai/ai-powered-eda/dso-ai.html), [Synopsys Formality](https://www.synopsys.com/implementation-and-signoff/signoff/formality-equivalence-checking.html), [Klover analysis](https://www.klover.ai/synopsys-ai-strategy-analysis-of-dominance-in-tools-services-for-semiconductor-design-manufacturing/), [Tom's Hardware Copilot announcement](https://www.tomshardware.com/tech-industry/semiconductors/synopsys-upgrades-generative-ai-for-chip-development-with-synopsys-ai-copilot-design-software).

### Siemens EDA

- **Questa One Agentic Toolkit** — domain-scoped agentic workflows for design
  + verification. RTL Code Agent: natural-language → synthesizable RTL with
  inline rule checks.
- Sources: [Siemens Questa One press](https://news.siemens.com/en-us/questa-one-agentic-ai-toolkit/).

### Combined incumbent observation

- All three are going hard on agentic AI in their own walled gardens.
- All three sell **top-down**, **closed-source**, **license-bound**.
- None can ship a frictionless GitHub Action without disrupting their
  enterprise sales model.
- Their FEC tools (Formality / Conformal) are **the only commercial
  alternatives to TapeOut for proof-grade equivalence** — and they cost
  $50k–$500k/seat/year and are not GitHub-native.

## 10. Open-source EDA / verification stack

- **YosysHQ** maintains Yosys (synthesis + equiv primitives), **EQY**
  (equivalence checking with Yosys), **SymbiYosys / sby** (formal
  property frontend), **MCY** (mutation cover), **OSS CAD Suite**.
- **sv2v** — open-source SystemVerilog → Verilog-2005 lowering. Used by us.
- **Surelog / UHDM** — SV parser.
- **yosys-slang** — Verilator slang frontend integration.
- **Verilator** — open-source SV simulator.
- **cocotb** — Python-based testbench framework (CI-friendly).
- **OpenROAD / OpenLane** — open-source RTL-to-GDS.
- **TinyTapeout / Efabless / Zero-to-ASIC** — small-team OSS silicon
  community.
- **awesome-open-hardware-verification** lists the ecosystem comprehensively.
- **Implications for us.** These are our **substrate** (Yosys, sv2v,
  iverilog) and our **community** (cocotb users, TinyTapeout designers).
  Not competitors. We *build on top of them*, package them for the
  GitHub-native flow, and surface their primitives behind a soundness
  contract.
- Sources: [YosysHQ org](https://github.com/YosysHQ), [Yosys repo](https://github.com/yosyshq/yosys), [awesome-open-hardware-verification](https://github.com/ben-marshall/awesome-open-hardware-verification), [tomverbeure on formal](https://tomverbeure.github.io/rtl/2019/01/04/Under-the-Hood-of-Formal-Verification.html), [cocotb](https://www.cocotb.org/).

## 11. MCP for EDA — early but real

- **MCP4EDA** (arXiv:2507.19570) — research-stage MCP server wrapping Yosys,
  Icarus Verilog, GTKWave, OpenLane, KLayout for AI assistants (Claude
  Desktop, Cursor IDE).
- **EDA Tools MCP** (Playbooks / mcpmarket listings) — early MCP wrappers
  around OSS EDA.
- **Gateflow-Plugin** — Claude SystemVerilog assistant.
- **Implications for us.**
  - MCP-for-EDA is *not yet commercially staked out*. It is research / hobby.
  - None of the existing MCP servers provide a *proof primitive* (only
    synthesis / simulation / waveform).
  - **A proof-grade MCP server (`tapeout-verify`) is a clean
    differentiator** — when Claude/Cursor/Codex edit RTL, they need a
    verdict source. Today they have none. We can be that source.
  - This is the "MCP as distribution + verification oracle" wedge — see
    [api_mcp_strategy.md](api_mcp_strategy.md).
- Sources: [MCP4EDA arxiv](https://arxiv.org/pdf/2507.19570), [MCP4EDA repo](https://github.com/NellyW8/MCP4EDA), [EDA Tools MCP listing](https://mcpmarket.com/server/eda-tools), [SystemVerilog Skill listing](https://mcpmarket.com/tools/skills/systemverilog-writing-standards), [Gateflow-Plugin](https://github.com/codejunkie99/Gateflow-Plugin).

## 12. AI repair + formal feedback loop research

- **RTLFixer** (DAC 2024): RAG + ReAct LLM agent fixes ~98.5% of compile
  errors in VerilogEval-derived bugs.
- **R3A** (arXiv 2511.20090, 2025): Multi-agent fault localization +
  Tree-of-Thoughts patch generation.
- **SpecLoop** (research): RTL→spec→RTL with formal equivalence check in
  the loop; feeds counterexamples back to refine.
- **RTL-Repair** (Berkeley 2024): formal + sim repair from buggy HDL +
  failing tests.
- **FixRTL** (TODAES 2025): mutation-driven multi-bug correction.
- **AwesomeLLM4APR** (TOSEM 2026): systematic literature review of
  LLMs-for-program-repair.
- **Implications for us.**
  - There's a clear academic frontier; *no one has shipped a commercial
    AI repair loop backed by a public soundness contract*.
  - The natural Phase 6 evolution of TapeOut — `EQUIVALENT or
    UNDETERMINED → AI patch → re-verify` — is well-established as a
    research recipe. The moat is **the soundness contract that makes the
    re-verify trustworthy**.
- Sources: [RTLFixer](https://arxiv.org/pdf/2311.16543), [R3A](https://arxiv.org/abs/2511.20090), [RTL-Repair Berkeley](https://www2.eecs.berkeley.edu/Pubs/TechRpts/2024/EECS-2024-157.pdf), [FixRTL TODAES](https://dl.acm.org/doi/10.1145/3733238), [AwesomeLLM4APR review](https://github.com/iSEngLab/AwesomeLLM4APR).

## 13. RTL benchmarks for AI

- **VerilogEval** — canonical RTL-design eval, hundreds of problems.
  Frontier models (GPT-4.1, Claude Sonnet 4) hit ~89.7%.
- **RTLLM** — open-source design-by-NL benchmark.
- **RTL-Repo** — large-scale RTL design context from GitHub.
- **CVDP (Comprehensive Verilog Design Problems)** — 783 expert-crafted
  problems across 13 categories (RTL gen, DV, debug, assertions,
  comprehension). Surpasses VerilogEval/RTLLM in complexity.
- **OpenLLM-RTL** — open dataset/benchmark for LLM-aided RTL gen.
- **RTL-OPT** — 36 handcrafted designs for RTL optimization eval.
- **VeriCoder** — enhances LLM RTL gen via curated supervision.
- **Implications for us.**
  - There is **no commercial, neutral, continuously-updated AI-RTL
    benchmark platform**. Numbers come from academic papers and individual
    vendors' marketing — not a single trusted leaderboard.
  - As more AI-EDA tools ship, *the benchmark question becomes
    business-critical* — buyers will want apples-to-apples comparisons.
  - Owning the **canonical proof-backed leaderboard for AI-RTL tools** is
    a real category and a real wedge (the eval/benchmark wedge — see
    [wedge_candidates.md §H/T/AI-RTL trust ledger](wedge_candidates.md)).
- Sources: [CVDP arxiv](https://arxiv.org/html/2506.14074v1), [OpenReview CVDP](https://openreview.net/forum?id=Xobl2VHyVb), [RTLLM repo](https://github.com/hkust-zhiyao/RTLLM), [RTL-Repo arxiv](https://arxiv.org/html/2405.17378v1), [OpenLLM-RTL ICCAD24](https://zhiyaoxie.com/files/ICCAD24_OpenLLM.pdf), [RTL-OPT arxiv](https://arxiv.org/html/2601.01765v1).

## 14. Hardware security verification AI

- **Caspia CODAx** — RTL security analyzer (150+ insecure patterns).
- **IEEE VTS 2026 survey** — "AI-Assisted Hardware Security Verification."
- **HT-PGFV** — formal hardware-Trojan property generation.
- **CAD for Assurance** — RTL trojan attack taxonomy.
- Research consensus: trust + grounding + hallucination concerns
  dominate; outputs must be grounded in formal/simulation evidence.
- **Implications for us.**
  - Security wedge is real but narrower (CWE-shape rules + Trojan detect).
  - Could be a Phase 7+ adjacent surface for TapeOut (proof + security
    pattern checks side by side), not the wedge.
- Sources: [IEEE VTS 2026 AI-assisted HW security survey](https://arxiv.org/html/2604.01572), [HT-PGFV MDPI](https://www.mdpi.com/2079-9292/13/21/4286), [CAD for Assurance trojans](https://cadforassurance.org/trust-issues/rtl-trojan-attacks/), [Caspia launch](https://www.prnewswire.com/news-releases/caspia-launches-new-rtl-security-analyzer-enabling-agentic-silicon-security-verification-302695563.html).

## 15. Market sizing (rough, not yet sourced to a vendor report)

- **Formal verification tools** (FEC + property + simulation-formal hybrid):
  Cadence + Synopsys + Siemens + JasperGold + OneSpin + Real Intent —
  estimated **~$1B–$2B/year** sub-segment of the ~$15–18B EDA market.
  *(Unverified — see "research_gaps.md" for what to confirm.)*
- **EDA market** total (Gartner / SEMI): mid-teens $B in 2024, growing
  mid-teens %/yr with AI lift expected.
- **Visibl's stated TAM**: $18B–$24B near-term → $30B by early 2030s
  (vendor source, take with salt).
- **Implications for us.**
  - Even if FEC alone is $1B/yr, **the company isn't selling FEC; it's
    selling the trust gate that AI-edited hardware requires**. The
    addressable spend is the chunk of EDA budget that will get re-spent
    on AI guardrails — likely $3–5B/yr inside a decade.
  - Plus regulated/safety-critical verticals (automotive ISO 26262,
    aerospace DO-254, defense) that will *require* audit trails for
    AI-touched IP.

## 16. Research gaps — what we still need to validate

| Gap | Why it matters | How to close |
|---|---|---|
| Formal-EDA segment revenue | Whether the FEC sub-market alone is $1B+ | Vendor reports (Wedbush, Cowen, SEMI). |
| Conformal/Formality pricing | Whether OSS-priced offering is 10–100× cheaper or roughly equal | Anonymized chip-team interviews. |
| Internal AI-RTL use rates | Whether AI-generated RTL is already 10–30% of PRs at frontier shops | Direct interviews with chip engineers (validation sprint). |
| ChipAgents / Silimate adoption | Whether they already own the "AI-RTL gatekeeper" mental position | Customer references + DAC 2026 booth visits. |
| Visibl pricing / install model | Whether they really require on-prem deployments only | Sales call as a fake-prospect; or LinkedIn check on first few customers. |
| MCP-for-EDA adoption | Whether agents already call Yosys via MCP at scale | Talk to MCP4EDA authors; ask Anthropic field engineers if customers ask. |
| Regulated-vertical demand | Whether ISO 26262 / DO-254 audit firms will pay for AI-attestation | Talk to automotive chip teams (NVIDIA Drive, Mobileye, etc.); ask compliance auditors. |

These gaps do not block the wedge decision but should be closed during the
validation sprint ([validation_sprint.md](validation_sprint.md)).

---

## Summary of competitive landscape (for the next layer of analysis)

| Layer of the stack | Who's there | Density |
|---|---|---|
| Spec → RTL generation | ChipAgents, Silimate, PrimisAI, Moores Lab, Siemens RTL Code Agent | Saturated |
| RTL → RTL repair / refactor | ChipAgents, Silimate, R3A / RTL-Repair (academic) | Moderate |
| Verification / UVM productivity | Bronco, Verisium, ChipStack, Silimate, VSO.ai, Questa One | Saturated |
| RTL → GDSII / physical design | Tattvam, DSO.ai, Cerebrus, Moores Lab | Saturated |
| Spec/RTL drift catch | **Visibl** | Solo (closed-source / on-prem) |
| **RTL change-safety / proof-backed PR review (OSS, GitHub-native)** | **TapeOut (us)** | **Empty** |
| RTL security verification | Caspia, academic | Moderate-light |
| Eval / benchmark for AI-RTL tools | Academic only (VerilogEval, CVDP, RTL-Repo) | **Empty commercially** |
| MCP / API for AI agents that edit RTL | MCP4EDA (research), EDA Tools MCP (hobby) | **Empty commercially** |
| Audit / attestation for AI-touched IP (compliance) | Nobody | **Empty** |

This is the input to [white_space_map.md](white_space_map.md). The right-most
column drives the wedge candidates we should generate next.
