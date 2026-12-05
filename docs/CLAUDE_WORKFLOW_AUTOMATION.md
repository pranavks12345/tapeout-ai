# CLAUDE_WORKFLOW_AUTOMATION.md — what's automated, what isn't

This document maps every part of the TapeOut task lifecycle to either an
automated script or a prompt-discipline rule. It is the inventory a new
contributor (human or AI) reads to understand "what is enforced for me"
versus "what I have to remember myself".

Companion to [TASK_LIFECYCLE.md](TASK_LIFECYCLE.md). If you change either
one, change the other.

---

## Scripts

All live under [scripts/](../scripts/). Run from the repo root.

| Script | What it does | Lifecycle step |
|---|---|---|
| `bootstrap_worktree.sh` | Creates a git worktree on a new branch and prints the standard onboarding reminders. | 1 |
| `create_task_skeleton.py` | Creates `runs/<task>/{RESULTS.md, results/results.json, artifacts/claim_boundaries.md, logs/, prompts/next_prompt.md}` with templated stubs. | 4 |
| `extract_changed_files.py` | Writes `git diff --name-only <base>...HEAD` to a file. Falls back to `git status --porcelain` when the base ref is unresolvable. | 14 |
| `check_forbidden_files.py` | Diffs a `changed_files.txt` against an `allowed_files.txt` allow-list. Exits non-zero if any change is outside the allow-list. | 5 / 14 |
| `validate_task_artifacts.py` | Checks structure: required dirs, required files, JSON validity, RESULTS.md mandatory section markers. | 15 |
| `package_task_artifacts.py` | Zips `runs/<task>/` (plus any `doc_index.txt` / `changed_files.txt` extras) into `bundles/<task>_bundle.zip` at repo root and prints absolute path, file count, size, SHA256. | 16 |
| `task_status.py` | Lightweight terminal dashboard for a single run: readiness verdict, metrics summary, validation status, bundle, changed-files count, next-prompt path. | (any time) |

Each script is single-file, has a `--help`, and exits non-zero on
structural failure. None of them edit source code; none of them touch
`shared/formal_equivalence.py`.

---

## Make targets

The [Makefile](../Makefile) wraps the scripts so they can be invoked
with `make` syntax. The Make targets are the canonical surface for
contributors who do not want to remember script paths.

| Target | Action |
|---|---|
| `make new-task TASK=<name>` | `python scripts/create_task_skeleton.py <name>` |
| `make validate-task TASK=<name>` | `python scripts/validate_task_artifacts.py runs/<name>` |
| `make package-task TASK=<name>` | `python scripts/package_task_artifacts.py runs/<name>` |
| `make changed-files TASK=<name>` | `python scripts/extract_changed_files.py --base main --output runs/<name>/artifacts/changed_files.txt` |
| `make task-status TASK=<name>` | `python scripts/task_status.py runs/<name>` |
| `make bootstrap-worktree BRANCH=<b> DIR=<d>` | `./scripts/bootstrap_worktree.sh <b> <d>` |

---

## Claude commands (slash commands)

Files under [.claude/commands/](../.claude/commands/). Each is a thin
prompt that invokes the relevant script(s) and applies the right
templates. Run as `/<command-name>` inside a Claude CLI session.

| Command | Wraps |
|---|---|
| `/new-task` | `create_task_skeleton.py` |
| `/validate-task` | `validate_task_artifacts.py` |
| `/package-task` | `package_task_artifacts.py` |
| `/task-status` | `task_status.py` |
| `/forbidden-file-check` | `check_forbidden_files.py` |
| `/next-prompt` | renders / inspects `runs/<task>/prompts/next_prompt.md` |
| `/soundness-review` | reads a run dir and reviews against the B9 + TESTING_RULES gates |
| `/claim-boundary-check` | reads `RESULTS.md` + `claim_boundaries.md` against `docs/CLAIM_BOUNDARY_STANDARD.md` |
| `/bundle-review` | unzips a bundle into a temp dir and validates it as a standalone artifact |

These commands exist so that human-typing-`/x` and prompt-template-`/x`
produce the same shape of work.

---

## What is enforced automatically (today)

- **Skeleton shape.** `create_task_skeleton.py` refuses to overwrite
  an existing run dir without `--force`.
- **Artifact structure.** `validate_task_artifacts.py` exits 1 on any
  missing required file or unparseable `results.json`.
- **Allow-list compliance.** `check_forbidden_files.py` exits 1 on any
  changed file outside the declared allow-list.
- **Bundle hash.** `package_task_artifacts.py` prints a SHA256 so two
  runs of the same content can be compared.
- **RESULTS.md section markers.** Validator looks for a readiness
  verdict, a commands-run section, a claim-boundaries pointer, and a
  next-prompt pointer. Missing → FAIL.

These are intentionally structural, not semantic. They cannot tell you
"this `false_equivalent_rate` is wrong"; they can tell you "you forgot
to write a `false_equivalent_rate` at all".

---

## What still depends on prompt discipline

The lifecycle requires *judgment* in several places that scripts cannot
enforce. These remain the session's responsibility:

- **The wedge.** No script knows whether a task is on-strategy. CLAUDE.md
  §1 and §3 are the source of truth; the session must read them.
- **FEC blast radius.** `check_forbidden_files.py` enforces an
  allow-list, but the *content* of that allow-list must come from the
  fec-soundness skill ([.claude/skills/fec-soundness/SKILL.md](../.claude/skills/fec-soundness/SKILL.md)).
  A task that declares `shared/*` allowed is technically passing the
  script and violating the contract.
- **B9 contract.** `validate_task_artifacts.py` does not check that
  bounded BMC success was correctly mapped to `UNDETERMINED`. That is
  a property of the engine's behavior, surfaced by the eval, read by
  a human.
- **Eight required metrics.** The validator checks that `results.json`
  parses; it does not check that all eight metrics from the eval-harness
  skill are present. Pass that bar in `RESULTS.md` review.
- **Claim boundaries.** A `claim_boundaries.md` can exist and still be
  wrong. The standard in [CLAIM_BOUNDARY_STANDARD.md](CLAIM_BOUNDARY_STANDARD.md)
  is human-judged.
- **Test labels.** "real RTL" vs "synthetic" vs "negative" are
  documented in TESTING_RULES.md §2 but not auto-detected. The session
  must label its own test cases honestly.

A future iteration can encode some of these as hooks
(see [HOOKS_PLAN.md](HOOKS_PLAN.md)), but the standing rule today is:
**every box on the lifecycle checklist is the session's responsibility,
even if no script checks it.**

---

## How automation grows

When we add a new mandatory check, we add it in this order:

1. document the rule (in TESTING_RULES.md, this file, or a skill)
2. write a script that enforces the rule on a new run
3. expose the script as a `make` target
4. expose it as a `/x` Claude command
5. (only after the rule has caught at least one real regression in
   manual review) consider adding it as a hook

Steps 1–4 are cheap. Step 5 is irreversible: a hook that fires on every
session is a contract with future contributors. We do not add hooks
that would block legitimate work.

---

## See also

- [docs/HOOKS_PLAN.md](HOOKS_PLAN.md) — which hooks are worth adding
  later, which are too risky now.
- [docs/PROMPT_PATTERNS.md](PROMPT_PATTERNS.md) — templates that
  reference the scripts above.
- [docs/SCALING_OPERATING_MODEL.md](SCALING_OPERATING_MODEL.md) — when
  automation moves from "encouraged" to "required" to "enforced".
