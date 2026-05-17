# HOOKS_PLAN.md — when to encode rules as Claude Code hooks

Hooks (configured in `.claude/settings.json`) fire on lifecycle events
(`PreToolUse`, `PostToolUse`, `Stop`, etc.) and run shell commands the
harness — not Claude — executes. They are the only way to *force* a
check; everything else is prompt discipline.

They are also the only way to break a session that was about to do the
right thing. This doc separates the hooks worth adding from the hooks
that would cost more than they save.

This is a **plan**, not a configuration. Implementation is deferred
behind explicit user approval, one hook at a time.

---

## Default posture

We do **not** ship aggressive hooks today. The cost of a wrong hook is
high: every future session pays it, and the failure mode is
"engineer-of-tomorrow blocked from doing the obvious thing". The bar
for adding a hook is:

1. The rule it enforces has caught at least one real regression in
   manual review.
2. The check is fast (sub-second).
3. The check is deterministic.
4. There is a clear, scriptable bypass for legitimate exceptions.
5. The rule is already documented in a binding doc (TESTING_RULES.md,
   CLAUDE.md §4, this doc, etc.).

A hook that fails any of these stays in this plan, not in
`settings.json`.

---

## Hooks worth adding (in priority order)

### H1. Forbidden-file check on write to `shared/formal_equivalence.py`

**Goal.** Prevent an accidental edit to the FEC engine from a session
whose task is not an FEC fix.

**Hook type.** `PreToolUse` on `Edit` / `Write`.

**Check.** If the target path is `shared/formal_equivalence.py` and the
current branch name does not match `^(fec/|b9-|b3-fec-|sv/.*-fec)`, exit
non-zero with a message: "this branch is not an FEC blast-radius branch
— either rename the branch or `git checkout fec/<name>` first."

**Risk.** Low. The branch-name heuristic is bypassable by renaming the
branch, which is the right escape hatch.

**Status.** **Recommended, deferred until at least one near-miss in
review.** Today no near-miss is on record; the script-based
`check_forbidden_files.py` covers the same ground after the fact.

---

### H2. Validate-artifacts on `Stop` for tasks with a `runs/<task>/` dir

**Goal.** A session that created a `runs/<task>/` directory should not
finish without a passing validator.

**Hook type.** `Stop`.

**Check.** For each `runs/<task>/` modified during the session, run
`python scripts/validate_task_artifacts.py runs/<task>`. If FAIL, print
the failure and *do not block* — just surface it as a strong reminder.
A blocking hook here would prevent legitimate "I'm checkpointing
mid-task" sessions.

**Risk.** Medium. False alarms on mid-task checkpoints. Mitigated by
making it advisory, not blocking.

**Status.** **Worth piloting after the validator has been used manually
on three to five real tasks.**

---

### H3. Claim-boundary reminder when writing to public-facing docs

**Goal.** Anyone writing to `README.md`, `docs/STARTUP_STRATEGY.md`,
`docs/SYSTEMVERILOG_SUPPORT.md`, or `.github/**` is forced to read
[docs/CLAIM_BOUNDARY_STANDARD.md](CLAIM_BOUNDARY_STANDARD.md) before
committing.

**Hook type.** `PreToolUse` on `Edit` / `Write` for paths matching the
above.

**Check.** Append a one-line `<system-reminder>` to the prompt: "you are
editing a public-facing doc; the claim-boundary standard applies. See
docs/CLAIM_BOUNDARY_STANDARD.md."

**Risk.** Very low. It is a reminder, not a block.

**Status.** **Safe to add. Recommended.** This is the first hook a future
operating-system task should land.

---

### H4. Tests reminder when editing `shared/formal_equivalence.py`

**Goal.** Surface the required test set (FSM + picorv32 + B3D + B3E +
unit) before a session forgets one.

**Hook type.** `PreToolUse` on `Edit` of `shared/formal_equivalence.py`.

**Check.** Print a `<system-reminder>` enumerating the required test
runs and the false_equivalent_rate gate. Non-blocking.

**Risk.** Very low.

**Status.** **Safe to add. Recommended after H3.**

---

### H5. Package reminder on `Stop` if `runs/<task>/` exists but no bundle

**Goal.** "Task is not done without a bundle." If a session created a
`runs/<task>/RESULTS.md` but never produced `<task>_bundle.zip`, remind
on Stop.

**Hook type.** `Stop`.

**Check.** For each `runs/<task>/` with a `RESULTS.md`, check whether
`<task>_bundle.zip` exists at repo root. If missing, print the
`scripts/package_task_artifacts.py` command. Non-blocking.

**Risk.** Low; advisory.

**Status.** **Worth piloting after H2.**

---

### H6. Forbidden-write check against `runs/<task>/artifacts/allowed_files.txt`

**Goal.** A stronger version of H1, using the task-declared allow-list
instead of a branch-name heuristic.

**Hook type.** `PreToolUse` on `Edit` / `Write`.

**Check.** If `runs/<task>/artifacts/allowed_files.txt` exists for the
current task, run `check_forbidden_files.py` against the proposed write
target. If FAIL, block.

**Risk.** Medium-high. Requires the session to maintain the allow-list
mid-flight; a stale allow-list will produce false blocks. Recommend
opt-in via a per-task flag rather than blanket enabling.

**Status.** **Worth piloting once allowed_files.txt is being maintained
on every task.** Currently most tasks declare allow-lists in the prompt
but not in a checked-in file. Build the habit first.

---

### H7. Test-realism reminder on `Stop` / `PreCompact`

**Goal.** Surface the realism gate near the end of a session so a task
that is about to be packaged cannot quietly ship with a missing or stale
`artifacts/test_realism_summary.json`.

**Hook type.** `Stop` (and optionally `PreCompact`).

**Check.** For each `runs/<task>/` modified during the session, run:

```bash
python scripts/validate_test_realism.py runs/<task>
```

Behavior:

- If the script reports `WARN` (e.g. summary missing on a non-product-ready
  task): print the WARN lines and a copy-pasteable command to fill in the
  summary. **Non-blocking.** Mid-task checkpoints are legitimate.
- If the script reports `FAIL` (product-ready claim with no real evidence,
  no negative on a behavior-changing surface, etc.): print the FAIL lines
  and recommend running `/test-realism-review`. **Non-blocking by default**
  — promote to blocking only after the standard has caught a real
  regression in manual review.

**Risk.** Low when advisory. The script is fast (sub-second; pure JSON +
regex). False positives are rare because the gate only fires when
`product_ready_claimed = true`.

**Status.** **Safe to add as advisory after H2 lands.** Promote to
blocking only after at least one near-miss is on record. The standing
rule from CLAUDE_WORKFLOW_AUTOMATION.md applies: documentation first,
script second, make target third, command fourth, hook fifth — and
**advisory before blocking**.

---

### H8. Auto-include realism check in final packaging

**Goal.** When `package_task_artifacts.py` runs, ensure the bundle
includes a realism summary that has been validated.

**Hook type.** Not a Claude hook — this is a script invariant. The
`/package-task` flow today calls `validate_task_artifacts.py`, which now
delegates to `validate_test_realism.py`. So packaging a bundle whose
realism summary FAILs will fail the lifecycle step 15 check
(per docs/TASK_LIFECYCLE.md).

**Risk.** None — this is the natural consequence of the validator
update. Documenting it here so future contributors know the realism gate
is enforced at packaging time, not just at hook time.

**Status.** **Already enforced** via the updated
`validate_task_artifacts.py`. No new Claude hook required.

---

## Hooks NOT worth adding (today)

### N1. Blocking-on-any-`Write` "did you write RESULTS.md yet?"

**Why not.** A `Write` to `tests/unit/test_formal_equivalence.py` ten
minutes into a fix is exactly the right thing to do — the session writes
`RESULTS.md` *after* it knows what passed. A blocking hook here forces
either lying or working around the hook.

### N2. Auto-running `pytest` on every `Stop`

**Why not.** Slow (10–60 s), and a session may legitimately stop
mid-implementation. The right place to gate is PR review, not session
Stop.

### N3. Blocking commits to `main`

**Why not.** GitHub branch protection rules already enforce this. A
client-side hook is redundant *and* annoyable to debug.

### N4. Auto-pushing branches on Stop

**Why not.** Pushing is a deliberate decision. A session that crashes
mid-fix should not auto-publish an in-progress diff.

### N5. Auto-bundling on Stop

**Why not.** `package_task_artifacts.py` writes `<task>_bundle.zip` at
repo root. Auto-running it on every Stop would litter the root with
half-finished bundles every time a session paused.

### N6. Anything that runs Yosys / iverilog / benchmark code in a hook

**Why not.** These can take minutes. A hook is the wrong place. Use a
script or a `make` target.

### N7. Forcing `Stop` to write a final summary

**Why not.** This is a quality-of-output check, not a structural one.
Hooks are bad at judging text quality.

### N8. Anything irreversible

**Why not.** Hooks that delete, push, force-overwrite, or commit are
how a bad day becomes a very bad day. We never write hooks that take
destructive actions without explicit confirmation.

---

## What a phased rollout looks like

If we adopt hooks in priority order:

| Phase | Hook | Trigger |
|---|---|---|
| 0 (today) | none enforced | rules are documented; humans enforce them |
| 1 | H3 (claim-boundary reminder) | public-doc edits |
| 2 | H4 (tests reminder) | FEC engine edits |
| 3 | H2 (validate on Stop, advisory) | run-dir present |
| 3b | H7 (realism reminder on Stop, advisory) | run-dir present |
| 4 | H5 (package reminder, advisory) | run-dir + RESULTS.md present |
| 5 | H1 (FEC blast-radius blocker) | only after at least one near-miss in review |
| 6 | H6 (allow-list blocker, opt-in) | only after allowed_files.txt is universally maintained |
| 7 | H7 promoted to blocking | only after the realism gate has caught at least one false-positive product-ready claim |

We do not skip phases. A phase that has not surfaced a real failure
does not earn the next one.

---

## How to add a hook (when the time comes)

1. Open a planning doc under `runs/<task>/` describing the hook and the
   bypass.
2. Add to `.claude/settings.json` (project-level, not user-level — the
   hook applies to the repo, not the editor).
3. Use the `/update-config` skill if hand-editing settings is risky.
4. Test the hook on a known-failing case and a known-passing case in a
   throwaway worktree.
5. Open a PR; the PR body must cite which TESTING_RULES.md rule the
   hook encodes.

A hook merged without a citation in TESTING_RULES.md is removable on
sight.

---

## See also

- [docs/CLAUDE_WORKFLOW_AUTOMATION.md](CLAUDE_WORKFLOW_AUTOMATION.md) —
  the broader automation inventory.
- [docs/TASK_LIFECYCLE.md](TASK_LIFECYCLE.md) — the lifecycle these
  hooks would enforce.
- Claude Code hooks reference (external; use `/update-config` for safe
  edits to `settings.json`).
