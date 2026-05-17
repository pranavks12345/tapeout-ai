# non_obvious_pivots.md

Pivots that are close to our code but less crowded than the
saturated AI-EDA lanes. None of these is the recommended primary
wedge — but they exist as plan-B / plan-C options if the recommended
A + K + H bundle fails the validation sprint.

This document is intentionally adversarial: it assumes the recommended
wedge dies and asks "what then?"

---

## Pivot 1 — Compliance / audit for AI-touched IP (ISO 26262, DO-254, CMMC)

**Why less crowded.** ChipAgents / Silimate / Visibl / Bronco all target
*developer productivity*. Nobody targets the *compliance officer / audit
firm* persona. The compliance budget is real (multi-million-$ per chip
program for ISO 26262 certification alone).

**How our code maps.** `results.json` + reproducibility digest + B-number
audit chain is already the *shape* of a compliance ledger entry. Sign
the artifact, archive it, give the audit firm a UI to review entries.

**First user.** Compliance officer / verification lead at an automotive
chip company (NVIDIA Drive, Mobileye, NXP, Bosch, Renesas) or aerospace
chip program.

**Enterprise buyer.** Same — or the audit firm (TÜV, UL, Exida).

**14-day MVP.** Signed `results.json` schema (Ed25519); CLI command
`tapeoutai sign-artifact <results.json>`; spec doc.

**Why it could be bigger than the current wedge.** Compliance is a
budget the developer-tool wedge doesn't see — separate buyer, separate
priority. A $5M ISO 26262 chip program will spend $50k–$500k on a tool
that produces an evidence ledger.

**Why it could be smaller.** Procurement cycle is slow (6–12 months).
Bottom-up adoption is harder; needs a few flagship customers to seed
the regulated-vertical conversation.

**Verdict.** **Use as Phase 3+ expansion vector of the bundled wedge.
Switch to as primary wedge only if validation sprint shows OSS adoption
stalls AND a regulated buyer is signing intent letters.**

---

## Pivot 2 — Hardware security verification (CWE / Trojan) for AI-edited RTL

**Why less crowded.** Caspia CODAx is the public player; academic
HT-PGFV / CAD-for-Assurance are not yet productized. The combined
"AI-edited RTL + security verification" is empty.

**How our code maps.** Our B3 deny-list shape (refuse hard-unsafe SV)
is a foundation for security-rule refusal. The CEX engine could be
extended to find information-flow violations.

**First user.** Security-conscious chip teams (defense, financial
hardware, automotive critical systems).

**Enterprise buyer.** Same — or the regulator (CWE-aligned audits).

**14-day MVP.** A `security-check` Action that runs Yosys + a small
set of taint-tracking properties + a curated CWE-shape rule set.

**Why it could be bigger.** Security is a separate budget; defense
verticals are well-funded.

**Why it could be smaller.** Caspia owns the early lead. We have no
DNA in CWE / Trojan taxonomy. Hiring a security-DV expert is a
6-month detour.

**Verdict.** **Stay adjacent. Partnership with Caspia is more likely
than a pivot.**

---

## Pivot 3 — Post-silicon debug / bring-up intelligence

**Why less crowded.** Bronco AI does sim/log-side RCA. Post-silicon (real
chip, JTAG, oscilloscope traces) is a different stack with different
buyers (post-silicon teams at chip cos and silicon-validation contractors).

**How our code maps.** Weakly. We have FEC + simulation infra; we have
no silicon-side substrate.

**Verdict.** **No. Out of scope. Repo fit is too weak; this is a clean
pivot to a different company.**

---

## Pivot 4 — DFT / test-pattern intelligence

**Why less crowded.** Synopsys TSO.ai and Cadence DFT solutions own
this lane; academic + small startups dot the rest.

**How our code maps.** Weakly. DFT is its own discipline.

**Verdict.** **No. Out of scope.**

---

## Pivot 5 — FPGA / embedded firmware-hardware co-verification CI

**Why less crowded.** OSS tools (cocotb, Verilator) are the substrate;
no commercial vendor owns the "FPGA CI" lane the way GitHub owns
software CI.

**How our code maps.** Decently — the FEC engine works on FPGA-targeted
Verilog; cocotb integration is a Phase 4 surface.

**First user.** FPGA developer at a small-team / startup hardware
company; embedded engineer who runs Vivado/Quartus on a laptop.

**14-day MVP.** A `fpga-ci` Action that runs FEC + Verilator-sim +
cocotb-tests on every FPGA PR.

**Why it could be bigger or smaller.** FPGA buyer is *much smaller*
than ASIC ($/seat is lower). Could reach scale via TinyTapeout /
hobbyist community, then upgrade to ASIC later.

**Verdict.** **Adjacent Phase 4 surface, not a pivot.** Bundle into the
GitHub-native check flow as an FPGA-specific preset.

---

## Pivot 6 — EDA tool eval / benchmarking-as-a-service

**Why less crowded.** Academic only (VerilogEval / RTLLM / RTL-Repo /
CVDP). No commercial neutral benchmark platform.

**How our code maps.** Strong — eval-harness JSON schema + B9 contract
+ reproducibility digest.

**First user.** Chip-team eng manager who wants to compare AI-EDA tools
before committing budget.

**Enterprise buyer.** Same — or the tool vendor that wants
certification.

**14-day MVP.** Run the engine on CVDP outputs from GPT-4.1 / Claude
Sonnet 4 / ChipAgents (where outputs are scrapeable or shared) →
publish the first leaderboard.

**Verdict.** **This is Wedge H already, recommended as a Phase 3
amplifier of the primary wedge.** It is not a separate pivot — it's
part of the recommended direction.

---

## Pivot 7 — AI tool governance / observability for chip teams

**Why less crowded.** No vendor offers "which AI tools touched our RTL,
when, and what did they change?" as a product. Adjacent to L
(audit/attestation) but governance-first rather than compliance-first.

**How our code maps.** Decent — the `results.json` + ai_tool field in
the ProofRecord schema is the substrate.

**First user.** VP Engineering / Chief AI Officer at a chip company.

**Enterprise buyer.** Same.

**14-day MVP.** A dashboard that ingests `results.json` artifacts + git
log + AI tool integration metadata; surfaces "X% of last quarter's PRs
were AI-edited; here's the verdict distribution."

**Why it could be bigger.** Becomes the AI-governance product chip
companies will eventually need.

**Why it could be smaller.** Dashboard product = the failure mode the
pre-pivot codebase fell into. We've explicitly deferred dashboards.

**Verdict.** **Phase 5+ surface of the bundled wedge. Sell the data,
not the dashboard.**

---

## Pivot 8 — Formal frontend validation (sv2v / yosys-slang / Surelog)

**Why less crowded.** Pure research / OSS today. Our B3A audit is one of
the more thorough public documents on SV semantic loss.

**How our code maps.** Strong — dialect_detector + sv_converter + B3
audit.

**First user.** OSS chip tool maintainer (Yosys / sv2v / Surelog
contributor); academic researcher.

**Enterprise buyer.** Unclear.

**Why it could be bigger or smaller.** Smaller — too narrow as a
standalone company; great as a competitive moat dimension of A.

**Verdict.** **Component of A, not pivot.**

---

## Pivot 9 — Verification data infrastructure (sim+formal evidence lake)

**Why less crowded.** Bronco indexes regressions; Verisium has its
own data. No commercial neutral "evidence lake" that aggregates
sim + formal + waveform + verdict across PRs across repos.

**How our code maps.** Phase 8 substrate; tied to workflow memory.

**Verdict.** **Phase 8 expansion. Not a pivot.**

---

## Pivot 10 — Simulation failure clustering

**Why less crowded.** Bronco AI is the closest player.

**How our code maps.** Weakly — we don't ingest simulation logs at
scale.

**Verdict.** **Partner with Bronco; not a pivot.**

---

## Pivot 11 — The most non-obvious one: SBOM / SLSA for hardware

**Why less crowded.** SBOM (Software Bill of Materials), SLSA (Supply-
chain Levels for Software Artifacts), in-toto, sigstore — these have
become standards in *software*. There is **no equivalent for hardware
IP**. As AI-touched RTL ships in regulated systems, the demand for an
HBOM (Hardware Bill of Materials) + signed-proof attestation will
explode.

**How our code maps.** `results.json` + reproducibility digest + signed
artifact is exactly the shape of an HBOM entry for a behavioral
property ("this module is proven equivalent to the prior version
under X primitive").

**First user.** Regulatory body (NIST, CMMC, ISO TC22 / SC32 for
automotive) or compliance officer.

**Enterprise buyer.** Audit firm, chip co compliance officer.

**14-day MVP.** Publish a draft HBOM-proof entry spec at
`tapeoutai.dev/spec/hbom-proof-v1`. Implement the signer
(`tapeoutai sign-artifact`). Demo with one regulated buyer.

**Why it could be bigger than the current wedge.** Standards work
compounds. Owning the equivalent of SPDX for AI-touched hardware is
*infrastructure ownership* at the highest level.

**Why it could be smaller.** Standards adoption is slow; needs at
least one regulator buy-in and at least one flagship enterprise to use
the spec before it ratchets.

**Verdict.** **Best non-obvious pivot. Embed as Phase 3+ amplifier of
the bundled wedge (overlaps with L). Switch to as primary wedge only
if validation sprint shows OSS adoption fails AND regulators are
ready to engage on a spec.**

---

## Summary

The strongest non-obvious pivots, ranked:

1. **Pivot 11 — HBOM / SLSA for hardware.** Best non-obvious; embeds
   into the bundled wedge naturally.
2. **Pivot 1 — Compliance / audit for AI-touched IP.** Real budget,
   adjacent to L; embed as Phase 3+ enterprise tier.
3. **Pivot 6 — EDA eval / benchmarking-as-a-service.** Already Wedge H;
   in scope.
4. **Pivot 5 — FPGA / embedded CI.** Phase 4 adjacency.
5. **Pivot 7 — AI tool governance.** Phase 5+ surface.

**Not pivots in any scenario:** Post-silicon (P3), DFT (P4), Analog
(out of scope). Repo fit too weak.

**Default plan.** Continue the bundled A + K + H wedge.
Pivots above are sequenced as Phase 3+ expansion vectors, *not*
substitutes. Validation-sprint pivot triggers are in
[validation_sprint.md](validation_sprint.md) and
[kill_criteria.md](kill_criteria.md).
