# Claim boundaries — tapeout_operating_system_v2

Anchored in [docs/CLAIM_BOUNDARY_STANDARD.md](../../../docs/CLAIM_BOUNDARY_STANDARD.md).

This task is **operations work**, not product work. It does not move
any soundness / coverage / runtime metric. Its claim surface is
narrow.

---

## What this task *claims*

- The repo's task-lifecycle is now reproducible via scripts and
  documented in [docs/TASK_LIFECYCLE.md](../../../docs/TASK_LIFECYCLE.md).
- Structural validation of a `runs/<task>/` bundle is one command:
  `python scripts/validate_task_artifacts.py runs/<task>`.
- Bundle packaging is one command:
  `python scripts/package_task_artifacts.py runs/<task>`.
- New task skeletons are one command:
  `python scripts/create_task_skeleton.py <task>`.
- Forbidden-file checks are one command:
  `python scripts/check_forbidden_files.py --allowed ... --changed ...`.
- Worktree onboarding is one command:
  `./scripts/bootstrap_worktree.sh <branch> <dir>`.
- All seven scripts pass smoke tests (logs in
  `runs/tapeout_operating_system_v2/logs/script_smoke_tests.log`).
- The new slash commands `/new-task`, `/validate-task`,
  `/package-task`, `/task-status`, `/soundness-review`,
  `/claim-boundary-check`, `/next-prompt`, `/forbidden-file-check`,
  `/bundle-review` exist under `.claude/commands/`.
- The new docs `TASK_LIFECYCLE.md`, `PROMPT_PATTERNS.md`,
  `CLAIM_BOUNDARY_STANDARD.md`, `WORKTREE_PLAYBOOK.md`,
  `HOOKS_PLAN.md`, `SCALING_OPERATING_MODEL.md`,
  `CONTRIBUTOR_OPERATING_MODEL.md`, `OSS_RELEASE_GATES.md`,
  `CLAUDE_WORKFLOW_AUTOMATION.md` exist under `docs/`.

## What this task explicitly **does not** claim

- That the FEC engine's `false_equivalent_rate` changed (it did not;
  no engine file was touched).
- That `false_equivalent_rate` is 0 on any cohort *because of this
  task* (it is 0, and was 0 before; this task did not re-measure).
- That the new scripts catch *all* lifecycle violations — they catch
  structural ones; the eight required eval-harness metrics are not
  individually verified.
- That hooks are now enforcing rules — [docs/HOOKS_PLAN.md](../../../docs/HOOKS_PLAN.md)
  is a *plan*, not a configuration. Today no hook fires.
- That the CONTRIBUTOR_OPERATING_MODEL.md activates today —
  it is forward-looking and activates at Stage 4 of
  SCALING_OPERATING_MODEL.md.
- That public release tiers (3, 4, 5) are unlocked — they are
  defined and gated; nothing is shipped publicly yet.

## What is unknown

- Whether the structural validator is *strict enough* to catch every
  real failure mode. We have not yet had a Stage-2-and-beyond task
  fail the validator in a way that exposed a missing check.
- Whether the slash commands will be invoked vs the underlying scripts
  directly. Adoption is a behavioral, not a technical, question.
- Whether the prompt patterns in `PROMPT_PATTERNS.md` are
  comprehensive enough to cover every future task type, or whether new
  patterns will need to be added (we expect: yes, additively).
- Whether contributor onboarding works in practice. The
  CONTRIBUTOR_OPERATING_MODEL.md is theory; it will be tested at Stage 4.

## Evidence trail

| Claim | Evidence path |
|---|---|
| 7 scripts exist and pass smoke tests | `runs/tapeout_operating_system_v2/logs/script_smoke_tests.log` |
| Validator exit-codes correctly on PASS/FAIL | same log + `runs/tapeout_operating_system_v2/logs/validation_self_test.log` |
| 9 new slash commands exist | `runs/tapeout_operating_system_v2/artifacts/command_inventory.csv` |
| 9 new docs exist | `runs/tapeout_operating_system_v2/artifacts/doc_inventory.csv` |
| Makefile targets work | `runs/tapeout_operating_system_v2/logs/script_smoke_tests.log` |
| Bundle produced | (final summary, prints absolute path + SHA256) |

## Allowed external claims after this task

- "TapeOut AI's task lifecycle is repo-encoded: every task produces
  a bundle, every bundle validates against a fixed schema, every
  claim is traceable to a checked-in `results.json`."
- "Bootstrap a new TapeOut task in one command: `python scripts/create_task_skeleton.py <task>`."

## Forbidden external claims after this task

- "TapeOut now prevents false EQUIVALENT mechanically." (Mechanisms
  prevent *some* structural failures; soundness is still proved by
  the engine, not the scripts.)
- "TapeOut's release process is automated." (Release tiers are
  *defined*; release execution is still founder-led.)
- "External contributors can start working today." (Stage 4 has not
  opened; the model is forward-looking.)
- Any quantitative claim about engine performance (this task did not
  measure engine performance).
