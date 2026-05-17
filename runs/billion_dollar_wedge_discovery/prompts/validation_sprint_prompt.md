# validation_sprint_prompt.md

The Claude Code session that helps the founder operate the validation
sprint day-by-day.

## Day 1 prompt

```
We're starting day 1 of the validation sprint at
runs/billion_dollar_wedge_discovery/artifacts/validation_sprint.md.

Today's tasks:
1. Refine the target list — 20 placeholder slots; help me identify
   real targets per profile.
   - Profile A (chip startup engineer): 8 people. Help me search
     LinkedIn / GitHub for AI-RTL active users.
   - Profile B (OSS chip maintainer): 4 people. Help me grep recent
     OpenROAD / picorv32 / ibex / BlackParrot / OpenC910 / TinyTapeout
     commits for active maintainers.
   - Profile C (AI-EDA tool builder): 3 people. Help me identify the
     CTO / founder of ChipAgents, Silimate, Bronco, Moores Lab, Visibl
     where their contact info is publicly listed.
   - Profile D (FPGA / embedded engineer): 3 people.
   - Profile E (compliance / regulated): 2 people.

2. For each target, draft the personalized first message — same
   master template, varied by what I know about the person.

3. Build the validation_tracker.md.

Allowed-files: runs/billion_dollar_wedge_discovery/artifacts/ (new
files only).

Forbidden: shared/, agents/, kg/, any other directory edit.
```

## Day 4 prompt (after replies start arriving)

```
We're on day 4 of the validation sprint. Some targets have replied.

Tasks:
1. For each reply: draft the profile-tailored second message with the
   8 discovery questions, varied by profile.

2. Open a per-target interview-prep doc with the 8 questions + space
   for notes during the call.

3. If a target is willing to install the Action skeleton, prepare the
   pilot-install walkthrough doc (5-min step-by-step).

Allowed-files: runs/billion_dollar_wedge_discovery/artifacts/ + a new
runs/billion_dollar_wedge_discovery/artifacts/interview_notes/ subdir.

Forbidden: shared/, agents/, kg/, any code surface.
```

## Day 7 prompt (synthesis)

```
We're on day 7. Interviews are done. Help me synthesize.

1. Read every interview_notes/<target>.md.

2. Compute the metrics defined in validation_sprint.md:
   - interest_rate
   - install_rate
   - MCP_demand_rate
   - leaderboard_interest_rate
   - compliance_signal_count
   - pricing_median
   - AI-EDA vendor publish-score-rate
   - kill_question_themes

3. Write runs/billion_dollar_wedge_discovery/artifacts/validation_results.md
   reporting:
   - Each metric.
   - Comparison against thresholds in validation_sprint.md.
   - Continue / pivot / kill verdict.
   - Top 3 unexpected findings (things we didn't predict).
   - Top 3 quotes (anonymized).

4. If the verdict is "continue", proceed to
   prompts/mvp_build_prompt.md.

5. If the verdict is "pivot", proceed to
   prompts/pivot_prompt_if_needed.md.

6. If the verdict is "kill", write a one-page shutdown / restart note
   for the founder.

Allowed-files: runs/billion_dollar_wedge_discovery/artifacts/validation_results.md (new).

Forbidden: source code edits.
```
