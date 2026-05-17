# validation_sprint.md

7-day validation sprint for the recommended A + K + H bundled wedge.

The goal: **before writing more code, confirm with real prospective
users (1) that the install moment lands, (2) that the AI-agent
integration is wanted, (3) that the leaderboard concept is welcomed,
and (4) that the enterprise / compliance tier is reachable.**

Pass/fail thresholds at the end. Triggers continue / pivot / kill per
[kill_criteria.md](kill_criteria.md).

---

## Day 0 — preparation

Before sending a single message:

- Validate the demo on a fixture repo locally (Action skeleton +
  manual `make eval`).
- Compose the exact outreach copy below.
- Set up a single anonymized Notion / Linear board for tracking
  responses.

---

## Day 1–3 — outreach (20 targets)

20 targets across five buyer profiles. Each gets the **same first
message** plus a profile-tailored second message if they reply.

### Target profile A — chip startup engineer (8 people)

Engineers at YC-batch chip startups or Series A/B chip cos who actively
use Claude / Cursor / Copilot to edit RTL. Found via:

- TinyTapeout / Zero-to-ASIC Discord activity.
- AI-EDA company employee lists on LinkedIn (alumni of ChipAgents,
  Silimate, Bronco, Visibl).
- Recent OSS chip PRs that show AI-edit signature in the commit
  message.
- Hacker News alumni who have posted about AI-RTL.

### Target profile B — OSS chip maintainer (4 people)

Maintainers of OpenROAD-class designs (picorv32, ibex, BlackParrot,
OpenC910, ChipsAlliance subprojects). Found via:

- GitHub commit-history grep.
- ChipsAlliance contributor list.
- TinyTapeout founders.

### Target profile C — AI-EDA tool builder (3 people)

CTOs / founders of AI-EDA startups (ChipAgents, Silimate, Bronco,
Moores Lab, Visibl). Found via:

- Crunchbase + YC company page + LinkedIn.

### Target profile D — FPGA / embedded engineer (3 people)

Embedded-hardware engineers at small / mid teams. Found via:

- cocotb / Verilator GitHub Discussion participants.
- FPGA Subreddit / Twitter active users.

### Target profile E — compliance / regulated chip co (2 people)

Verification leads / compliance officers at automotive (NVIDIA Drive,
Mobileye, NXP, Bosch, Renesas), aerospace (Honeywell Aerospace,
Collins), or defense chip programs. Found via:

- LinkedIn search.
- ISO 26262 / DO-254 working group rosters.

---

## Outreach copy

### First message (sent to all 20)

```
Subject: A 30-min favor — is "proof-backed RTL PR review" a thing you'd use?

Hi <NAME>,

I'm building TapeOut AI — an open-source GitHub Action that runs formal
equivalence checking on RTL pull requests. For each changed module, it
returns EQUIVALENT, NOT_EQUIVALENT (with a re-simulatable
counterexample), or UNDETERMINED. Engine is built on Yosys; the
soundness contract is published; no false-EQUIVALENT on our labeled
real-RTL cohort yet.

I'm trying to figure out if this is something you'd actually install if
it appeared on your repo. Could I borrow 30 minutes this week for a no-
slides, no-pitch chat? Just want to ask 8–10 questions and listen.

If easier, I can send three discovery questions in writing instead.

Thanks,
Pranav
```

### Second message (after reply)

A profile-tailored follow-up, e.g., for Profile A (chip startup
engineer):

```
Great, thanks for replying. Here are the 8 questions:

1. How many RTL PRs/week do you review where the diff was written or
   assisted by AI (Claude / Cursor / Copilot / ChipAgents / Silimate /
   etc.)?
2. When you review an AI-edited diff today, what gives you confidence
   it didn't break behavior? Tests? Sim? Eyeballing?
3. If a free GitHub Action gave you per-module EQUIVALENT /
   NOT_EQUIVALENT / UNDETERMINED on every PR, would you install it?
4. Are you comfortable with a per-module UNDETERMINED verdict when the
   engine can't prove it?
5. Have you ever wanted an AI agent (Claude, Cursor) to call a formal
   verification tool inline before committing a fix?
6. Would you publish your own AI-RTL tool's score on a public
   leaderboard if it existed?
7. Does your company need signed audit artifacts for AI-touched IP for
   compliance (ISO 26262 / DO-254 / CMMC)?
8. What's the one thing that would make you NOT install a tool like
   this even if it were free?

And the open one: anything I haven't asked that I should be asking
about this?
```

Vary questions 5, 6, 7 by buyer profile.

---

## Day 4–5 — interviews

30-minute calls. **Listen more than talk.** Do not pitch the bundle;
ask discovery questions. Record (with consent).

### 10 discovery questions (master list — pick 8 per buyer profile)

1. **AI-RTL frequency.** "How many RTL PRs / week are AI-edited at
   your shop today?"
2. **Current pain.** "What's the most painful thing about reviewing an
   AI-edited RTL diff today?"
3. **Trust signal.** "What signal would you need to merge an AI-
   generated diff at code review?"
4. **Install willingness.** "If a free GitHub Action gave you this
   signal, would you install it without asking a VP?"
5. **MCP / Agent integration.** "Have you tried letting Claude / Cursor
   call a verification tool inline? What stopped you?"
6. **Leaderboard interest.** "If a third party scored ChipAgents /
   Silimate / Cursor / Claude on a public soundness leaderboard, would
   you cite that score when picking a tool?"
7. **Pricing sensitivity.** "What would you pay for private-repo
   access + faster runners + a team dashboard, monthly per seat?"
8. **Compliance hook.** "Does anyone in your company ask 'did AI touch
   this IP'?"
9. **Failure tolerance.** "If the engine says UNDETERMINED on 20% of
   your PRs, is that useful or noise?"
10. **Kill question.** "What's the one thing that would make you NOT
    use this even if it were free?"

For Profile C (AI-EDA tool builder), add:

- "Would you publish your tool's `false_equivalent_rate` on our public
  leaderboard?"
- "Would you call our MCP server from inside your agent loop?"
- "What would block you from doing either?"

For Profile E (compliance):

- "Does ISO 26262 / DO-254 / CMMC currently have any guidance on AI-
  touched IP?"
- "Would a signed `results.json` artifact + audit-ledger entry
  satisfy 'evidence that AI didn't break behavior' for an auditor?"
- "What's your audit budget per chip program?"

---

## Day 6 — pilot install (≤5 users)

For any user who said "I'd install it":

- Walk them through installing the Action skeleton on a fixture or
  their own private repo.
- Observe install friction. Time-to-first-verdict. Confusion points.
- Capture three specific user quotes (with consent).

If they're an AI-EDA tool builder:

- Walk them through calling the MCP server skeleton from a local
  Claude Code session.
- Observe.

If they're a compliance officer:

- Walk them through a signed `results.json` artifact + audit-ledger
  entry preview.
- Observe.

---

## Day 7 — synthesis

Aggregate the 20 responses into a single report under
`runs/billion_dollar_wedge_discovery/artifacts/validation_results.md`
(to be created at sprint end).

Compute:

| Metric | Definition |
|---|---|
| **interest_rate** | Fraction of 20 who said yes to question 4 (install willingness). |
| **install_rate** | Fraction of yes-respondents who actually installed during the pilot. |
| **MCP_demand_rate** | Fraction of 20 who said yes to question 5 (MCP integration interest). |
| **leaderboard_interest_rate** | Fraction of 20 who said yes to question 6. |
| **compliance_signal_count** | Number of 2 compliance buyers who said the signed-artifact format would be useful. |
| **pricing_median** | Median answer to question 7 (Pro tier price). |
| **AI-EDA vendor publish-score-rate** | Fraction of 3 AI-EDA vendors who said they'd publish their score. |
| **kill_question_themes** | Cluster of question 10 answers. |

Then compare against the thresholds below.

---

## Pass / fail thresholds

### Continue triggers (any of these = continue + execute the plan)

- **interest_rate ≥ 0.15** (≥ 3 of 20 will install).
- **install_rate ≥ 0.5** (≥ half of yes-respondents actually install).
- **MCP_demand_rate ≥ 0.2** (≥ 4 of 20 want MCP integration).
- **compliance_signal_count ≥ 1** (at least 1 of 2 compliance buyers
  finds signed artifact useful).
- **AI-EDA vendor publish-score-rate ≥ 1/3** (at least 1 of 3 vendors
  willing to be benchmarked).

If **at least 3** of these pass, continue per
[recommended_company_direction.md](recommended_company_direction.md).

### Pivot triggers (specific pattern emerges)

- **interest_rate ≥ 0.15** *and* **compliance_signal_count ≥ 1** *but*
  **MCP_demand_rate < 0.1** → continue without MCP push; reprioritize
  audit-ledger forward. Plan-B in [non_obvious_pivots.md §"Pivot 1 —
  Compliance / audit"](non_obvious_pivots.md).
- **MCP_demand_rate ≥ 0.3** *but* **interest_rate < 0.15** → continue
  with MCP-first positioning; Action becomes secondary.
- **AI-EDA vendor publish-score-rate ≥ 2/3** *but* **interest_rate <
  0.15** → continue as Wedge B (the firewall framing); sell to
  vendors first.

### Kill triggers (any of these = pause + reassess)

- **interest_rate = 0** (zero of 20 will install).
- **compliance_signal_count = 0** AND **AI-EDA vendor publish-score-
  rate = 0** AND **interest_rate < 0.1**.
- **kill_question_themes** dominated by "false EQUIVALENT scares us
  more than no tool at all" — soundness story is not believed.

Hard kill triggers and recovery in [kill_criteria.md](kill_criteria.md).

---

## What we will NOT show during the sprint

- The leaderboard. It does not exist yet; mention conceptually only.
- The audit-ledger format. Concept only.
- Internal numbers from B3D / B9 audits. Cite the **shape** of the
  result, not the headline number, to avoid premature claim drift.

We let prospective users tell us what they want first, before pitching.

---

## What we WILL show

- The B9 audit doc (one paragraph summary).
- A demo of the engine on `picorv32_pcpi_mul` Case C (the MUL ↔ MULH
  trigger) returning UNDETERMINED rather than EQUIVALENT.
- A demo of the Action skeleton running locally on a fixture repo.
- A demo of an MCP call from a local Claude Code session (if the user
  is technical).

---

## What we ask but never promise

- "Would you pay $X/user/month?" — we ask. We do not commit to any
  price during the sprint.
- "Would you adopt the leaderboard score in your tool buying decision?"
  — we ask. We do not promise we'll score them by date Y.
- "Would you sign an audit-ledger pilot intent letter?" — we ask. We
  do not draft the letter during the sprint.

We treat all answers as **signal**, not contracts.

---

## After the sprint

- Day 8. Synthesize results in
  `runs/billion_dollar_wedge_discovery/artifacts/validation_results.md`.
- Day 9. Update [recommended_company_direction.md](recommended_company_direction.md)
  if any threshold triggered a pivot.
- Day 10. Begin the 14-day build window per
  [recommended_company_direction.md §"14-day plan"](recommended_company_direction.md).

---

## Owners

This sprint is run by the founder (Pranav). Claude Code can help draft
outreach copy and synthesize results but does not make outreach calls.
Each interview is the founder's call.

---

## See also

- [kill_criteria.md](kill_criteria.md) — what kills the wedge.
- [recommended_company_direction.md](recommended_company_direction.md) — the post-sprint plan.
- [non_obvious_pivots.md](non_obvious_pivots.md) — plan-B options if a pivot trigger fires.
- [docs/CLAIM_BOUNDARY_STANDARD.md](../../../docs/CLAIM_BOUNDARY_STANDARD.md) — what we can promise.
